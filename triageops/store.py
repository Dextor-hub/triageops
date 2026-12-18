"""SQLite store for every triage decision, so routing can be audited later."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS triage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT DEFAULT (datetime('now')),
    ticket_id TEXT,
    text TEXT NOT NULL,
    category TEXT, priority TEXT, grp TEXT,
    confidence REAL, kb_id TEXT, escalate INTEGER,
    backend TEXT, latency_ms REAL, raw TEXT
)"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute(SCHEMA)
    return conn


def save(conn: sqlite3.Connection, text: str, resp: dict) -> int:
    cur = conn.execute(
        "INSERT INTO triage (ticket_id, text, category, priority, grp, confidence, kb_id, escalate, backend, latency_ms, raw)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (resp.get("ticket_id"), text, resp["category"], resp["priority"], resp["group"], resp["confidence"],
         resp["suggested_fix"]["kb_id"], int(resp["escalate"]), resp["backend"], resp["latency_ms"], json.dumps(resp)),
    )
    conn.commit()
    return cur.lastrowid


def recent(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    rows = conn.execute(
        "SELECT id, created_at, ticket_id, category, priority, grp, confidence, kb_id, escalate, backend"
        " FROM triage ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    keys = ["id", "created_at", "ticket_id", "category", "priority", "group", "confidence", "kb_id", "escalate", "backend"]
    return [dict(zip(keys, r)) for r in rows]
