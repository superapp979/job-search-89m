"""Источник: сайты фирм — открытые XML-ленты вакансий фирм, которые ведут набор через Personio.

У каждой такой фирмы есть публичная лента https://<фирма>.jobs.personio.de/xml — без ключа и без входа.
Общего каталога нет, поэтому список фирм у каждого пользователя свой, по его региону:
1. discover(): программа берёт фирмы, чьи вакансии вокруг города пользователя уже нашли другие источники,
   и проверяет, есть ли у них такая страница (результат — таблица firmen_seiten);
2. пользователь сам добавляет ссылки в мастере (config.json → personio.companies: {"поддомен": "название"}).
Расстояние отсекает общий фильтр по названию города (location_filter)."""
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

from .source_arbeitnow import html_to_text


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (job-search-mvp/0.1)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def fetch_company(sub, company):
    """Все открытые вакансии одной фирмы → список нормализованных вакансий."""
    root = ET.fromstring(_get(f"https://{sub}.jobs.personio.de/xml?language=de"))
    out = []
    for p in root.findall("position"):
        pid = (p.findtext("id") or "").strip()
        title = re.sub(r"\s+", " ", p.findtext("name") or "").strip()
        if not pid or not title or re.search(r"initiativ|teambewerbung", title, re.I):
            continue  # «Initiativbewerbung» — не вакансия; инициативные отклики ведём во вкладке «Инициатив»
        offices = [p.findtext("office") or ""] + [o.text or "" for o in p.findall("additionalOffices/office")]
        offices = [o.strip() for o in offices if o and o.strip()]
        parts = []
        for d in p.findall("jobDescriptions/jobDescription"):
            head = (d.findtext("name") or "").strip()
            body = html_to_text(d.findtext("value") or "")
            parts.append(f"{head}\n{body}" if head else body)
        meta = " · ".join(x for x in (", ".join(offices), p.findtext("schedule"), p.findtext("employmentType"),
                                      p.findtext("seniority"), p.findtext("department")) if x)
        desc = (meta + "\n\n" + "\n\n".join(parts)).strip()
        remote = 1 if re.search(r"remote|home\s*-?office|hybrid|mobil", " ".join(offices) + " " + title, re.I) else 0
        url = f"https://{sub}.jobs.personio.de/job/{pid}?language=de"
        out.append(({
            "source": "personio",
            "source_id": f"{sub}:{pid}",
            "title": title,
            "company": (p.findtext("subcompany") or "").strip() or company,
            "location": ", ".join(offices),
            "distance_km": None,
            "remote": remote,
            "url": url,
            "external_url": url,
            "published": (p.findtext("createdAt") or "")[:10] or None,
            "description": desc[:15000],
        }, {"personio": sub, "department": p.findtext("department"), "occupation": p.findtext("occupationCategory")}))
    return out


_LEGAL = re.compile(r"\b(gmbh|ag|se|kg|kgaa|ohg|co|mbh|ug|e\.?\s?v|gruppe|group|deutschland|germany|holding)\b\.?", re.I)
_LINK = re.compile(r"(?:https?://)?([a-z0-9][a-z0-9-]*)\.jobs\.personio\.(?:de|com)", re.I)


def parse_links(lines):
    """Строки из мастера («https://firma.jobs.personio.de» или «firma.jobs.personio.de Название») → ({sub: название}, непонятые)."""
    ok, bad = {}, []
    for ln in lines:
        m = _LINK.search(ln)
        if not m:
            bad.append(ln)
            continue
        name = re.sub(r"^[\s,;:–—-]+|[\s,;:–—-]+$", "", re.sub(r"^\S+", "", ln[m.start():]))
        sub = m.group(1).lower()
        ok[sub] = name or sub.replace("-", " ").title()
    return ok, bad


def slugs(company):
    """Возможные адреса страницы по полному названию фирмы: с правовой формой и без неё."""
    def slug(s):
        s = s.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
        return re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return [s for s in dict.fromkeys([slug(company), slug(_LEGAL.sub(" ", company))]) if 4 <= len(s) <= 60]


def discover(db, is_near, limit=40, pause=0.3, log=lambda m: None):
    """Проверяет до limit ещё не проверенных фирм из базы: есть ли своя страница и вакансии в регионе. Возвращает, сколько найдено."""
    import time
    from .core import now
    # и отсеянные вакансии тоже: сама вакансия не подошла, но фирма из региона
    rows = db.q("SELECT company, location, MAX(created_at) c FROM jobs WHERE company != '' AND source != 'personio' "
                "GROUP BY company, location ORDER BY c DESC LIMIT 5000")
    rows = [r for r in rows if is_near(r["location"])]
    seen = {r["sub"] for r in db.q("SELECT sub FROM firmen_seiten WHERE ok=1 OR checked_at >= date('now','-60 day')")}
    found = checked = 0
    for r in rows:
        todo = [s for s in slugs(r["company"]) if s not in seen]
        if not todo:
            continue
        if checked >= limit:
            break
        checked += 1
        for sub in todo:
            seen.add(sub)
            ok = 0
            try:
                jobs = fetch_company(sub, r["company"])
                ok = int(any(is_near(j["location"]) for j, _ in jobs))  # однофамилец из другого города не нужен
            except urllib.error.HTTPError as e:
                if e.code != 404:  # 429/5xx — сайт занят: не запоминаем, проверим в другой раз
                    log(f"Сайты фирм: проверка прервана ({e.code})")
                    return found
            except ET.ParseError:
                pass
            except OSError:
                continue
            db.x("INSERT OR REPLACE INTO firmen_seiten(sub, name, ok, checked_at) VALUES(?,?,?,?)", (sub, r["company"], ok, now()))
            time.sleep(pause)
            if ok:
                found += 1
                break
    return found


def companies(db, cfg):
    """Все фирмы пользователя: найденные программой + добавленные вручную (ручные важнее)."""
    pcfg = cfg.get("personio") or {}
    auto = {r["sub"]: r["name"] for r in db.q("SELECT sub, name FROM firmen_seiten WHERE ok=1")} if pcfg.get("auto", True) else {}
    return {**auto, **(pcfg.get("companies") or {})}
