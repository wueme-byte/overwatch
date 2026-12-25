"""Продажи маркета Telegram (tgsales.py): кто пропал из списка и что ответил Telegram."""
import json
import time
from dataclasses import replace
from decimal import Decimal

import pytest

import live
import tgsales
from models import Marketplace
from tests.test_strike import sync


@pytest.fixture
def lot(make_listing):
    def make(n, price, ago=60):
        return make_listing(nft_address=f"tg:LootBag-{n}", name=f"Loot Bag #{n}", price_ton=Decimal(price),
                            marketplace=Marketplace.TELEGRAM, fetched_at=time.time() - ago)
    return make


def saved(*lots):
    return json.loads(json.dumps([vars(x) for x in lots], default=str))


def gone(before, lots):
    return [x["name"] for x in tgsales.missing(before, lots, time.time())]


def test_only_lots_that_must_be_in_the_list_are_missing(lot, monkeypatch):
    before = saved(lot(1, "5"), lot(2, "6"), lot(3, "9"), lot(4, "5", ago=7 * 3600))
    assert gone(before, [lot(2, "6")]) == ["Loot Bag #1", "Loot Bag #3"]     # список целый; №4 видели давно
    monkeypatch.setattr(tgsales, "MAX_LISTINGS", 2)
    assert gone(before, [lot(2, "6"), lot(7, "8")]) == ["Loot Bag #1"]       # дороже 8 — мог просто не влезть
    assert gone(before, []) == []                                            # пустой ответ — не распродажа


def test_price_cut_right_before_the_sale():
    rates = [Decimal("30.5")] * 5
    assert tgsales.true_price(Decimal("12"), Decimal(368), rates) == 12                      # сошлось — цена лота
    assert tgsales.true_price(Decimal("202.53"), Decimal(5132), rates) == Decimal("168.26")  # снизили перед покупкой
    assert tgsales.true_price(Decimal("12"), Decimal(368), rates[:4]) is None                # проверить нечем


@sync
async def test_only_market_sales_are_written(lot, monkeypatch):
    now, answers, kept, rates = time.time(), {}, [], ["30"] * 5

    class Redis:
        async def lrange(self, *a):
            return list(rates)

        async def lpush(self, key, value):
            assert key == "tg:sales:rates:UAH"
            rates.insert(0, value)

        async def ltrim(self, *a):
            pass

    async def info(slug):
        return {"sold_at": None, "paid": None, "currency": "UAH", "on_chain": False, "floor": 1, **answers[slug]}

    async def record(sale):
        kept.append(sale)
    monkeypatch.setattr(tgsales.telegram_market, "value_info", info)
    monkeypatch.setattr(tgsales.sales, "record", record)
    monkeypatch.setattr(tgsales, "_queue", {})
    answers.update({"LootBag-1": {"sold_at": now, "paid": 3000}, "LootBag-2": {"sold_at": now, "paid": 6000, "on_chain": True},
                    "LootBag-3": {}, "LootBag-4": {"sold_at": now - 9999, "paid": 12000},
                    "LootBag-5": {"sold_at": now, "paid": 12000}})
    lots = [replace(lot(n, str(n)), attributes={}) for n in range(1, 6)]
    lots[0].attributes.update({"Model": "Aero Swift", "Backdrop": "Onyx Black", "Symbol": "Star"})
    tgsales.on_load("Loot Bags", saved(*lots), [lot(9, "9")])
    while tgsales._queue:
        await tgsales.ask_next(Redis())
    assert [(s.collection, s.number, s.price, s.market, int(s.ts)) for s in kept] == [
        ("Loot Bags", 1, 1, "Telegram", int(now)), ("Loot Bags", 5, 4, "Telegram", int(now))]
    assert (kept[0].model, kept[0].backdrop, kept[0].symbol) == ("Aero Swift", "Onyx Black", "Star")
    assert len(rates) == 7                                                   # учимся только на своих продажах


@sync
async def test_absent_telegram_lot_is_not_called_sold(lot, make_listing, fake_redis):
    """25.12: дорогой лот Telegram не влез в копию — через 15 минут экран писал SOLD и прятал его у всех."""
    card = live._lot_info(lot(5, "1000"))
    crafted = {card["model"]}
    assert await live.live_status(fake_redis, [make_listing()], [card], crafted=crafted) == {}
