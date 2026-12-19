"""Повторы: одна и та же вакансия с разных площадок, с обрезанным названием («Prozessmanag...») или другой записью фирмы.

Осторожность важнее полноты: лишний повтор — мелочь, спрятанная настоящая вакансия — потеря. Поэтому разные фирмы
считаются одной вакансией только при длинном одинаковом названии в том же городе или при одинаковом тексте."""
import re

from .filters import _INVISIBLE, same_company

TEXT_MIN = 600        # с такой длины описание считаем полным текстом
MAX_AGE_DAYS = 45     # старше — скорее новая публикация, чем повтор
_PAREN = re.compile(r"\((?!\s*junior)[^)]*\)|\((?!\s*junior)[^)]*$", re.I)
_SLASH = re.compile(r"\b[mwfdxi]\s*/\s*[mwfdxi](\s*/\s*[mwfdxi*]+)?\b|\bmwd\b|\bgn\b", re.I)
_INNEN = re.compile(r"(?<=\w)(?:\*|:|_|/)-?in(?:nen)?\b", re.I)
_NOISE = re.compile(r"mitarbeiter dringend gesucht|ab sofort|\bjob in\b.*$|inklusiver job", re.I)
_LEGAL = re.compile(r"\b(gmbh|ag|se|kg|kgaa|ohg|co|mbh|ug|e\.?\s?v|eg|bv|b\.\s?v|ltd|limited|inc|aktiengesellschaft|"
                    r"gruppe|group|deutschland|germany|holding|unbekannt|recruiting de)\b\.?", re.I)
_CUT = re.compile(r"(\.\.\.|…)\)?\s*$")


def _words(s):
    return re.sub(r"[^a-zäöüß0-9+#]+", " ", s.lower()).strip()


def _company(c):
    return _words(_LEGAL.sub(" ", _INVISIBLE.sub("", c or "").lower()))


def _cities(loc):
    loc = re.sub(r"\(.*?\)|\d{5}", " ", loc or "")
    return {_words(p) for p in re.split(r"[,;/|]", loc) if len(_words(p)) > 2} - {
        # регионы — не город: по ним нельзя решить, что это одно и то же место
        "deutschland", "germany", "beliebiger ort", "remote", "homeoffice", "bundesweit", "nrw", "nordrhein westfalen",
        "ruhr", "ruhrgebiet", "westfalen", "rheinland", "bayern", "baden württemberg", "hessen", "sachsen", "thüringen",
        "sachsen anhalt", "niedersachsen", "brandenburg", "rheinland pfalz", "saarland", "schleswig holstein",
        "mecklenburg vorpommern"}


def info(job):
    raw = _INVISIBLE.sub("", job["title"] or "")
    cut = bool(_CUT.search(raw))
    raw = _NOISE.sub(" ", _CUT.sub("", raw))
    raw = re.sub(r"\(\s*junior\s*\)", "junior", raw, flags=re.I)
    raw = _INNEN.sub("", raw)
    # «SoftwareOne GmbH: Hauptbuchhalter»: фирма в названии делает похожими разные должности — убираем её
    firm = (job["company"] or "").strip()
    if len(firm) >= 4:
        raw = re.sub(rf"^\s*{re.escape(firm)}\s*[:–—|-]\s*", "", raw, flags=re.I)
    cities = _cities(job["location"])
    marked = _SLASH.sub(" ", _PAREN.sub(" \x00 ", raw))
    core = _words(re.split(r"\x00|\s[–—|-]\s|,\s", marked.strip(" \x00"), maxsplit=1)[0])
    full = _words(marked.replace("\x00", " "))
    for c in cities:  # «… in Essen», «… Hagen» в конце названия — это город, а не другая должность
        full = re.sub(rf"(?:\s(?:in|standort))?\s{re.escape(c)}$", "", full)
    return {"full": full, "core": core, "cut": cut, "company": _company(job["company"]), "cities": cities,
            "text": job["description"] or ""}


def _prefix(short, long):
    return len(short["full"]) >= 18 and len(short["full"].split()) >= 3 and long["full"].startswith(short["full"])


def _same_text(a, b):
    if len(a) < TEXT_MIN or len(b) < TEXT_MIN:
        return False
    wa, wb = _words(a[:4000]).split(), _words(b[:4000]).split()
    sa, sb = ({tuple(w[i:i + 4]) for i in range(len(w) - 3)} for w in (wa, wb))
    return bool(sa and sb) and len(sa & sb) / min(len(sa), len(sb)) >= 0.75


def same_job(a, b, strict=False):
    """a, b — результаты info(). strict=True: только в пределах одной фирмы."""
    if not a["full"] or not b["full"]:
        return False
    city = bool(a["cities"] & b["cities"])
    ta, tb = set(a["full"].split()), set(b["full"].split())
    similar = len(ta & tb) / min(len(ta), len(tb)) >= 0.75
    if a["company"] and b["company"] and same_company(a["company"], b["company"]):
        if a["full"] == b["full"]:
            return True
        if a["cut"] and _prefix(a, b) or b["cut"] and _prefix(b, a):
            return True
        # одно название с подзаголовком, другое без: «Junior AI Security Engineer» и «… – Sichere GenAI-Systeme»
        for x, y in ((a, b), (b, a)):
            if city and not x["cut"] and x["full"] == x["core"] == y["core"] and len(x["core"].split()) >= 3:
                return True
        return similar and _same_text(a["text"], b["text"])
    if strict or not city:
        return False
    if a["full"] == b["full"] and len(ta) >= 5:
        return True
    return similar and _same_text(a["text"], b["text"])


_REJECTED = ("(filter_reason LIKE 'стоп-фактор%' OR filter_reason LIKE 'скорее нет%' OR filter_reason LIKE 'не по профилю (ИИ%')")
_APPLIED = "('beworben','antwort','interview','angebot','absage')"


def _rank(j):
    """Какую карточку оставить: сначала ту, с которой человек уже работал, потом с полным текстом и целым названием."""
    return (j["status"] != "neu", bool((j["notes"] or "").strip()), len(j["description"] or "") >= TEXT_MIN,
            not _CUT.search(j["title"] or ""), bool(j["company"]), j["score"] or 0, -j["id"])


def cleanup(db, log=lambda m: None, dry=False):
    """Убирает повторы из «Новых». Возвращает список (id, причина, id оставленной карточки, пояснение)."""
    from .core import now
    cards = [dict(r) for r in db.q("SELECT * FROM jobs WHERE filter_reason IS NULL AND source!='initiativ' "
                                   "AND status IN ('neu','interessant','unterlagen')")]
    inf = {j["id"]: info(j) for j in cards}
    out, gone = [], set()

    def archive(j, reason, other, note):
        out.append((j["id"], reason, other["id"], note))
        gone.add(j["id"])
        if dry:
            return
        db.x("UPDATE jobs SET status='archiv', filter_reason=?, status_changed_at=?, "
             "notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?", (reason, now(), note, j["id"]))
        db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (j["id"], now(), "archiv"))

    # 1. на эту вакансию уже есть отклик или ответ
    applied = [dict(r) for r in db.q(f"SELECT * FROM jobs WHERE status IN {_APPLIED} AND source!='initiativ' "
                                     "AND COALESCE(applied_at, created_at) >= date('now','-120 day')")]
    applied = [(r, info(r)) for r in applied]
    # 2. та же вакансия с полным текстом уже проверена и не подошла, а эта копия — только название
    rejected = [dict(r) for r in db.q(f"SELECT * FROM jobs WHERE {_REJECTED} AND length(description) >= ? "
                                      "AND created_at >= date('now', ?)", (TEXT_MIN, f"-{MAX_AGE_DAYS} day"))]
    rejected = [(r, info(r)) for r in rejected]
    for j in cards:
        if j["status"] != "neu" or len(inf[j["id"]]["full"].split()) < 3:
            continue  # «Projektassistenz» у кадрового агентства — это каждый раз другая вакансия
        hit = next((r for r, x in applied if same_job(inf[j["id"]], x, strict=True)), None)
        if hit:
            archive(j, "дубликат", hit, f"🔁 копия вакансии, по которой уже есть отклик (карточка {hit['id']})")
            continue
        if len(j["description"] or "") < TEXT_MIN and not (j["notes"] or "").strip():
            hit = next((r for r, x in rejected if same_job(inf[j["id"]], x)), None)
            if hit:
                archive(j, hit["filter_reason"], hit, f"🔁 полный текст этой вакансии уже проверен в карточке {hit['id']}")
    # 3. повторы внутри списка
    keep = []
    for j in sorted((c for c in cards if c["id"] not in gone), key=_rank, reverse=True):
        k = next((k for k in keep if same_job(inf[j["id"]], inf[k["id"]])), None)
        if not k or j["status"] != "neu":
            keep.append(j)
            continue
        archive(j, "дубликат", k, f"🔁 повтор карточки {k['id']}")
        new_city = inf[j["id"]]["cities"] - inf[k["id"]]["cities"]
        if len(k["description"] or "") < TEXT_MIN <= len(j["description"] or ""):  # текст не теряем, оценка — заново
            k["description"] = j["description"]
            if not dry:
                db.x("UPDATE jobs SET description=?, score=NULL WHERE id=?", (j["description"], k["id"]))
        if new_city and not dry:
            db.x("UPDATE jobs SET notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?",
                 (f"📍 та же вакансия также: {j['location']}", k["id"]))
        inf[k["id"]]["cities"] |= inf[j["id"]]["cities"]
    if out:
        log(f"Повторы: убрано из «Новых» {len(out)}")
    return out
