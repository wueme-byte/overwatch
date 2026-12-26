"""Средняя цена продаж такого подарка — по настоящим продажам (26.12.2026; до этого — resale.py).

Флор — это чего продавцы просят, а не сколько платят: 26.12.2026 Rares прислал «−20% от флора модели» о лоте
за 120, а продавали такие за 80–95. Поэтому в сообщении видно среднюю цену продаж, а явно плохое (дороже неё на BAD_OVER)
не присылаем. Выгоду НЕ обещаем и остальное не режем (решение владельца): бот показывает интересные варианты.

Средняя цена — середина (медиана) LAST_GIFTS последних продаж модели, каждая с поправкой на то, как с тех пор
изменился рынок коллекции (level). Проверено 26.12.2026 на 178 тыс. продаж: обычная ошибка 4.8 % против 7.5 %
у прежней формулы (нижняя четверть без поправки), у моделей реже 1 % — 7.1 % против 13.5 %.
Один подарок считаем один раз: иначе его гоняют туда-сюда и рисуют цену. Чёрный фон стоит в разы дороже:
такой лот сравниваем только с чёрными, остальные — только с нечёрными.
"""
import asyncio
import logging
import time
from bisect import bisect_left
from dataclasses import dataclass
from decimal import Decimal
from statistics import median

import sales
import sales_past
from config import tuning
from logsetup import rarely
from models import NFTListing, Sale
from sales import DAY
from watch_match import BLACKS

log = logging.getLogger("Sales")

CHECKED = {"model", "arb", "rares"}           # явно плохое не присылаем
SHOWN = CHECKED | {"sniper"}                  # у кого показываем обычную цену
LAST = 200                                    # столько последних продаж модели смотрим
LAST_GIFTS = 9                                # …и по стольким разным подаркам считаем цену
MONTH = 30 * DAY
LEVEL_DAYS, LEVEL_MIN, LEVEL_LAST = 2, 8, 150      # уровень рынка: продажи коллекции за 2 дня, не меньше 8


@dataclass(frozen=True)
class Usual:
    price: Decimal | None                     # средняя цена продаж; None — продаж мало, не знаем
    week: int = 0                             # сколько таких продали за неделю

    def over(self, price: Decimal) -> Decimal | None:
        """На сколько лот дороже обычной цены: 0.2 — на 20 %, меньше нуля — дешевле."""
        return (price - self.price) / self.price if self.price else None


def _low(prices: list[Decimal], part: float) -> Decimal:
    return sorted(prices)[int((len(prices) - 1) * part)]


def level(points: list[tuple[int, Decimal]], at: float) -> Decimal | None:
    """Почём шла коллекция к моменту at: нижняя четверть продаж за LEVEL_DAYS. points — (время, цена), старые первыми."""
    lo, hi = bisect_left(points, at - LEVEL_DAYS * DAY, key=lambda p: p[0]), bisect_left(points, at, key=lambda p: p[0])
    prices = [p for _, p in points[max(lo, hi - LEVEL_LAST):hi]]
    return _low(prices, .25) if len(prices) >= LEVEL_MIN else None


def usual(sold: list[Sale], points: list[tuple[int, Decimal]], now: float) -> Usual:
    """sold — продажи таких же подарков, новые первыми."""
    gifts: dict[int, Sale] = {}
    for s in sold:
        if now - s.ts <= MONTH:
            gifts.setdefault(s.number, s)
    recent = list(gifts.values())
    today, prices = level(points, now), []
    for s in recent[:LAST_GIFTS]:
        then = level(points, s.ts)
        # рынок не посчитать (продаж коллекции мало) — цена как есть; поправка не больше чем вдвое
        prices.append(s.price * min(Decimal(2), max(Decimal("0.5"), today / then)) if today and then else s.price)
    return Usual(median(prices) if len(prices) >= tuning.SALES_MIN else None,
                 sum(now - s.ts <= 7 * DAY for s in recent))


def is_black(backdrop: str | None) -> bool:
    return backdrop in BLACKS


def alike(sold: list[Sale], backdrop: str | None) -> list[Sale]:
    """Продажи, с которыми лот честно сравнивать: чёрный фон — с чёрными, остальные — с нечёрными."""
    return [s for s in sold if is_black(s.backdrop) == is_black(backdrop)]


async def assess(collection: str, lots: list[NFTListing]) -> dict[str, Usual]:
    """Адрес лота → обычная цена. Не вышло узнать — пусто: сообщение уйдёт без неё."""
    async def model_sales(model: str) -> list[Sale]:
        await sales_past.ensure(collection, model)
        return await asyncio.to_thread(sales.last, collection, model, None, now - MONTH, LAST)

    now = time.time()
    models = sorted({lot.model for lot in lots if lot.model})
    try:
        sold = dict(zip(models, await asyncio.gather(*map(model_sales, models)), strict=True))
        points = await asyncio.to_thread(sales.points, collection, now - MONTH - LEVEL_DAYS * DAY)
    except Exception as e:
        rarely(log, "обычная цена по продажам", e)
        return {}
    return {lot.nft_address: usual(alike(sold[lot.model], lot.attributes.get("Backdrop")), points, now)
            for lot in lots if lot.model}


def bad(price: Decimal, u: Usual | None) -> bool:
    """Явно плохой вариант: такие продают заметно дешевле. Не знаем цену — не плохой."""
    over = u.over(price) if u else None
    return over is not None and over > tuning.BAD_OVER
