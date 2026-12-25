"""Продажи маркета Telegram для истории продаж — пока ПРОБА (25.12.2026): копим ответы, в историю не пишем.

Списка продаж Telegram не даёт. Но при каждой загрузке коллекции у нас есть её самые дешёвые лоты сейчас и в прошлый
раз: лот пропал, хотя по цене должен быть в списке, — его купили или сняли. Что именно, говорит сам Telegram: дата
последней продажи подарка. Так новых запросов за лотами нет, только один на пропавший лот, не чаще TG_SALES_GAP.

Продано «на Fragment» у Telegram значит «в блокчейне»: Loot Bag #4231 с такой пометкой купили на GetGems, та же
секунда уже была в истории. Эти продажи приносит GetGems, здесь их не считаем.

Проба отвечает на два вопроса: сколько таких продаж и верна ли цена, которую мы помним у лота (Telegram называет цену
в валюте аккаунта; у верных цен отношение paid / price одинаковое). Ответы — в Redis, список TRIAL.
"""
import asyncio
import json
import logging
import time
from decimal import Decimal

from config import tuning
from fetchers.telegram import MAX_LISTINGS, telegram_market
from logsetup import rarely
from models import NFTListing

log = logging.getLogger("Telegram")

TRIAL = "tg:sales:trial"
KEEP = 2000                # ответов пробы храним
OLD = 6 * 3600             # с — прошлый список старше: цены в нём уже не те
QUEUE = 300                # больше не копим: сначала дешёвые, их и покупают
PAUSE = 60
_queue: dict[str, dict] = {}


def missing(before: list[dict], lots: list[NFTListing], now: float) -> list[dict]:
    """Лоты прошлого списка, которых нет в новом, хотя по цене они должны в нём быть."""
    if not lots:
        return []
    here = {x.nft_address for x in lots}
    edge = max(x.price_ton for x in lots) if len(lots) >= MAX_LISTINGS else None
    return [x for x in before if x["nft_address"] not in here and now - x["fetched_at"] < OLD
            and (edge is None or Decimal(x["price_ton"]) < edge)]


def on_load(collection: str, before: list[dict], lots: list[NFTListing]) -> None:
    for x in sorted(missing(before, lots, time.time()), key=lambda x: Decimal(x["price_ton"])):
        if len(_queue) >= QUEUE:
            break
        _queue[x["nft_address"]] = {"collection": collection, "name": x["name"], "price": x["price_ton"],
                                    "seen": x["fetched_at"], "gone": time.time()}


async def ask_next(redis) -> None:
    addr = next(iter(_queue))
    info = await telegram_market.value_info(addr.removeprefix("tg:"))
    lot = _queue.pop(addr)
    kind = "none" if not info["sold_at"] or info["sold_at"] < lot["seen"] else "chain" if info["on_chain"] else "telegram"
    await redis.lpush(TRIAL, json.dumps({**lot, **info, "kind": kind}))
    await redis.ltrim(TRIAL, 0, KEEP - 1)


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
