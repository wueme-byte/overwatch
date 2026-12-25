"""Сколько заработаешь, если купить лот и перепродать, — по настоящим продажам (25.12.2026).

Честная цена — меньшая из двух:
  * нижняя четверть недавних продаж модели: не средняя, потому что часть продаж завышена (накрутка, редкий фон);
  * следующий по цене лот той же модели: дороже него не продать.
Один подарок считаем один раз, по последней продаже: иначе его гоняют туда-сюда и рисуют цену.
Продажи берём за неделю, мало — за месяц; меньше SALES_MIN — цену не знаем и ничего не обещаем (None).

Замер 24.12.2026: из находок Under model 28 % при такой перепродаже дали бы минус. Поэтому Under model и
Arbitrage (CHECKED) о лоте без выгоды не пишут, а в сообщении видно, сколько выйдет после комиссии.
Rares, Black hunter и Numbers не считаем: их ценят не за модель.
"""
import asyncio
import logging
import time
from dataclasses import dataclass
from decimal import Decimal

import sales
import sales_past
from config import tuning
from logsetup import rarely
from models import NFTListing, Sale
from sales import DAY
from watch_match import LotIndex

log = logging.getLogger("Sales")

CHECKED = {"model", "arb"}                    # без выгоды — не пишем
SHOWN = CHECKED | {"sniper"}                  # у кого показываем «сколько заработаешь»
LAST = 200                                    # столько последних продаж модели смотрим


@dataclass(frozen=True)
class Resale:
    price: Decimal                            # за сколько реально продать
    profit: Decimal                           # что останется после комиссии, за вычетом цены лота


def fair_price(sold: list[Sale], next_lot: Decimal | None, now: float) -> Decimal | None:
    """sold — продажи модели, новые первыми."""
    for days in (7, 30):
        by_gift: dict[int, Decimal] = {}
        for s in sold:
            if now - s.ts <= days * DAY:
                by_gift.setdefault(s.number, s.price)
        if len(by_gift) >= tuning.SALES_MIN:
            quarter = sorted(by_gift.values())[(len(by_gift) - 1) // 4]
            return quarter if next_lot is None else min(quarter, next_lot)
    return None


def resale(price: Decimal, sold: list[Sale], next_lot: Decimal | None, now: float) -> Resale | None:
    fair = fair_price(sold, next_lot, now)
    return None if fair is None else Resale(fair, fair * tuning.FEE_PORTALS - price)


async def assess(collection: str, lots: list[NFTListing], idx: LotIndex) -> dict[str, Resale]:
    """Адрес лота → выгода. Нет в ответе — продаж мало или их не удалось узнать."""
    async def model_sales(model: str) -> list[Sale]:
        await sales_past.ensure(collection, model)
        return await asyncio.to_thread(sales.last, collection, model, None, now - 30 * DAY, LAST)

    now = time.time()
    models = sorted({lot.model for lot in lots if lot.model})
    try:
        sold = dict(zip(models, await asyncio.gather(*map(model_sales, models)), strict=True))
    except Exception as e:
        rarely(log, "проверка продажами", e)
        return {}
    out = {lot.nft_address: resale(lot.price_ton, sold[lot.model], idx.model_floor(lot), now) for lot in lots if lot.model}
    return {addr: r for addr, r in out.items() if r}
