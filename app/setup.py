"""Мастер первого запуска: ИИ и ключ → резюме → черновик профиля → город и источники → сохранение.

Тот же мастер открывается позже из «Настроек» — уже заполненным. Всё личное пишется только к пользователю:
.env (ключи), config.json (город, источники, данные для писем), profile/ (профиль, резюме-текст, пожелания),
lebenslauf/ (PDF резюме). Ничего из этого не попадает в репозиторий (.gitignore)."""
import base64
import json
import re

from . import llm
from .core import ROOT, load_config, load_profil, save_env

PROFILE_DIR = ROOT / "profile"

# Источники вакансий: (ключ в config.json, название, для кого). land — список земель, city — город, need — что нужно.
SOURCES = [
    {"id": "arbeitsagentur", "name": "Bundesagentur für Arbeit (Jobbörse)", "scope": "all"},
    {"id": "bund", "name": "service.bund.de — öffentlicher Dienst in Ihrer Region (Bund, Land, Kommunen)", "scope": "all"},
    {"id": "interamt", "name": "Interamt — öffentlicher Dienst (Bund, Länder, Kommunen)", "scope": "all"},
    {"id": "arbeitnow", "name": "Arbeitnow — oft IT und Englisch", "scope": "all", "english": True},
    {"id": "personio", "name": "Karriereseiten von Firmen in Ihrer Region (Personio)", "scope": "all"},
    {"id": "karriere_nrw", "name": "karriere.nrw — Landesverwaltung NRW", "scope": "land",
     "land": ["Nordrhein-Westfalen"]},
]
KEY_SOURCES = [  # включаются сами, когда вставлен ключ (шаг «Дополнительные ключи»)
    {"id": "jooble", "name": "Jooble", "env": "JOOBLE_API_KEY", "url": "https://jooble.org/api/about"},
    {"id": "adzuna", "name": "Adzuna", "env": "ADZUNA_APP_KEY", "url": "https://developer.adzuna.com/signup"},
    {"id": "google", "name": "Google Jobs (SerpAPI)", "env": "SERPAPI_KEY", "url": "https://serpapi.com/users/sign_up"},
]

CV_PROMPT = """Du hilfst einer Person, die in Deutschland Arbeit sucht, ein Suchprofil anzulegen.
Im Anhang ist ihr Lebenslauf (PDF). Erfinde NICHTS: alles nur aus dem Lebenslauf und aus ihren Angaben unten.

## Angaben der Person
Gewünschte Arbeit (eigene Worte, kann leer sein): {wunsch}
Richtungen vorschlagen: {modus}

## Aufgabe
1. "lebenslauf_text": der vollständige Inhalt des Lebenslaufs als sauberer Text (alle Stationen mit Zeiträumen,
   Aufgaben, Ausbildung, Kenntnisse, Sprachen). Nichts weglassen, nichts hinzufügen.
2. "absender": Name, Wohnort, Telefon, E-Mail aus dem Lebenslauf (leer, wenn nicht vorhanden).
3. "profil":
   - "richtungen": 2–4 Suchrichtungen. Jede: "id" (kurz, nur a-z und _), "name" (deutsch, 1–4 Wörter),
     "beschreibung" (ein Satz: was man dort tut), "beispiele" (3–5 typische deutsche Stellentitel),
     "queries" (4–8 kurze deutsche Suchbegriffe für Jobbörsen, ohne „(m/w/d)“),
     "herkunft": "erfahrung" (nah an der bisherigen Berufserfahrung) oder "wunsch" (aus den Wünschen der Person).
   - "nicht_passend": 3–6 Fachgebiete, die offensichtlich nicht passen oder die die Person ausschließt.
   - "staerken": 3–6 übertragbare Erfahrungen/Kenntnisse als kurze Fakten aus dem Lebenslauf.
   - "ausbildung": höchster Abschluss in einem Satz (z. B. „Bachelor Betriebswirtschaft, anerkannt“).
   - "sprachen": {{"deutsch": "A1|A2|B1|B2|C1|C2|muttersprache", "englisch": "keine|A1|A2|B1|B2|C1|C2|muttersprache"}}
     — nur aus dem Lebenslauf; fehlt die Angabe, schätze vorsichtig niedriger.
   - "fuehrung_ok": true nur, wenn die Person Führungserfahrung hat UND Führung nicht ausschließt.
   - "kalibrierung": {{"passt": [3 Stellentitel], "passt_nicht": [3 Stellentitel]}}.
   - "erfolge": 0–3 konkrete Erfolge oder eigene Projekte aus dem Lebenslauf (für Anschreiben).

Antworte NUR mit JSON:
{{"lebenslauf_text": "...", "absender": {{"name": "", "ort": "", "telefon": "", "email": ""}}, "profil": {{...}}}}"""

MODUS = {
    "wunsch": "nur nach den Wünschen der Person (herkunft \"wunsch\")",
    "erfahrung": "nur nah an der bisherigen Berufserfahrung (herkunft \"erfahrung\")",
    "beides": "beides: 1–2 Richtungen nach den Wünschen und 1–2 nah an der bisherigen Erfahrung",
}

PLANB_PROMPT = """Eine Person sucht neben ihrer Hauptsuche einen BRÜCKENJOB (Plan B): eine Stelle für den Übergang
(Einkommen, Praxis in Deutschland, Sprache). Lebenslauf unten. Ihre Vorstellung vom Brückenjob: {text}
Erfinde nichts. Schlage 1–3 Richtungen vor, die mit ihrer Erfahrung realistisch sind.

## Lebenslauf
{cv}

Antworte NUR mit JSON:
{{"richtungen": [{{"id": "a-z_", "name": "deutsch, 1–4 Wörter", "beschreibung": "ein Satz",
  "beispiele": ["3–5 Stellentitel"], "queries": ["4–8 Suchbegriffe"], "herkunft": "erfahrung"}}],
  "nicht_passend": ["3–6 Fachgebiete"], "kalibrierung": {{"passt": ["…"], "passt_nicht": ["…"]}}}}"""

DIRS_PROMPT = """Eine Person sucht in Deutschland Arbeit und beschreibt in eigenen Worten (evtl. auf Russisch, diktiert),
in welchen Bereichen oder Branchen sie suchen möchte:
{text}

Lebenslauf (zur Einordnung, nichts erfinden):
{cv}

Mache daraus {anzahl} Suchrichtung(en). Name und alles andere auf Deutsch.
Antworte NUR mit JSON:
{{"richtungen": [{{"id": "a-z_", "name": "1–4 Wörter", "beschreibung": "ein Satz: was man dort tut",
  "beispiele": ["3–5 typische deutsche Stellentitel"], "queries": ["4–8 kurze deutsche Suchbegriffe für Jobbörsen, ohne (m/w/d)"],
  "herkunft": "wunsch"}}]}}"""

BAUSTEINE_PROMPT = """Eine Person sucht in Deutschland Arbeit. Schreibe 3–6 kurze, wiederverwendbare Absätze für ihre Anschreiben.
Sie wählt später pro Bewerbung 1–3 davon aus. Quelle sind NUR der Lebenslauf und ihre eigenen Worte. Erfinde NICHTS
(keine Zahlen, Systeme, Erfolge, Eigenschaften), übertreibe nicht.

## Eigene Worte der Person (evtl. auf Russisch, diktiert)
{text}

## Lebenslauf
{cv}

## Regeln
- 1 Absatz Motivation (nur, wenn die eigenen Worte etwas dazu sagen), 2–4 Absätze mit je EINEM konkreten Beispiel aus der
  Arbeit (Aufgabe, was getan wurde, Ergebnis nur wenn belegt), 1 Absatz zum Umgang mit Neuem/Lücken (wenn belegt).
- Je 35–70 Wörter, 2–4 vollständige, gut verbundene Sätze (keine abgehackten Kurzsätze wie „Es bestand aus drei Personen.“),
  sachlicher, professioneller Ton, kein Pathos. Lieber 3 gute Absätze als 6 dünne. Sprachniveau und Kurse für sich genommen
  sind kein Absatz. Keine Gedankenstriche, keine
  Floskeln („motiviert, engagiert und teamfähig“, „Mehrwert“, „mit großer Begeisterung“). Keine Sätze aus dem Lebenslauf kopieren.
- Kein Bezug auf eine bestimmte Firma, keine Anrede, kein Schlusssatz.

Antworte NUR mit JSON: {{"absaetze": [{{"de": "Absatz auf Deutsch", "ru": "точный перевод этого абзаца на русский"}}]}}"""

GEO_PROMPT = """Ort in Deutschland: {city}. Suchradius: {radius} km.
Antworte NUR mit JSON:
{{"ort": "offizieller Ortsname", "plz": "eine typische PLZ (Zentrum)", "lat": Breitengrad, "lon": Längengrad,
  "bundesland": "Bundesland auf Deutsch", "bundesland_en": "Bundesland auf Englisch",
  "nearby": ["bis zu 60 Städte und Gemeinden ab ca. 15 000 Einwohnern im Umkreis von {radius} km, nur Namen"]}}
Ist der Ort nicht in Deutschland oder unbekannt: {{"fehler": "kurze Erklärung"}}."""


def _ask(prompt, files=(), timeout=240, m=None):
    text = llm.chat([{"role": "user", "content": prompt}], files=files, timeout=timeout, effort="low", m=m)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise llm.LLMError(f"ИИ ответил не в формате JSON: {text[:200]}")


def _slug(s):
    s = (s or "").lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:30] or "richtung"


def _clean_profil(p):
    """Приводим черновик/правку к ожидаемому виду: уникальные id, списки строк, без пустых направлений."""
    p = dict(p or {})
    seen, rs = set(), []
    for r in p.get("richtungen") or []:
        if not (r.get("name") or "").strip():
            continue
        rid = _slug(r.get("id") or r["name"])
        while rid in seen or rid == "planb":
            rid += "_2"
        seen.add(rid)
        rs.append({"id": rid, "name": r["name"].strip(), "beschreibung": (r.get("beschreibung") or "").strip(),
                   "beispiele": _strs(r.get("beispiele")), "queries": _strs(r.get("queries")),
                   "herkunft": "erfahrung" if r.get("herkunft") == "erfahrung" else "wunsch",
                   "remote": r.get("remote", True)})
    p["richtungen"] = rs
    for k in ("nicht_passend", "staerken", "erfolge", "brief_hinweise"):
        p[k] = _strs(p.get(k))
    kal = p.get("kalibrierung") or {}
    p["kalibrierung"] = {"passt": _strs(kal.get("passt")), "passt_nicht": _strs(kal.get("passt_nicht"))}
    return p


def _strs(v):
    if isinstance(v, str):
        v = re.split(r"[\n;]", v)
    return [str(x).strip() for x in v or [] if str(x).strip()]


def state():
    """Всё, что мастер показывает при открытии (для повторного входа из «Настроек» — уже заполненным)."""
    cfg = load_config()
    f = PROFILE_DIR / "profil_planb.json"
    planb = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None  # и выключенный — чтобы не терять
    read = lambda name: (PROFILE_DIR / name).read_text(encoding="utf-8") if (PROFILE_DIR / name).exists() else ""
    import os
    profil = load_profil("main") or {}
    draft = {}
    if not (profil.get("richtungen") or []) and (PROFILE_DIR / "entwurf.json").exists():
        draft = json.loads((PROFILE_DIR / "entwurf.json").read_text(encoding="utf-8"))
        profil = draft.get("profil") or profil
    return {
        "has_draft": bool(draft),
        "setup_done": bool(cfg.get("setup_done")),
        "providers": {k: {kk: v[kk] for kk in ("name", "key_hint", "key_url", "models")} for k, v in llm.PROVIDERS.items()},
        "provider": llm.provider(), "model": llm.model(), "has_key": llm.has_key(),
        "profil": profil, "planb": planb, "wuensche": read("wuensche.md"), "wuensche_planb": read("wuensche_planb.md"),
        "has_cv_text": bool(read("lebenslauf.txt")),
        "location": cfg.get("location") or "", "radius_km": cfg.get("radius_km", 50), "geo": cfg.get("geo") or {},
        "min_salary": cfg.get("min_salary", 0),
        "sources": sources_for(cfg), "key_sources": [dict(s, has=bool(os.environ.get(s["env"]))) for s in KEY_SOURCES],
        "absender": cfg.get("absender") or draft.get("absender") or {},
        "bewerbung": {**(cfg.get("bewerbung") or {}), **({"cv_pdf": draft["cv_pdf"]} if draft.get("cv_pdf") else {})},
        "bausteine": read("bausteine.md"),
        "firmen": [f"{sub}.jobs.personio.de {name}" for sub, name in ((cfg.get("personio") or {}).get("companies") or {}).items()],
        "has_mail": bool(os.environ.get("MAIL_APP_PASSWORD")), "mail_address": os.environ.get("MAIL_ADDRESS", ""),
    }


def sources_for(cfg, geo=None):
    """Список источников с галочками: включён ли и подходит ли по земле/городу."""
    geo = geo or cfg.get("geo") or {}
    land, city = geo.get("bundesland") or "", (cfg.get("location") or geo.get("ort") or "").lower()
    from .core import lang_level
    english = lang_level(load_profil("main"), "englisch") >= 4
    out = []
    for s in SOURCES:
        fits = s["scope"] == "all" or (s["scope"] == "land" and land in s["land"]) or \
            (s["scope"] == "city" and any(c in city for c in s["city"]))
        why = "" if fits else "region"
        if s.get("english") and not english:
            fits, why = False, "english"  # почти всё на английском — по умолчанию только для английского B2+
        enabled = (cfg.get(s["id"]) or {}).get("enabled")
        out.append({"id": s["id"], "name": s["name"], "fits": fits, "why": why, "scope": s["scope"],
                    "enabled": fits if enabled is None or not cfg.get("setup_done") else bool(enabled)})
    return out


def save_ai(provider, model, key):
    if provider not in llm.PROVIDERS:
        return "Неизвестный провайдер"
    key = re.sub(r"\s", "", key or "") or llm.api_key(provider)
    if not key:
        return "Вставьте ключ"
    err = llm.test_key(provider, key, model)
    if err:
        return f"Ключ не работает: {err}"
    save_env(llm.PROVIDERS[provider]["env"], key)
    save_env("AI_PROVIDER", provider)
    save_env("AI_MODEL", model or llm.PROVIDERS[provider]["models"][0])
    return ""


def draft_from_cv(pdf_b64, filename, wunsch, modus):
    """Резюме (PDF) → текст резюме + черновик профиля. PDF сохраняется как резюме для откликов."""
    data = base64.b64decode(pdf_b64.split(",", 1)[-1])
    if not data.startswith(b"%PDF"):
        raise llm.LLMError("Это не PDF-файл. Сохраните резюме как PDF и загрузите ещё раз")
    res = _ask(CV_PROMPT.format(wunsch=(wunsch or "").strip() or "(keine Angabe)", modus=MODUS.get(modus, MODUS["beides"])),
               files=[("application/pdf", data)])
    (ROOT / "lebenslauf").mkdir(exist_ok=True)
    name = re.sub(r"[^\w-]+", "_", ((res.get("absender") or {}).get("name") or "").strip()).strip("_")
    pdf = ROOT / "lebenslauf" / (f"Lebenslauf_{name}.pdf" if name else "Lebenslauf.pdf")
    pdf.write_bytes(data)
    PROFILE_DIR.mkdir(exist_ok=True)
    (PROFILE_DIR / "lebenslauf.txt").write_text((res.get("lebenslauf_text") or "").strip() + "\n", encoding="utf-8")
    out = {"profil": _clean_profil(res.get("profil")), "absender": res.get("absender") or {}, "cv_pdf": pdf.name}
    # черновик на диске: если страницу обновили до конца мастера, резюме не надо загружать заново
    (PROFILE_DIR / "entwurf.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def draft_planb(text):
    cv = (PROFILE_DIR / "lebenslauf.txt").read_text(encoding="utf-8") if (PROFILE_DIR / "lebenslauf.txt").exists() else ""
    if not cv.strip():
        raise llm.LLMError("Сначала загрузите резюме (шаг «Резюме»)")
    return _clean_profil(_ask(PLANB_PROMPT.format(text=(text or "").strip() or "(keine Angabe)", cv=cv[:12000])))


def draft_dirs(text, single=False):
    """Направления из слов человека: одно по названию («Заполнить с помощью ИИ») или 1–3 по описанию."""
    text = (text or "").strip()
    if not text:
        raise llm.LLMError("Сначала напишите или надиктуйте, что хотите искать")
    cv = (PROFILE_DIR / "lebenslauf.txt").read_text(encoding="utf-8") if (PROFILE_DIR / "lebenslauf.txt").exists() else ""
    res = _ask(DIRS_PROMPT.format(text=text[:3000], cv=cv[:8000] or "(kein Lebenslauf)",
                                  anzahl="genau eine" if single else "1–3"), timeout=120)
    return _clean_profil({"richtungen": res.get("richtungen") or []}).get("richtungen") or []


def draft_bausteine(text):
    """Черновик своих абзацев для писем: по резюме и рассказу человека. Немецкий текст + перевод для проверки."""
    cv = (PROFILE_DIR / "lebenslauf.txt").read_text(encoding="utf-8") if (PROFILE_DIR / "lebenslauf.txt").exists() else ""
    if not cv.strip():
        raise llm.LLMError("Сначала загрузите резюме (шаг «Резюме»)")
    res = _ask(BAUSTEINE_PROMPT.format(text=(text or "").strip()[:4000] or "(keine Angabe)", cv=cv[:12000]), m=llm.letter_model())
    rows = [a for a in res.get("absaetze") or [] if isinstance(a, dict) and (a.get("de") or "").strip()]
    if not rows:
        raise llm.LLMError("ИИ не предложил абзацев, попробуйте ещё раз")
    return {"text": "\n\n".join(a["de"].strip() for a in rows), "ru": "\n\n".join((a.get("ru") or "").strip() for a in rows)}


ALERT_PLATFORMS = ["StepStone", "Indeed", "XING", "LinkedIn"]


def alerts_check(days=30):
    """Сколько писем-подписок пришло от каждой площадки за последние дни (только чтение Gmail)."""
    from datetime import datetime, timedelta
    from . import mail
    senders = (load_config().get("mail_alerts") or {}).get("senders") or {}
    since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
    out = {}
    m = mail._connect()
    try:
        for folder in mail._folders(m):  # Входящие + «Спам» (туда часто попадает LinkedIn)
            if m.select(folder, readonly=True)[0] != "OK":
                continue
            for addr, name in senders.items():
                typ, data = m.search(None, "SINCE", since, "FROM", f'"{addr}"')
                out[name] = out.get(name, 0) + len((data[0] or b"").split())
    finally:
        try:
            m.logout()
        except Exception:
            pass
    return out


def geo(city, radius):
    res = _ask(GEO_PROMPT.format(city=city.strip(), radius=int(radius or 50)), timeout=120)
    if res.get("fehler"):
        raise llm.LLMError(res["fehler"])
    res["nearby"] = _strs(res.get("nearby"))[:80]
    cfg = load_config()
    cfg["location"] = res.get("ort") or city
    return {"geo": res, "sources": sources_for(cfg, res)}


def save(d):
    """Сохраняет всё из мастера. Возвращает "" или текст ошибки."""
    profil = _clean_profil(d.get("profil"))
    if not profil["richtungen"]:
        return "Нужно хотя бы одно направление поиска"
    if not any(r["queries"] for r in profil["richtungen"]):
        return "Добавьте поисковые запросы хотя бы к одному направлению"
    if not (d.get("location") or "").strip():
        return "Укажите город"
    from .source_personio import parse_links
    firmen, unklar = parse_links(_strs(d.get("firmen")))
    if unklar:
        return f"Не понял ссылку на сайт фирмы: {unklar[0][:80]}. Нужен адрес вида firma.jobs.personio.de"
    PROFILE_DIR.mkdir(exist_ok=True)
    if d.get("bausteine") is not None:
        (PROFILE_DIR / "bausteine.md").write_text(d["bausteine"].strip() + "\n", encoding="utf-8")
    (PROFILE_DIR / "profil.json").write_text(json.dumps(profil, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (PROFILE_DIR / "wuensche.md").write_text((d.get("wuensche") or "").strip() + "\n", encoding="utf-8")
    pb = d.get("planb")
    if pb and pb.get("enabled") and (pb.get("richtungen") or []):
        pbc = _clean_profil(pb)
        pbc.update(enabled=True, name=pb.get("name") or "План Б", min_salary=int(pb.get("min_salary") or 0))
        (PROFILE_DIR / "profil_planb.json").write_text(json.dumps(pbc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (PROFILE_DIR / "wuensche_planb.md").write_text((d.get("wuensche_planb") or "").strip() + "\n", encoding="utf-8")
    elif (PROFILE_DIR / "profil_planb.json").exists():
        old = json.loads((PROFILE_DIR / "profil_planb.json").read_text(encoding="utf-8"))
        old["enabled"] = False
        (PROFILE_DIR / "profil_planb.json").write_text(json.dumps(old, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cfg_path = ROOT / "config.json"
    load_config()  # создаёт config.json из примера, если его ещё нет
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    g = d.get("geo") or {}
    cfg["location"] = d["location"].strip()
    cfg["radius_km"] = int(d.get("radius_km") or 50)
    cfg["geo"] = {k: g.get(k) for k in ("plz", "lat", "lon", "bundesland", "bundesland_en", "nearby")}
    if d.get("min_salary") is not None:
        cfg["min_salary"] = int(d.get("min_salary") or 0)
    gj = cfg.setdefault("google_jobs", {})
    gj["location"] = f"{cfg['location']},{g.get('bundesland_en') or ''},Germany".replace(",,", ",")
    queries = [q for r in profil["richtungen"] for q in r["queries"]]
    gj["queries"] = [[r["id"], q] for r in profil["richtungen"] for q in r["queries"][:3]][:13]
    ia = cfg.setdefault("interamt", {})
    ia.update(plz=g.get("plz") or "", radius_km=cfg["radius_km"], queries=[{"text": q} for q in queries[:15]])
    for s in d.get("sources") or []:
        if s.get("id") in {x["id"] for x in SOURCES}:
            cfg.setdefault(s["id"], {})["enabled"] = bool(s.get("enabled"))
    if d.get("firmen") is not None:
        cfg.setdefault("personio", {})["companies"] = firmen
    a = d.get("absender") or {}
    cfg["absender"] = {k: (a.get(k) or "").strip() for k in ("name", "ort", "telefon", "email")}
    b = cfg.setdefault("bewerbung", {})
    b["eintritt"] = (d.get("eintritt") or "").strip()
    if d.get("cv_pdf"):
        b["cv_pdf"] = d["cv_pdf"]
    if d.get("ui_lang") in ("ru", "de"):
        cfg["ui_lang"] = d["ui_lang"]
    cfg["setup_done"] = True
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ""
