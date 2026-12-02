"""Источник: service.bund.de — общий портал вакансий госслужбы: Bund, все земли, города и коммуны (в т. ч. interamt).

Ключ не нужен. Основной режим — поиск на портале по земле пользователя и по его поисковым запросам из профиля;
оставляем вакансии, у которых место работы в радиусе поиска (мастер, шаг «Город»). Так у каждой земли есть
свой региональный источник госслужбы. Если земля не задана — запасной режим: RSS-лента ~500 последних
вакансий по всей Германии, отбор по городу и словам из направлений профиля.
Описание берём со страницы вакансии (только для отобранных, с паузой между запросами)."""
import html
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

SEARCH = ("https://www.service.bund.de/Content/DE/Stellen/Suche/Formular.html?nn=4642046&type=0&searchResult=true"
          "&resultsPerPage=100&cl2Addresses_Adresse_State={land}&templateQueryString={q}")
BASE = "https://www.service.bund.de/"
FEED = "https://www.service.bund.de/Content/Globals/Functions/RSSFeed/RSSGenerator_Stellen.xml?nn=4642046&resultsPerPage=500"
HEADERS = {"User-Agent": "Mozilla/5.0 (job-search-mvp/0.1)"}

def _get(url, timeout=40):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _field(desc, name):
    m = re.search(name + r":\s*<strong>([^<]*)</strong>", desc or "")
    return html.unescape(m.group(1)).strip() if m else ""


def feed_items():
    """Все пункты ленты: [{title, link, employer, place, published}]."""
    root = ET.fromstring(_get(FEED))
    out = []
    for it in root.iter("item"):
        desc = it.findtext("description") or ""
        link = (it.findtext("link") or "").split("#")[0]
        pub = it.findtext("pubDate")
        try:
            published = parsedate_to_datetime(pub).date().isoformat() if pub else None
        except (TypeError, ValueError):
            published = None
        out.append({"title": html.unescape(it.findtext("title") or "").strip(), "link": link,
                    "employer": _field(desc, "Arbeitgeber"), "place": _field(desc, "Ort"),
                    "deadline": _field(desc, "Bewerbungsfrist"), "published": published})
    return out


def relevant(item):
    from .filters import nearby, topic_match
    city = re.sub(r"^\d{5}\s*", "", item["place"]).lower()
    return bool(city) and any(c in city for c in nearby()) and topic_match(item["title"])


def search(land, query):
    """Поиск на портале: [{title, link, employer}] по земле («Bayern» → bayern) и запросу."""
    import urllib.parse
    url = SEARCH.format(land=urllib.parse.quote(land.lower().replace(" ", "-")), q=urllib.parse.quote(query))
    out = []
    for m in re.finditer(r'<a href="(IMPORTE/Stellenangebote/[^"]+?\.html)[^"]*"[^>]*>(.*?)</a>', _get(url), re.S):
        block = m.group(2)
        t = re.search(r"<h3><em>[^<]*</em>(.*?)</h3>", block, re.S)
        e = re.search(r"<em>Arbeitgeber</em>(.*?)</p>", block, re.S)
        clean = lambda x: html.unescape(re.sub(r"<[^>]+>", "", x or "")).replace("\xad", "").strip()
        out.append({"title": clean(t.group(1) if t else ""), "link": BASE + m.group(1).split(";")[0],
                    "employer": clean(e.group(1) if e else ""), "place": "", "deadline": "", "published": None})
    return out


def _place(page):
    m = re.search(r"<dt>Ort</dt>\s*<dd>([^<]+)", page)
    return html.unescape(m.group(1)).strip() if m else ""


def detail_text(url, page=None):
    """Текст страницы вакансии: краткая информация + само объявление (без меню и подвала сайта)."""
    s = page or _get(url)
    i = s.find('<div class="content"')
    j = s.find('id="footer"')
    t = s[i if i >= 0 else 0: j if j > i else None]
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    t = re.sub(r"<li[^>]*>", "• ", t, flags=re.I)
    t = re.sub(r"<(br|/p|/li|/h\d|/dd|/dt|/tr|/div)[^>]*>", "\n", t, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xad", "")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t).strip()
    # служебный абзац портала («service.bund.de ist nur die Veröffentlichungsplattform…») и строки меню не нужны
    t = re.sub(r"Hinweis: service\.bund\.de ist nur.*?Stelle bewerben möchten\n", "", t, flags=re.S)
    t = re.sub(r"^.*?Information per E-Mail weiterempfehlen\n", "", t, flags=re.S)
    return t[:12000]


def normalize(item, description):
    m = re.search(r"/Stellenangebote/(.+?)\.html", item["link"])
    city = re.sub(r"^\d{5}\s*", "", item["place"])
    return {
        "source": "bund",
        "source_id": m.group(1) if m else item["link"],
        "title": item["title"],
        "company": item["employer"],
        "location": city,
        "distance_km": None,
        "remote": 1 if re.search(r"homeoffice|mobiles arbeiten|mobile arbeit", description, re.I) else 0,
        "url": item["link"],
        "external_url": None,
        "published": item["published"],
        "description": description,
    }


def _profile_queries(limit=12):
    from .core import load_profil
    qs = []
    for kind in ("main", "planb"):
        p = load_profil(kind) or {}
        if kind == "planb" and not p.get("enabled", True):
            continue
        for r in p.get("richtungen") or []:
            qs += r.get("queries") or []
    return list(dict.fromkeys(q.strip() for q in qs if q.strip()))[:limit]


def fetch(known=lambda source_id: False, pause=0.7, land=""):
    """Отобранные вакансии с описанием. known(source_id) → True, если уже в базе (страницу не качаем)."""
    from .filters import nearby, topic_match
    queries = _profile_queries() if land else []
    jobs, seen = [], set()
    if queries:
        items = []
        for q in queries:
            try:
                items += search(land, q)
            except Exception:
                continue
            time.sleep(pause)
        near = nearby()
        for it in items:
            m = re.search(r"/Stellenangebote/(.+?)\.html", it["link"])
            sid = m.group(1) if m else it["link"]
            if sid in seen or known(sid) or not topic_match(it["title"]):
                continue  # поиск портала полнотекстовый: в названии должны быть слова из направлений
            seen.add(sid)
            try:
                page = _get(it["link"])
            except Exception:
                continue
            time.sleep(pause)
            it["place"] = _place(page)
            if not any(c in it["place"].lower() for c in near):
                continue  # другой конец земли
            jobs.append((normalize(it, detail_text(it["link"], page)), it))
        return jobs
    for it in feed_items():  # земля не задана — запасной режим по общей ленте
        if not relevant(it):
            continue
        m = re.search(r"/Stellenangebote/(.+?)\.html", it["link"])
        if m and known(m.group(1)):
            continue
        try:
            desc = detail_text(it["link"])
        except Exception:
            desc = ""
        jobs.append((normalize(it, desc), it))
        time.sleep(pause)
    return jobs
