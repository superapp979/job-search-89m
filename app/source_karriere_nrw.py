"""Источник: Karriere.NRW — портал вакансий госслужбы земли NRW (открытый интерфейс сайта, ключ не нужен).

Один запрос отдаёт все текущие вакансии (~2000) сразу с полным текстом, сроком подачи, координатами и контактом.
Отбираем сами: радиус от города пользователя + слова из направлений профиля в названии."""
import json
import math
import re
import urllib.request

from .source_arbeitnow import html_to_text
from .filters import topic_match

URL = "https://api.karriere.nrw/v1.0/combined-jobs/"


_HOME = []


def _home():
    """Координаты города пользователя (config.json → geo, заполняет мастер); читаются один раз за запуск сбора."""
    if not _HOME:
        from .core import load_config
        geo = load_config().get("geo") or {}
        _HOME.extend([float(geo.get("lat") or 51.2277), float(geo.get("lon") or 6.7735)])  # по умолчанию — Düsseldorf
    return _HOME


def _km(lat, lon):
    p = math.radians
    HOME = _home()
    a = math.sin(p(lat - HOME[0]) / 2) ** 2 + math.cos(p(HOME[0])) * math.cos(p(lat)) * math.sin(p(lon - HOME[1]) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(a))


def fetch_all():
    _HOME.clear()  # город мог поменяться в настройках
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (job-search-mvp/0.1)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def relevant(it, radius_km):
    try:
        dist = _km(float(it["lat"]), float(it["lon"]))
    except (KeyError, TypeError, ValueError):
        return None
    if dist > radius_km:
        return None
    fields = " ".join(it.get("taetigkeitsfeld_display") or [])
    if topic_match(it.get("titel_der_stelle") or ""):
        return round(dist)
    return None


def normalize(it, dist):
    desc = html_to_text(it.get("stellenbeschreibung") or "")
    for extra in it.get("ergaenzende_inhalte") or []:  # иногда задачи/требования лежат отдельными блоками
        if isinstance(extra, dict):
            desc += "\n\n" + html_to_text(" ".join(str(v) for v in extra.values() if isinstance(v, str)))
    head = []
    if it.get("besoldung_entgelt"):
        head.append("Entgelt: " + ", ".join(it["besoldung_entgelt"]))
    if it.get("bewerbungsfrist"):
        d = it["bewerbungsfrist"]
        head.append(f"Bewerbungsfrist: {d[8:10]}.{d[5:7]}.{d[:4]}")
    for c in it.get("ansprechpartner") or []:  # контакт — чтобы «Распознать контакт» нашёл e-mail
        if isinstance(c, dict) and c.get("e_mail"):
            head.append(f"Kontakt ({c.get('zst_auswahl') or 'Ansprechpartner'}): {c.get('name') or ''}, E-Mail: {c['e_mail']}")
    text = "\n".join(head) + "\n\n" + desc.strip()
    return {
        "source": "karriere_nrw",
        "source_id": it["uuid"],
        "title": re.sub(r"\s+", " ", it.get("titel_der_stelle") or "").strip(),
        "company": it.get("ausschreibende_behoerde") or it.get("behoerde") or "",
        "location": " ".join(x for x in [it.get("plz"), it.get("ort")] if x),
        "distance_km": dist,
        "remote": 1 if re.search(r"homeoffice|mobiles arbeiten|mobile arbeit|telearbeit", desc, re.I) else 0,
        "url": f"https://karriere.nrw/stellenausschreibung/{it['uuid']}",
        "external_url": it.get("jetzt_bewerben") if isinstance(it.get("jetzt_bewerben"), str) and it["jetzt_bewerben"].startswith("http") else None,
        "published": (it.get("erscheinungsdatum") or "")[:10] or None,
        "description": text[:15000],
    }


def fetch(radius_km=50):
    out = []
    for it in fetch_all():
        if not isinstance(it, dict) or not it.get("uuid"):
            continue
        dist = relevant(it, radius_km)
        if dist is not None:
            out.append((normalize(it, dist), it))
    return out
