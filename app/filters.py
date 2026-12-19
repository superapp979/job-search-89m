"""Дешёвые фильтры до обращения к ИИ."""
import re


_INVISIBLE = re.compile("[\u200b-\u200d\u2060\ufeff\u00ad]")  # агрегаторы вставляют невидимые символы в названия
_GENDER = re.compile(r"\(.*?\)|\([^)]*$|[;,]?\s*\b[mwfdx]\s*/\s*[mwfdx]\s*/\s*[mwfdx]\b\)?|\*in|:in|/in")
# одно такое слово ещё не значит, что это одна фирма: «Stadtwerke Bochum» и «Stadtwerke Essen» — разные
_GENERIC_COMPANY = {"stadtwerke", "stadt", "deutsche", "deutscher", "die", "der", "das", "bundesagentur", "universität",
                    "hochschule", "landeshauptstadt", "kreis", "gemeinde", "evangelische", "katholische", "international",
                    "digital", "it", "ki"}


def dedup_key(title, company):
    t = _GENDER.sub(" ", _INVISIBLE.sub("", (title or "").lower()))
    t = re.sub(r"[^a-zäöüß0-9]+", " ", t).strip()
    c = re.sub(r"\b(gmbh|ag|se|kg|co|mbh|e\.?v)\b", " ", _INVISIBLE.sub("", (company or "").lower()))
    c = re.sub(r"[^a-zäöüß0-9]+", " ", c).strip()
    return f"{t}|{c}"


def same_company(key_a, key_b):
    """Сравнивает части ключа dedup_key после «|». «remondis» = «remondis docs to data», но «stadtwerke» ≠ «stadtwerke bochum»."""
    a, b = key_a.split(), key_b.split()
    if not a or not b:
        return False
    n = min(len(a), len(b))
    if a[:n] != b[:n]:
        return False
    return a == b if n == 1 and (a[0] in _GENERIC_COMPANY or len(a[0]) < 3) else True


# ---------- Уровень должности ----------
# Что считать «слишком высоким», зависит от человека: всё берётся из его профиля (decisions/manager-titles).
_LEAD = re.compile(r"(?<!beg)leiter|leitung|\blead\b|teamlead|head\b|chief|direktor|director|architekt|architect|vorstand|geschäftsführ", re.I)
_MGR = re.compile(r"projekt\s*-?\s*manag|project\s*-?\s*manag|produkt\s*-?\s*manag|product\s*-?\s*manag|product\s*owner"
                  r"|\bmanager|managerin|\bmanagement\b", re.I)
_MGR_OK = re.compile(r"prozess\s*-?\s*manag|process manag|account manag|application manag|anwendung", re.I)  # обычно специалисты
# Слова из title_exclude, которые не отсеивают, если в названии явно Junior/Trainee (напр. «Junior Projektleiter»)
_JUNIOR_OVERRIDE = {"projektleit"}
_JUNIOR = re.compile(r"junior|trainee|einstieg|einsteiger|absolvent|associate|assisten|quereinst|nachwuchs", re.I)
_LEAD_WORDS = {"head of"}  # слова из title_exclude, которые снимает галочка «руководящие должности подходят»

# Слова-должности и общие слова: по ним не видно, какая это область
_ROLE = re.compile(r"projekt|project|produkt|product|manage(?:r|ment)\w*|leit(?:er|ung)\w*|mitarbeiter\w*|sachbearbeit\w*|fachkraft|spe[zc]ialist\w*|"
                   r"referent\w*|assisten[tz]\w*|koordinat\w*|owner|junior|senior|trainee|kauf(?:mann|frau|leute)|team|consultant|"
                   r"experte\w*|expertin|stelle|bereich|verantwortlich\w*", re.I)
_SUFFIX = re.compile(r"(isierung|isieren|ierung|ungen|ung|erinnen|erin|innen|iker|ik|er|in|en|e|n|(?<!s)s)$")
_SHORT = {"it": r"\bit\b", "ki": r"\bki\b|\bai\b|künstliche\w* intelligenz", "ai": r"\bki\b|\bai\b", "hr": r"\bhr\b|personal",
          "sap": r"\bsap\b", "crm": r"\bcrm\b", "rpa": r"\brpa\b", "edv": r"\bedv\b"}
_SYNONYM = [  # немецкий корень → английские названия той же области
    ("vertrieb", "vertrieb|sales"), ("verkauf", "verkauf|sales"), ("prozess", "prozess|process"), ("automat", "automat"),
    ("einkauf", "einkauf|procurement|purchas"), ("buchhalt", "buchhalt|accounting|finan[zc]"), ("finanz", "finan[zc]"),
    ("controll", "controll"), ("lager", "lager|warehouse|logisti[ck]"), ("logist", "logisti[ck]|supply chain"),
    ("personal", "personal|\\bhr\\b|human resources|recruit"), ("qualit", "qualität|quality"), ("kund", "kunden|customer")]
_FILL = {"und", "oder", "für", "mit", "der", "die", "das", "im", "in", "von", "bei", "zur", "zum", "ohne", "reine", "reiner",
         "klassische", "klassischer", "allgemeine", "allgemeiner", "arbeit", "deutsch", "deutschland"}


def _stems(phrases):
    """«Digitalisierung», «Finanzbuchhalter» → корни слов, по которым узнаётся область: digital, finanzbuchhalt."""
    out = set()
    for w in re.findall(r"[a-zäöüß]+", " ".join(phrases).lower()):
        if w in _SHORT:
            out.add(_SHORT[w])
            continue
        if w in _FILL:
            continue
        w = _ROLE.sub("", w)
        s = _SUFFIX.sub("", re.sub(r"(?<!s)s$", "", w)) if len(w) > 6 else w
        s = s if len(s) >= 4 else w
        if len(s) >= 4:
            out.add(s)
            out.update(rx for root, rx in _SYNONYM if root in s)
    return out


_WISH_CACHE = [0.0, None]


def _wish():
    """Из профиля (основного и плана Б): подходит ли руководство, какие названия человек ищет сам, его области и запреты."""
    import time
    if _WISH_CACHE[1] and time.time() - _WISH_CACHE[0] < 60:  # вызывается на каждую вакансию
        return _WISH_CACHE[1]
    from .core import load_profil
    titles, topic, off, lead, found = [], [], [], False, False
    for kind in ("main", "planb"):
        p = load_profil(kind) or {}
        found = found or bool(p.get("richtungen"))
        lead = lead or bool(p.get("fuehrung_ok"))
        off += p.get("nicht_passend") or []
        for r in p.get("richtungen") or []:
            titles += (r.get("queries") or []) + (r.get("beispiele") or [])
            topic += [r.get("name") or ""]
    on = _stems(titles + topic)
    off = {s for s in _stems(off) if s not in on and not s.startswith("\\b")}  # «IT-Support» в запретах не запрещает всю IT
    rx = lambda words: re.compile("|".join(sorted(words, key=len, reverse=True)), re.I) if words else None
    wanted = [w for w in ([x for x in re.findall(r"[a-zäöüß]+", _GENDER.sub(" ", t.lower())) if x not in _FILL] for t in titles) if w]
    _WISH_CACHE[:] = [time.time(), {"profil": found, "lead": lead, "on": rx(on), "off": rx(off), "wanted": wanted}]
    return _WISH_CACHE[1]


def _asked_for(title, rx):
    """Человек сам ищет такую должность: запрос «Teamleiter Lager» пропускает «Teamleiter (m/w/d) Lager und Versand»."""
    t = title.lower()
    return any(rx.search(" ".join(words)) and all(re.sub(r"in$", "", w) in t for w in words) for words in _wish()["wanted"])


def level_filter(title, public=False, lead_ok=None):
    """Руководящие должности и «Manager». Пропускаем, если человек отметил «руководящие должности подходят», сам ищет
    такие названия или (для Manager/Product Owner) область в названии — его: в Германии это часто обычный специалист,
    а опыт и руководство проверит оценка ИИ по тексту.
    public=True — госслужба: там почти никогда не пишут «Junior», поэтому «Manager» по названию не отсеиваем."""
    t = title or ""
    if _JUNIOR.search(t):
        return None
    w = _wish()
    if w["lead"]:
        return None
    if _LEAD.search(t) and not (lead_ok and re.search(lead_ok, t, re.I)) and not _asked_for(t, _LEAD):
        return "уровень: руководящая роль"
    if not public and _MGR.search(t) and not _MGR_OK.search(t) and not _asked_for(t, _MGR):
        on_topic = not w["profil"] or (w["on"] and w["on"].search(t) and not (w["off"] and w["off"].search(t)))
        if not on_topic:
            return "уровень: менеджер/PM не по вашим направлениям"
    return None


def title_filter(title, cat_cfg, cfg, public=False):
    """Возвращает причину отсева или None."""
    t = (title or "").lower()
    skip = set(cat_cfg.get("title_exclude_skip", []))  # план Б: «Filialleitung» сюда как раз подходит
    if _wish()["lead"]:
        skip |= _LEAD_WORDS
    for w in cfg["title_exclude"] + cat_cfg.get("title_exclude", []):
        if w in skip:
            continue
        if w in t and not (w in _JUNIOR_OVERRIDE and _JUNIOR.search(t)) and not _asked_for(t, re.compile(re.escape(w), re.I)):
            return f"в названии «{w}»"
    lvl = level_filter(title, public, cat_cfg.get("lead_ok"))
    if lvl:
        return lvl
    must = cat_cfg.get("title_must_contain")
    if must and not any(w in t for w in must):
        return "название не про руководство магазином"
    return None


_EN_WORDS = re.compile(r"\b(the|and|you|with|our|we|will|your|for|team|experience|skills)\b", re.I)
_DE_WORDS = re.compile(r"\b(und|der|die|das|wir|sie|mit|für|ihre|unser|erfahrung|kenntnisse)\b", re.I)


_WUNSCH = re.compile(r"vorteil|wünschenswert|idealerweise|gerne|gern |plus|nice to have|optional|hilfreich|ausbau|lernen|"
                     r"weiterentwickeln|grundkenntnisse|wäre schön|erste kenntnisse", re.I)
_EN = re.compile(r"englisch|english", re.I)
_EN_REQ = re.compile(r"sehr gut|verhandlungs|fließend|fliessend|sicher|\bc1\b|\bc2\b|business|arbeitssprache|konzernsprache|zwingend",
                     re.I)  # «gute Englischkenntnisse» не отсеиваем — их учитывает оценка (−12 баллов)
def requirement_filter(desc):
    """Обязательный свободный английский в тексте, если это не «von Vorteil». Проверяется только для тех,
    у кого английский ниже B2 (уровень из профиля, см. description_filter)."""
    parts = re.split(r"(?<=[.!?;•])\s+|\n", desc or "")
    for s in parts:
        # «Fließende Deutsch- und gute Englischkenntnisse»: смотрим только на часть фразы про английский
        en_part = next((p for p in re.split(r"\s+und\s+|\s+sowie\s+|,\s*", s) if _EN.search(p)), "")
        if en_part and _EN_REQ.search(en_part) and not _WUNSCH.search(s) and not re.search(r"deutsch\w*\s*(oder|bzw)", s, re.I):
            return "требуется английский: " + s.strip()[:120]
    return None


_MONTHS = {m: i for i, m in enumerate(["januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september",
                                       "oktober", "november", "dezember"], 1)}
_DEADLINE = re.compile(r"(bewerbungsfrist|bewerbungsschluss|bewerbungsende|einsendeschluss|bewerben sie sich bis|bewirb dich bis|"
                       r"bewerbungen bis|bewerbung bis)[^0-9]{0,40}?(\d{1,2})\.\s?(\d{1,2}\.|" + "|".join(_MONTHS) + r")\s?(\d{4}|\d{2})?",
                       re.I)


def deadline(desc):
    """Срок подачи из текста вакансии (datetime.date) или None."""
    from datetime import date
    m = _DEADLINE.search(desc or "")
    if not m:
        return None
    day, mon, year = int(m.group(2)), m.group(3).lower().rstrip("."), m.group(4)
    mon = _MONTHS.get(mon) or (int(mon) if mon.isdigit() else 0)
    today = date.today()
    y = int(year) + (2000 if year and len(year) == 2 else 0) if year else today.year
    try:
        d = date(y, mon, day)
    except ValueError:
        return None
    if not year and d < today and (today - d).days > 180:  # «bis 15. Januar» без года, сказано в декабре
        d = date(y + 1, mon, day)
    return d


def expired_reason(desc):
    from datetime import date
    d = deadline(desc)
    return f"срок подачи истёк ({d:%d.%m.%Y})" if d and d < date.today() else None


# «Вакансии» учебных центров (Itera Campus и т. п.): на деле курс за Bildungsgutschein от Jobcenter / Agentur für Arbeit.
_BILDUNGSTRAEGER = re.compile(r"bildungsgutschein|förderbar durch (das )?jobcenter|förderbar durch die agentur|"
                              r"bei der agentur für arbeit oder dem jobcenter gemeldet|starte jetzt deine weiterbildung|"
                              r"anspruch auf alg ?i|azav-zertifiziert|unsere weiterbildungen und unser karriereprogramm", re.I)


def description_filter(desc, cfg):
    d = (desc or "").lower()
    exp = expired_reason(desc)
    if exp:
        return exp
    if len(_BILDUNGSTRAEGER.findall(d)) >= 1 and re.search(r"weiterbildung|umschulung|kurs|teilnehmer", d):
        return "это курс (Weiterbildung через Jobcenter/Agentur), а не вакансия"
    from .core import lang_level, load_profil
    if lang_level(load_profil("main"), "englisch") >= 4:
        return None  # английский B2+ — вакансии с английским и на английском не отсеиваем, их оценит ИИ
    for p in cfg["english_required_patterns"]:
        if re.search(p, d):
            return "требуется свободный английский"
    req = requirement_filter(desc)
    if req:
        return req
    en, de = len(_EN_WORDS.findall(d)), len(_DE_WORDS.findall(d))
    if en > 30 and en > de * 1.5:
        return "вакансия на английском"
    return None


_FULL_REMOTE = re.compile(
    r"100\s*%\s*(remote|homeoffice|home-office|mobil)|vollständig\w*\s+(remote|mobil|im homeoffice|aus dem homeoffice)"
    r"|full[\s-]?remote|fully remote|remote[\s-]first|ortsunabhängig|deutschlandweit\s+(remote|mobil|aus dem homeoffice)"
    r"|komplett\w*\s+(remote|mobil|im homeoffice|aus dem homeoffice)|ausschließlich\w*\s+(remote|im homeoffice)"
    r"|remote aus ganz deutschland|von überall in deutschland", re.I)


def far_remote_filter(job, desc, radius):
    """Вакансия дальше радиуса проходит, только если работа явно полностью удалённая."""
    if job["distance_km"] is not None and job["distance_km"] <= radius:
        return None
    if _FULL_REMOTE.search(desc or ""):
        return None
    return "далеко и не полная удалёнка"


_NEARBY_CACHE = [0.0, []]


def nearby():
    """Города в радиусе поиска (config.json → geo.nearby, заполняет мастер) — для источников без расстояния."""
    import time
    if time.time() - _NEARBY_CACHE[0] < 60:  # вызывается на каждую вакансию — не читаем файл тысячи раз
        return _NEARBY_CACHE[1]
    from .core import load_config
    cfg = load_config()
    geo = cfg.get("geo") or {}
    names = [n.lower() for n in (geo.get("nearby") or []) + [cfg.get("location") or ""] if n]
    for n in list(names):  # «Mülheim an der Ruhr» → «mülheim», умлауты → ae/oe/ue
        short = n.split(" an der ")[0].split(" am ")[0].split(" (")[0].strip()
        names += [short, short.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")]
    _NEARBY_CACHE[:] = [time.time(), [n for n in dict.fromkeys(names) if len(n) >= 3]]
    return _NEARBY_CACHE[1]


_TOPIC_CACHE = [0, None]
_STOP = {"und", "oder", "für", "mit", "der", "die", "das", "im", "in", "von", "bei", "zur", "zum", "m/w/d", "w/m/d",
         "senior", "junior", "mitarbeiter", "mitarbeiterin", "sachbearbeiter", "sachbearbeiterin", "fachkraft", "manager",
         "referent", "referentin", "leiter", "leiterin", "assistenz", "kaufmann", "kauffrau", "stelle", "bereich"}


def topic_re():
    """Слова из направлений профиля (поисковые запросы + примеры вакансий, основной и план Б) — для источников,
    которые отдают всё подряд без поиска (service.bund.de, karriere.nrw). None — профиля нет, берём всё."""
    import time
    if time.time() - _TOPIC_CACHE[0] < 60:
        return _TOPIC_CACHE[1]
    from .core import load_profil
    words = set()
    for kind in ("main", "planb"):
        p = load_profil(kind) or {}
        if kind == "planb" and not p.get("enabled", True):
            continue
        for r in p.get("richtungen") or []:
            for t in (r.get("queries") or []) + (r.get("beispiele") or []):
                for w in re.findall(r"[a-zäöüß]+", t.lower()):
                    if len(w) >= 4 and w not in _STOP:
                        words.add(w[:max(4, len(w) - 2)])  # «buchhalter» ловит и «buchhalterin»
                    elif w in ("it", "ki", "hr", "edv", "sap"):
                        words.add(rf"\b{w}\b")
    rx = re.compile("|".join(sorted(words, key=len, reverse=True)), re.I) if words else None
    _TOPIC_CACHE[:] = [time.time(), rx]
    return rx


def topic_match(title):
    rx = topic_re()
    return True if rx is None else bool(rx.search(title or ""))


_REGION_ONLY = re.compile(r"^\s*(deutschland|germany|[a-zäöü -]*(land|westfalen|westphalia|bayern|bavaria|sachsen|saxony|hessen|hesse|berlin|hamburg|bremen|thüringen|thuringia|holstein|brandenburg|pommern|pfalz|nrw))\s*$", re.I)


def location_filter(job, desc, radius):
    """Для источников без расстояния: рядом по названию города, иначе — только полная удалёнка."""
    loc = (job["location"] or "").lower()
    if any(c in loc for c in nearby()):
        return None
    if job["source"] in ("google", "mail_alert", "adzuna") and _REGION_ONLY.match(loc):
        return None  # Google искал с радиусом вокруг города пользователя — оставляем, разберётся ИИ
    if _FULL_REMOTE.search(desc or "") or (job["remote"] and re.search(r"deutschland|germany|beliebiger ort|anywhere", loc + (desc or "").lower())):
        return None
    return "далеко и не полная удалёнка"


def priority_employer(company, cfg):
    """Рекомендованный работодатель (config: priority_employers) — его вакансии не отсеиваются по низкой оценке."""
    c = (company or "").lower()
    return next((e["name"] for e in cfg.get("priority_employers") or [] if any(m in c for m in e.get("match") or [])), None)
