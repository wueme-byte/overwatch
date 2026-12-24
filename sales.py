"""Последние продажи модели (14.12.2026, шаг 11 чек-листа улучшений инструментов).

Флор — это чей-то запрос, а продажа — настоящие деньги. В сообщении о лоте показываем, за сколько
эта модель недавно продавалась: «🧾 продажи Pink Crush: 14.2 · 13.9 · 14.5 GRAM» — так видно, что
находка правда дешевле рынка.

Без новых запросов к GetGems: продажи, о которых сервер и так узнаёт —
  * лента GetGems: лот пропал с пометкой «продан» (watch_lots._apply_events);
  * живая проверка карточек в Search: лот продан (live._remember_hidden).
Цена продажи — цена лота, по которой его купили. Ключ — подарок и модель («Myth Mask|Pink Crush»),
Redis zset, последние KEEP продаж за TTL.
"""
import logging
import time
from decimal import Decimal, InvalidOperation
from logsetup import rarely

log = logging.getLogger("Sales")

KEEP = 10
TTL = 30 * 86400
SHOW_MIN = 1          # 14.12: продажи одной модели редки (Loot Bags: 9 продаж на 100 событий, ни одной
                      # модели дважды) — показываем и одну, но с тем, как давно она была


def key(name: str | None, model: str | None) -> str | None:
    gift = (name or "").split(" #")[0].strip()
    return f"sales:{gift}|{model}" if gift and model else None


async def record(redis, name: str | None, model: str | None, price, ts: float | None = None) -> None:
    k = key(name, model)
    if not k or price in (None, ""):
        return
    ts = ts or time.time()
    try:
        pipe = redis.pipeline()
        pipe.zadd(k, {f"{price}|{int(ts)}": ts})
        pipe.zremrangebyrank(k, 0, -KEEP - 1)
        pipe.expire(k, TTL)
        await pipe.execute()
    except Exception as e:
        log.debug(f"продажа {k}: {e!r}")


async def recent(redis, name: str | None, model: str | None, n: int = 3) -> list[tuple[Decimal, float]]:
    """Последние n продаж модели [(цена, когда)], новые первыми; меньше SHOW_MIN — пусто."""
    k = key(name, model)
    if not k:
        return []
    try:
        raw = await redis.zrevrange(k, 0, n - 1)
    except Exception as e:
        rarely(log, "последние продажи", e)
        return []
    out = []
    for m in raw:
        price, _, ts = str(m).partition("|")
        try:
            out.append((Decimal(price), float(ts or 0)))
        except (InvalidOperation, ValueError):
            continue
    return out if len(out) >= SHOW_MIN else []
