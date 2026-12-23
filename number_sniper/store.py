"""Кто подключил бота и какие права дал: SQLite data/number_sniper.db.

Не Redis: Telegram присылает подключение один раз, и потерять его — значит просить людей
подключаться заново.
"""
import json
import os
import sqlite3
import time
from contextlib import closing

DB_PATH = os.getenv("NUMBER_SNIPER_DB", "/data/number_sniper.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS connections (
    user_id INTEGER PRIMARY KEY,
    conn_id TEXT    NOT NULL,
    enabled INTEGER NOT NULL,
    rights  TEXT    NOT NULL,   -- JSON-список прав, как их зовёт Telegram: can_view_gifts_and_stars…
    updated REAL    NOT NULL
)"""


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute(SCHEMA)
    return con


def save(user_id: int, conn_id: str, enabled: bool, rights: list[str]) -> None:
    with closing(_connect()) as con, con:
        con.execute("INSERT OR REPLACE INTO connections VALUES (?, ?, ?, ?, ?)",
                    (user_id, conn_id, int(enabled), json.dumps(sorted(rights)), time.time()))


def get(user_id: int) -> dict | None:
    with closing(_connect()) as con:
        row = con.execute("SELECT * FROM connections WHERE user_id = ?", (user_id,)).fetchone()
    return {"conn_id": row["conn_id"], "enabled": bool(row["enabled"]), "rights": json.loads(row["rights"])} if row else None


def disable(user_id: int, conn_id: str) -> None:
    """Telegram ответил, что подключения больше нет. conn_id — чтобы не погасить уже новое."""
    with closing(_connect()) as con, con:
        con.execute("UPDATE connections SET enabled = 0 WHERE user_id = ? AND conn_id = ?", (user_id, conn_id))
