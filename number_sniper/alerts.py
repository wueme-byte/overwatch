"""ALERT (26.12.2026): человек улучшает подарок сам, а мы зовём его в нужный момент.

Прав на подарки не нужно: Telegram закрыл их ботам. Коллекции сейчас идут медленно (около номера в час), и у
человека обычно есть минуты. Счётчик читает снайпер (gift-sniper, alerts.py), здесь — заявки и решение, что сказать.
Ждать можно днями, поэтому сигналов у человека несколько, и охоте они не мешают.
"""
import sqlite3
import time
from contextlib import closing

from . import hunts, numbers, store

MAX_AGE = 30 * 86400
MAX_MINE, MAX_ALL = 5, 300
SHOW_ENDED = 86400            # с — столько итог ещё виден в списке, если его не закрыли
# осталось номеров не больше (или столько выйдет за столько секунд) → ступень и сообщение
STAGES = ((0, 0, 3, "now"), (2, 60, 2, "ready"), (5, 600, 1, "soon"))
HUMAN = 4.0                   # с — увидеть «жми», нажать цену, и Telegram улучшит подарок
MAX_DELAY = 5.0
_delay = 1.0                  # с — сколько сейчас идёт сообщение до Telegram, меряем на каждом (sent)
FAST, QUICK = 1 / 30, 1 / 300                                # номеров в секунду: человек почти не успевает / успевает не всегда

SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    gift_id TEXT    NOT NULL,
    title   TEXT    NOT NULL,
    slug    TEXT    NOT NULL,
    number  INTEGER NOT NULL,
    start   INTEGER NOT NULL,                  -- где был счётчик, когда попросили позвать
    now     INTEGER NOT NULL,
    stage   INTEGER NOT NULL DEFAULT 0,        -- о чём уже сказали: 1 — скоро, 2 — приготовься, 3 — жми
    status  TEXT    NOT NULL DEFAULT 'active', -- active | hit | miss | passed | stopped
    got     INTEGER NOT NULL DEFAULT 0,        -- какой номер достался
    lang    TEXT    NOT NULL DEFAULT 'en',
    created REAL    NOT NULL,
    ended   REAL,
    seen    INTEGER NOT NULL DEFAULT 0,
    guest   INTEGER NOT NULL DEFAULT 0         -- подарка у человека ещё нет: позовём, но номер за ним не держим
)"""


class Many(Exception):
    """У человека уже MAX_MINE сигналов или мест нет ни у кого."""


def _connect() -> sqlite3.Connection:
    con = store.connect()
    con.execute(SCHEMA)
    if "guest" not in {r["name"] for r in con.execute("PRAGMA table_info(alerts)")}:      # таблица до 26.12.2026
        con.execute("ALTER TABLE alerts ADD COLUMN guest INTEGER NOT NULL DEFAULT 0")
    return con


def sent(seconds: float) -> None:
    """Сообщение дошло до Telegram за столько: тормозит он — зовём раньше."""
    global _delay
    _delay = 0.6 * _delay + 0.4 * min(MAX_DELAY, seconds)


def stage_of(left: int, rate: float) -> tuple[int, str]:
    """О чём пора сказать, если осталось left номеров, а идут они со скоростью rate в секунду."""
    lead = {"now": HUMAN + _delay}
    return next(((s, k) for most, sec, s, k in STAGES if left <= max(most, rate * lead.get(k, sec))), (0, ""))


def chance(number: int, rate: float) -> str:
    """Насколько вероятно успеть рукой: good | fair | low. Точных процентов не обещаем."""
    heat = float(numbers.HEAT.get(number, "0.1"))                # сколько людей и ботов ждут этот номер
    level = 0 if heat >= 0.85 else 1 if heat >= 0.35 else 2
    level -= 2 if rate > FAST else 1 if rate > QUICK else 0
    return ("low", "fair", "good")[max(0, level)]


def _view(r: sqlite3.Row) -> dict:
    out = {k: r[k] for k in ("id", "gift_id", "title", "slug", "number", "start", "now", "status", "got", "stage")}
    return out | {"left": max(0, r["number"] - 1 - r["now"]), "rate": hunts.counters.get(r["gift_id"], {}).get("rate", 0)}


def mine(user_id: int) -> list[dict]:
    with closing(_connect()) as con:
        return [_view(r) for r in con.execute(
            "SELECT * FROM alerts WHERE user_id = ? AND seen = 0 AND (status = 'active' OR ended > ?) ORDER BY id DESC",
            (user_id, time.time() - SHOW_ENDED))]


def caught(user_id: int) -> list[dict]:
    with closing(_connect()) as con:
        return [dict(r) for r in con.execute("SELECT 'a' || id AS id, title, slug, number, ended FROM alerts"
                                             " WHERE user_id = ? AND status = 'hit' ORDER BY ended DESC LIMIT 200", (user_id,))]


def add(user_id: int, counter: dict, number: int, lang: str, guest: bool = False) -> dict:
    """guest — подарка ещё нет: такой сигнал номер не занимает и чужих мест не отнимает (аудит, 26.12.2026)."""
    with closing(_connect()) as con, con:
        active = con.execute("SELECT * FROM alerts WHERE status = 'active'").fetchall()
        for r in active:
            if (r["gift_id"], r["number"]) == (counter["id"], number):
                if r["user_id"] == user_id:
                    return _view(r)
                if not guest and not r["guest"]:
                    raise hunts.Taken                       # двоих на один номер не зовём: достанется он одному
        if sum(r["guest"] == guest for r in active) >= MAX_ALL or sum(r["user_id"] == user_id for r in active) >= MAX_MINE:
            raise Many
        i = con.execute("INSERT INTO alerts (user_id, gift_id, title, slug, number, start, now, lang, created, guest)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (user_id, counter["id"], counter["title"], counter["slug"], number, counter["now"],
                         counter["now"], lang, time.time(), int(guest))).lastrowid
        return _view(con.execute("SELECT * FROM alerts WHERE id = ?", (i,)).fetchone())


def close(user_id: int, alert_id: int) -> None:
    """Отменить сигнал или убрать итог из списка."""
    with closing(_connect()) as con, con:
        con.execute("UPDATE alerts SET seen = 1, ended = COALESCE(ended, ?),"
                    " status = CASE status WHEN 'active' THEN 'stopped' ELSE status END WHERE id = ? AND user_id = ?",
                    (time.time(), alert_id, user_id))


def result(alert_id: int, status: str, got: int) -> None:
    with closing(_connect()) as con, con:
        con.execute("UPDATE alerts SET status = ?, got = ? WHERE id = ? AND status IN ('passed', 'miss')", (status, got, alert_id))


def sync(reports: list[dict]) -> tuple[list[dict], list[tuple[str, dict]]]:
    """Доклад снайпера → (за чем следить дальше, кому что сказать: soon | ready | now | passed)."""
    for r in reports:
        if c := hunts.counters.get(r["gift_id"]):
            c["now"] = max(c["now"], r["now"])
            if r.get("rate"):
                c["rate"] = r["rate"]
    news, wanted, t = [], {}, time.time()
    with closing(_connect()) as con, con:
        con.execute("UPDATE alerts SET status = 'stopped', ended = ? WHERE status = 'active' AND created < ?", (t, t - MAX_AGE))
        for r in con.execute("SELECT * FROM alerts WHERE status = 'active'").fetchall():
            c = hunts.counters.get(r["gift_id"], {})
            now, rate = max(r["now"], c.get("now", 0)), c.get("rate", 0)
            left = r["number"] - 1 - now
            if left < 0:
                con.execute("UPDATE alerts SET status = 'passed', now = ?, ended = ? WHERE id = ?", (now, t, r["id"]))
                news.append(("passed", dict(r) | {"now": now}))
                continue
            stage, kind = stage_of(left, rate)
            if stage > r["stage"]:
                news.append((kind, dict(r) | {"now": now, "left": left}))
            if now != r["now"] or stage > r["stage"]:
                con.execute("UPDATE alerts SET now = ?, stage = MAX(stage, ?) WHERE id = ?", (now, stage, r["id"]))
            w = wanted.setdefault(r["gift_id"], {"gift_id": r["gift_id"], "slug": r["slug"], "number": r["number"]})
            w["number"] = min(w["number"], r["number"])
    return list(wanted.values()), news
