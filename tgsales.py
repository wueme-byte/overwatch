"""Продажи маркета Telegram для истории продаж (sales.py), 25.12.2026.

Списка продаж Telegram не даёт. Но при каждой загрузке коллекции у нас есть её самые дешёвые лоты сейчас и в прошлый
раз: лот пропал, хотя по цене должен быть в списке, — его купили или сняли. Что именно, говорит сам Telegram: дата
последней продажи подарка. Так новых запросов за лотами нет, только один на пропавший лот, не чаще TG_SALES_GAP.

Продано «на Fragment» у Telegram значит «в блокчейне»: Loot Bag #4231 с такой пометкой купили на GetGems, та же
секунда уже была в истории. Эти продажи приносит GetGems, здесь их не пишем.

Цена: мы помним её у лота, но перед самой покупкой её могли снизить. Telegram называет, сколько заплатили, в валюте
аккаунта. У верных цен курс один и тот же (проба 25.12: 30.3–30.7 у 23 продаж из 25), поэтому сверяемся с обычным
курсом последних продаж, а если цена с ним не сходится — считаем её из заплаченного.
"""
import asyncio
import logging
import time
from decimal import Decimal
from statistics import median

import sales
from config import tuning
from fetchers.telegram import telegram_market
from logsetup import rarely
from models import Marketplace, NFTListing, Sale

log = logging.getLogger("Telegram")

RATES = "tg:sales:rates:{}"    # курсы последних продаж: заплачено / цена лота; {} — валюта
KEEP_RATES = 30
MIN_RATES = 5              # курсов меньше — цену проверить нечем, продажу не пишем
CLOSE = Decimal("0.03")    # цена и заплаченное расходятся не больше — цена верна
OLD = 6 * 3600             # с — прошлый список старше: цены в нём уже не те
QUEUE = 300                # больше не копим: сначала дешёвые, их и покупают
PAUSE = 60
_queue: dict[str, dict] = {}


def missing(before: list[dict], lots: list[NFTListing], now: float) -> list[dict]:
    """Лоты прошлого списка, которых нет в новом, хотя по цене они должны в нём быть.
    Дороже всех нынешних — не судим: список обрезан по числу лотов, а бывает и короче обычного (fetchers/telegram.py)."""
    if not lots:
        return []
    here = {x.nft_address for x in lots}
    edge = max(x.price_ton for x in lots)
    return [x for x in before if x["nft_address"] not in here and now - x["fetched_at"] < OLD
            and Decimal(x["price_ton"]) < edge]


def on_load(collection: str, before: list[dict], lots: list[NFTListing]) -> None:
    for x in sorted(missing(before, lots, time.time()), key=lambda x: Decimal(x["price_ton"])):
        if len(_queue) >= QUEUE:
            break
        _queue[x["nft_address"]] = {**x, "collection": collection}


def true_price(price: Decimal, paid: Decimal, rates: list[Decimal]) -> Decimal | None:
    """Цена продажи: та, что помним у лота, а если с заплаченным не сходится — из заплаченного. None — не проверить."""
    if len(rates) < MIN_RATES:
        return None
    by_paid = paid / median(rates)
    return price if abs(price / by_paid - 1) <= CLOSE else round(by_paid, 2)


async def ask_next(redis) -> None:
    """Спросить у Telegram про один пропавший лот; продан на его маркете — в историю."""
    addr = next(iter(_queue))
    info = await telegram_market.value_info(addr.removeprefix("tg:"))
    lot = _queue.pop(addr)
    if info["on_chain"] or not info["paid"] or not info["sold_at"] or info["sold_at"] < lot["fetched_at"]:
        return
    asked, paid, key = Decimal(lot["price_ton"]), Decimal(info["paid"]) / 100, RATES.format(info["currency"])
    price = true_price(asked, paid, [Decimal(x) for x in await redis.lrange(key, 0, -1)])
    await redis.lpush(key, str(paid / asked))
    await redis.ltrim(key, 0, KEEP_RATES - 1)
    if price is None:
        return
    traits = lot["attributes"]
    await sales.record(Sale(lot["collection"], int(lot["name"].rpartition("#")[2]), price, Marketplace.TELEGRAM.value,
                            info["sold_at"], traits.get("Model"), traits.get("Backdrop"), traits.get("Symbol")))
    log.info(f"продан на маркете Telegram: {lot['name']}, {price}" + (f" (просили {asked})" if price != asked else ""))


async def tgsales_loop(redis) -> None:
    while True:
        pause = tuning.TG_SALES_GAP
        if _queue and telegram_market.enabled:
            try:
                await ask_next(redis)
            except Exception as e:
                rarely(log, "продажи маркета Telegram", e)
                _queue.pop(next(iter(_queue)), None)       # не застреваем на одном лоте
                pause = PAUSE
        await asyncio.sleep(pause)
