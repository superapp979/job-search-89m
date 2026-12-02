"""Источник: Google Jobs через SerpAPI. Google сам собирает вакансии со StepStone, Indeed, LinkedIn,
сайтов компаний и т. д. Каждый запрос тратит 1 поиск из месячного лимита SerpAPI (бесплатно — 250 в месяц)."""
import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

URL = "https://serpapi.com/search.json"


class SerpError(Exception):
    pass


def search(query, location, radius_km, next_page_token=None):
    """Одна страница (до 10 вакансий) = 1 поиск SerpAPI. Возвращает (вакансии, токен следующей страницы или None)."""
    key = os.environ.get("SERPAPI_KEY", "")
    if not key:
        raise SerpError("нет ключа SerpAPI")
    params = {"engine": "google_jobs", "q": query, "location": location, "lrad": radius_km,
              "gl": "de", "hl": "de", "api_key": key}
    if next_page_token:
        params["next_page_token"] = next_page_token
    try:
        with urllib.request.urlopen(f"{URL}?{urllib.parse.urlencode(params)}", timeout=60) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise SerpError(f"SerpAPI {e.code}: {e.read().decode(errors='replace')[:300]}")
    if data.get("error"):
        if "hasn't returned any results" in data["error"]:
            return [], None
        raise SerpError(data["error"])
    return data.get("jobs_results") or [], (data.get("serpapi_pagination") or {}).get("next_page_token")


def _published(posted_at):
    """«vor 3 Tagen» / «3 days ago» → дата."""
    if not posted_at:
        return None
    m = re.search(r"(\d+)", posted_at)
    n = int(m.group(1)) if m else 0
    p = posted_at.lower()
    days = n * 30 if ("monat" in p or "month" in p) else n * 7 if ("woche" in p or "week" in p) else \
        0 if ("stunde" in p or "hour" in p or "minute" in p) else n
    return (date.today() - timedelta(days=days)).isoformat()


def normalize(it, blocked=()):
    """blocked — порталы, где отклик платный (например BeBee): берём другую ссылку на отклик, если она есть."""
    ext = it.get("detected_extensions") or {}
    highlights = "\n\n".join(
        f"{h.get('title', '')}:\n" + "\n".join(f"• {x}" for x in h.get("items") or [])
        for h in it.get("job_highlights") or [])
    desc = (it.get("description") or "")
    if highlights:
        desc += "\n\n" + highlights
    opts = it.get("apply_options") or [{}]
    ok = [o for o in opts if not any(b in ((o.get("title") or "") + (o.get("link") or "")).lower() for b in blocked)]
    apply = (ok or opts)[0]
    via = (it.get("via") or "").replace("über ", "").replace("via ", "")
    if ok and any(b in via.lower() for b in blocked):
        via = apply.get("title") or ""
    source_id = it.get("job_id") or hashlib.sha1((it.get("title", "") + it.get("company_name", "")).encode()).hexdigest()
    return {
        "source": "google",
        "source_id": source_id[:200],
        "title": it.get("title") or "",
        "company": it.get("company_name") or "",
        "location": it.get("location") or "",
        "distance_km": None,
        "remote": 1 if ext.get("work_from_home") else 0,
        "url": it.get("share_link") or apply.get("link"),
        "external_url": apply.get("link"),
        "published": _published(ext.get("posted_at")),
        "description": desc.strip(),
        "via": via,
    }
