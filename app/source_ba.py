"""Источник: Jobbörse der Bundesagentur für Arbeit (открытый API)."""
import base64
import json
import time
import urllib.parse
import urllib.request

BASE = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service"
HEADERS = {"X-API-Key": "jobboerse-jobsuche", "User-Agent": "job-search-mvp/0.1"}


def _get(url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def search(query, location=None, radius=None, days=14, max_pages=2, size=50):
    """Возвращает список «коротких» вакансий (без описания)."""
    results = []
    for page in range(1, max_pages + 1):
        params = {"was": query, "angebotsart": 1, "arbeitszeit": "vz",
                  "veroeffentlichtseit": days, "size": size, "page": page}
        if location:
            params["wo"] = location
            params["umkreis"] = radius
        data = _get(f"{BASE}/pc/v6/jobs?{urllib.parse.urlencode(params)}")
        items = data.get("ergebnisliste") or []
        results.extend(items)
        if len(items) < size or page * size >= int(data.get("maxErgebnisse") or 0):
            break
        time.sleep(0.3)
    return results


def details(refnr):
    enc = base64.b64encode(refnr.encode()).decode()
    return _get(f"{BASE}/pc/v4/jobdetails/{enc}")


def normalize(item):
    loc = (item.get("stellenlokationen") or [{}])[0].get("adresse") or {}
    refnr = item["referenznummer"]
    return {
        "source": "arbeitsagentur",
        "source_id": refnr,
        "title": item.get("stellenangebotsTitel") or item.get("hauptberuf") or "",
        "company": item.get("firma") or "",
        "location": " ".join(x for x in [loc.get("plz"), loc.get("ort")] if x),
        "distance_km": item.get("entfernung"),
        "remote": 1 if item.get("homeofficemoeglich") else 0,
        "url": f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{refnr}",
        "external_url": item.get("externeURL"),
        "published": (item.get("veroeffentlichungszeitraum") or {}).get("von") or item.get("datumErsteVeroeffentlichung"),
    }
