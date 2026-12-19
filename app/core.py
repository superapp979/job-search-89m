"""Общие вещи: пути, настройки, база данных."""
import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "jobs.db"
_db_lock = threading.Lock()

STATUSES = ["neu", "interessant", "unterlagen", "beworben", "antwort", "interview", "angebot", "absage", "archiv"]


def load_env():
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def save_env(name, value):
    """Записывает ключ в .env (только у пользователя на компьютере) и сразу применяет его."""
    env_file = ROOT / ".env"
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
    lines = [ln for ln in lines if not ln.startswith(f"{name}=")] + [f"{name}={value}"]
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[name] = value


def load_config():
    """Личные настройки — config.json (не в репозитории). При первом запуске создаётся из config.example.json."""
    cfg = ROOT / "config.json"
    if not cfg.exists():
        cfg.write_text((ROOT / "config.example.json").read_text(encoding="utf-8"), encoding="utf-8")
    data = json.loads(cfg.read_text(encoding="utf-8"))
    example = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    for key, val in example.items():  # новые разделы после обновления программы
        data.setdefault(key, val)
    for m, price in (example.get("openai_prices") or {}).items():  # цены новых моделей — и в старом config.json
        data["openai_prices"].setdefault(m, price)
    cats = categories_from_profile(data)
    if cats:
        data["categories"] = cats
    return data


# ---------- Профиль пользователя (profile/profil.json, profile/profil_planb.json) ----------
# Создаётся мастером первого запуска, правится в «Настройках». Пример — profile_example/.
LEVELS = {"keine": 0, "": 0, "A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "muttersprache": 7}


def load_profil(kind="main"):
    """Профиль как dict или None. kind: "main" — основной поиск, "planb" — план Б (только если включён)."""
    f = ROOT / "profile" / ("profil_planb.json" if kind == "planb" else "profil.json")
    if not f.exists():
        return None
    data = json.loads(f.read_text(encoding="utf-8"))
    if kind == "planb" and not data.get("enabled", True):
        return None
    return data


def lang_level(profil, lang):
    """Уровень языка из профиля числом: 0 — нет, 4 — B2, 5 — C1 … (lang: "deutsch" | "englisch")."""
    raw = str(((profil or {}).get("sprachen") or {}).get(lang) or "").strip()
    return LEVELS.get(raw.upper() if len(raw) == 2 else raw.lower(), 0)


def categories_from_profile(cfg):
    """Направления поиска из профиля → cfg["categories"] (id → label, queries, remote); план Б — категория "planb"."""
    main = load_profil("main")
    if not main or not main.get("richtungen"):
        return None
    cats = {r["id"]: {"label": r.get("name") or r["id"], "queries": r.get("queries") or [], "remote": r.get("remote", True)}
            for r in main["richtungen"] if r.get("id")}
    planb = load_profil("planb")
    if planb:
        old = (cfg.get("categories") or {}).get("planb") or {}
        cats["planb"] = {"label": planb.get("name") or "План Б", "remote": planb.get("remote", True),
                         "queries": [q for r in planb.get("richtungen") or [] for q in r.get("queries") or []],
                         "min_salary": planb.get("min_salary", old.get("min_salary", cfg.get("min_salary", 0))),
                         "min_score": planb.get("min_score", old.get("min_score", cfg.get("min_score", 40)))}
    return cats


def default_category(cfg):
    """Категория для вакансий без направления (подписки, госпорталы): первое направление; оценка потом уточнит."""
    return next((k for k in cfg["categories"] if k != "planb"), "main")


def load_profile():
    cv = (ROOT / "profile" / "lebenslauf.txt").read_text(encoding="utf-8")
    wishes = (ROOT / "profile" / "wuensche.md").read_text(encoding="utf-8")
    course = ROOT / "profile" / "weiterbildung.md"
    if course.exists():
        cv += "\n\n" + course.read_text(encoding="utf-8")
    return cv, wishes


def now():
    return datetime.now().isoformat(timespec="seconds")


def connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    dedup_key TEXT NOT NULL,
    category TEXT,
    query TEXT,
    title TEXT,
    company TEXT,
    location TEXT,
    distance_km INTEGER,
    remote INTEGER DEFAULT 0,
    zeitarbeit INTEGER DEFAULT 0,
    url TEXT,
    external_url TEXT,
    published TEXT,
    description TEXT,
    raw TEXT,
    filter_reason TEXT,          -- почему отсеяна автоматически (NULL = прошла фильтр)
    score INTEGER,
    ai TEXT,                     -- JSON с оценкой ИИ
    ai_error TEXT,
    status TEXT DEFAULT 'neu',
    notes TEXT DEFAULT '',
    applied_at TEXT,
    status_changed_at TEXT,
    created_at TEXT,
    UNIQUE(source, source_id)
);
CREATE INDEX IF NOT EXISTS idx_jobs_dedup ON jobs(dedup_key);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT, started_at TEXT, finished_at TEXT, summary TEXT
);
CREATE TABLE IF NOT EXISTS api_usage (
    month TEXT, api TEXT, n INTEGER DEFAULT 0, PRIMARY KEY (month, api)
);
CREATE TABLE IF NOT EXISTS mails (
    msg_id TEXT PRIMARY KEY, job_id INTEGER, typ TEXT, sender TEXT, subject TEXT, received_at TEXT,
    summary_ru TEXT, termin TEXT, handlung_ru TEXT, folder TEXT, seen INTEGER DEFAULT 1, checked_at TEXT
);
CREATE TABLE IF NOT EXISTS query_runs (
    query_key TEXT PRIMARY KEY, last_at TEXT
);
CREATE TABLE IF NOT EXISTS firmen_seiten (   -- карьерные страницы фирм на Personio, найденные программой (source_personio.discover)
    sub TEXT PRIMARY KEY, name TEXT, ok INTEGER, checked_at TEXT
);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER, at TEXT, status TEXT
);
"""


class DB:
    """Одно соединение на процесс, доступ через блокировку (сервер многопоточный)."""

    def __init__(self):
        self.con = connect()
        self.con.executescript(SCHEMA)
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(jobs)")}
        for col, typ in [("relevanz", "INTEGER"), ("translation_ru", "TEXT"), ("via", "TEXT"), ("pre_relevanz", "INTEGER"), ("anschreiben", "TEXT"), ("bewerbung_dir", "TEXT"), ("contact_email", "TEXT"), ("contact_anrede", "TEXT"), ("ref", "TEXT"), ("ai_de", "TEXT"), ("reminded_at", "TEXT"), ("enrich_tried", "TEXT"), ("archiv_grund", "TEXT")]:
            if col not in cols:
                self.con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {typ}")
        self.con.commit()

    def q(self, sql, params=()):
        with _db_lock:
            return [dict(r) for r in self.con.execute(sql, params).fetchall()]

    def x(self, sql, params=()):
        with _db_lock:
            cur = self.con.execute(sql, params)
            self.con.commit()
            return cur.lastrowid
