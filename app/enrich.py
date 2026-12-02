"""Полный текст для вакансий без описания (Jooble, письма-рассылки, Adzuna).

Для писем с открытых площадок (Absolventa, Stellenanzeigen.de, kimeta, heise) сначала открываем ссылку из письма (app/fulltext.py).
Иначе ищем ту же вакансию в открытом API Arbeitsagentur: та же фирма + похожее название.
Нашли — берём полное описание оттуда, и ИИ оценивает вакансию заново уже по полному тексту.
Каждую вакансию пробуем один раз (отметка enrich_tried), чтобы не тратить запросы впустую."""
import re
import time

from . import fulltext, source_ba
from .core import now
from .core import load_config
from .filters import dedup_key, description_filter, same_company

SHORT = 700  # короче — считаем, что полного текста нет


def _clean_title(t):
    t = re.sub(r"\(.*?\)|\[.*?\]|\b[mwdfx]\s*/\s*[mwdfx]\s*/\s*[mwdfx]\b|\*in\b|:in\b|/-?in\b", " ", t or "", flags=re.I)
    t = re.sub(r"\s[|–—#].*$", "", t)
    t = re.sub(r"\.{2,}|…", " ", t)  # в письмах-рассылках название часто обрезано «...»
    return re.sub(r"\s+", " ", t).strip()


def _words(t):
    return [w for w in re.findall(r"[a-zäöüß0-9]+", _clean_title(t).lower()) if len(w) > 2]


def similar_title(a, b):
    """Названия похожи: большинство слов короткого названия есть в длинном (короткое могло быть обрезано)."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    hit = sum(1 for w in short if any(x.startswith(w) or w.startswith(x) for x in long_))
    return hit / len(short) >= 0.75


def find_in_ba(job):
    """Возвращает (refnr, описание) или None."""
    q = _clean_title(job["title"])[:80]
    if len(q) < 4:
        return None
    items = source_ba.search(q, None, None, days=60, max_pages=1, size=25)
    company = dedup_key("", job["company"]).split("|", 1)[1]
    if not company:
        return None
    cands = [it for it in items if it.get("referenznummer")
             and same_company(company, dedup_key("", it.get("firma") or "").split("|", 1)[1])
             and similar_title(job["title"], it.get("stellenangebotsTitel"))]
    if len(cands) > 1:  # у агентств (Hays и т. п.) много одинаковых названий — уточняем по городу
        city = (job.get("location") or "").lower()
        cands = [it for it in cands if any((l.get("adresse") or {}).get("ort", "").lower() in city
                                           for l in (it.get("stellenlokationen") or []) if (l.get("adresse") or {}).get("ort"))]
    if len(cands) != 1:
        return None  # не нашли или не уверены — лучше без текста, чем с текстом чужой вакансии
    d = source_ba.details(cands[0]["referenznummer"])
    desc = (d or {}).get("stellenangebotsBeschreibung") or ""
    return (cands[0]["referenznummer"], desc) if len(desc) >= SHORT else None
    return None


def enrich(db, progress, limit=80):
    """Дополняет описания. Возвращает число вакансий, для которых нашёлся полный текст."""
    todo = db.q("SELECT id, title, company, location, score, via, url FROM jobs WHERE filter_reason IS NULL AND status IN ('neu','interessant') "
                "AND enrich_tried IS NULL AND length(COALESCE(description,'')) < ? ORDER BY id DESC LIMIT ?", (SHORT, limit))
    found = 0
    cfg = load_config()
    for i, job in enumerate(todo, 1):
        progress.update(stage="Ищу полный текст вакансий", detail=job["title"][:70], done=i, total=len(todo))
        hit = None
        if fulltext.supported(job.get("via")):  # письмо с открытой площадки — берём текст по ссылке из письма
            try:
                text = fulltext.fetch(job["url"], job["via"], job["title"])
            except Exception:
                text = ""  # вакансию сняли (404/410) или сайт не ответил — пробуем Arbeitsagentur
            if len(text) >= 400:
                hit = (f"📄 полный текст взят со страницы вакансии ({job['via']})", text)
        if not hit:
            try:
                ba = find_in_ba(job)
            except Exception:
                continue  # сеть или API временно недоступны — попробуем при следующем сборе
            if ba:
                hit = (f"📄 полный текст взят из Arbeitsagentur (Ref. {ba[0]})", ba[1])
        db.x("UPDATE jobs SET enrich_tried=? WHERE id=?", (now(), job["id"]))
        if hit:
            note, desc = hit
            # оценка была по одному названию — сбрасываем, ИИ оценит заново по полному тексту
            db.x("UPDATE jobs SET description=?, score=NULL, relevanz=NULL, ai_de=NULL, translation_ru=NULL, "
                 "notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?",
                 (desc, note, job["id"]))
            found += 1
            # полный текст может показать то, чего не было в анонсе (курс по Bildungsgutschein, английский и т. п.)
            reason = description_filter(desc, cfg)
            if reason:
                db.x("UPDATE jobs SET filter_reason=?, status='archiv', status_changed_at=? WHERE id=?", (reason, now(), job["id"]))
        time.sleep(0.3)
    if todo:
        progress.log(f"Полный текст найден для {found} из {len(todo)} вакансий без описания")
    return found
