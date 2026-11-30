"""Base propre à l'agent : journal des questions, avis, apprentissage, état des URL, sessions.

Séparée de la base de l'AFI (lecture seule) : l'agent n'écrit jamais dans le référentiel.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time

from app.config import data_path, settings

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, session_id TEXT, question TEXT,
  lang TEXT, script TEXT, intent TEXT, concepts TEXT, unknown_tokens TEXT, confidence REAL,
  answer TEXT, source TEXT, action TEXT, latency_ms INTEGER, understood INTEGER,
  avis INTEGER, avis_commentaire TEXT, learned INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS learning_journal (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, kind TEXT, concept TEXT, label TEXT, lang TEXT,
  payload TEXT, evidence TEXT, status TEXT, reason TEXT, checks TEXT, graph_version INTEGER,
  rolled_back_at REAL
);
CREATE TABLE IF NOT EXISTS url_status (
  name TEXT PRIMARY KEY, url TEXT, organisme TEXT, last_attempt REAL, last_success REAL,
  status TEXT, error TEXT, chars INTEGER, injection_flags INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS source_snippets (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, url TEXT, title TEXT, content TEXT, fetched_at REAL
);
CREATE TABLE IF NOT EXISTS translations (
  h TEXT, lang TEXT, text TEXT, PRIMARY KEY (h, lang)
);
CREATE TABLE IF NOT EXISTS sessions (
  session_id TEXT PRIMARY KEY, data TEXT, updated REAL
);
CREATE TABLE IF NOT EXISTS learned_knowledge (
  id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, reponse TEXT, source_url TEXT, lang TEXT,
  actif INTEGER DEFAULT 1, journal_id INTEGER, created REAL
);
CREATE TABLE IF NOT EXISTS learning_candidates (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, word TEXT, concept TEXT, lang TEXT,
  session_id TEXT, log_id INTEGER, origin TEXT, processed INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS lot_vitrines (
  lot_id INTEGER PRIMARY KEY, zone_id INTEGER, titre TEXT, type TEXT, description TEXT, modele TEXT, updated REAL
);
CREATE TABLE IF NOT EXISTS lot_medias (
  id INTEGER PRIMARY KEY AUTOINCREMENT, lot_id INTEGER, espace TEXT, legende TEXT, fichier TEXT, ordre INTEGER, created REAL
);
CREATE TABLE IF NOT EXISTS metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, label TEXT, data TEXT
);
"""


def db() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            path = data_path(settings().get_path("database.agent_store", "data/agent.db"))
            _conn = sqlite3.connect(path, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(SCHEMA)
        return _conn


def execute(sql: str, args: tuple = ()) -> sqlite3.Cursor:
    with _lock:
        cur = db().execute(sql, args)
        db().commit()
        return cur


def query(sql: str, args: tuple = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in db().execute(sql, args)]


# --- Journal -----------------------------------------------------------------
def log_turn(**kw) -> int:
    kw.setdefault("ts", time.time())
    for k in ("concepts", "unknown_tokens"):
        if k in kw and not isinstance(kw[k], str):
            kw[k] = json.dumps(kw[k], ensure_ascii=False)
    cols = ",".join(kw)
    cur = execute(f"INSERT INTO logs ({cols}) VALUES ({','.join('?' * len(kw))})", tuple(kw.values()))
    return cur.lastrowid


def set_feedback(log_id: int, avis: int, commentaire: str | None) -> bool:
    cur = execute("UPDATE logs SET avis=?, avis_commentaire=? WHERE id=?", (avis, commentaire, log_id))
    return cur.rowcount > 0


# --- Sessions (mémoire courte de conversation) -------------------------------
def session_get(sid: str) -> dict:
    rows = query("SELECT data FROM sessions WHERE session_id=?", (sid,))
    return json.loads(rows[0]["data"]) if rows else {}


def session_set(sid: str, data: dict) -> None:
    execute("INSERT OR REPLACE INTO sessions VALUES (?,?,?)", (sid, json.dumps(data, ensure_ascii=False), time.time()))


# --- Cache de traductions (cohérence entre appels : BNF13) -------------------
def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]


def translation_get(text: str, lang: str) -> str | None:
    rows = query("SELECT text FROM translations WHERE h=? AND lang=?", (_h(text), lang))
    return rows[0]["text"] if rows else None


def translation_put(text: str, lang: str, out: str) -> None:
    execute("INSERT OR REPLACE INTO translations VALUES (?,?,?)", (_h(text), lang, out))
