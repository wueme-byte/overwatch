"""История флора: снимок раз в час по каждой коллекции и каждому маркету.

Нужна для линий цены на странице Gifts, арбитража («где дешевле») и графиков в кабинете.
Пишет floor_loop (floor.py) после каждого подсчёта флора — раз в 15 минут; в пределах
одного часа запись перезаписывается, так что за час остаётся последнее значение.

Хранится НЕ в Redis (он в памяти и при нехватке сам выкидывает ключи — история тихо
пропала бы), а в файле SQLite на диске: HISTORY_DB, в контейнере /data/history.db
(папка сервера DATA_DIR, см. docker-compose.yml).

Компактно: коллекции и маркеты — числа, цена — целые миллиTON (6.26 TON → 6260),
общий флор не хранится (это минимум по маркетам). ~60 000 строк/сутки → ~100 МБ/год.

Посмотреть: python history.py            — сколько строк, размер файла, последние снимки
            python history.py "Myth Masks" — ряд одной коллекции за 3 дня
"""
import os
import sqlite3
import time
from decimal import Decimal

import logging
log = logging.getLogger("History")

DB_PATH = os.getenv("HISTORY_DB", "/data/history.db")
HOUR = 3600

# коды маркетов — менять нельзя (уже лежат в файле), только добавлять новые
MARKETS = {"GetGems": 1, "MRKT": 2, "Portals": 3, "Telegram": 4, "Fragment": 5}
MARKET_NAMES = {v: k for k, v in MARKETS.items()}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS collections (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS floor_history (
    collection_id INTEGER NOT NULL,
    hour          INTEGER NOT NULL,   -- начало часа, unix-время (UTC)
    market        INTEGER NOT NULL,   -- код из MARKETS
    price_mton    INTEGER NOT NULL,   -- флор маркета в миллиTON
    PRIMARY KEY (collection_id, hour, market)
) WITHOUT ROWID;
"""


def _connect(path: str | None = None) -> sqlite3.Connection:
    path = path or DB_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.executescript(_SCHEMA)
    return con


def _collection_id(con: sqlite3.Connection, name: str) -> int:
    con.execute("INSERT OR IGNORE INTO collections(name) VALUES (?)", (name,))
    return con.execute("SELECT id FROM collections WHERE name = ?", (name,)).fetchone()[0]


def save(snapshots: dict[str, dict[str, Decimal]], now: float | None = None, path: str | None = None) -> int:
    """{коллекция: {маркет: флор TON}} → строки текущего часа. Возвращает число записанных строк.
    Синхронная (sqlite3) — из async звать через asyncio.to_thread."""
    hour = int(now if now is not None else time.time()) // HOUR * HOUR
    rows = 0
    con = _connect(path)
    try:
        with con:  # одна транзакция на весь проход
            for name, by_market in snapshots.items():
                cid = _collection_id(con, name)
                for market, price in by_market.items():
                    code = MARKETS.get(market)
                    if code is None or price is None or price <= 0:
                        continue
                    con.execute(
                        "INSERT OR REPLACE INTO floor_history VALUES (?, ?, ?, ?)",
                        (cid, hour, code, int((Decimal(price) * 1000).to_integral_value())),
                    )
                    rows += 1
    finally:
        con.close()
    return rows


def series(name: str, since: float, path: str | None = None) -> list[dict]:
    """Ряд коллекции с момента since: [{hour, market, price}], price в TON."""
    con = _connect(path)
    try:
        cur = con.execute(
            "SELECT h.hour, h.market, h.price_mton FROM floor_history h "
            "JOIN collections c ON c.id = h.collection_id "
            "WHERE c.name = ? AND h.hour >= ? ORDER BY h.hour, h.market",
            (name, int(since)),
        )
        return [{"hour": hr, "market": MARKET_NAMES.get(m, str(m)), "price": p / 1000}
                for hr, m, p in cur]
    finally:
        con.close()


def first_floor_since(names: list[str], since: float, path: str | None = None) -> dict[str, tuple[int, float]]:
    """Самый ранний снимок каждой коллекции не раньше since: {имя: (час, флор в TON)}.
    Флор снимка — минимум по маркетам. Нужен штабу (hq.py): «как стоила коллекция неделю назад»."""
    if not names:
        return {}
    con = _connect(path)
    try:
        marks = ",".join("?" * len(names))
        cur = con.execute(
            "SELECT c.name, h.hour, MIN(h.price_mton) FROM floor_history h "
            "JOIN collections c ON c.id = h.collection_id "
            f"WHERE c.name IN ({marks}) AND h.hour = ("
            "  SELECT MIN(h2.hour) FROM floor_history h2 "
            "  WHERE h2.collection_id = h.collection_id AND h2.hour >= ?) "
            "GROUP BY c.name, h.hour",
            (*names, int(since)),
        )
        return {name: (hr, p / 1000) for name, hr, p in cur}
    finally:
        con.close()


def floor_series(names: list[str], since: float, step: int = HOUR, path: str | None = None) -> dict[str, list[list]]:
    """Линии флора для графиков: {имя: [[час, флор TON], ...]} с момента since.
    Флор часа — минимум по маркетам; точки прорежены до одной на step секунд (берём последнюю)."""
    if not names:
        return {}
    con = _connect(path)
    try:
        marks = ",".join("?" * len(names))
        cur = con.execute(
            "SELECT c.name, h.hour, MIN(h.price_mton) FROM floor_history h "
            "JOIN collections c ON c.id = h.collection_id "
            f"WHERE c.name IN ({marks}) AND h.hour >= ? "
            "GROUP BY c.name, h.hour ORDER BY c.name, h.hour",
            (*names, int(since)),
        )
        out: dict[str, dict[int, list]] = {}
        for name, hr, p in cur:
            out.setdefault(name, {})[hr // step] = [hr, p / 1000]   # позже в том же окне — перезапишет
        return {name: list(by.values()) for name, by in out.items()}
    finally:
        con.close()


def trends(names: list[str], days: int = 7, step: int = 6 * HOUR, path: str | None = None) -> dict[str, list[float]]:
    """Линии флора для карточек коллекций на странице Search: {имя: [флор, ...]} за последние
    days дней, точка раз в step (по умолчанию 7 дней × 4 = ~28 точек). Меньше 2 точек — коллекции нет."""
    series = floor_series(names, time.time() - days * 86400, step, path)
    return {n: [round(p, 3) for _, p in pts] for n, pts in series.items() if len(pts) >= 2}


if __name__ == "__main__":
    import sys
    from datetime import UTC, datetime
    con = _connect()
    n = con.execute("SELECT COUNT(*) FROM floor_history").fetchone()[0]
    cols = con.execute("SELECT COUNT(*) FROM collections").fetchone()[0]
    hours = con.execute("SELECT COUNT(DISTINCT hour), MIN(hour), MAX(hour) FROM floor_history").fetchone()
    con.close()
    size = os.path.getsize(DB_PATH) / 1024

    def fmt(t):
        return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%d %H:00 UTC") if t else "—"
    print(f"{DB_PATH}: {size:.0f} КБ, строк {n}, коллекций {cols}, часов {hours[0]} ({fmt(hours[1])} … {fmt(hours[2])})")
    if len(sys.argv) > 1:
        for r in series(sys.argv[1], time.time() - 3 * 24 * HOUR):
            print(fmt(r["hour"]), f'{r["market"]:<9}', r["price"])
