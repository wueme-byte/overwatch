"""Счётчик посетителей мини-аппа.

Фронт шлёт POST /visit: {event: "open" | "collection", collection?, init_data?}.
Кто это — по Telegram id из подписанного initData; вне Telegram — по IP (web:<ip>).

Хранится в SQLite на диске сервера (data/stats.db), рядом с историей флора, — с 10.12.2026.
До этого жило в Redis (stats:*, 90 дней): при пересоздании Redis пропало бы всё.
Старые записи из Redis переносятся один раз при старте API (migrate_from_redis).
  visits        события {t, day, vid, event, collection}, не больше MAX_EVENTS_PER_DAY в день
  day_visitors  кто заходил в какой день (день + id)
  users         id → имя, username, ua, first_seen, last_seen
Храним KEEP_DAYS дней; посетители, не заходившие дольше, удаляются вместе с именами.
Резервная копия — каждую ночь вместе с историей (ops/backup-history.sh).

Посмотреть: docker exec overwatch-api-1 python stats.py [дней=4]
Каждое утро бот присылает владельцу сводку за вчера (day_summary → bot/daily_report.py).
"""
import asyncio
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl

DB_PATH = os.getenv("STATS_DB", "/data/stats.db")
KYIV = timezone(timedelta(hours=2))
MAX_EVENTS_PER_DAY = 5000          # дальше события дня не пишем (защита от спама /visit)
KEEP_DAYS = 365

SCHEMA = """
CREATE TABLE IF NOT EXISTS visits (
    t          INTEGER NOT NULL,
    day        TEXT    NOT NULL,   -- YYYY-MM-DD по Киеву
    vid        TEXT    NOT NULL,   -- tg:<id> | web:<ip>
    event      TEXT    NOT NULL,   -- open | collection | page | tool | trade | watch (15.12; что — в collection)
    collection TEXT    NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS visits_day ON visits (day);
CREATE TABLE IF NOT EXISTS day_visitors (
    day TEXT NOT NULL,
    vid TEXT NOT NULL,
    PRIMARY KEY (day, vid)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS users (
    vid        TEXT PRIMARY KEY,
    name       TEXT,
    username   TEXT,
    ua         TEXT,
    first_seen INTEGER NOT NULL,
    last_seen  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def verify_init_data(init_data: str, bot_token: str, max_age: int = 86400) -> dict | None:
    """Проверка подписи Telegram WebApp initData (core.telegram.org/bots/webapps).
    Подделать нельзя без токена бота. Возвращает user или None."""
    if not init_data or not bot_token:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
        got = pairs.pop("hash", None)
        if not got:
            return None
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        want = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want, got):
            return None
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            return None
        user = json.loads(pairs.get("user", "null"))
        return user if isinstance(user, dict) and isinstance(user.get("id"), int) else None
    except Exception:
        return None


def _day(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), KYIV).strftime("%Y-%m-%d")


def _connect(path: str | None = None) -> sqlite3.Connection:
    path = path or DB_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.execute("PRAGMA journal_mode=WAL")   # API пишет, бот в это время читает
    con.executescript(SCHEMA)
    return con


# ── запись ────────────────────────────────────────────────────────────────

def record_sync(event: str, collection: str | None, user: dict | None, ip: str | None,
                ua: str | None, now: float | None = None, path: str | None = None) -> None:
    now = now or time.time()
    vid = f"tg:{int(user['id'])}" if user and user.get("id") else f"web:{ip or 'unknown'}"
    day = _day(now)
    name = username = None
    if user:
        name = " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x)[:100] or None
        username = str(user["username"])[:64] if user.get("username") else None
    con = _connect(path)
    try:
        with con:
            con.execute("INSERT OR IGNORE INTO day_visitors (day, vid) VALUES (?, ?)", (day, vid))
            (count,) = con.execute("SELECT COUNT(*) FROM visits WHERE day = ?", (day,)).fetchone()
            if count < MAX_EVENTS_PER_DAY:
                con.execute("INSERT INTO visits (t, day, vid, event, collection) VALUES (?, ?, ?, ?, ?)",
                            (int(now), day, vid, event, (collection or "")[:100]))
            # имя и username — только если пришли (как раньше hset: не затираем известное пустым)
            con.execute(
                "INSERT INTO users (vid, name, username, ua, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(vid) DO UPDATE SET last_seen = excluded.last_seen, "
                "name = COALESCE(excluded.name, users.name), "
                "username = COALESCE(excluded.username, users.username), "
                "ua = COALESCE(excluded.ua, users.ua)",
                (vid, name, username, ua[:200] if ua else None, int(now), int(now)))
    finally:
        con.close()


async def record(event: str, collection: str | None, user: dict | None, ip: str | None, ua: str | None):
    await asyncio.to_thread(record_sync, event, collection, user, ip, ua)


def cleanup(now: float | None = None, path: str | None = None) -> int:
    """Удалить всё старше KEEP_DAYS (и посетителей, кто столько не заходил). → сколько событий удалено."""
    now = now or time.time()
    cut_day = _day(now - KEEP_DAYS * 86400)
    con = _connect(path)
    try:
        with con:
            n = con.execute("DELETE FROM visits WHERE day < ?", (cut_day,)).rowcount
            con.execute("DELETE FROM day_visitors WHERE day < ?", (cut_day,))
            con.execute("DELETE FROM users WHERE last_seen < ?", (int(now - KEEP_DAYS * 86400),))
        return n
    finally:
        con.close()


# ── чтение ────────────────────────────────────────────────────────────────

def _visitors(con: sqlite3.Connection, day: str) -> set[str]:
    return {v for (v,) in con.execute("SELECT vid FROM day_visitors WHERE day = ?", (day,))}


def _events(con: sqlite3.Connection, day: str) -> list[dict]:
    rows = con.execute("SELECT t, vid, event, collection FROM visits WHERE day = ? ORDER BY t, rowid", (day,))
    return [{"t": t, "id": v, "event": e, "collection": c} for t, v, e, c in rows]


def _user(con: sqlite3.Connection, vid: str) -> dict:
    row = con.execute("SELECT name, username, first_seen FROM users WHERE vid = ?", (vid,)).fetchone()
    if not row:
        return {}
    return {"name": row[0] or "", "username": row[1] or "", "first_seen": row[2]}


def _activity(events: list[dict]) -> tuple[dict[str, int], int]:
    """События одного посетителя → (коллекция → сколько раз открыл, сколько раз открыл апп)."""
    cols: dict[str, int] = {}
    for e in events:
        if e["event"] == "collection" and e["collection"]:
            cols[e["collection"]] = cols.get(e["collection"], 0) + 1
    return cols, sum(1 for e in events if e["event"] == "open")


# 15.12.2026: куда человек дошёл, кроме коллекций — (событие, что) → подпись для сводки
TOOL_NAMES = {"sniper": "Search Alert", "model": "Model floor", "black": "Black hunter", "rares": "Rares",
              "numbers": "Numbers", "dip": "Floor break", "arb": "Arbitrage", "target": "TARGET"}


def step_label(event: str, what: str) -> str | None:
    if event == "page":
        return {"portfolio": "Portfolio", "equipment": "Equipment", "themes": "Themes",
                "alert": "из сообщения бота"}.get(what)
    if event == "tool":
        return f"смотрел {TOOL_NAMES.get(what, what)}"
    if event == "trade":
        return what.upper()
    if event == "watch":
        return f"поставил {TOOL_NAMES.get(what, what)}"
    return None


def steps(events: list[dict]) -> dict[str, int]:
    """События одного посетителя → {подпись шага: сколько раз}, в порядке первого появления."""
    out: dict[str, int] = {}
    for e in events:
        label = step_label(e["event"], e["collection"])
        if label:
            out[label] = out.get(label, 0) + 1
    return out


def steps_text(did: dict[str, int]) -> str:
    return ", ".join(f"{s}×{n}" if n > 1 else s for s, n in did.items())


def cols_text(cols: dict[str, int]) -> str:
    return ", ".join(f"{c}×{n}" if n > 1 else c for c, n in cols.items()) or "только главная/поиск"


def day_summary_sync(day: str, exclude: set[str] = frozenset(), path: str | None = None) -> dict:
    """Итог дня для ежедневной сводки бота (bot/daily_report.py).

    exclude — id посетителей, которых не считать (сам владелец, «tg:<id>»).
    Возвращает {visitors: [{id, name, username, opens, cols, new}], web: N}:
    гости из Telegram — поимённо, заходы из браузера — только числом (это почти всегда боты).
    """
    con = _connect(path)
    try:
        visitors = _visitors(con, day) - set(exclude)
        events = _events(con, day)
        tg = []
        for vid in sorted(v for v in visitors if v.startswith("tg:")):
            u = _user(con, vid)
            mine = [e for e in events if e["id"] == vid]
            cols, opens = _activity(mine)
            first = int(u.get("first_seen") or 0)
            tg.append({"id": vid, "name": u.get("name", ""), "username": u.get("username", ""),
                       "opens": opens, "cols": cols, "did": steps(mine), "new": bool(first) and _day(first) == day})
    finally:
        con.close()
    # самые активные — сверху
    tg.sort(key=lambda v: (-v["opens"], -sum(v["cols"].values())))
    return {"visitors": tg, "web": sum(1 for v in visitors if not v.startswith("tg:"))}


def unique_tg_visitors_sync(last_day: str, days: int, exclude: set[str] = frozenset(),
                            path: str | None = None) -> int:
    """Сколько разных людей из Telegram заходило за days дней, заканчивая last_day."""
    end = datetime.strptime(last_day, "%Y-%m-%d")
    first = (end - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    con = _connect(path)
    try:
        seen = {v for (v,) in con.execute(
            "SELECT DISTINCT vid FROM day_visitors WHERE day BETWEEN ? AND ?", (first, last_day))}
    finally:
        con.close()
    return sum(1 for v in seen - set(exclude) if v.startswith("tg:"))


def users_sync(vids: list[str], path: str | None = None) -> dict[str, dict]:
    """Имена посетителей {vid: {name, username, first_seen}} — кого знаем (для «Пульта»)."""
    con = _connect(path)
    try:
        return {v: u for v in vids if (u := _user(con, v))}
    finally:
        con.close()


async def day_summary(day: str, exclude: set[str] = frozenset()) -> dict:
    return await asyncio.to_thread(day_summary_sync, day, exclude)


async def unique_tg_visitors(last_day: str, days: int, exclude: set[str] = frozenset()) -> int:
    return await asyncio.to_thread(unique_tg_visitors_sync, last_day, days, exclude)


def report(days: int = 4, path: str | None = None) -> str:
    """Текстом по дням: кто заходил и что смотрел (для `python stats.py`)."""
    out = []
    today = datetime.now(KYIV)
    con = _connect(path)
    try:
        for i in range(days - 1, -1, -1):
            day = (today - timedelta(days=i)).strftime("%Y-%m-%d")
            visitors = _visitors(con, day)
            out.append(f"\n=== {day}: посетителей {len(visitors)} ===")
            events = _events(con, day)
            for vid in sorted(visitors):
                u = _user(con, vid)
                who = u.get("name", "") + (f" @{u['username']}" if u.get("username") else "")
                mine = [e for e in events if e["id"] == vid]
                cols, opens = _activity(mine)
                times = [datetime.fromtimestamp(e["t"], KYIV).strftime("%H:%M") for e in mine]
                span = f"{times[0]}–{times[-1]}" if times else ""
                out.append(f"  {vid} {who.strip()}  [{span}, заходов {opens}]")
                out.append(f"      смотрел: {cols_text(cols)}")
                if did := steps(mine):
                    out.append(f"      дошёл до: {steps_text(did)}")
    finally:
        con.close()
    return "\n".join(out)


# ── перенос из Redis (один раз) ───────────────────────────────────────────

MIGRATED = "redis_migrated"


def _migrated(path: str | None = None) -> bool:
    con = _connect(path)
    try:
        return con.execute("SELECT 1 FROM meta WHERE key = ?", (MIGRATED,)).fetchone() is not None
    finally:
        con.close()


async def migrate_from_redis(redis, path: str | None = None) -> dict | None:
    """Перенести статистику из Redis (stats:*), если ещё не переносили. Ключи в Redis не трогаем —
    они сами истекут через 90 дней (страховка на случай отката). Всё одной транзакцией:
    упадёт посередине — не останется ни половины данных, ни отметки «перенесено»."""
    if await asyncio.to_thread(_migrated, path):
        return None
    visitors, visits, users = [], [], []
    async for key in redis.scan_iter(match="stats:visitors:*", count=500):
        day = key.rsplit(":", 1)[1]
        visitors += [(day, v) for v in await redis.smembers(key)]
    async for key in redis.scan_iter(match="stats:log:*", count=500):
        day = key.rsplit(":", 1)[1]
        for raw in await redis.lrange(key, 0, -1):
            e = json.loads(raw)
            visits.append((int(e["t"]), day, e["id"], e["event"], e.get("collection") or ""))
    async for key in redis.scan_iter(match="stats:user:*", count=500):
        u = await redis.hgetall(key)
        if u:
            first = int(u.get("first_seen") or u.get("last_seen") or 0)
            users.append((key.removeprefix("stats:user:"), u.get("name"), u.get("username"), u.get("ua"),
                          first, int(u.get("last_seen") or first)))

    def write():
        con = _connect(path)
        try:
            with con:
                con.executemany("INSERT OR IGNORE INTO day_visitors (day, vid) VALUES (?, ?)", visitors)
                con.executemany("INSERT INTO visits (t, day, vid, event, collection) VALUES (?, ?, ?, ?, ?)",
                                visits)
                # данные из Redis старее записанных после выкладки: first_seen — меньший,
                # last_seen — больший, имя — то, что уже есть, иначе из Redis
                con.executemany(
                    "INSERT INTO users (vid, name, username, ua, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(vid) DO UPDATE SET first_seen = MIN(users.first_seen, excluded.first_seen), "
                    "last_seen = MAX(users.last_seen, excluded.last_seen), "
                    "name = COALESCE(users.name, excluded.name), "
                    "username = COALESCE(users.username, excluded.username), "
                    "ua = COALESCE(users.ua, excluded.ua)", users)
                con.execute("INSERT INTO meta (key, value) VALUES (?, ?)", (MIGRATED, str(int(time.time()))))
        finally:
            con.close()
    await asyncio.to_thread(write)
    return {"visitors": len(visitors), "visits": len(visits), "users": len(users)}


if __name__ == "__main__":
    print(report(int(sys.argv[1]) if len(sys.argv) > 1 else 4))
