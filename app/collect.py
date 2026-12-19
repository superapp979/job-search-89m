"""Сбор вакансий из всех источников: поиск → фильтр названия → дубли → описание → фильтры → база."""
import json
import re
import math
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from .core import default_category
from . import source_adzuna, source_alerts, source_arbeitnow, source_ba, source_bund, source_google, source_interamt, source_jooble, source_karriere_nrw, source_personio
from .core import now
from .filters import priority_employer, dedup_key, description_filter, far_remote_filter, location_filter, nearby, title_filter


_EDU = re.compile(r"ausbildung|duales studium|studium|praktik|werkstudent|werkstudier|schüler|azubi|trainee-programm|abschlussarbeit|bachelorarbeit|masterarbeit", re.I)


PUBLIC_SOURCES = ("interamt", "karriere_nrw", "bund")  # госслужба


def _make_store(db, cfg, stats, by_source):
    def store(job, cat, qr, cc, raw, zeitarbeit=0, desc=None, loc_check=far_remote_filter):
        """Сохраняет вакансию (новую или отсеянную) и обновляет статистику."""
        stats["gefunden"] += 1
        if db.q("SELECT 1 FROM jobs WHERE source=? AND source_id=?", (job["source"], job["source_id"])):
            return
        key = dedup_key(job["title"], job["company"])
        links = " ".join(str(job.get(k) or "") for k in ("external_url", "via")).lower()
        if job["source"] != "google":
            links += " " + str(job.get("url") or "").lower()
        blocked = next((b for b in cfg.get("blocked_portals", []) if b.lower() in links), None)
        if blocked:
            reason = f"платный отклик на портале ({blocked})"
        elif priority_employer(job["company"], cfg):  # рекомендованный работодатель: убираем только учёбу/практику/Ausbildung
            m = _EDU.search(job["title"] or "")
            reason = f"в названии «{m.group(0).lower()}»" if m else None
        else:
            reason = title_filter(job["title"], cc, cfg, public=job["source"] in PUBLIC_SOURCES)
        if not reason and db.q("SELECT 1 FROM jobs WHERE dedup_key=? AND filter_reason IS NULL", (key,)):
            reason = "дубликат"
        desc = job.get("description", "") if desc is None else desc
        if not reason:
            reason = description_filter(desc, cfg) or loc_check(job, desc, cfg["radius_km"])
        bucket = "duplikate" if reason == "дубликат" else "gefiltert" if reason else "neu"
        stats[bucket] += 1
        if bucket == "neu":
            by_source[job["source"]] = by_source.get(job["source"], 0) + 1
        db.x("""INSERT INTO jobs(source, source_id, dedup_key, category, query, title, company, location,
                distance_km, remote, zeitarbeit, url, external_url, published, description, raw, via,
                filter_reason, status, status_changed_at, created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (job["source"], job["source_id"], key, cat, qr, job["title"], job["company"], job["location"],
              job["distance_km"], job["remote"], zeitarbeit, job["url"], job["external_url"], job["published"],
              desc if not reason or reason != "дубликат" else "", json.dumps(raw, ensure_ascii=False), job.get("via"),
              reason, "archiv" if reason else "neu", now(), now()))
    return store


def collect_alerts_only(db, cfg, progress):
    """Только письма-подписки — запускается вместе с проверкой почты каждые 3 часа."""
    stats = {"gefunden": 0, "neu": 0, "gefiltert": 0, "duplikate": 0, "fehler": 0}
    _collect_alerts(db, cfg, progress, stats, _make_store(db, cfg, stats, {}))
    return stats


def collect(db, cfg, progress, google_sweep=False):
    run_id = db.x("INSERT INTO runs(kind, started_at) VALUES('collect', ?)", (now(),))
    stats = {"gefunden": 0, "neu": 0, "gefiltert": 0, "duplikate": 0, "fehler": 0}
    by_source = {}
    store = _make_store(db, cfg, stats, by_source)

    _collect_ba(db, cfg, progress, stats, store)
    _collect_google(db, cfg, progress, stats, store, sweep=google_sweep)
    _collect_adzuna(db, cfg, progress, stats, store)
    _collect_jooble(db, cfg, progress, stats, store)
    _collect_arbeitnow(cfg, progress, stats, store)
    _collect_bund(db, cfg, progress, stats, store)
    _collect_karriere_nrw(cfg, progress, stats, store)
    _collect_interamt(db, cfg, progress, stats, store)
    _collect_priority(db, cfg, progress, stats, store)
    _collect_alerts(db, cfg, progress, stats, store)
    _collect_personio(db, cfg, progress, stats, store)  # последним: фирмы региона берёт из найденного выше

    stats["neu_nach_quelle"] = by_source
    db.x("UPDATE runs SET finished_at=?, summary=? WHERE id=?", (now(), json.dumps(stats, ensure_ascii=False), run_id))
    return stats


# ---------- Arbeitsagentur ----------

def _collect_ba(db, cfg, progress, stats, store):
    if not (cfg.get("arbeitsagentur") or {}).get("enabled", True):
        return
    tasks = []
    for cat, cc in cfg["categories"].items():
        for qr in cc["queries"]:
            tasks.append((cat, cc, qr, "local"))
            if cc.get("remote") and cfg.get("include_remote_germany"):
                tasks.append((cat, cc, qr, "remote"))

    def query_days(qkey):
        """Новый запрос ищет за first_run_days, уже выполнявшийся — с момента последнего запуска."""
        row = db.q("SELECT last_at FROM query_runs WHERE query_key=?", (qkey,))
        if not row:
            return cfg["first_run_days"]
        delta = datetime.now() - datetime.fromisoformat(row[0]["last_at"])
        return max(1, min(cfg["first_run_days"], math.ceil(delta.total_seconds() / 86400) + 1))

    for i, (cat, cc, qr, mode) in enumerate(tasks, 1):
        progress.update(stage="Arbeitsagentur", detail=f"«{qr}» ({'удалёнка' if mode == 'remote' else 'рядом'})",
                        done=i, total=len(tasks))
        try:
            qkey = f"{qr}|{mode}"
            days = query_days(qkey)
            if mode == "local":
                items = source_ba.search(qr, cfg["location"], cfg["radius_km"], days)
            else:
                items = [it for it in source_ba.search(qr, days=days) if it.get("homeofficemoeglich")]
            db.x("INSERT OR REPLACE INTO query_runs(query_key, last_at) VALUES(?, ?)", (qkey, now()))
        except Exception as e:
            stats["fehler"] += 1
            progress.log(f"Arbeitsagentur, ошибка поиска «{qr}»: {e}")
            continue

        # Описания загружаем параллельно — только для новых вакансий, прошедших фильтр по названию
        todo = [it["referenznummer"] for it in items if it.get("referenznummer")
                and not title_filter(it.get("stellenangebotsTitel"), cc, cfg)
                and not db.q("SELECT 1 FROM jobs WHERE source='arbeitsagentur' AND source_id=?", (it["referenznummer"],))]
        fetched = {}

        def fetch(refnr):
            try:
                fetched[refnr] = source_ba.details(refnr)
            except Exception as e:
                progress.log(f"Не получил описание {refnr}: {e}")

        with ThreadPoolExecutor(max_workers=6) as ex:
            list(ex.map(fetch, todo))

        for it in items:
            if not it.get("referenznummer"):
                continue
            job = source_ba.normalize(it)
            d = fetched.get(job["source_id"]) or {}
            store(job, cat, qr, cc, d or it, zeitarbeit=1 if d.get("istArbeitnehmerUeberlassung") else 0,
                  desc=d.get("stellenangebotsBeschreibung") or "")


# ---------- Google Jobs (SerpAPI) ----------

def serp_cycle(cfg, today=None):
    """Период SerpAPI идёт не по календарю, а от дня продления (billing_day). Возвращает (начало, начало следующего)."""
    today = (today or datetime.now()).date()
    day = (cfg.get("google_jobs") or {}).get("billing_day", 16)
    start = today.replace(day=day) if today.day >= day else (today.replace(day=1) - timedelta(days=1)).replace(day=day)
    nxt = (start.replace(day=28) + timedelta(days=4)).replace(day=day)
    return start, nxt


def serp_used(db, cfg):
    start, _ = serp_cycle(cfg)
    return db.q("SELECT COALESCE(SUM(n), 0) s FROM api_usage WHERE api='serpapi_day' AND month >= ?", (start.isoformat(),))[0]["s"]


def _collect_google(db, cfg, progress, stats, store, sweep=False):
    """Google Jobs: по несколько страниц на запрос. Месячный лимит SerpAPI делится поровну на оставшиеся дни.
    sweep=True — разовый проход по всем запросам (в пределах месячного остатка)."""
    gcfg = cfg.get("google_jobs") or {}
    if not os.environ.get("SERPAPI_KEY") or not gcfg.get("enabled", True):
        return
    used = serp_used(db, cfg)
    left = gcfg.get("monthly_limit", 230) - used
    queries = gcfg.get("queries") or []
    pages = max(1, gcfg.get("pages_per_query", 3))
    if left <= 0 or not queries:
        progress.log(f"Google Jobs: лимит SerpAPI исчерпан ({used}), продолжу с {serp_cycle(cfg)[1]:%d.%m.}")
        return
    today = datetime.now()
    days_left = max(1, (serp_cycle(cfg)[1] - today.date()).days)
    used_today = (db.q("SELECT n FROM api_usage WHERE month=? AND api='serpapi_day'",
                       (today.strftime("%Y-%m-%d"),)) or [{"n": 0}])[0]["n"]
    budget = left if sweep else max(0, math.ceil(left / days_left) - used_today)
    if budget <= 0:
        progress.log("Google Jobs: дневная доля запросов SerpAPI уже использована")
        return
    # Запросы идут по кругу: каждый запуск берёт следующие, чтобы за несколько дней пройти весь список.
    # Если у запроса меньше страниц, чем запланировано, оставшиеся запросы дня отдаются следующему запросу по кругу.
    row = db.q("SELECT last_at FROM query_runs WHERE query_key='__google_pos__'")
    pos = int(row[0]["last_at"]) if row else 0
    batch = [queries[(pos + i) % len(queries)] for i in range(len(queries))]

    spent = done_q = 0
    for i, (cat, qr) in enumerate(batch, 1):
        if spent >= budget:
            break
        done_q = i
        cc = cfg["categories"].get(cat, {})
        token = None
        for page in range(pages):
            if spent >= budget:
                break
            progress.update(stage="Google Jobs", detail=f"«{qr}», страница {page + 1}", done=i, total=len(batch))
            try:
                items, token = source_google.search(qr, gcfg.get("location") or f"{cfg['location']},Germany",
                                                    cfg["radius_km"], token)
                spent += 1
                db.x("INSERT INTO api_usage(month, api, n) VALUES(?, 'serpapi_day', 1) "
                     "ON CONFLICT(month, api) DO UPDATE SET n = n + 1", (today.strftime("%Y-%m-%d"),))
            except Exception as e:
                stats["fehler"] += 1
                progress.log(f"Google Jobs, ошибка «{qr}»: {e}")
                if "key" in str(e).lower() or "401" in str(e) or "run out of searches" in str(e):
                    return  # дальше пробовать бессмысленно
                break
            for it in items:
                job = source_google.normalize(it, [b.lower() for b in cfg.get("blocked_portals", [])])
                # То, что Google взял из Arbeitsagentur, у нас уже есть
                via = (job["via"] or "").lower()
                if "arbeitsagentur" in via or "agentur für arbeit" in via or "bundesagentur" in via:
                    continue
                store(job, cat, qr, cc, it, loc_check=location_filter)
            if not token:
                break
    db.x("INSERT OR REPLACE INTO query_runs(query_key, last_at) VALUES('__google_pos__', ?)",
         (str((pos + done_q) % len(queries)),))
    progress.log(f"Google Jobs: {spent} запросов SerpAPI сейчас, всего в текущем периоде {used + spent} "
                 f"из {gcfg.get('monthly_limit', 230)}")


# ---------- Adzuna ----------

def _collect_adzuna(db, cfg, progress, stats, store):
    acfg = cfg.get("adzuna") or {}
    if not os.environ.get("ADZUNA_APP_KEY") or not acfg.get("enabled", True):
        return
    day = datetime.now().strftime("%Y-%m-%d")
    used = (db.q("SELECT n FROM api_usage WHERE month=? AND api='adzuna_day'", (day,)) or [{"n": 0}])[0]["n"]
    total = db.q("SELECT COALESCE(SUM(n), 0) s FROM api_usage WHERE api='adzuna_day'")[0]["s"]
    budget = min(acfg.get("daily_limit", 12) - used, acfg.get("total_limit", 24) - total)  # пробный план: всего 25 запросов
    if budget <= 0:
        if total >= acfg.get("total_limit", 24):
            progress.log(f"Adzuna: пробные запросы использованы ({total}), сбор с Adzuna остановлен")
        return
    queries = (cfg.get("google_jobs") or {}).get("queries") or []  # те же ключевые запросы, что и для Google Jobs
    for i, (cat, qr) in enumerate(queries[:max(0, budget)], 1):
        progress.update(stage="Adzuna", detail=f"«{qr}»", done=i, total=len(queries))
        try:
            items, _ = source_adzuna.search(qr, cfg["location"], cfg["radius_km"], days=acfg.get("max_days_old", 7))
            db.x("INSERT INTO api_usage(month, api, n) VALUES(?, 'adzuna_day', 1) "
                 "ON CONFLICT(month, api) DO UPDATE SET n = n + 1", (day,))
        except Exception as e:
            stats["fehler"] += 1
            progress.log(f"Adzuna, ошибка «{qr}»: {e}")
            return  # при ошибке или лимите не продолжаем: условия сервиса ещё не проверены
        cc = cfg["categories"].get(cat, {})
        for it in items:
            if it.get("id"):
                store(source_adzuna.normalize(it), cat, qr, cc, it, loc_check=location_filter)


# ---------- Письма-подписки площадок (Indeed, StepStone, XING, LinkedIn…) ----------

def _collect_alerts(db, cfg, progress, stats, store):
    if not os.environ.get("MAIL_APP_PASSWORD"):
        return
    progress.update(stage="Подписки в почте", detail="Indeed, StepStone, XING, LinkedIn…", done=0, total=1)
    try:
        jobs = source_alerts.fetch(db, cfg, progress)
    except Exception as e:
        stats["fehler"] += 1
        progress.log(f"Подписки в почте, ошибка: {e}")
        return
    for job in jobs:
        store(job, default_category(cfg), "почтовая подписка", {}, {"via": job["via"]}, loc_check=location_filter)
    progress.update(done=1)


# ---------- Arbeitnow ----------

def _collect_arbeitnow(cfg, progress, stats, store):
    if not (cfg.get("arbeitnow") or {}).get("enabled", True):
        return
    progress.update(stage="Arbeitnow", detail="свежие вакансии", done=0, total=1)
    try:
        items = source_arbeitnow.fetch(pages=(cfg.get("arbeitnow") or {}).get("pages", 3))
    except Exception as e:
        stats["fehler"] += 1
        progress.log(f"Arbeitnow, ошибка: {e}")
        return
    for it in items:
        if not it.get("slug"):
            continue
        store(source_arbeitnow.normalize(it), default_category(cfg), "arbeitnow", {}, it, loc_check=location_filter)
    progress.update(done=1)


# ---------- service.bund.de (госслужба) ----------

def _collect_bund(db, cfg, progress, stats, store):
    if not (cfg.get("bund") or {}).get("enabled", True):
        return
    progress.update(stage="service.bund.de", detail="вакансии госслужбы рядом", done=0, total=1)
    try:
        jobs = source_bund.fetch(known=lambda sid: bool(db.q("SELECT 1 FROM jobs WHERE source='bund' AND source_id=?", (sid,))),
                                 land=(cfg.get("geo") or {}).get("bundesland", ""))
    except Exception as e:
        stats["fehler"] += 1
        progress.log(f"service.bund.de, ошибка: {e}")
        return
    for job, raw in jobs:
        # место работы уже проверено в source_bund (города из радиуса поиска)
        store(job, default_category(cfg), "service.bund.de", {}, raw, loc_check=lambda *a: None)
    progress.update(done=1)


# ---------- Jooble ----------

def _collect_jooble(db, cfg, progress, stats, store):
    jcfg = cfg.get("jooble") or {}
    if not os.environ.get("JOOBLE_API_KEY") or not jcfg.get("enabled", True):
        return
    day = datetime.now().strftime("%Y-%m-%d")
    used = (db.q("SELECT n FROM api_usage WHERE month=? AND api='jooble_day'", (day,)) or [{"n": 0}])[0]["n"]
    total = db.q("SELECT COALESCE(SUM(n), 0) s FROM api_usage WHERE api='jooble_day'")[0]["s"]
    # у ключа Jooble 500 запросов на всё время (больше — по письму в Jooble); держим запас
    budget = min(jcfg.get("daily_limit", 15) - used, jcfg.get("total_limit", 490) - total)
    if budget <= 0:
        if total >= jcfg.get("total_limit", 490):
            progress.log(f"Jooble: запросы ключа почти исчерпаны ({total} из 500), сбор с Jooble остановлен")
        return
    queries = (cfg.get("google_jobs") or {}).get("queries") or []  # те же ключевые запросы, что и для Google Jobs
    for i, (cat, qr) in enumerate(queries[:max(0, budget)], 1):
        progress.update(stage="Jooble", detail=f"«{qr}»", done=i, total=len(queries))
        try:
            items, _ = source_jooble.search(qr, cfg["location"], cfg["radius_km"])
            db.x("INSERT INTO api_usage(month, api, n) VALUES(?, 'jooble_day', 1) "
                 "ON CONFLICT(month, api) DO UPDATE SET n = n + 1", (day,))
        except Exception as e:
            stats["fehler"] += 1
            progress.log(f"Jooble, ошибка «{qr}»: {e}")
            return
        cc = cfg["categories"].get(cat, {})
        for it in items:
            if it.get("id") or it.get("link"):
                store(source_jooble.normalize(it), cat, qr, cc, it, loc_check=location_filter)


# ---------- Karriere.NRW (госслужба земли NRW) ----------

def _collect_karriere_nrw(cfg, progress, stats, store):
    if not (cfg.get("karriere_nrw") or {}).get("enabled", True):
        return
    progress.update(stage="Karriere.NRW", detail="вакансии госслужбы NRW рядом", done=0, total=1)
    try:
        jobs = source_karriere_nrw.fetch(cfg["radius_km"])
    except Exception as e:
        stats["fehler"] += 1
        progress.log(f"Karriere.NRW, ошибка: {e}")
        return
    for job, raw in jobs:
        slim = {k: raw.get(k) for k in ("uuid", "bewerbungsfrist", "besoldung_entgelt", "laufbahngruppe_display", "ansprechpartner")}
        store(job, default_category(cfg), "karriere.nrw", {}, slim, loc_check=lambda *a: None)  # расстояние уже посчитано по координатам
    progress.update(done=1)


def _collect_interamt(db, cfg, progress, stats, store):
    icfg = cfg.get("interamt") or {}
    if not icfg.get("enabled", True) or not icfg.get("queries"):
        return
    progress.update(stage="Interamt", detail=f"госслужба вокруг {cfg.get('location') or 'вашего города'}", done=0, total=1)
    try:
        jobs = source_interamt.fetch(icfg["queries"], icfg.get("plz", ""), icfg.get("radius_km", 50),
                                     known=lambda sid: bool(db.q("SELECT 1 FROM jobs WHERE source='interamt' AND source_id=?", (sid,))),
                                     log=progress.log)
    except Exception as e:
        stats["fehler"] += 1
        progress.log(f"Interamt, ошибка: {e}")
        return
    for job, raw, label in jobs:
        store(job, default_category(cfg), f"interamt: {label}", {}, raw, loc_check=lambda *a: None)  # радиус уже задан в поиске
    progress.update(done=1)


# ---------- Сайты фирм (Personio): фирмы региона, найденные программой, и добавленные пользователем ----------

def _collect_personio(db, cfg, progress, stats, store):
    pcfg = cfg.get("personio") or {}
    if not pcfg.get("enabled", True):
        return
    if pcfg.get("auto", True):
        progress.update(stage="Сайты фирм", detail="ищу страницы вакансий фирм вашего региона", done=0, total=1)
        try:
            near = nearby()
            n = source_personio.discover(db, lambda loc: any(c in (loc or "").lower() for c in near), log=progress.log)
            if n:
                progress.log(f"Сайты фирм: найдено новых страниц вакансий — {n}")
        except Exception as e:
            progress.log(f"Сайты фирм, ошибка поиска: {e}")
    firms = source_personio.companies(db, cfg)
    for i, (sub, name) in enumerate(firms.items(), 1):
        progress.update(stage="Сайты фирм", detail=name, done=i, total=len(firms))
        try:
            jobs = source_personio.fetch_company(sub, name)
        except Exception as e:
            stats["fehler"] += 1
            progress.log(f"Сайт фирмы {name}, ошибка: {e}")
            continue
        for job, raw in jobs:
            store(job, default_category(cfg), "сайт фирмы", {}, raw, loc_check=location_filter)


# ---------- Рекомендованные работодатели (config: priority_employers): все их вакансии, без фильтра по городу ----------

def _collect_priority(db, cfg, progress, stats, store):
    emps = cfg.get("priority_employers") or []
    for i, emp in enumerate(emps, 1):
        progress.update(stage="Рекомендованные работодатели", detail=emp["name"], done=i - 1, total=len(emps))
        if emp.get("ba_query"):  # Arbeitsagentur: поиск по названию работодателя по всей Германии
            try:
                items = [it for it in source_ba.search(emp["ba_query"], days=60, max_pages=2)
                         if any(m in (it.get("arbeitgeber") or it.get("firma") or "").lower() for m in emp["match"])]
                for it in items:
                    if not it.get("referenznummer") or db.q("SELECT 1 FROM jobs WHERE source='arbeitsagentur' AND source_id=?", (it["referenznummer"],)):
                        continue
                    d = source_ba.details(it["referenznummer"]) or {}
                    store(source_ba.normalize(it), default_category(cfg), f"работодатель: {emp['name']}", {}, d or it,
                          desc=d.get("stellenangebotsBeschreibung") or "", loc_check=lambda *a: None)
            except Exception as e:
                stats["fehler"] += 1
                progress.log(f"{emp['name']} (Arbeitsagentur), ошибка: {e}")
    progress.update(done=len(emps))
