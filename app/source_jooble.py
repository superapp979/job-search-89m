"""Источник: Jooble (официальный API, бесплатный ключ по заявке на de.jooble.org/api/about).

Запрос: POST https://de.jooble.org/api/<ключ> с JSON {keywords, location, radius, page}.
В ответе только короткий отрывок описания (snippet) — полную оценку ИИ делает по нему."""
import html
import json
import os
import re
import urllib.error
import urllib.request

# Ключи у Jooble по странам: нужен ключ с de.jooble.org/api/about (ключ с jooble.org ищет по США)
URLS = ["https://de.jooble.org/api/{key}", "https://jooble.org/api/{key}"]


class JoobleError(Exception):
    pass


def search(query, location, radius_km, page=1, key=None):
    """Одна страница вакансий = 1 запрос. Возвращает (вакансии, всего найдено)."""
    key = key or os.environ.get("JOOBLE_API_KEY", "")
    if not key:
        raise JoobleError("нет ключа Jooble")
    body = json.dumps({"keywords": query, "location": location, "radius": str(radius_km), "page": str(page)}).encode()
    errors = []
    for url in URLS:
        req = urllib.request.Request(url.format(key=key), data=body,
                                     headers={"Content-Type": "application/json", "User-Agent": "job-search-mvp/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", e.read().decode(errors="replace")))
            errors.append(f"{url.split('/api')[0]} → {e.code}: {text.strip()[:120]}")
    else:
        raise JoobleError("Jooble не принял ключ: " + " | ".join(errors))
    return data.get("jobs") or [], data.get("totalCount") or 0


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def normalize(it):
    desc = _clean(it.get("snippet"))
    if it.get("salary"):
        desc += f"\nGehalt: {_clean(it['salary'])}"
    return {
        "source": "jooble",
        "source_id": str(it.get("id") or it.get("link")),
        "title": _clean(it.get("title")),
        "company": _clean(it.get("company")),
        "location": _clean(it.get("location")),
        "distance_km": None,
        "remote": 1 if re.search(r"homeoffice|home-office|remote", f"{it.get('title')} {desc}", re.I) else 0,
        "url": it.get("link"),
        "external_url": None,
        "published": (it.get("updated") or "")[:10] or None,
        "description": desc,
        "via": _clean(it.get("source")) or "Jooble",
    }
