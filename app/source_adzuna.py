"""Источник: Adzuna (официальный API с ключом app_id / app_key). В ответе только отрывок описания."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

URL = "https://api.adzuna.com/v1/api/jobs/de/search/1"


class AdzunaError(Exception):
    pass


def search(query, location, radius_km, days=None, app_id=None, app_key=None):
    """Одна страница до 50 вакансий = 1 запрос. Возвращает (вакансии, всего найдено)."""
    app_id = app_id or os.environ.get("ADZUNA_APP_ID", "")
    app_key = app_key or os.environ.get("ADZUNA_APP_KEY", "")
    if not app_id or not app_key:
        raise AdzunaError("нет ключа Adzuna")
    params = {"app_id": app_id, "app_key": app_key, "what": query, "where": location, "distance": radius_km,
              "results_per_page": 50, "content-type": "application/json"}
    if days:
        params["max_days_old"] = days
    try:
        with urllib.request.urlopen(f"{URL}?{urllib.parse.urlencode(params)}", timeout=60) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise AdzunaError(f"Adzuna {e.code}: {e.read().decode(errors='replace')[:200]}")
    return data.get("results") or [], data.get("count") or 0


def _clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()


def normalize(it):
    desc = _clean(it.get("description"))
    if it.get("salary_min") and it.get("salary_is_predicted") in (0, "0", None):
        desc += f"\nGehalt: {int(it['salary_min'])}–{int(it.get('salary_max') or it['salary_min'])} EUR/Jahr"
    return {
        "source": "adzuna",
        "source_id": str(it.get("id")),
        "title": _clean(it.get("title")),
        "company": _clean((it.get("company") or {}).get("display_name")),
        "location": _clean((it.get("location") or {}).get("display_name")),
        "distance_km": None,
        "remote": 1 if re.search(r"homeoffice|home-office|remote", f"{it.get('title')} {desc}", re.I) else 0,
        "url": it.get("redirect_url"),
        "external_url": None,
        "published": (it.get("created") or "")[:10] or None,
        "description": desc,
        "via": "Adzuna",
    }
