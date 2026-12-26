"""Охоты людей. Хозяин заявок — эта таблица; гоняет их снайпер (gift-sniper, служба gift-watch):
раз в пару секунд он забирает идущие охоты и докладывает счётчик и итог (sync).

Обычная охота — РЕПЕТИЦИЯ: счётчик настоящий, подарки и звёзды не тратятся. Настоящая несёт live: какие
подарки человек разрешил улучшить и предел звёзд. Пустой live — тратить нечего.
"""
import json
import sqlite3
import time
from contextlib import closing

from . import store

MAX_AGE = 7 * 86400          # с — дольше охоту не держим
MAX_ACTIVE = 5               # охот сразу у всех вместе — столько ведёт снайпер (gift-sniper, serve.MAX_HUNTS)
MAX_LIVE = 50                # настоящих сразу у всех (serve.MAX_LIVE); место они не уступают
TURN = 3600                  # с — мест нет: самая старая охота, идущая дольше, уступает место новой
WATCH_KEEP = 12              # с — столько после последнего вопроса экрана снайпер ещё следит за коллекцией
MAX_WATCH = 3                # столько коллекций сразу: каждая — вопросы Telegram раз в секунду
SILENT = 30                  # с — снайпер молчит дольше: считаем, что его нет
YOUNG_AFTER = 86400          # с — столько после конца падения цены коллекция ещё «только что открыта» (serve.YOUNG_AFTER)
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
    seen    INTEGER NOT NULL DEFAULT 0,   -- итог человек уже посмотрел
    live    TEXT    NOT NULL DEFAULT '',  -- настоящая охота: JSON {conn, gifts, max_price, max_stars, chance}
    spent   INTEGER NOT NULL DEFAULT 0,   -- звёзд потрачено
    why     TEXT    NOT NULL DEFAULT ''   -- почему сорвалась: refused — ничего не потрачено, unsure — ответа не было
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON hunts (user_id) WHERE status = 'active'"""

counters: dict[str, dict] = {}            # id вида подарка → строка снайпера; живут в памяти, он пришлёт снова
watched: dict[str, dict] = {}             # за чем смотрят в терминале: id → {asked, at, rate}; живёт секунды
_beat = 0.0
_born = time.time()


class Busy(Exception):
    """У человека уже идёт охота."""


class Taken(Exception):
    """За этим номером уже по-настоящему охотится другой наш человек: двоим он не достанется."""


class Full(Exception):
    """Все места заняты, и никто ещё не отохотился свой час."""


def _connect() -> sqlite3.Connection:
    con = store.connect()
    con.executescript(SCHEMA)
    have = {r["name"] for r in con.execute("PRAGMA table_info(hunts)")}
    for name, kind in (("live", "TEXT NOT NULL DEFAULT ''"), ("spent", "INTEGER NOT NULL DEFAULT 0"), ("why", "TEXT NOT NULL DEFAULT ''")):
        if name not in have:                     # таблица создана до 26.12.2026
            con.execute(f"ALTER TABLE hunts ADD COLUMN {name} {kind}")
    return con


def _row(r: sqlite3.Row | None) -> dict | None:
    """Охота для экрана: live — только да/нет и предел, номер подключения наружу не отдаём."""
    if not r:
        return None
    return {**dict(r), "numbers": json.loads(r["numbers"]), "live": bool(r["live"]),
            "max_stars": json.loads(r["live"])["max_stars"] if r["live"] else 0}


def alive() -> bool:
    return time.time() - _beat < SILENT


def silent_for() -> float:
    """Сколько секунд снайпер не отмечался (после перезапуска API — считая с него)."""
    return time.time() - max(_beat, _born)


def _make_room(con: sqlite3.Connection) -> None:
    active = con.execute("SELECT id, created FROM hunts WHERE status = 'active' AND live = '' ORDER BY id").fetchall()
    if len(active) < MAX_ACTIVE:
        return
    if time.time() - active[0]["created"] < TURN:
        raise Full
    con.execute("UPDATE hunts SET status = 'stopped', ended = ? WHERE id = ?", (time.time(), active[0]["id"]))


def start(user_id: int, counter: dict, number: int, shots: int, live: dict | None = None) -> dict:
    with closing(_connect()) as con, con:
        if con.execute("SELECT 1 FROM hunts WHERE user_id = ? AND status = 'active'", (user_id,)).fetchone():
            raise Busy
        if not live:
            _make_room(con)
        else:
            real = [(r["gift_id"], r["number"]) for r in
                    con.execute("SELECT gift_id, number FROM hunts WHERE status = 'active' AND live != ''")]
            if (counter["id"], number) in real:
                raise Taken
            if len(real) >= MAX_LIVE:
                raise Full
        try:
            i = con.execute("INSERT INTO hunts (user_id, gift_id, title, slug, number, shots, start, now, rate, created, live)"
                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (user_id, counter["id"], counter["title"], counter["slug"], number, shots,
                             counter["now"], counter["now"], counter["rate"], time.time(), json.dumps(live) if live else "")).lastrowid
        except sqlite3.IntegrityError as e:
            raise Busy from e
        return _row(con.execute("SELECT * FROM hunts WHERE id = ?", (i,)).fetchone())


def current(user_id: int) -> dict | None:
    """Идущая охота или последний итог, который человек ещё не закрыл."""
    with closing(_connect()) as con:
        return _row(con.execute("SELECT * FROM hunts WHERE user_id = ? AND seen = 0 ORDER BY id DESC LIMIT 1",
                                (user_id,)).fetchone())


def caught(user_id: int, count: int = 200) -> list[dict]:
    """Галерея: номера, которые человек поймал по-настоящему, новые первыми. Репетиции не считаем."""
    with closing(_connect()) as con:
        return [dict(r) for r in con.execute("SELECT id, title, slug, number, ended FROM hunts"
                                             " WHERE user_id = ? AND status = 'hit' AND live != '' ORDER BY id DESC LIMIT ?",
                                             (user_id, count))]


def stop(user_id: int) -> None:
    with closing(_connect()) as con, con:
        con.execute("UPDATE hunts SET status = 'stopped', ended = ?, seen = 1 WHERE user_id = ? AND status = 'active'",
                    (time.time(), user_id))


def dismiss(user_id: int) -> None:
    with closing(_connect()) as con, con:
        con.execute("UPDATE hunts SET seen = 1 WHERE user_id = ? AND status != 'active'", (user_id,))


def opening() -> list[dict]:
    """Только что открытые коллекции: цена улучшения ещё падает (или упала меньше суток назад). Номеров может не быть."""
    t = time.time()
    return [c for c in list(counters.values()) if (c.get("until") or 0) + YOUNG_AFTER > t]


def falling(c: dict | None) -> dict:
    """{"until", "floor"}: до какого времени и до скольких звёзд падает цена; уже не падает — пусто."""
    return {"until": c["until"], "floor": c["floor"]} if c and (c.get("until") or 0) > time.time() else {}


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
            # Stop нажали, когда настоящий выстрел уже ушёл: итог всё равно записываем и показываем
            late = " OR (status = 'stopped' AND live != '')" if r["numbers"] or r.get("why") == "unsure" else ""
            cur = con.execute("UPDATE hunts SET status = ?, now = MAX(now, ?), rate = ?, numbers = ?, ended = ?, spent = ?, why = ?,"
                              f" seen = 0 WHERE id = ? AND (status = 'active'{late})",
                              (status, r["now"], r["rate"], json.dumps(r["numbers"]),
                               time.time() if status != "active" else None, r.get("spent", 0), r.get("why", ""), r["id"]))
            if cur.rowcount and status != "active":
                done.append(_row(con.execute("SELECT * FROM hunts WHERE id = ?", (r["id"],)).fetchone()))
        con.execute("UPDATE hunts SET status = 'stopped', ended = ? WHERE status = 'active' AND created < ?",
                    (time.time(), time.time() - MAX_AGE))
        active = [dict(r) for r in con.execute("SELECT * FROM hunts WHERE status = 'active' ORDER BY id")]
    for h in active:
        c = counters.get(h["gift_id"])
        if c and h["now"] > c["now"]:
            c["now"] = h["now"]
    orders = [{k: h[k] for k in ("id", "slug", "gift_id", "number", "shots")}
              | ({"title": h["title"], "live": json.loads(h["live"])} if h["live"] else {}) for h in active]
    return {"need_counters": not counters, "hunts": orders, "watch": _watching()}, done
