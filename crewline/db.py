import json
import sqlite3
import threading
from datetime import datetime, timezone

from .config import DB_PATH

_lock = threading.RLock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(
  id INTEGER PRIMARY KEY AUTOINCREMENT, client TEXT, brief TEXT, lead_type TEXT, lead_area TEXT, services TEXT,
  status TEXT, plan TEXT, briefs TEXT, tokens_used INTEGER DEFAULT 0, token_cap INTEGER,
  cost_used REAL DEFAULT 0, cost_cap REAL, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, idx INTEGER, agent TEXT, title TEXT,
  instruction TEXT, status TEXT, output TEXT, review TEXT, checks TEXT, files TEXT, meta TEXT,
  feedback TEXT, attempts INTEGER DEFAULT 0, rejections INTEGER DEFAULT 0, started_at TEXT, finished_at TEXT);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, ts TEXT, sender TEXT, receiver TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS actions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, project_id INTEGER, task_id INTEGER, agent TEXT,
  action TEXT, detail TEXT, tokens INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS emails(
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, task_id INTEGER, lead TEXT, to_addr TEXT,
  subject TEXT, body TEXT, phone TEXT, website TEXT, call_script TEXT, status TEXT, error TEXT,
  created_at TEXT, sent_at TEXT, follow_up_of INTEGER);
CREATE TABLE IF NOT EXISTS replies(
  id INTEGER PRIMARY KEY AUTOINCREMENT, msg_id TEXT UNIQUE, from_addr TEXT, subject TEXT, body TEXT, received_at TEXT);
CREATE TABLE IF NOT EXISTS leads(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, address TEXT, website TEXT, email TEXT, phone TEXT,
  source_url TEXT, lead_type TEXT, lead_area TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, jti TEXT UNIQUE, created_at REAL, last_seen REAL, expires_at REAL,
  ip TEXT, ua TEXT, revoked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS login_attempts(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, ip TEXT, kind TEXT, ok INTEGER);
CREATE INDEX IF NOT EXISTS idx_attempts ON login_attempts(ok, ts);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init():
    global _conn
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _conn = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA journal_mode=WAL")
    _conn.executescript(SCHEMA)
    _migrate()


def _add_col(table, col, decl):
    cols = [r[1] for r in _conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if col not in cols:
        try:
            _conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        except sqlite3.OperationalError:
            pass


def _migrate():
    """Add columns that newer versions need to an existing database."""
    for col, decl in (("phone", "TEXT"), ("website", "TEXT"), ("call_script", "TEXT"), ("follow_up_of", "INTEGER")):
        _add_col("emails", col, decl)
    _add_col("projects", "services", "TEXT")
    _add_col("leads", "source_url", "TEXT")


def run(sql, args=()):
    with _lock:
        return _conn.execute(sql, args).lastrowid


def rows(sql, args=()):
    with _lock:
        return [dict(r) for r in _conn.execute(sql, args).fetchall()]


def row(sql, args=()):
    r = rows(sql, args)
    return r[0] if r else None


def jload(s, default=None):
    try:
        return json.loads(s) if s else default
    except (TypeError, ValueError):
        return default


def get_setting(key, default=None):
    r = row("SELECT value FROM settings WHERE key=?", (key,))
    return jload(r["value"], default) if r else default


def set_setting(key, value):
    run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)))
