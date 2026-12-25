"""Продажи маркета Telegram (tgsales.py): кто пропал из списка и что ответил Telegram."""
import json
import time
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


@sync
async def test_trial_tells_market_sale_from_chain_and_removal(lot, monkeypatch):
    now, answers, kept = time.time(), {}, []

    class Redis:
        async def lpush(self, key, value):
            kept.append(json.loads(value))

        async def ltrim(self, *a):
            pass

    async def info(slug):
        return {"sold_at": None, "paid": None, "currency": "UAH", "on_chain": False, "floor": 1, **answers[slug]}
    monkeypatch.setattr(tgsales.telegram_market, "value_info", info)
    monkeypatch.setattr(tgsales, "_queue", {})
    answers.update({"LootBag-1": {"sold_at": now, "paid": 100}, "LootBag-2": {"sold_at": now, "on_chain": True},
                    "LootBag-3": {}, "LootBag-4": {"sold_at": now - 9999}})
    tgsales.on_load("Loot Bags", saved(*(lot(n, str(n)) for n in range(1, 5))), [lot(9, "9")])
    while tgsales._queue:
        await tgsales.ask_next(Redis())
    assert {x["name"][-1]: x["kind"] for x in kept} == {"1": "telegram", "2": "chain", "3": "none", "4": "none"}


@sync
async def test_absent_telegram_lot_is_not_called_sold(lot, make_listing, fake_redis):
    """25.12: дорогой лот Telegram не влез в копию — через 15 минут экран писал SOLD и прятал его у всех."""
    card = live._lot_info(lot(5, "1000"))
    crafted = {card["model"]}
    assert await live.live_status(fake_redis, [make_listing()], [card], crafted=crafted) == {}
