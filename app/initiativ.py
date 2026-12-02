"""Инициативные отклики (Initiativbewerbung): фирмы, которые принимают отклики без вакансии.

Каждая фирма — строка в jobs с source='initiativ'. Так работают уже готовые письмо, PDF, вложения, отправка,
напоминания и привязка ответов из почты. ИИ-оценки нет (вакансии нет): вместо неё в ai — короткое
«почему подходит» и подсказки к письму, их пишет Claude по проверенным данным с сайта фирмы.

Список фирм ищет Claude в чате (решение 17.11.2026) и добавляет через add()."""
import hashlib
import json
from datetime import datetime

from .filters import dedup_key

def bereich(richtung_id=None):
    """Целевая область для письма — из направления профиля: «Name (z. B. Beispiel 1, Beispiel 2)»."""
    from .core import load_profil
    rs = (load_profil("main") or {}).get("richtungen") or []
    r = next((x for x in rs if x.get("id") == richtung_id), rs[0] if rs else {"name": "eine passende Position"})
    ex = ", ".join((r.get("beispiele") or [])[:3])
    return (r.get("name") or r.get("id")) + (f" (z. B. {ex})" if ex else ""), r.get("id") or "main"


def _now():
    return datetime.now().isoformat(timespec="seconds")


def add(db, firma, ort, url, info, warum_ru, cv=None, weg="", tipps_ru=(), distance_km=None, status="neu"):
    """Добавляет фирму (повтор по названию фирмы пропускается). info — факты о фирме по-немецки, с сайта фирмы:
    из них ИИ пишет первый абзац письма. Возвращает id или None, если фирма уже есть."""
    sid = hashlib.sha1(firma.lower().encode()).hexdigest()[:16]
    if db.q("SELECT id FROM jobs WHERE source='initiativ' AND source_id=?", (sid,)):
        return None
    zielbereich, cat = bereich(cv)  # cv — id направления из профиля
    title = f"Initiativbewerbung – {zielbereich.split(' (z. B.')[0]}"
    desc = (f"INITIATIVBEWERBUNG (keine Stellenanzeige).\nZielbereich: {zielbereich}\n"
            f"Bewerbungsweg: {weg or 'siehe Karriereseite'}\n\nÜber das Unternehmen (von der Firmenwebsite):\n{info}")
    ai = {"zusammenfassung_ru": warum_ru, "anschreiben_tipps_ru": list(tipps_ru), "initiativ": {"cv": cv, "weg": weg}}
    now = _now()
    jid = db.x("""INSERT INTO jobs(source, source_id, dedup_key, category, query, title, company, location, distance_km,
                  remote, url, external_url, published, description, raw, via, status, status_changed_at, created_at,
                  pre_relevanz, ai, enrich_tried)
                  VALUES('initiativ',?,?,?,'initiativ',?,?,?,?,0,?,?,?,?,?,'Initiativbewerbung',?,?,?,10,?,?)""",
               (sid, dedup_key(title, firma), cat, title, firma, ort, distance_km, url, url, now[:10], desc,
                json.dumps({"cv": cv}), status, now, now, json.dumps(ai, ensure_ascii=False), now))
    db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (jid, now, status))
    return jid
