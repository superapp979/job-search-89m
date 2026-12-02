"""Источник: Arbeitnow (бесплатный открытый API, свежие вакансии в порядке публикации)."""
import html
import json
import re
import time
import urllib.request
from datetime import datetime

URL = "https://www.arbeitnow.com/api/job-board-api?page={page}"


def fetch(pages=3):
    items = []
    for page in range(1, pages + 1):
        req = urllib.request.Request(URL.format(page=page), headers={"User-Agent": "job-search-mvp/0.1"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
        items.extend(data.get("data") or [])
        if not (data.get("links") or {}).get("next"):
            break
        time.sleep(1)
    return items


def html_to_text(s):
    s = re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", s or "", flags=re.I)
    s = re.sub(r"<li[^>]*>", "• ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(s)).strip()


def normalize(it):
    created = it.get("created_at")
    published = datetime.fromtimestamp(int(created)).date().isoformat() if created else None
    return {
        "source": "arbeitnow",
        "source_id": it["slug"],
        "title": it.get("title") or "",
        "company": it.get("company_name") or "",
        "location": it.get("location") or "",
        "distance_km": None,
        "remote": 1 if str(it.get("remote")).lower() == "true" else 0,
        "url": it.get("url"),
        "external_url": None,
        "published": published,
        "description": html_to_text(it.get("description")),
    }
