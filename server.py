"""Локальный сервер: API + веб-интерфейс. Запуск: python3 server.py"""
import json
import os
import hashlib
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.collect import collect, collect_alerts_only, serp_used  # noqa: E402
from app.core import DB, ROOT, STATUSES, default_category, load_config, load_env, now, save_env  # noqa: E402
from app.filters import dedup_key, deadline, expired_reason, priority_employer, same_company  # noqa: E402
from app import bewerbung, dubletten, enrich, kontakt, llm, mail, scoring, setup, source_adzuna, source_jooble
from app.scoring import ScoringError, prefilter, score_job, translate  # noqa: E402

load_env()
db = DB()


class Progress:
    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "stage": "", "detail": "", "done": 0, "total": 0, "log": [], "last": None}

    def update(self, **kw):
        with self.lock:
            self.state.update(kw)

    def log(self, msg):
        with self.lock:
            self.state["log"] = (self.state["log"] + [f"{datetime.now():%H:%M} {msg}"])[-30:]

    def snapshot(self):
        with self.lock:
            return dict(self.state)


progress = Progress()
_job_lock = threading.Lock()


_usage_lock = threading.Lock()
_CYR = re.compile(r"[а-яА-ЯёЁ]")


def record_usage(model, usage):
    """Считает стоимость запроса к OpenAI по ценам из config.json и копит её по дням (в микродолларах)."""
    price = (load_config().get("openai_prices") or {}).get(model) or {"in": 0.25, "cached": 0.025, "out": 2.0}
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    fresh = (usage.get("prompt_tokens") or 0) - cached
    usd = (fresh * price["in"] + cached * price["cached"] + (usage.get("completion_tokens") or 0) * price["out"]) / 1e6
    with _usage_lock:
        db.x("INSERT INTO api_usage(month, api, n) VALUES(?, 'openai_micro_usd', ?) "
             "ON CONFLICT(month, api) DO UPDATE SET n = n + excluded.n", (datetime.now().strftime("%Y-%m-%d"), int(usd * 1e6)))


scoring.on_usage = record_usage


def spent_usd(prefix):
    return (db.q("SELECT COALESCE(SUM(n), 0) s FROM api_usage WHERE api='openai_micro_usd' AND month LIKE ?",
                 (prefix + "%",))[0]["s"]) / 1e6


def over_budget(cfg):
    limit = cfg.get("openai_daily_budget_usd", 1.0)
    one_day = cfg.get("openai_budget_one_day") or {}  # разовое повышение лимита на один день, назавтра снова обычный
    if one_day.get("date") == datetime.now().strftime("%Y-%m-%d"):
        limit = one_day.get("usd", limit)
    return limit and spent_usd(datetime.now().strftime("%Y-%m-%d")) >= limit


def run_prefilter(cfg):
    """Шаг 1: дешёвый отбор пачками по названиям. Явно чужое не доходит до дорогой полной оценки."""
    todo = db.q("SELECT id, title, company, description, status, category FROM jobs "
                "WHERE filter_reason IS NULL AND score IS NULL AND pre_relevanz IS NULL AND source!='initiativ' ORDER BY id")
    batches = [todo[i:i + 30] for i in range(0, len(todo), 30)]
    removed = 0
    for i, batch in enumerate(batches, 1):
        if over_budget(cfg):
            progress.log("Достигнут дневной лимит расходов OpenAI — продолжу завтра")
            return removed
        progress.update(stage="Быстрый отбор по названиям", detail="", done=i, total=len(batches))
        try:
            res = prefilter(batch)
        except ScoringError as e:
            progress.log(str(e))
            return removed
        for j in batch:
            rel = res[j["id"]]
            db.x("UPDATE jobs SET pre_relevanz=?, category=? WHERE id=?", (rel, j["category"], j["id"]))  # category: могла стать «planb»
            if rel < cfg.get("prefilter_min_relevanz", 3) and j["status"] == "neu" and not priority_employer(j["company"], cfg):
                db.x("UPDATE jobs SET filter_reason=?, status='archiv' WHERE id=?",
                     (f"не по профилю (быстрый отбор: {rel}/10)", j["id"]))
                removed += 1
    if todo:
        progress.log(f"Быстрый отбор: из {len(todo)} отсеяно {removed} не по профилю")
    return removed


def remove_duplicates():
    """Повторы одной вакансии с разных площадок — в архив (см. app/dubletten.py)."""
    try:
        dubletten.cleanup(db, progress.log)
    except Exception as e:
        progress.log(f"Повторы: ошибка {e}")


def score_pending():
    remove_duplicates()  # до оценки: повторы не оцениваем
    n = _score_pending()
    if n:
        remove_duplicates()  # после: у части вакансий появился полный текст
    return n


def _score_pending():
    cfg = load_config()
    run_prefilter(cfg)
    try:  # до дорогой оценки: полный текст для вакансий, где было только название
        enrich.enrich(db, progress)
    except Exception as e:
        progress.log(f"Поиск полного текста: ошибка {e}")
    pending = db.q("SELECT * FROM jobs WHERE filter_reason IS NULL AND score IS NULL AND pre_relevanz IS NOT NULL "
                   "AND source!='initiativ' ORDER BY id")  # инициативные отклики не оцениваются: вакансии нет
    if not pending:
        return 0
    progress.update(stage="Оценка ИИ", detail="", done=0, total=len(pending))
    done = [0]
    stop = [False]

    def work(job):
        if stop[0]:
            return
        if over_budget(cfg):
            if not stop[0]:
                progress.log("Достигнут дневной лимит расходов OpenAI — остальные вакансии оценю завтра")
            stop[0] = True
            return
        try:
            score, relevanz, ai = score_job(job, cfg)
            db.x("UPDATE jobs SET score=?, relevanz=?, ai=?, ai_error=NULL WHERE id=?",
                 (score, relevanz, json.dumps(ai, ensure_ascii=False), job["id"]))
            if ai.get("zielrichtung") in cfg["categories"]:  # направление по сути работы, а не по поисковому запросу
                db.x("UPDATE jobs SET category=? WHERE id=?", (ai["zielrichtung"], job["id"]))
            prio = priority_employer(job["company"], cfg)  # рекомендованный работодатель: показываем всё, кроме стоп-факторов
            if relevanz < cfg.get("min_relevanz", 4) and job["status"] == "neu" and not prio:
                db.x("UPDATE jobs SET filter_reason=?, status='archiv' WHERE id=?",
                     (f"не по профилю (ИИ: профильность {relevanz}/10)", job["id"]))
            elif ai.get("stopp") and job["status"] == "neu":
                db.x("UPDATE jobs SET filter_reason=?, status='archiv' WHERE id=?", (f"стоп-фактор: {ai['stopp']}", job["id"]))
            elif score < (cfg["categories"].get(job.get("category")) or {}).get("min_score", cfg.get("min_score", 40)) \
                    and job["status"] == "neu" and not prio:  # у плана Б свой, более высокий порог
                db.x("UPDATE jobs SET filter_reason=?, status='archiv' WHERE id=?",
                     (f"скорее нет ({score}/100)", job["id"]))
        except ScoringError as e:
            db.x("UPDATE jobs SET ai_error=? WHERE id=?", (str(e), job["id"]))
            progress.log(str(e))
            msg = str(e)
            if "ключа" in msg or " 401" in msg or (" 429" in msg and "quota" in msg):
                stop[0] = True
        except Exception as e:
            db.x("UPDATE jobs SET ai_error=? WHERE id=?", (str(e)[:300], job["id"]))
        finally:
            done[0] += 1
            progress.update(done=done[0], detail=job["title"][:70])

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(work, pending))
    return done[0]


def run_pipeline(score_only=False, google_sweep=False):
    if not load_config().get("setup_done"):
        return False  # пока мастер первого запуска не пройден, искать не по чему
    if not _job_lock.acquire(blocking=False):
        return False

    def target():
        try:
            progress.update(running=True, log=[])
            if not score_only:
                stats = collect(db, load_config(), progress, google_sweep=google_sweep)
                progress.log(f"Сбор: найдено {stats['gefunden']}, новых {stats['neu']}, "
                             f"отсеяно {stats['gefiltert']}, дублей {stats['duplikate']}")
            n = score_pending()
            if n:
                progress.log(f"Оценено ИИ: {n}")
        except Exception as e:
            traceback.print_exc()
            progress.log(f"Ошибка: {e}")
        finally:
            progress.update(running=False, stage="", detail="", last=now())
            _job_lock.release()

    threading.Thread(target=target, daemon=True).start()
    return True


_mail_lock = threading.Lock()


def notify_mac(title, text):
    """Уведомление в правом верхнем углу Mac (на других системах и в Docker — только в окне программы)."""
    if sys.platform != "darwin" or not shutil.which("osascript"):
        return
    def q(x):
        return (x or "").replace("\\", " ").replace('"', "'")[:200]
    subprocess.run(["osascript", "-e", f'display notification "{q(text)}" with title "Job Search" subtitle "{q(title)}" sound name "Glass"'],
                   capture_output=True)


def open_folder(folder):
    """Открыть папку в Finder / Проводнике. В Docker нельзя — тогда False."""
    if os.environ.get("IN_DOCKER"):
        return False
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", str(folder)])
        elif sys.platform == "win32":
            os.startfile(str(folder))  # noqa: S606
        else:
            subprocess.run(["xdg-open", str(folder)])
        return True
    except Exception:
        return False


_mail_started = [0.0]


def run_mail_check():
    if not os.environ.get("MAIL_APP_PASSWORD"):
        return False
    if not _mail_lock.acquire(blocking=False):
        # защита: если предыдущая проверка «висит» дольше 30 минут — считаем её мёртвой и начинаем новую
        if time.time() - _mail_started[0] < 1800:
            return False
        progress.log("Почта: предыдущая проверка зависла — запускаю заново")
    _mail_started[0] = time.time()

    def target():
        try:
            st = mail.check(db, progress, notify=notify_mac)
            progress.log(f"Почта: проверено писем {st['geprueft']}, по откликам {st['zugeordnet']}, важных {st['neu_wichtig']}")
            # письма-подписки (Indeed, StepStone, LinkedIn…) — тоже каждые 3 часа, если сейчас не идёт большой сбор
            if _job_lock.acquire(blocking=False):
                try:
                    al = collect_alerts_only(db, load_config(), progress)
                    if al["neu"]:
                        progress.log(f"Подписки: новых вакансий {al['neu']}")
                        score_pending()
                finally:
                    _job_lock.release()
        except Exception as e:
            progress.log(f"Почта: ошибка проверки — {str(e)[:200]}")
        finally:
            try:
                _mail_lock.release()
            except RuntimeError:
                pass  # замок уже сняла «перезапущенная» проверка

    threading.Thread(target=target, daemon=True).start()
    return True


def sync_same_vacancy():
    """Если на вакансию уже есть отклик или отказ, её копия из другого источника убирается из «Новых» и «Интересно».
    Другие вакансии той же фирмы не трогаем: на них только пометка об отказе (см. mark_company_absage)."""
    done = [(*dedup_key(r["title"], r["company"]).split("|", 1), r["id"], r["status"]) for r in db.q(
        "SELECT id, title, company, status FROM jobs WHERE filter_reason IS NULL AND status IN ('beworben','antwort','interview','angebot','absage')")]
    for j in db.q("SELECT id, title, company FROM jobs WHERE filter_reason IS NULL AND status IN ('neu','interessant','unterlagen')"):
        title, company = dedup_key(j["title"], j["company"]).split("|", 1)
        orig = next((d for d in done if d[0] == title and same_company(company, d[1])), None)
        if orig:
            kind = "отказ" if orig[3] == "absage" else "отклик"
            note = f"🔁 {datetime.now():%d.%m.} убрано: копия вакансии, по которой уже есть {kind} (карточка {orig[2]})"
            db.x("UPDATE jobs SET status='archiv', filter_reason='дубликат', status_changed_at=?, "
                 "notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?", (now(), note, j["id"]))
            db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (j["id"], now(), "archiv"))
            progress.log(f"Копия вакансии убрана: {j['company']}, {j['title'][:50]} ({kind})")


PLATFORMS = ("stepstone", "studysmarter", "indeed", "linkedin", "xing", "glassdoor", "jobware", "softgarden", "personio")
RANK_ST = {"beworben": 1, "antwort": 2, "interview": 3, "absage": 4, "angebot": 5}


def sync_applied_copies():
    """Цепочка «отклик → ответ»: письмо привязывается к одной карточке, а её копия (та же вакансия из другого источника
    или карточка платформы вроде Stepstone) оставалась «Отклик отправлен» и висела в «Напомнить».
    Такая копия уходит в архив как дубликат, если по основной карточке уже есть ответ/отказ, или если основная —
    карточка с настоящим названием фирмы, а копия — карточка платформы."""
    rows = db.q("SELECT id, title, company, status, status_changed_at FROM jobs WHERE filter_reason IS NULL "
                "AND status IN ('beworben','antwort','interview','angebot','absage')")
    keyed = [(r, dedup_key("", r["company"]).split("|", 1)[1]) for r in rows]
    is_platform = lambda c: any(p in (c or "").lower() for p in PLATFORMS)
    def overlap(a, b):  # доля совпавших слов от более длинного названия (обрезанное «…» засчитывается по началу слова)
        wa, wb = enrich._words(a), enrich._words(b)
        if not wa or not wb:
            return 0
        short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
        return sum(1 for w in short if any(x.startswith(w) or w.startswith(x) for x in long_)) / len(long_)
    generic = lambda t: (t or "").lower().startswith("bewerbung (aus e-mail)")
    for j, jc in keyed:
        if j["status"] != "beworben" or generic(j["title"]):
            continue
        best = None
        for o, oc in keyed:
            if o["id"] == j["id"] or generic(o["title"]):
                continue
            if same_company(jc, oc):
                ok, sc = enrich.similar_title(j["title"], o["title"]), 2 + overlap(j["title"], o["title"])
            elif is_platform(j["company"]) or is_platform(o["company"]):
                sc = overlap(j["title"], o["title"])
                ok = sc >= 0.75  # фирма неизвестна — нужно почти полное совпадение названия
            else:
                continue
            further = RANK_ST[o["status"]] > 1
            platform_copy = o["status"] == "beworben" and is_platform(j["company"]) and not is_platform(o["company"])
            if ok and (further or platform_copy) and (not best or sc > best[1]):
                best = (o, sc)
        if best:
            o = best[0]
            kind = {"absage": "отказ", "antwort": "ответ", "interview": "приглашение", "angebot": "оффер"}.get(o["status"], "отклик")
            note = f"🔁 {datetime.now():%d.%m.} убрано из «Напомнить»: копия вакансии, по ней уже есть {kind} (карточка {o['id']})"
            db.x("UPDATE jobs SET status='archiv', archiv_grund='duplikat', filter_reason='дубликат', status_changed_at=?, "
                 "notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?", (now(), note, j["id"]))
            db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (j["id"], now(), "archiv"))
            progress.log(f"Копия отклика убрана: {j['company']}, {j['title'][:50]} ({kind}, карточка {o['id']})")


def sync_expired():
    """Вакансии с истёкшим сроком подачи убираются из «Новых» и «Интересно» (с причиной, можно вернуть)."""
    for j in db.q("SELECT id, title, company, description FROM jobs WHERE filter_reason IS NULL AND status IN ('neu','interessant')"):
        reason = expired_reason(j["description"])
        if reason:
            db.x("UPDATE jobs SET status='archiv', filter_reason=?, status_changed_at=?, "
                 "notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?",
                 (reason, now(), f"⌛ {datetime.now():%d.%m.} убрано: {reason}", j["id"]))
            db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (j["id"], now(), "archiv"))
            progress.log(f"Срок подачи истёк: {j['company']}, {j['title'][:50]}")


def mark_company_absage(rows):
    """Добавляет дату отказа от той же фирмы к вакансиям, по которым ещё нет отклика."""
    absagen = [(dedup_key("", r["company"]).split("|", 1)[1], r["status_changed_at"] or "") for r in db.q(
        "SELECT company, status_changed_at FROM jobs WHERE status='absage' AND filter_reason IS NULL")]
    applied = [(dedup_key("", r["company"]).split("|", 1)[1], r["id"], r["title"], (r["applied_at"] or r["status_changed_at"] or "")[:10])
               for r in db.q("SELECT id, title, company, applied_at, status_changed_at FROM jobs WHERE filter_reason IS NULL "
                             "AND status IN ('beworben','antwort','interview','angebot','absage')")]
    for j in rows:
        if j.get("status") == "beworben":  # отказ от этой фирмы по другой карточке — напоминать странно
            company = dedup_key("", j.get("company")).split("|", 1)[1]
            dates = [d for c, d in absagen if same_company(company, c) and d[:10] >= (j.get("applied_at") or "")[:10]]
            if dates:
                j["company_absage"] = max(dates)[:10]
        if j.get("status") in ("neu", "interessant", "unterlagen"):
            company = dedup_key("", j.get("company")).split("|", 1)[1]
            dates = [d for c, d in absagen if same_company(company, c)]
            if dates:
                j["company_absage"] = max(dates)[:10]
            same = [a for a in applied if a[1] != j.get("id") and same_company(company, a[0])]
            hit = next((a for a in same if enrich.similar_title(j.get("title"), a[2])), None)
            if hit:  # похоже, это та же вакансия, на которую уже был отклик
                j["already_applied"] = {"d": hit[3], "id": hit[1], "title": hit[2]}
            elif same:  # в эту фирму уже откликались, но на другую должность
                last = max(same, key=lambda a: a[3])
                j["company_applied"] = {"d": last[3], "id": last[1], "title": last[2]}
    return rows


def scheduler():
    """Каждую минуту: сбор — раз в день, утром после 7:00 (или сразу после пробуждения Mac); почта — каждые 3 часа."""
    while True:
        try:
            if not load_config().get("setup_done"):
                time.sleep(60)
                continue
            sync_same_vacancy()
            sync_applied_copies()
            if datetime.now().minute % 30 == 0:  # срок подачи достаточно проверять раз в полчаса
                sync_expired()
            rows = db.q("SELECT finished_at FROM runs WHERE kind='collect' AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 1")
            last = datetime.fromisoformat(rows[0]["finished_at"]) if rows else None
            now_ = datetime.now()
            if now_.hour >= 7 and (last is None or last.date() < now_.date()):
                run_pipeline()
            m = db.q("SELECT last_at FROM query_runs WHERE query_key='__mail_last__'")
            if not m or (now_ - datetime.fromisoformat(m[0]["last_at"])).total_seconds() > 3 * 3600:
                run_mail_check()
        except Exception as e:
            progress.log(f"Планировщик: {e}")
        time.sleep(60)  # раз в минуту — чтобы после пробуждения Mac сбор стартовал сразу


def _files(folder):
    return [{"name": f.name, "url": "/files/" + quote(f"{folder.name}/{f.name}")}
            for f in bewerbung.ordered_pdfs(folder)]


def job_out(j, full=False):
    j = dict(j)
    j["ai"] = json.loads(j["ai"]) if j.get("ai") else None
    j["ai_de"] = json.loads(j["ai_de"]) if j.get("ai_de") else None
    j.pop("raw", None)
    dl = deadline(j.get("description"))
    j["deadline"] = dl.isoformat() if dl else None
    dlen = len((j.get("description") or "").strip())
    j["title_only"] = dlen < 300  # в письме-рассылке только название
    # балл посчитан по названию / короткому фрагменту: перед откликом нужен полный текст (тот же порог, что в карточке)
    j["needs_text"] = dlen < 700 and j.get("source") not in ("initiativ", "mail") and not j.get("anschreiben")
    j["priority"] = priority_employer(j.get("company"), load_config())
    if not full:
        j.pop("description", None)
    return j


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT / "static"), **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        # Браузер не должен держать старую версию интерфейса после обновлений
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def _setup(self, step, d):
        """Шаги мастера первого запуска (app/setup.py)."""
        try:
            if step == "ai":
                err = setup.save_ai(d.get("provider"), d.get("model"), d.get("key"))
                return self._json({"ok": not err, "error": err})
            if step == "cv":
                return self._json({"ok": True, **setup.draft_from_cv(d.get("pdf") or "", d.get("filename") or "",
                                                                     d.get("wunsch"), d.get("modus"))})
            if step == "planb":
                return self._json({"ok": True, "profil": setup.draft_planb(d.get("text"))})
            if step == "dir":
                dirs = setup.draft_dirs(d.get("name") or d.get("text"), single=bool(d.get("name")))
                return self._json({"ok": bool(dirs), "richtungen": dirs, "richtung": dirs[0] if dirs else {},
                                   "error": "" if dirs else "ИИ не предложил направлений"})
            if step == "alerts":
                return self._json({"ok": True, "counts": setup.alerts_check()})
            if step == "bausteine":
                return self._json({"ok": True, **setup.draft_bausteine(d.get("text"))})
            if step == "geo":
                return self._json({"ok": True, **setup.geo(d.get("city") or "", d.get("radius") or 50)})
            if step == "save":
                err = setup.save(d)
                return self._json({"ok": not err, "error": err, "started": False if err else run_pipeline()})
        except (llm.LLMError, ScoringError, ValueError, OSError) as e:
            return self._json({"ok": False, "error": str(e)[:400]})
        return self._json({"error": "not found"}, 404)

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def _localize(self, jid):
        """Карточка в режиме DE: переводим русские тексты ИИ один раз и кэшируем в ai_de."""
        rows = db.q("SELECT ai, anschreiben, ai_de FROM jobs WHERE id=?", (jid,))
        if not rows:
            return self._json({"ok": False})
        ai = json.loads(rows[0]["ai"] or "{}") or {}
        letter = json.loads(rows[0]["anschreiben"] or "{}") or {}
        cache = json.loads(rows[0]["ai_de"] or "{}")
        mails = db.q("SELECT msg_id, summary_ru, handlung_ru FROM mails WHERE job_id=? AND typ NOT IN ('kein_bezug','eigene')", (jid,))
        payload = {}
        for k in ("zusammenfassung_ru", "passt_ru", "hindernisse_ru", "wunsch_fehlt_ru", "anschreiben_tipps_ru", "aufgaben_ru", "fehlt_ru"):
            if _CYR.search(json.dumps(ai.get(k) or "", ensure_ascii=False)) and k not in cache.get("ai", {}):
                payload[f"ai.{k}"] = ai[k]
        # анкета требований и пояснения к баллу — только тексты, порядок сохраняется
        extra = {"anforderungen_texte": [r.get("text_ru", "") for r in ai.get("anforderungen") or [] if isinstance(r, dict)],
                 "score_parts_texte": [p[0] for p in ai.get("score_parts") or []]}
        for k, v in extra.items():
            if v and _CYR.search(json.dumps(v, ensure_ascii=False)) and k not in cache.get("ai", {}):
                payload[f"ai.{k}"] = v
        for k in ("zusammenfassung_ru", "pruefen_ru"):
            if _CYR.search(json.dumps(letter.get(k) or "", ensure_ascii=False)) and k not in cache.get("letter", {}):
                payload[f"letter.{k}"] = letter[k]
        for mm in mails:
            for k in ("summary_ru", "handlung_ru"):
                if _CYR.search(mm[k] or "") and k not in cache.get("mails", {}).get(mm["msg_id"], {}):
                    payload[f"mail.{mm['msg_id']}.{k}"] = mm[k]
        if payload and not over_budget(load_config()):
            try:
                res = scoring.localize(payload)
                for key, val in res.items():
                    if key not in payload:
                        continue
                    part, rest = key.split(".", 1)
                    if part == "mail":
                        mid, field = rest.rsplit(".", 1)
                        cache.setdefault("mails", {}).setdefault(mid, {})[field] = val
                    else:
                        cache.setdefault(part, {})[rest] = val
                db.x("UPDATE jobs SET ai_de=? WHERE id=?", (json.dumps(cache, ensure_ascii=False), jid))
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:200], "de": cache})
        return self._json({"ok": True, "de": cache})

    def _anschreiben(self, jid, data):
        """Без text — сгенерировать письмо; с text/betreff — сохранить правки. В обоих случаях пересобрать PDF."""
        rows = db.q("SELECT * FROM jobs WHERE id=?", (jid,))
        if not rows:
            return self._json({"ok": False, "error": "Вакансия не найдена"})
        job = rows[0]
        try:
            if "text" in data:
                letter = json.loads(job["anschreiben"] or "{}")
                letter.update({k: data[k] for k in ("betreff", "anrede", "text") if k in data})
            else:
                if over_budget(load_config()):
                    return self._json({"ok": False, "error": "Достигнут дневной лимит расходов OpenAI (config.json)"})
                cfg = load_config()
                if data.get("gehalt"):
                    cfg.setdefault("bewerbung", {})["gehaltsvorstellung"] = data["gehalt"]
                letter = bewerbung.generate(job, cfg, data.get("fakten", ""), notiz=(data.get("notiz") or "").strip())
                if job.get("contact_anrede"):
                    letter["anrede"] = job["contact_anrede"]
            folder = bewerbung.build_documents(job, letter)
        except Exception as e:
            return self._json({"ok": False, "error": str(e)[:300]})
        db.x("UPDATE jobs SET anschreiben=?, bewerbung_dir=? WHERE id=?",
             (json.dumps(letter, ensure_ascii=False), str(folder), jid))
        if job["status"] in ("neu", "interessant"):
            db.x("UPDATE jobs SET status='unterlagen', status_changed_at=? WHERE id=?", (now(), jid))
            db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (jid, now(), "unterlagen"))
        return self._json({"ok": True, "letter": letter, "files": _files(folder)})

    def do_GET(self):
        u = urlparse(self.path)
        if u.path.startswith("/files/"):
            target = (bewerbung.OUT_DIR / unquote(u.path[len("/files/"):])).resolve()
            if not str(target).startswith(str(bewerbung.OUT_DIR.resolve())) or not target.is_file():
                return self._json({"error": "not found"}, 404)
            body = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf" if target.suffix == ".pdf" else "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        qs = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/jobs":
            view = qs.get("view", "board")
            if view == "filtered":
                rows = db.q("SELECT * FROM jobs WHERE filter_reason IS NOT NULL AND filter_reason!='дубликат' "
                            "ORDER BY COALESCE(status_changed_at, created_at) DESC, id DESC LIMIT 500")
            else:
                rows = db.q("SELECT * FROM jobs WHERE filter_reason IS NULL ORDER BY COALESCE(score,-1) DESC, id DESC")
            return self._json(mark_company_absage([job_out(r) for r in rows]))
        m = re.fullmatch(r"/api/jobs/(\d+)", u.path)
        if m:
            rows = db.q("SELECT * FROM jobs WHERE id=?", (int(m.group(1)),))
            if not rows:
                return self._json({"error": "not found"}, 404)
            out = mark_company_absage([job_out(rows[0], full=True)])[0]
            out["anschreiben"] = json.loads(rows[0]["anschreiben"]) if rows[0].get("anschreiben") else None
            out["email_draft"] = kontakt.email_draft(rows[0], out["anschreiben"])
            out["reminder_draft"] = kontakt.reminder_draft(rows[0])
            out["reminder_files"] = [f.name for f in kontakt.reminder_attachments(rows[0].get("bewerbung_dir"))]
            d = rows[0].get("bewerbung_dir")
            if d and Path(d).exists() and not rows[0].get("applied_at"):  # в уже отправленные отклики не добавляем
                bewerbung.add_anlagen(d)
            out["files"] = _files(Path(d)) if d and Path(d).exists() else []
            out["mails"] = db.q("SELECT msg_id, typ, sender, subject, received_at, summary_ru, termin, handlung_ru FROM mails "
                                "WHERE job_id=? AND typ NOT IN ('kein_bezug', 'eigene') ORDER BY received_at", (out["id"],))
            for r in out["mails"]:
                r["typ_ru"] = mail.TYP_RU.get(r["typ"], r["typ"])
            out["history"] = db.q("SELECT at, status FROM history WHERE job_id=? ORDER BY id", (out["id"],))
            return self._json(out)
        if u.path == "/api/mails":
            rows = db.q("""SELECT m.msg_id, m.job_id, m.typ, m.sender, m.subject, m.received_at, m.summary_ru, m.termin,
                           m.handlung_ru, m.folder, j.company, j.title FROM mails m LEFT JOIN jobs j ON j.id = m.job_id
                           WHERE m.seen = 0 AND m.typ NOT IN ('kein_bezug', 'eigene') ORDER BY m.received_at DESC""")
            for r in rows:
                r["typ_ru"] = mail.TYP_RU.get(r["typ"], r["typ"])
            return self._json(rows)
        if u.path == "/api/absagen":
            # Отказы для аналитики: письма-отказы (даже если карточку потом убрали в архив) + карточки со статусом «Отказ» без письма
            rows = db.q("""SELECT m.job_id, m.sender, m.received_at AS absage_at, m.summary_ru, m.subject,
                           j.company, j.title, j.source, j.category, j.applied_at, j.score, j.status
                           FROM mails m LEFT JOIN jobs j ON j.id = m.job_id WHERE m.typ = 'absage'
                           UNION ALL
                           SELECT j.id, NULL, j.status_changed_at, NULL, NULL, j.company, j.title, j.source, j.category,
                           j.applied_at, j.score, j.status FROM jobs j WHERE j.status = 'absage' AND j.filter_reason IS NULL
                           AND j.id NOT IN (SELECT job_id FROM mails WHERE typ = 'absage' AND job_id IS NOT NULL)
                           ORDER BY absage_at DESC""")
            seen = set()
            out = []
            for r in rows:
                if r["job_id"] and r["job_id"] in seen:
                    continue
                seen.add(r["job_id"])
                if not r["company"]:
                    r["company"] = re.sub(r'\s*<.*', "", r["sender"] or "").strip('" ')
                out.append(r)
            applied = db.q("""SELECT source, category, COUNT(*) n FROM jobs WHERE filter_reason IS NULL AND applied_at IS NOT NULL
                              GROUP BY source, category""")
            return self._json({"rows": out, "applied": applied})
        if u.path == "/api/status":
            cfg = load_config()
            last = db.q("SELECT * FROM runs WHERE kind='collect' ORDER BY id DESC LIMIT 1")
            counts = {r["status"]: r["n"] for r in db.q(
                "SELECT status, COUNT(*) n FROM jobs WHERE filter_reason IS NULL GROUP BY status")}
            return self._json({
                "progress": progress.snapshot(), "last_run": last[0] if last else None, "counts": counts,
                "statuses": STATUSES, "has_key": llm.has_key(), "setup_done": bool(cfg.get("setup_done")),
                "model": llm.model(), "provider": llm.PROVIDERS[llm.provider()]["name"],
                "categories": {k: v["label"] for k, v in cfg["categories"].items()},
                "has_serp": bool(os.environ.get("SERPAPI_KEY")),
                "has_adzuna": bool(os.environ.get("ADZUNA_APP_KEY")),
                "has_jooble": bool(os.environ.get("JOOBLE_API_KEY")),
                "jooble_today": (db.q("SELECT n FROM api_usage WHERE month=? AND api='jooble_day'",
                                      (datetime.now().strftime("%Y-%m-%d"),)) or [{"n": 0}])[0]["n"],
                "jooble_limit": (cfg.get("jooble") or {}).get("daily_limit", 15),
                "jooble_total": db.q("SELECT COALESCE(SUM(n), 0) s FROM api_usage WHERE api='jooble_day'")[0]["s"],
                "adzuna_today": (db.q("SELECT n FROM api_usage WHERE month=? AND api='adzuna_day'",
                                      (datetime.now().strftime("%Y-%m-%d"),)) or [{"n": 0}])[0]["n"],
                "adzuna_limit": (cfg.get("adzuna") or {}).get("daily_limit", 25),
                "has_mail": bool(os.environ.get("MAIL_APP_PASSWORD")),
                "mail_address": os.environ.get("MAIL_ADDRESS", ""),
                "mail_last": (db.q("SELECT last_at FROM query_runs WHERE query_key='__mail_last__'") or [{"last_at": None}])[0]["last_at"],
                "mails_unseen": db.q("SELECT COUNT(*) n FROM mails WHERE seen=0")[0]["n"],
                "spent_today": round(spent_usd(datetime.now().strftime("%Y-%m-%d")), 3),
                "spent_month": round(spent_usd(datetime.now().strftime("%Y-%m")), 3),
                "daily_budget": cfg.get("openai_daily_budget_usd", 1.0),
                "serp_used": serp_used(db, cfg),
                "serp_limit": (cfg.get("google_jobs") or {}).get("monthly_limit", 230),
                "sources": {r["source"]: r["n"] for r in db.q(
                    "SELECT source, COUNT(*) n FROM jobs WHERE filter_reason IS NULL GROUP BY source")},
                "unscored": db.q("SELECT COUNT(*) n FROM jobs WHERE filter_reason IS NULL AND score IS NULL AND source!='initiativ'")[0]["n"],
            })
        if u.path == "/api/setup":
            return self._json(setup.state())
        if u.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        if u.path.startswith("/api/setup/"):
            return self._setup(u.path.rsplit("/", 1)[1], self._body())
        if u.path == "/api/collect":
            return self._json({"started": run_pipeline(google_sweep=bool(self._body().get("google_sweep")))})
        if u.path == "/api/jobs/manual":
            d = self._body()
            title, company = (d.get("title") or "").strip(), (d.get("company") or "").strip()
            desc = (d.get("description") or "").strip()
            if len(desc) < 100:
                return self._json({"ok": False, "error": "Вставьте текст вакансии целиком"})
            url = (d.get("url") or "").strip()
            if not url:
                mu = re.search(r"https?://\S+", desc)
                url = mu.group(0).rstrip(".,;)") if mu else ""
            if not title or not company or not (d.get("location") or "").strip():
                try:  # поля не заполнены — ИИ берёт их из текста (дёшево, одна короткая просьба)
                    meta = scoring.extract_meta(desc)
                except Exception:
                    meta = {}
                title = title or meta.get("titel") or "Без названия"
                company = company or meta.get("firma") or "Фирма не указана"
                d["location"] = (d.get("location") or "").strip() or meta.get("ort") or ""
                url = url or meta.get("url") or ""
            d["url"] = url
            sid = hashlib.sha1(f"{title}|{company}|{desc[:500]}".encode()).hexdigest()[:16]
            if db.q("SELECT id FROM jobs WHERE source='manuell' AND source_id=?", (sid,)):
                return self._json({"ok": False, "error": "Эта вакансия уже добавлена"})
            # та же вакансия уже пришла автопоиском? Не плодим дубль: переносим её в «Интересно» и открываем
            key = dedup_key(title, company)
            t_key, c_key = key.split("|", 1)
            if len(t_key) >= 20:
                for ex in db.q("SELECT id, dedup_key, status, score, description FROM jobs WHERE source NOT IN ('manuell','initiativ') "
                               "AND dedup_key LIKE ?", (t_key[:20] + "%",)):
                    et, ec = ex["dedup_key"].split("|", 1)
                    if (et.startswith(t_key[:len(et)]) or t_key.startswith(et[:len(t_key)])) and same_company(ec, c_key):
                        if ex["status"] in ("neu", "archiv"):
                            db.x("UPDATE jobs SET status='interessant', status_changed_at=? WHERE id=?", (now(), ex["id"]))
                            db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (ex["id"], now(), "interessant"))
                        return self._json({"ok": True, "id": ex["id"], "existing": True, "score": ex["score"]})
            jid = db.x("""INSERT INTO jobs(source, source_id, dedup_key, category, query, title, company, location,
                          remote, url, external_url, published, description, raw, via, status, status_changed_at, created_at,
                          pre_relevanz) VALUES('manuell',?,?,?,'manuell',?,?,?,?,?,?,?,?, '{}', ?, 'interessant', ?, ?, 10)""",
                       (sid, dedup_key(title, company), "planb" if d.get("scale") == "planb" else default_category(load_config()), title, company, d.get("location") or "",
                        1 if re.search(r"homeoffice|remote|hybrid", desc, re.I) else 0, d.get("url") or "",
                        d.get("url") or "", datetime.now().date().isoformat(), desc, d.get("via") or "вручную",
                        now(), now()))
            db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (jid, now(), "interessant"))
            try:  # оцениваем сразу, чтобы в карточке были подсказки для письма
                # шкалу выбирает пользователь: «it»/«planb» — одна оценка, «auto» — обе (IT, а если не зелёная — ещё план Б)
                job_row = db.q("SELECT * FROM jobs WHERE id=?", (jid,))[0]
                scorer = scoring.score_job_best if d.get("scale") == "auto" else score_job  # score_job сам уходит в план Б по категории
                score, relevanz, ai = scorer(job_row, load_config())
                db.x("UPDATE jobs SET score=?, relevanz=?, ai=? WHERE id=?",
                     (score, relevanz, json.dumps(ai, ensure_ascii=False), jid))
                if ai.get("zielrichtung") in load_config()["categories"]:
                    db.x("UPDATE jobs SET category=? WHERE id=?", (ai["zielrichtung"], jid))
            except Exception as e:
                db.x("UPDATE jobs SET ai_error=? WHERE id=?", (str(e)[:300], jid))
            return self._json({"ok": True, "id": jid})
        if u.path == "/api/mail/check":
            return self._json({"started": run_mail_check()})
        if u.path == "/api/mails/seen":
            data = self._body()
            if data.get("all"):
                db.x("UPDATE mails SET seen=1")
            else:
                db.x("UPDATE mails SET seen=1 WHERE msg_id=?", (data.get("msg_id"),))
            return self._json({"ok": True})
        if u.path == "/api/settings":
            data = self._body()
            if data.get("ui_lang") in ("ru", "de"):
                cfg_path = ROOT / "config.json"
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                if cfg.get("ui_lang") != data["ui_lang"]:
                    cfg["ui_lang"] = data["ui_lang"]
                    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                return self._json({"ok": True})
            if "adzuna_id" in data:
                app_id, app_key = (data.get("adzuna_id") or "").strip(), (data.get("adzuna_key") or "").strip()
                if not app_id or not app_key:
                    return self._json({"ok": False, "error": "Нужны оба значения: app_id и app_key"})
                try:  # сразу проверяем ключ и наличие вакансий в Германии
                    _, found = source_adzuna.search("Projektmanager", load_config()["location"], load_config()["radius_km"],
                                                    app_id=app_id, app_key=app_key)
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)[:250]})
                db.x("INSERT INTO api_usage(month, api, n) VALUES(?, 'adzuna_day', 1) "
                     "ON CONFLICT(month, api) DO UPDATE SET n = n + 1", (datetime.now().strftime("%Y-%m-%d"),))
                save_env("ADZUNA_APP_ID", app_id)
                save_env("ADZUNA_APP_KEY", app_key)
                return self._json({"ok": True, "found": found, "started": run_pipeline()})
            if "jooble_key" in data:
                key = re.sub(r"\s", "", data.get("jooble_key") or "")
                if not key:
                    return self._json({"ok": False, "error": "Вставьте ключ Jooble"})
                try:  # сразу проверяем ключ и наличие вакансий вокруг города пользователя
                    _, found = source_jooble.search("Digitalisierung", load_config()["location"], load_config()["radius_km"], key=key)
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)[:250]})
                db.x("INSERT INTO api_usage(month, api, n) VALUES(?, 'jooble_day', 1) "
                     "ON CONFLICT(month, api) DO UPDATE SET n = n + 1", (datetime.now().strftime("%Y-%m-%d"),))
                save_env("JOOBLE_API_KEY", key)
                return self._json({"ok": True, "found": found, "started": run_pipeline()})
            if "mail_password" in data:
                addr = (data.get("mail_address") or "").strip()
                pwd = re.sub(r"\s", "", data.get("mail_password") or "")
                if "@" not in addr or len(pwd) != 16:
                    return self._json({"ok": False, "error": "Нужен адрес Gmail и пароль приложения из 16 букв (пробелы не важны)"})
                try:
                    mail.test_login(addr, pwd)
                except Exception as e:
                    return self._json({"ok": False, "error": f"Gmail не принял вход: {str(e)[:150]}. Проверьте адрес и пароль приложения"})
                save_env("MAIL_ADDRESS", addr)
                save_env("MAIL_APP_PASSWORD", pwd)
                return self._json({"ok": True, "started": run_mail_check()})
            if "serpapi_key" in data:
                key = re.sub(r"[\s\"'`]", "", data["serpapi_key"] or "")
                if key.lower().startswith("api_key="):
                    key = key[8:]
                if not re.fullmatch(r"[A-Za-z0-9_-]{20,120}", key):
                    return self._json({"ok": False, "error": "Не похоже на ключ SerpAPI. Скопируйте «Your Private API Key» целиком"})
                save_env("SERPAPI_KEY", key)
                return self._json({"ok": True, "started": run_pipeline()})
            key = (data.get("openai_key") or "").strip()
            if not key.startswith("sk-") or len(key) < 20 or "\n" in key:
                return self._json({"ok": False, "error": "Ключ должен начинаться с sk- — проверьте, что скопировали целиком"})
            save_env("OPENAI_API_KEY", key)
            db.x("UPDATE jobs SET ai_error=NULL WHERE score IS NULL")
            return self._json({"ok": True, "started": run_pipeline(score_only=True)})
        if u.path == "/api/score":
            return self._json({"started": run_pipeline(score_only=True)})
        m = re.fullmatch(r"/api/jobs/(\d+)/anschreiben", u.path)
        if m:
            return self._anschreiben(int(m.group(1)), self._body())
        m = re.fullmatch(r"/api/jobs/(\d+)/contact", u.path)
        if m:
            # вставленный блок «Informationen zur Bewerbung» (или весь текст вакансии) → e-mail, обращение, номер
            jid, text = int(m.group(1)), self._body().get("text") or ""
            job = db.q("SELECT * FROM jobs WHERE id=?", (jid,))[0]
            c = kontakt.parse(text, job)
            if not c["email"]:
                return self._json({"ok": False, "error": "В тексте не найден e-mail. Скопируйте блок «Informationen zur Bewerbung» целиком"})
            db.x("UPDATE jobs SET contact_email=?, contact_anrede=COALESCE(NULLIF(?, ''), contact_anrede), ref=? WHERE id=?",
                 (c["email"], c["anrede"], c["ref"], jid))
            if len(text) > max(700, len(job["description"] or "")):  # вставили полный текст — обновляем и переоцениваем
                db.x("UPDATE jobs SET description=? WHERE id=?", (text, jid))
                try:
                    score, relevanz, ai = score_job(db.q("SELECT * FROM jobs WHERE id=?", (jid,))[0], load_config())
                    db.x("UPDATE jobs SET score=?, relevanz=?, ai=? WHERE id=?", (score, relevanz, json.dumps(ai, ensure_ascii=False), jid))
                except Exception:
                    pass
            if c["anrede"] and job["anschreiben"]:  # письмо уже есть — меняем обращение и пересобираем PDF
                letter = json.loads(job["anschreiben"])
                letter["anrede"] = c["anrede"]
                folder = bewerbung.build_documents(db.q("SELECT * FROM jobs WHERE id=?", (jid,))[0], letter)
                db.x("UPDATE jobs SET anschreiben=?, bewerbung_dir=? WHERE id=?", (json.dumps(letter, ensure_ascii=False), str(folder), jid))
            return self._json({"ok": True, **c})
        m = re.fullmatch(r"/api/jobs/(\d+)/send-email", u.path)
        if m:
            jid, d = int(m.group(1)), self._body()
            job = db.q("SELECT * FROM jobs WHERE id=?", (jid,))[0]
            if not job["bewerbung_dir"] or not Path(job["bewerbung_dir"]).exists():
                return self._json({"ok": False, "error": "Сначала подготовьте Anschreiben"})
            try:
                files = kontakt.send(d.get("to", "").strip(), d.get("subject", ""), d.get("body", ""), job["bewerbung_dir"])
            except Exception as e:
                return self._json({"ok": False, "error": f"Не отправлено: {str(e)[:250]}"})
            db.x("UPDATE jobs SET status='beworben', applied_at=COALESCE(applied_at, ?), status_changed_at=?, contact_email=? WHERE id=?",
                 (now(), now(), d.get("to"), jid))
            db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (jid, now(), "beworben"))
            note = f"📤 {datetime.now():%d.%m. %H:%M} отклик отправлен на {d.get('to')} ({', '.join(files)})"
            db.x("UPDATE jobs SET notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?", (note, jid))
            return self._json({"ok": True, "files": files})
        m = re.fullmatch(r"/api/jobs/(\d+)/remind", u.path)
        if m:
            # напоминание уходит только по нажатию кнопки; manual — вы написали сами, система лишь отмечает это
            jid, d = int(m.group(1)), self._body()
            job = db.q("SELECT reminded_at, notes, bewerbung_dir FROM jobs WHERE id=?", (jid,))
            if not job:
                return self._json({"ok": False, "error": "Вакансия не найдена"})
            again = ""
            if job[0]["reminded_at"]:
                # одно повторное напоминание разрешено, если после первого прошло 14+ дней
                days = (datetime.now() - datetime.fromisoformat(job[0]["reminded_at"][:19])).days
                if "🔔🔔" in (job[0]["notes"] or "") or days < 14:
                    return self._json({"ok": False, "error": "Напоминание уже отправлено"})
                again = "🔔"
            if d.get("manual"):
                note = f"🔔{again} {datetime.now():%d.%m. %H:%M} напомнил о себе сам" + (" (повторно)" if again else "")
            else:
                to = d.get("to", "").strip()
                files = kontakt.reminder_attachments(job[0]["bewerbung_dir"]) if d.get("attach") else []
                try:
                    kontakt.send_reminder(to, d.get("subject", ""), d.get("body", ""), files)
                except Exception as e:
                    return self._json({"ok": False, "error": f"Не отправлено: {str(e)[:250]}"})
                db.x("UPDATE jobs SET contact_email=? WHERE id=?", (to, jid))
                note = (f"🔔{again} {datetime.now():%d.%m. %H:%M} {'повторное ' if again else ''}напоминание отправлено на {to}"
                        + (f" (вложения: {', '.join(f.name for f in files)})" if files else ""))
            db.x("UPDATE jobs SET reminded_at=?, notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?", (now(), note, jid))
            return self._json({"ok": True})
        m = re.fullmatch(r"/api/jobs/(\d+)/refresh-docs", u.path)
        if m:
            # повторный отклик / напоминание через платформу: письмо то же (без ИИ), но с сегодняшней датой,
            # текущее утверждённое резюме и дипломы. Отправленные раньше PDF сохраняются в .technisch/gesendet_<дата>
            jid = int(m.group(1))
            job = db.q("SELECT * FROM jobs WHERE id=?", (jid,))[0]
            if not job.get("anschreiben"):
                return self._json({"ok": False, "error": "Письма для этой вакансии ещё нет — подготовьте его в разделе «Отклик»"})
            letter = json.loads(job["anschreiben"])
            d = job.get("bewerbung_dir")
            if d and Path(d).exists():
                old = list(Path(d).glob("*.pdf"))
                if old:
                    keep = Path(d) / ".technisch" / f"gesendet_{(job.get('applied_at') or now())[:10]}"
                    if not keep.exists():
                        keep.mkdir(parents=True)
                        for f in old:
                            shutil.copy(f, keep / f.name)
            folder = bewerbung.build_documents(job, letter)
            db.x("UPDATE jobs SET bewerbung_dir=?, notes=TRIM(COALESCE(notes,'') || char(10) || ?) WHERE id=?",
                 (str(folder), f"📂 {datetime.now():%d.%m.} документы подготовлены заново (новое резюме, дипломы, письмо с сегодняшней датой)", jid))
            open_folder(folder)
            return self._json({"ok": True, "files": [f.name for f in bewerbung.ordered_pdfs(folder)]})
        m = re.fullmatch(r"/api/jobs/(\d+)/open-folder", u.path)
        if m:
            row = db.q("SELECT bewerbung_dir FROM jobs WHERE id=?", (int(m.group(1)),))
            if row and row[0]["bewerbung_dir"] and Path(row[0]["bewerbung_dir"]).exists():
                d = Path(row[0]["bewerbung_dir"])
                if open_folder(d):
                    return self._json({"ok": True})
                rel = d.relative_to(ROOT) if d.is_relative_to(ROOT) else d
                return self._json({"ok": False, "error": f"Откройте на компьютере папку программы → {rel}. "
                                                         f"PDF можно скачать и прямо здесь, в карточке."})
            return self._json({"ok": False, "error": "Папка ещё не создана"})
        if u.path == "/api/localize-summaries":
            # короткие пересказы в списке — пачкой (до 40 за раз), с кэшем в ai_de
            ids = [int(i) for i in (self._body().get("ids") or [])][:40]
            out, todo = {}, {}
            for r in db.q(f"SELECT id, ai, ai_de FROM jobs WHERE id IN ({','.join('?' * len(ids))})", ids) if ids else []:
                cache = json.loads(r["ai_de"] or "{}")
                s = (json.loads(r["ai"] or "{}") or {}).get("zusammenfassung_ru") or ""
                if cache.get("ai", {}).get("zusammenfassung_ru"):
                    out[r["id"]] = cache["ai"]["zusammenfassung_ru"]
                elif _CYR.search(s):
                    todo[str(r["id"])] = s
            if todo:
                if over_budget(load_config()):
                    return self._json({"ok": False, "error": "Tageslimit erreicht", "summaries": out})
                try:
                    res = scoring.localize(todo)
                except Exception as e:
                    return self._json({"ok": False, "error": str(e)[:200], "summaries": out})
                for k, v in res.items():
                    if k in todo and isinstance(v, str):
                        jid = int(k)
                        cache = json.loads((db.q("SELECT ai_de FROM jobs WHERE id=?", (jid,))[0]["ai_de"]) or "{}")
                        cache.setdefault("ai", {})["zusammenfassung_ru"] = v
                        db.x("UPDATE jobs SET ai_de=? WHERE id=?", (json.dumps(cache, ensure_ascii=False), jid))
                        out[jid] = v
            return self._json({"ok": True, "summaries": out})
        m = re.fullmatch(r"/api/jobs/(\d+)/localize", u.path)
        if m:
            return self._localize(int(m.group(1)))
        m = re.fullmatch(r"/api/jobs/(\d+)/translate", u.path)
        if m:
            jid = int(m.group(1))
            row = db.q("SELECT description, translation_ru FROM jobs WHERE id=?", (jid,))
            if not row or not row[0]["description"]:
                return self._json({"ok": False, "error": "Нет описания для перевода"})
            if row[0]["translation_ru"]:
                return self._json({"ok": True, "text": row[0]["translation_ru"]})
            try:
                text = translate(row[0]["description"])
            except Exception as e:
                return self._json({"ok": False, "error": str(e)[:300]})
            db.x("UPDATE jobs SET translation_ru=? WHERE id=?", (text, jid))
            return self._json({"ok": True, "text": text})
        m = re.fullmatch(r"/api/jobs/(\d+)", u.path)
        if m:
            jid, data = int(m.group(1)), self._body()
            if "status" in data and data["status"] in STATUSES:
                db.x("UPDATE jobs SET status=?, status_changed_at=?, archiv_grund=? WHERE id=?",
                     (data["status"], now(), data.get("archiv_grund") if data["status"] == "archiv" else None, jid))
                db.x("INSERT INTO history(job_id, at, status) VALUES(?,?,?)", (jid, now(), data["status"]))
                if data["status"] == "beworben":
                    db.x("UPDATE jobs SET applied_at=COALESCE(applied_at, ?) WHERE id=?", (now(), jid))
            src = db.q("SELECT source FROM jobs WHERE id=?", (jid,))
            if (data.get("description") or "").strip() and src and src[0]["source"] != "initiativ":
                # полный текст вакансии вставлен вручную (письма-подписки дают только краткое описание) → переоценка
                db.x("UPDATE jobs SET description=? WHERE id=?", (data["description"].strip(), jid))
                try:
                    score, relevanz, ai = score_job(db.q("SELECT * FROM jobs WHERE id=?", (jid,))[0], load_config())
                    db.x("UPDATE jobs SET score=?, relevanz=?, ai=?, ai_error=NULL WHERE id=?",
                         (score, relevanz, json.dumps(ai, ensure_ascii=False), jid))
                except Exception as e:
                    db.x("UPDATE jobs SET ai_error=? WHERE id=?", (str(e)[:300], jid))
            if data.get("restore"):
                db.x("UPDATE jobs SET filter_reason=NULL, status='neu', status_changed_at=? WHERE id=?", (now(), jid))
            if "notes" in data:
                db.x("UPDATE jobs SET notes=? WHERE id=?", (data["notes"], jid))
            if data.get("edit_meta"):  # правка названия, фирмы, города, ссылки, источника в карточке
                f = {k: (data.get(k) or "").strip() for k in ("title", "company", "location", "url", "via")}
                cur = db.q("SELECT title, company FROM jobs WHERE id=?", (jid,))[0]
                title, company = f["title"] or cur["title"], f["company"] or cur["company"]
                db.x("UPDATE jobs SET title=?, company=?, location=?, url=?, external_url=?, via=?, dedup_key=? WHERE id=?",
                     (title, company, f["location"], f["url"], f["url"], f["via"] or "вручную", dedup_key(title, company), jid))
            return self._json({"ok": True})
        self._json({"error": "not found"}, 404)


def main():
    port = int(os.environ.get("PORT", 8765))
    srv = ThreadingHTTPServer((os.environ.get("HOST", "127.0.0.1"), port), Handler)  # в Docker HOST=0.0.0.0
    if not os.environ.get("NO_SCHEDULER"):  # NO_SCHEDULER=1 — только интерфейс, без сбора и трат на ИИ (для проверки)
        threading.Thread(target=scheduler, daemon=True).start()
    url = f"http://localhost:{port}"
    print(f"Job Search работает: {url}  (остановить: Ctrl+C)")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
