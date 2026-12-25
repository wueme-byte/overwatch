"""Охоты людей. Хозяин заявок — эта таблица; гоняет их снайпер (gift-sniper, служба gift-watch):
раз в пару секунд он забирает идущие охоты и докладывает счётчик и итог (sync).

Пока все охоты — РЕПЕТИЦИЯ: счётчик настоящий, подарки и звёзды не тратятся. Боевого режима нет ни
здесь, ни в той службе.
"""
import json
import sqlite3
import time
from contextlib import closing

from . import store

MAX_AGE = 7 * 86400          # с — дольше охоту не держим
MAX_ACTIVE = 5               # охот сразу у всех вместе — столько ведёт снайпер (gift-sniper, serve.MAX_HUNTS)
TURN = 3600                  # с — мест нет: самая старая охота, идущая дольше, уступает место новой
WATCH_KEEP = 12              # с — столько после последнего вопроса экрана снайпер ещё следит за коллекцией
MAX_WATCH = 3                # столько коллекций сразу: каждая — вопросы Telegram раз в секунду
SILENT = 30                  # с — снайпер молчит дольше: считаем, что его нет
ENDED = ("hit", "miss", "passed", "failed", "stopped")

SCHEMA = """
CREATE TABLE IF NOT EXISTS hunts (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    gift_id TEXT    NOT NULL,
    title   TEXT    NOT NULL,
    slug    TEXT    NOT NULL,
    number  INTEGER NOT NULL,
    shots   INTEGER NOT NULL,
    status  TEXT    NOT NULL DEFAULT 'active',
    start   INTEGER NOT NULL,             -- где был счётчик, когда начали
    now     INTEGER NOT NULL,
    rate    REAL    NOT NULL DEFAULT 0,
    numbers TEXT    NOT NULL DEFAULT '[]',
    created REAL    NOT NULL,
    ended   REAL,
    seen    INTEGER NOT NULL DEFAULT 0    -- итог человек уже посмотрел
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON hunts (user_id) WHERE status = 'active'"""

counters: dict[str, dict] = {}            # id вида подарка → строка снайпера; живут в памяти, он пришлёт снова
watched: dict[str, dict] = {}             # за чем смотрят в терминале: id → {asked, at, rate}; живёт секунды
_beat = 0.0
_born = time.time()


class Busy(Exception):
    """У человека уже идёт охота."""


class Full(Exception):
    """Все места заняты, и никто ещё не отохотился свой час."""


def _connect() -> sqlite3.Connection:
    con = store.connect()
    con.executescript(SCHEMA)
    return con


def _row(r: sqlite3.Row | None) -> dict | None:
    return {**dict(r), "numbers": json.loads(r["numbers"])} if r else None


def alive() -> bool:
    return time.time() - _beat < SILENT


def silent_for() -> float:
    """Сколько секунд снайпер не отмечался (после перезапуска API — считая с него)."""
    return time.time() - max(_beat, _born)


def _make_room(con: sqlite3.Connection) -> None:
    active = con.execute("SELECT id, created FROM hunts WHERE status = 'active' ORDER BY id").fetchall()
    if len(active) < MAX_ACTIVE:
        return
    if time.time() - active[0]["created"] < TURN:
        raise Full
    con.execute("UPDATE hunts SET status = 'stopped', ended = ? WHERE id = ?", (time.time(), active[0]["id"]))


def start(user_id: int, counter: dict, number: int, shots: int) -> dict:
    with closing(_connect()) as con, con:
        if con.execute("SELECT 1 FROM hunts WHERE user_id = ? AND status = 'active'", (user_id,)).fetchone():
            raise Busy
        _make_room(con)
        try:
            i = con.execute("INSERT INTO hunts (user_id, gift_id, title, slug, number, shots, start, now, rate, created)"
                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (user_id, counter["id"], counter["title"], counter["slug"], number, shots,
                             counter["now"], counter["now"], counter["rate"], time.time())).lastrowid
        except sqlite3.IntegrityError as e:
            raise Busy from e
        return _row(con.execute("SELECT * FROM hunts WHERE id = ?", (i,)).fetchone())


def current(user_id: int) -> dict | None:
    """Идущая охота или последний итог, который человек ещё не закрыл."""
    with closing(_connect()) as con:
        return _row(con.execute("SELECT * FROM hunts WHERE user_id = ? AND seen = 0 ORDER BY id DESC LIMIT 1",
                                (user_id,)).fetchone())


def caught(user_id: int, count: int = 200) -> list[dict]:
    """Галерея: номера, которые человек поймал, новые первыми."""
    with closing(_connect()) as con:
        return [dict(r) for r in con.execute("SELECT id, title, slug, number, ended FROM hunts"
                                             " WHERE user_id = ? AND status = 'hit' ORDER BY id DESC LIMIT ?",
                                             (user_id, count))]


def stop(user_id: int) -> None:
    with closing(_connect()) as con, con:
        con.execute("UPDATE hunts SET status = 'stopped', ended = ?, seen = 1 WHERE user_id = ? AND status = 'active'",
                    (time.time(), user_id))


def dismiss(user_id: int) -> None:
    with closing(_connect()) as con, con:
        con.execute("UPDATE hunts SET seen = 1 WHERE user_id = ? AND status != 'active'", (user_id,))


def watch(gift_id: str) -> dict:
    """Экран с терминалом открыт: просим снайпера следить и отдаём, где счётчик. live — данные свежие."""
    t, c = time.time(), counters[gift_id]
    w = watched.setdefault(gift_id, {"at": 0.0, "rate": 0.0})
    w["asked"] = t
    return {"now": c["now"], "rate": w["rate"] or c["rate"], "live": t - w["at"] < WATCH_KEEP}


def _watching() -> list[dict]:
    t = time.time()
    for gid in [g for g, w in watched.items() if t - w["asked"] > WATCH_KEEP]:
        del watched[gid]
    last = sorted(watched, key=lambda g: -watched[g]["asked"])[:MAX_WATCH]
    return [{"gift_id": g, "slug": counters[g]["slug"]} for g in last if g in counters]


def _seen(live: list[dict]) -> None:
    for r in live:
        c, w = counters.get(r["gift_id"]), watched.get(r["gift_id"])
        if c and w:
            c["now"] = max(c["now"], r["now"])
            w |= {"at": time.time(), "rate": r["rate"]}


def sync(reports: list[dict], fresh: list[dict] | None, live: list[dict] = ()) -> tuple[dict, list[dict]]:
    """Доклад снайпера → (что ему делать дальше, охоты, которые сейчас закончились)."""
    global _beat
    _beat = time.time()
    if fresh:
        counters.update({c["id"]: c for c in fresh})
    _seen(live)
    done = []
    with closing(_connect()) as con, con:
        for r in reports:
            status = r["status"] if r["status"] in ENDED else "active"
            cur = con.execute("UPDATE hunts SET status = ?, now = MAX(now, ?), rate = ?, numbers = ?, ended = ?"
                              " WHERE id = ? AND status = 'active'",
                              (status, r["now"], r["rate"], json.dumps(r["numbers"]),
                               time.time() if status != "active" else None, r["id"]))
            if cur.rowcount and status != "active":
                done.append(_row(con.execute("SELECT * FROM hunts WHERE id = ?", (r["id"],)).fetchone()))
        con.execute("UPDATE hunts SET status = 'stopped', ended = ? WHERE status = 'active' AND created < ?",
                    (time.time(), time.time() - MAX_AGE))
        active = [_row(r) for r in con.execute("SELECT * FROM hunts WHERE status = 'active' ORDER BY id")]
    for h in active:
        c = counters.get(h["gift_id"])
        if c and h["now"] > c["now"]:
            c["now"] = h["now"]
    orders = [{k: h[k] for k in ("id", "slug", "gift_id", "number", "shots")} for h in active]
    return {"need_counters": not counters, "hunts": orders, "watch": _watching()}, done


def busiest(count: int = 6) -> list[dict]:
    """Где репетировать: коллекции, у которых номера сейчас идут быстрее всего. Скорость ещё не измерена
    (снайпер только что запустился) — всё равно показываем: пустой раздел выглядит сломанным."""
    return sorted((c for c in counters.values() if c["now"] < c["total"]), key=lambda c: -c["rate"])[:count]
