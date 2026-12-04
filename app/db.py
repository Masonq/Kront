import json
import sqlite3
import threading
import time
from contextlib import contextmanager

from .config import DB_PATH, DEFAULT_SETTINGS

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created REAL, updated REAL,
  format TEXT, style TEXT, lang TEXT, idea TEXT,
  video_model TEXT, image_model TEXT,
  status TEXT,            -- queued | running | review | done | failed | stopped
  stage TEXT,             -- script | characters | frames | animate | voice | render | publish | done
  review TEXT,            -- script | frames | ''
  progress REAL DEFAULT 0,
  error TEXT DEFAULT '',
  script TEXT DEFAULT '{}',
  title TEXT DEFAULT '',
  secret TEXT,
  final TEXT DEFAULT '',
  cover TEXT DEFAULT '',
  duration REAL DEFAULT 0,
  credits REAL DEFAULT 0,
  usd REAL DEFAULT 0,
  autopilot INTEGER DEFAULT 0,
  review_script INTEGER DEFAULT 1,
  review_frames INTEGER DEFAULT 0,
  publish_auto INTEGER DEFAULT 0,
  opts TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS assets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id INTEGER, kind TEXT, key TEXT,
  status TEXT DEFAULT 'pending',  -- pending | working | done | failed
  task_id TEXT DEFAULT '', prompt TEXT DEFAULT '', path TEXT DEFAULT '',
  credits REAL DEFAULT 0, error TEXT DEFAULT '', attempts INTEGER DEFAULT 0,
  meta TEXT DEFAULT '{}', updated REAL,
  UNIQUE(project_id, kind, key)
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, ts REAL, level TEXT, text TEXT
);
CREATE TABLE IF NOT EXISTS publications (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, platform TEXT,
  status TEXT, url TEXT DEFAULT '', error TEXT DEFAULT '', ts REAL,
  UNIQUE(project_id, platform)
);
CREATE TABLE IF NOT EXISTS spend (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, project_id INTEGER, provider TEXT, what TEXT,
  credits REAL DEFAULT 0, usd REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, created REAL);
CREATE TABLE IF NOT EXISTS cast_members (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, name TEXT, look TEXT, voice TEXT DEFAULT '',
  voice_id TEXT DEFAULT '', style TEXT, image TEXT DEFAULT '', uses INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS schedule (
  id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, at REAL, platforms TEXT DEFAULT '',
  status TEXT DEFAULT 'planned', error TEXT DEFAULT '', created REAL
);
CREATE TABLE IF NOT EXISTS video_stats (
  project_id INTEGER, platform TEXT, views INTEGER DEFAULT 0, likes INTEGER DEFAULT 0, comments INTEGER DEFAULT 0,
  shares INTEGER DEFAULT 0, updated REAL, UNIQUE(project_id, platform)
);
CREATE TABLE IF NOT EXISTS humor (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, kind TEXT, text TEXT, vote INTEGER, project_id INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS locations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, name TEXT, description TEXT, style TEXT, image TEXT, uses INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS series (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, name TEXT, premise TEXT, style TEXT, lang TEXT DEFAULT 'ru',
  cast_ids TEXT DEFAULT '', location_id INTEGER DEFAULT 0, active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS refs (id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, path TEXT, analysis TEXT);
CREATE TABLE IF NOT EXISTS music (
  id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, name TEXT, path TEXT, duration REAL DEFAULT 0
);
"""


def _connect():
    c = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


_conn = _connect()
_conn.executescript(SCHEMA)
_conn.commit()
for _sql in ("ALTER TABLE publications ADD COLUMN ext_id TEXT DEFAULT ''",):
    try:
        _conn.execute(_sql)
        _conn.commit()
    except sqlite3.OperationalError:
        pass


@contextmanager
def tx():
    with _lock:
        try:
            yield _conn
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise


def q(sql, args=()):
    with _lock:
        return [dict(r) for r in _conn.execute(sql, args).fetchall()]


def q1(sql, args=()):
    r = q(sql, args)
    return r[0] if r else None


def ex(sql, args=()):
    with tx() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


# ---------- settings ----------
def get_setting(key):
    r = q1("SELECT value FROM settings WHERE key=?", (key,))
    if r is None:
        return DEFAULT_SETTINGS.get(key, "")
    return r["value"]


def all_settings():
    s = dict(DEFAULT_SETTINGS)
    for r in q("SELECT key,value FROM settings"):
        s[r["key"]] = r["value"]
    return s


def set_setting(key, value):
    ex("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


# ---------- projects ----------
def project(pid):
    p = q1("SELECT * FROM projects WHERE id=?", (pid,))
    if p:
        p["script"] = json.loads(p["script"] or "{}")
        p["opts"] = json.loads(p["opts"] or "{}")
    return p


def update_project(pid, **kw):
    if not kw:
        return
    for k in ("script", "opts"):
        if k in kw and not isinstance(kw[k], str):
            kw[k] = json.dumps(kw[k], ensure_ascii=False)
    kw["updated"] = time.time()
    cols = ",".join(f"{k}=?" for k in kw)
    ex(f"UPDATE projects SET {cols} WHERE id=?", (*kw.values(), pid))


def log(pid, text, level="info"):
    ex("INSERT INTO events(project_id,ts,level,text) VALUES(?,?,?,?)", (pid, time.time(), level, text))


# ---------- assets ----------
def asset(pid, kind, key):
    a = q1("SELECT * FROM assets WHERE project_id=? AND kind=? AND key=?", (pid, kind, key))
    if a:
        a["meta"] = json.loads(a["meta"] or "{}")
    return a


def ensure_asset(pid, kind, key, prompt=""):
    a = asset(pid, kind, key)
    if a:
        return a
    ex("INSERT OR IGNORE INTO assets(project_id,kind,key,prompt,updated) VALUES(?,?,?,?,?)", (pid, kind, key, prompt, time.time()))
    return asset(pid, kind, key)


def update_asset(aid, **kw):
    if "meta" in kw and not isinstance(kw["meta"], str):
        kw["meta"] = json.dumps(kw["meta"], ensure_ascii=False)
    kw["updated"] = time.time()
    cols = ",".join(f"{k}=?" for k in kw)
    ex(f"UPDATE assets SET {cols} WHERE id=?", (*kw.values(), aid))


def assets(pid, kind=None):
    if kind:
        rows = q("SELECT * FROM assets WHERE project_id=? AND kind=? ORDER BY id", (pid, kind))
    else:
        rows = q("SELECT * FROM assets WHERE project_id=? ORDER BY id", (pid,))
    for a in rows:
        a["meta"] = json.loads(a["meta"] or "{}")
    return rows


def add_spend(pid, provider, what, credits=0.0, usd=0.0):
    ex("INSERT INTO spend(ts,project_id,provider,what,credits,usd) VALUES(?,?,?,?,?,?)",
       (time.time(), pid, provider, what, credits, usd))
    if pid:
        ex("UPDATE projects SET credits=credits+?, usd=usd+? WHERE id=?", (credits, usd, pid))
