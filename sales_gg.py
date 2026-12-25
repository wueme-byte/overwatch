"""Продажи GetGems для истории (sales.py), 25.12.2026.

Лента событий (events.py) даёт номер, точную цену и время, но не модель и фон. Их приносит поток изменений
(updates.py): проданный подарок в нём тоже появляется, уже со всеми признаками. Кто придёт первым, неизвестно,
поэтому помним и то и другое: признаки недавних подарков и продажи, которые их ждут. Обе ленты — в процессе api,
новых запросов к GetGems нет.
Прошлое, до первого дня, — sales_gg_past.py.
"""
import asyncio
import logging
import re
from collections import OrderedDict
from decimal import Decimal, InvalidOperation

import sales
from logsetup import rarely
from models import Marketplace, Sale

log = logging.getLogger("Sales")

KEEP = 5000                                   # адресов помним: минуты потока изменений
_traits: "OrderedDict[str, tuple]" = OrderedDict()      # адрес → (модель, фон, узор)
_waiting: "OrderedDict[str, tuple[str, int]]" = OrderedDict()   # адрес → (коллекция, номер): продажа без модели
_NUMBER = re.compile(r"#(\d+)\s*$")


def _put(memo: OrderedDict, key: str, value: tuple) -> None:
    memo[key] = value
    memo.move_to_end(key)
    while len(memo) > KEEP:
        memo.popitem(last=False)


def to_sale(ev: dict, collection: str, traits: tuple | None) -> Sale | None:
    """Событие sold → продажа; None — не за TON или без номера."""
    td = ev.get("typeData") or {}
    number = _NUMBER.search(ev.get("name") or "")
    if td.get("currency") != "TON" or not number:
        return None
    try:
        price = Decimal(str(td.get("price")))
    except InvalidOperation:
        return None
    auction = (td.get("saleDescription") or {}).get("type") == "telemintAuction"      # аукционы Fragment
    return Sale(collection, int(number.group(1)), price, (Marketplace.FRAGMENT if auction else Marketplace.GETGEMS).value,
                int(ev.get("timestamp") or 0) / 1000, *(traits or ()))


async def on_sold(ev: dict, collection: str) -> None:
    """Событие sold из ленты GetGems → история продаж."""
    addr = ev["address"]
    traits = _traits.get(addr)
    if sale := to_sale(ev, collection, traits):
        await sales.record(sale)
        if traits is None:
            _put(_waiting, addr, (collection, sale.number))


def traits_of(item: dict) -> tuple | None:
    """Подарок из ответа GetGems → (модель, фон, узор)."""
    a = {x.get("traitType"): x.get("value") for x in item.get("attributes") or []}
    return (a["Model"], a.get("Backdrop"), a.get("Symbol")) if a.get("Model") else None


async def on_item(item: dict) -> None:
    """Подарок из потока изменений: запомнить признаки; его продажа ждала их — дописать."""
    addr, traits = item.get("address"), traits_of(item)
    if not addr or not traits:
        return
    _put(_traits, addr, traits)
    if sold := _waiting.pop(addr, None):
        try:
            await asyncio.to_thread(sales.describe, *sold, *traits)
        except Exception as e:
            rarely(log, "признаки проданного", e)
