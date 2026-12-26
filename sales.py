"""История продаж: каждая настоящая продажа подарка — номер, модель, фон, узор, цена, маркет, время.

Флор — чей-то запрос, а продажа — настоящие деньги (25.12.2026, просьба владельца: трейдер сначала смотрит
историю продаж и по ней решает, выгоден ли лот). До этого хранили 10 последних цен модели в Redis — без номера,
фона и маркета.

Откуда продажи (только точные, догадок «пропал из выдачи — значит, продан» здесь нет):
  * Portals — его лента (ptfeed.py);
  * GetGems и Fragment — лента событий GetGems (events.py → sales_gg.py);
  * маркет Telegram — лоты, пропавшие из его списка: проданы ли, говорит сам Telegram (tgsales.py);
  * прошлое GetGems и аукционов Fragment за месяц — один раз, в тихие минуты (sales_gg_past.py);
  * прошлое модели или фона на Portals и Fragment — по запросу (sales_past.py).
MRKT продажи не отдаёт — его в истории нет.

Файл SQLite SALES_DB (в контейнере /data/sales.db). Компактно: имена — числа из таблицы names, цена — миллиTON.
Около 20 000 продаж в сутки, храним KEEP_DAYS дней. Одна и та же продажа из ленты и из прошлого — одна строка.
Всё синхронное: из async — через asyncio.to_thread (record делает это сам).

Посмотреть: python sales.py                             — сколько продаж и размер файла
            python sales.py "Loot Bags" "Aero Swift"    — последние продажи модели
"""
import asyncio
import logging
import os
import sqlite3
import time
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from decimal import Decimal
from statistics import median_low

import markets
from config import tuning
from logsetup import rarely
from models import Sale

log = logging.getLogger("Sales")

DB_PATH = os.getenv("SALES_DB", "/data/sales.db")
DAY = 86400
MARKET_CODES = {m.market.value: m.code for m in markets.MARKETS}
MARKET_NAMES = {v: k for k, v in MARKET_CODES.items()}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS names (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS sales (
    collection INTEGER NOT NULL,      -- names.id, как и модель, фон, узор
    number     INTEGER NOT NULL,
    ts         INTEGER NOT NULL,      -- unix, с
    market     INTEGER NOT NULL,      -- markets.Market.code
    price_mton INTEGER NOT NULL,
    model      INTEGER,               -- NULL — ещё не узнали (sales_gg.py)
    backdrop   INTEGER,
    symbol     INTEGER,
    PRIMARY KEY (collection, number, ts, market)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS sales_model ON sales(collection, model, ts);
CREATE INDEX IF NOT EXISTS sales_backdrop ON sales(collection, backdrop, ts);
CREATE INDEX IF NOT EXISTS sales_ts ON sales(ts);
CREATE TABLE IF NOT EXISTS past (     -- прошлое каких моделей и фонов уже спросили (sales_past.py)
    key TEXT PRIMARY KEY,
    at  INTEGER NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.execute("PRAGMA journal_mode=WAL")       # пишет api, читает и слежка — не ждут друг друга
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(_SCHEMA)
    return con


@contextmanager
def _writing() -> Iterator[sqlite3.Connection]:
    """Запись — по одному с самого начала (IMMEDIATE): иначе два писателя видят «такого имени ещё нет»,
    оба его добавляют, и у второго пропадает вся запись."""
    with closing(_connect()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        yield con


def _name_id(con: sqlite3.Connection, name: str | None) -> int | None:
    if not name:
        return None
    row = con.execute("SELECT id FROM names WHERE name = ?", (name,)).fetchone()
    return row[0] if row else con.execute("INSERT INTO names(name) VALUES (?)", (name,)).lastrowid


def add(sales: Iterable[Sale]) -> int:
    """Записать продажи; такая уже есть — только дописать признаки, которых в ней не было.
    Возвращает, сколько новых или дополненных."""
    n = 0
    with _writing() as con:
        for s in sales:
            code = MARKET_CODES.get(s.market)
            if code is None or not s.number or s.price <= 0:
                continue
            n += con.execute(
                "INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET "
                "model = coalesce(model, excluded.model), backdrop = coalesce(backdrop, excluded.backdrop), "
                "symbol = coalesce(symbol, excluded.symbol) "
                "WHERE (model IS NULL AND excluded.model IS NOT NULL) OR (backdrop IS NULL AND excluded.backdrop IS NOT NULL) "
                "OR (symbol IS NULL AND excluded.symbol IS NOT NULL)",
                (_name_id(con, s.collection), s.number, int(s.ts), code, int((s.price * 1000).to_integral_value()),
                 _name_id(con, s.model), _name_id(con, s.backdrop), _name_id(con, s.symbol))).rowcount
    return n


def describe(collection: str, number: int, model: str | None, backdrop: str | None, symbol: str | None) -> None:
    """Узнали модель и фон подарка — дописать в его продажи, где их не было."""
    with _writing() as con:
        con.execute("UPDATE sales SET model = ?, backdrop = ?, symbol = ? "
                    "WHERE collection = ? AND number = ? AND model IS NULL",
                    (_name_id(con, model), _name_id(con, backdrop), _name_id(con, symbol),
                     _name_id(con, collection), number))


def points(collection: str, since: float) -> list[tuple[int, Decimal]]:
    """(время, цена) всех продаж коллекции, старые первыми — по ним видно, как двигался рынок (usual.level)."""
    with closing(_connect()) as con:
        rows = con.execute("SELECT s.ts, s.price_mton FROM sales s JOIN names c ON c.id = s.collection "
                           "WHERE c.name = ? AND s.ts >= ? ORDER BY s.ts", (collection, int(since))).fetchall()
    return [(ts, Decimal(price) / 1000) for ts, price in rows]


def last(collection: str, model: str | None = None, backdrop: str | None = None,
         since: float = 0, limit: int = 100) -> list[Sale]:
    """Последние продажи, новые первыми: модели, фона или модели на этом фоне."""
    where, args = ["c.name = ?", "s.ts >= ?"], [collection, int(since)]
    for column, value in (("m.name", model), ("b.name", backdrop)):
        if value:
            where.append(f"{column} = ?")
            args.append(value)
    with closing(_connect()) as con:
        rows = con.execute(
            "SELECT s.number, s.price_mton, s.market, s.ts, m.name, b.name, y.name FROM sales s "
            "JOIN names c ON c.id = s.collection LEFT JOIN names m ON m.id = s.model "
            "LEFT JOIN names b ON b.id = s.backdrop LEFT JOIN names y ON y.id = s.symbol "
            f"WHERE {' AND '.join(where)} ORDER BY s.ts DESC LIMIT ?", (*args, limit)).fetchall()
    return [Sale(collection, number, Decimal(price) / 1000, MARKET_NAMES.get(market, "?"), ts, m, b, y)
            for number, price, market, ts, m, b, y in rows]


def typical(collection: str, since: float) -> dict[str, tuple[int, float]]:
    """Обычная цена продаж моделей («m|Zorro») и фонов («b|Black») коллекции: (сколько РАЗНЫХ подарков продано,
    средняя по счёту цена в GRAM). Один подарок, проданный десять раз, — это одна продажа (strike/fair.py)."""
    with closing(_connect()) as con:
        rows = con.execute("SELECT s.number, s.price_mton, m.name, b.name FROM sales s JOIN names c ON c.id = s.collection "
                           "LEFT JOIN names m ON m.id = s.model LEFT JOIN names b ON b.id = s.backdrop "
                           "WHERE c.name = ? AND s.ts >= ? ORDER BY s.price_mton DESC", (collection, int(since))).fetchall()
    seen: dict[str, dict[int, int]] = {}
    for number, price, model, backdrop in rows:                  # от дорогих к дешёвым: остаётся самая низкая цена подарка
        for key in (f"m|{model}" if model else "", f"b|{backdrop}" if backdrop else ""):
            if key:
                seen.setdefault(key, {})[number] = price
    return {k: (len(v), median_low(v.values()) / 1000) for k, v in seen.items()}


def past_asked(key: str) -> float:
    """Когда последний раз спрашивали прошлое (sales_past.py); 0 — никогда."""
    with closing(_connect()) as con:
        row = con.execute("SELECT at FROM past WHERE key = ?", (key,)).fetchone()
    return row[0] if row else 0


def past_done(key: str) -> None:
    with _writing() as con:
        con.execute("INSERT OR REPLACE INTO past VALUES (?, ?)", (key, int(time.time())))


def cleanup() -> int:
    """Убрать продажи старше KEEP_DAYS."""
    with _writing() as con:
        return con.execute("DELETE FROM sales WHERE ts < ?", (int(time.time() - tuning.SALES_KEEP_DAYS * DAY),)).rowcount


async def record(sale: Sale) -> None:
    """Одна продажа из ленты. Сбой записи ленту не останавливает."""
    try:
        await asyncio.to_thread(add, [sale])
    except Exception as e:
        rarely(log, "запись продажи", e)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        for x in last(*sys.argv[1:4], limit=30):
            print(time.strftime("%d.%m %H:%M", time.gmtime(x.ts)), f"#{x.number}", x.price, x.market, x.model, "·", x.backdrop)
    else:
        with closing(_connect()) as c:
            print(c.execute("SELECT COUNT(*), COUNT(model), datetime(MIN(ts), 'unixepoch') FROM sales").fetchone(),
                  f"{os.path.getsize(DB_PATH) / 1e6:.1f} МБ")
