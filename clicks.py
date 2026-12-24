"""Счётчик переходов к покупке (14.12.2026): сколько людей мы привели на каждый маркет.

Цифры для разговора с MRKT, Portals и другими: «через Overwatch к вам пришли N покупателей».
Два источника:
  * app — нажали на лот в приложении: приложение шлёт отметку (POST /click), ссылка открывается как обычно;
  * bot — нажали «Открыть лот» в уведомлении: кнопка ведёт через наш сервер (GET /go), он записывает
    переход и сразу перекидывает на маркет. Перекидываем только на известные адреса маркетов (ALLOWED).

Хранится в той же базе, что посетители (stats.py), таблица clicks: когда, откуда, маркет, коллекция,
кто (tg:<id>, если знаем).
"""
import asyncio
import sqlite3
import time
from contextlib import suppress
from urllib.parse import quote, urlsplit

import stats
from config import tuning

ALLOWED = {"t.me", "getgems.io", "fragment.com"}      # куда /go вообще может перекинуть
MARKETS = {"GetGems", "MRKT", "Portals", "Fragment", "Telegram"}
MAX_PER_DAY = 20000                                   # защита от спама отметками

SCHEMA = """
CREATE TABLE IF NOT EXISTS clicks (
    t          INTEGER NOT NULL,
    day        TEXT    NOT NULL,
    source     TEXT    NOT NULL,   -- app | bot
    market     TEXT    NOT NULL,
    collection TEXT    NOT NULL DEFAULT '',
    vid        TEXT    NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS clicks_day ON clicks (day);
"""


def safe_target(url: str) -> bool:
    """Можно ли перекинуть на этот адрес: только https и только маркеты из ALLOWED."""
    try:
        u = urlsplit(url)
    except ValueError:
        return False
    return u.scheme == "https" and (u.hostname or "").lower() in ALLOWED and not u.username and not u.password


def go_link(url: str, market: str, collection: str, watch_id: int) -> str:
    """Ссылка для кнопки «Открыть лот» в уведомлении: через наш сервер (GET /go)."""
    return (f"{tuning.PUBLIC_API_URL}/go?u={quote(url, safe='')}&m={quote(market)}"
            f"&c={quote(collection)}&w={int(watch_id)}")


def _open(path: str | None):
    con = stats._connect(path)
    con.executescript(SCHEMA)
    if "tool" not in {r[1] for r in con.execute("PRAGMA table_info(clicks)")}:   # 24.12.2026: чьё сообщение открыли
        with suppress(sqlite3.OperationalError):
            con.execute("ALTER TABLE clicks ADD COLUMN tool TEXT NOT NULL DEFAULT ''")
    return con


def record_sync(source: str, market: str, collection: str, vid: str = "", tool: str = "",
                now: float | None = None, path: str | None = None) -> bool:
    now = now or time.time()
    day = stats._day(now)
    con = _open(path)
    try:
        with con:
            (n,) = con.execute("SELECT COUNT(*) FROM clicks WHERE day = ?", (day,)).fetchone()
            if n >= MAX_PER_DAY:
                return False
            con.execute("INSERT INTO clicks (t, day, source, market, collection, vid, tool) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (int(now), day, source, market if market in MARKETS else "other",
                         (collection or "")[:100], (vid or "")[:40], (tool or "")[:20]))
        return True
    finally:
        con.close()


async def record(source: str, market: str, collection: str, vid: str = "", tool: str = "") -> None:
    with suppress(Exception):      # счётчик не должен мешать переходу
        await asyncio.to_thread(record_sync, source, market, collection, vid, tool)


def by_tool_sync(since: float, path: str | None = None) -> dict[str, int]:
    """{инструмент: сколько лотов открыли из его сообщений} — для пульта."""
    con = _open(path)
    try:
        return dict(con.execute("SELECT tool, COUNT(*) FROM clicks WHERE source = 'bot' AND tool != '' AND t >= ? "
                                "GROUP BY tool", (since,)).fetchall())
    finally:
        con.close()


def summary_sync(now: float | None = None, path: str | None = None) -> dict:
    """{today, week, all: {total, people, by_market{}, by_source{}}} — для пульта."""
    now = now or time.time()
    con = _open(path)
    try:
        out = {}
        for name, since in (("today", stats._day(now)), ("week", stats._day(now - 6 * 86400)), ("all", "")):
            where, args = ("WHERE day >= ?", (since,)) if since else ("", ())
            total, people = con.execute(f"SELECT COUNT(*), COUNT(DISTINCT NULLIF(vid, '')) FROM clicks {where}", args).fetchone()
            by_market = dict(con.execute(f"SELECT market, COUNT(*) FROM clicks {where} GROUP BY market ORDER BY 2 DESC", args).fetchall())
            by_source = dict(con.execute(f"SELECT source, COUNT(*) FROM clicks {where} GROUP BY source", args).fetchall())
            out[name] = {"total": total, "people": people, "by_market": by_market, "by_source": by_source}
        return out
    finally:
        con.close()
