"""Слежки «Следить» (Equipment, 11.12.2026): сохранённый поиск + условие по цене.

Человек на экране коллекции выбрал модели и фон и нажал «Watch this search» — сюда
записывается правило. Наблюдатель (watcher.py) раз в 30 с проверяет коллекции, за
которыми кто-то следит, и бот пишет в чат, когда появляется подходящий лот.

Режимы (mode):
  cheaper — дешевле, чем был самый дешёвый подходящий лот в момент нажатия (price);
            подходящих тогда не было — как any;
  price   — не дороже цены, которую человек ввёл сам (price);
  any     — любой новый подходящий лот, по любой цене.

Хранится в SQLite (data/watches.db): API пишет, бот меняет по кнопкам «Пауза»/«Стоп»
(папка data подключена к обоим, docker-compose.yml). Не больше MAX_PER_USER на человека.
"""
import json
import os
import sqlite3
import time

DB_PATH = os.getenv("WATCHES_DB", "/data/watches.db")
MAX_PER_USER = 10
MODES = ("cheaper", "price", "any")
MARKETS = ("GetGems", "MRKT", "Portals", "Fragment", "Telegram")

SCHEMA = """
CREATE TABLE IF NOT EXISTS watches (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    collection   TEXT    NOT NULL,
    models       TEXT    NOT NULL,   -- JSON-список, пустой = любые
    backdrops    TEXT    NOT NULL,   -- JSON-список, пустой = любые
    markets      TEXT    NOT NULL,   -- JSON-список маркетов
    mode         TEXT    NOT NULL,
    price        REAL,               -- порог в TON (cheaper/price); NULL — без порога
    active       INTEGER NOT NULL DEFAULT 1,
    paused_until REAL    NOT NULL DEFAULT 0,
    blocked      INTEGER NOT NULL DEFAULT 0,  -- бот не может написать (нет разрешения / заблокировали)
    hits         INTEGER NOT NULL DEFAULT 0,
    last_hit     REAL,
    created      REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS watches_user ON watches(user_id);
"""


class LimitReached(Exception):
    """У человека уже MAX_PER_USER слежек."""


def _connect(path: str | None = None) -> sqlite3.Connection:
    path = path or DB_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")   # API и бот пишут из разных процессов
    con.executescript(SCHEMA)
    return con


def _row(r: sqlite3.Row) -> dict:
    d = dict(r)
    for k in ("models", "backdrops", "markets"):
        d[k] = json.loads(d[k])
    d["active"] = bool(d["active"])
    d["blocked"] = bool(d["blocked"])
    return d


def add(user_id: int, collection: str, models: list[str], backdrops: list[str],
        markets: list[str], mode: str, price: float | None, path: str | None = None) -> dict:
    if mode not in MODES:
        raise ValueError(f"mode {mode!r}")
    with _connect(path) as con:
        n = con.execute("SELECT COUNT(*) FROM watches WHERE user_id = ?", (user_id,)).fetchone()[0]
        if n >= MAX_PER_USER:
            raise LimitReached
        cur = con.execute(
            "INSERT INTO watches (user_id, collection, models, backdrops, markets, mode, price, created)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, collection, json.dumps(models, ensure_ascii=False),
             json.dumps(backdrops, ensure_ascii=False), json.dumps(markets), mode, price, time.time()))
        # новое разрешение на сообщения могло появиться — пробуем писать снова
        con.execute("UPDATE watches SET blocked = 0 WHERE user_id = ?", (user_id,))
        return _row(con.execute("SELECT * FROM watches WHERE id = ?", (cur.lastrowid,)).fetchone())


def of_user(user_id: int, path: str | None = None) -> list[dict]:
    with _connect(path) as con:
        rows = con.execute("SELECT * FROM watches WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()
    return [_row(r) for r in rows]


def get(watch_id: int, path: str | None = None) -> dict | None:
    with _connect(path) as con:
        r = con.execute("SELECT * FROM watches WHERE id = ?", (watch_id,)).fetchone()
    return _row(r) if r else None


def set_active(watch_id: int, user_id: int, active: bool, path: str | None = None) -> bool:
    """Глаз: открыт — следит, закрыт — выключен. Включение снимает и паузу."""
    with _connect(path) as con:
        cur = con.execute("UPDATE watches SET active = ?, paused_until = 0 WHERE id = ? AND user_id = ?",
                          (int(active), watch_id, user_id))
        return cur.rowcount > 0


def pause(watch_id: int, user_id: int, until: float, path: str | None = None) -> bool:
    with _connect(path) as con:
        cur = con.execute("UPDATE watches SET paused_until = ? WHERE id = ? AND user_id = ?",
                          (until, watch_id, user_id))
        return cur.rowcount > 0


def delete(watch_id: int, user_id: int, path: str | None = None) -> bool:
    with _connect(path) as con:
        cur = con.execute("DELETE FROM watches WHERE id = ? AND user_id = ?", (watch_id, user_id))
        return cur.rowcount > 0


def running(now: float | None = None, path: str | None = None) -> list[dict]:
    """Слежки, которые сейчас надо проверять: включены, не на паузе, боту есть куда писать."""
    now = now or time.time()
    with _connect(path) as con:
        rows = con.execute(
            "SELECT * FROM watches WHERE active = 1 AND blocked = 0 AND paused_until <= ?", (now,)).fetchall()
    return [_row(r) for r in rows]


def hit(watch_id: int, n: int = 1, now: float | None = None, path: str | None = None) -> None:
    with _connect(path) as con:
        con.execute("UPDATE watches SET hits = hits + ?, last_hit = ? WHERE id = ?",
                    (n, now or time.time(), watch_id))


def block_user(user_id: int, path: str | None = None) -> None:
    """Бот не может написать человеку: не проверяем его слежки, пока он не создаст новую."""
    with _connect(path) as con:
        con.execute("UPDATE watches SET blocked = 1 WHERE user_id = ?", (user_id,))
