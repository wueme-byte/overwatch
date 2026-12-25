"""Autobuy не переплачивает (24.12.2026): лот сравнивается с тем, почём такие же ПРОДАЮТСЯ (strike/fair.py)."""
import asyncio
import json
import time
from decimal import Decimal

import pytest

import sales
from filters import cheapest_peers
from models.money import NANO
from sales import Sale
from strike.offer import Offer
from strike.prices import FAIR_KEY, PEERS_KEY, WANTED_KEY, collect, seal, unseal
from tests.test_strike import env, fund, offer, prices, sync  # noqa: F401

COL = "Hoarse Horses"


@sync
async def test_overpriced_lot_is_skipped_and_said_once(env):  # noqa: F811
    led, m, eng, said = env
    fund(led, 1, 5000)
    led.add_strike(1, COL, 1000 * NANO, qty=5)
    eng.reload()
    prices(eng, 10)
    assert await eng.on_offer(offer("900", lot="L1")) == "pricey"
    assert await eng.on_offer(offer("800", lot="L2")) == "pricey"
    assert m.fired == [] and led.balance(1) == 5000 * NANO
    assert len(said) == 1 and "SKIPPED" in said[0][1] and "10.00" in said[0][1]      # пишем раз в сутки
    assert await eng.on_offer(offer("20", lot="L3")) == "bought"                     # ровно вдвое — можно


@sync
async def test_rare_lot_compares_with_sales_of_same_model_or_backdrop(env):  # noqa: F811
    led, _m, eng, _ = env
    fund(led, 1, 5000)
    led.add_strike(1, COL, 1000 * NANO, qty=5)
    eng.reload()
    prices(eng, 10, sold={"m|Protein": (3, 200), "b|Black": (9, 150)})
    assert await eng.on_offer(offer("350", lot="L1")) == "bought"                                  # модель продают по 200
    assert await eng.on_offer(offer("290", lot="L2", model="Plain", backdrop="Black")) == "bought"  # фон — по 150
    assert await eng.on_offer(offer("290", lot="L3", model="Plain")) == "pricey"


@sync
async def test_asked_prices_alone_prove_nothing(env):  # noqa: F811
    """Атака аудита 26.12: два своих лота редкой модели по 1000 — и третий «жертве» за 1400 при флоре 10."""
    led, m, eng, _ = env
    fund(led, 1, 5000)
    led.add_strike(1, COL, 1400 * NANO)
    eng.reload()
    asks = {"m|Protein": [["Hoarse Horse #2", "1000"], ["Hoarse Horse #3", "1000"]]}
    prices(eng, 10, asks=asks)
    assert await eng.on_offer(offer("1400")) == "pricey"
    prices(eng, 10, sold={"m|Protein": (2, 1000)}, asks=asks)                        # двух продаж мало
    assert await eng.on_offer(offer("1400")) == "pricey" and m.fired == []


@sync
async def test_cheaper_lot_on_sale_beats_old_sales(env):  # noqa: F811
    led, _m, eng, _ = env
    fund(led, 1, 5000)
    led.add_strike(1, COL, 1000 * NANO)
    eng.reload()
    prices(eng, 10, sold={"m|Protein": (5, 200)}, asks={"m|Protein": [["Hoarse Horse #1", "5"], ["Hoarse Horse #7", "30"]]})
    assert eng.fair.similar(offer("9")) == 30 * NANO                                 # #1 — сам этот лот, не в счёт


@sync
async def test_no_or_old_prices_no_purchase(env):  # noqa: F811
    led, m, eng, said = env
    fund(led, 1, 50)
    led.add_strike(1, COL, 12 * NANO)
    eng.reload()
    prices(eng, None)
    assert await eng.on_offer(offer("10")) == "pricey"
    prices(eng, 10, at=time.time() - 3600)
    assert await eng.on_offer(offer("10")) == "pricey" and m.fired == [] and said == []


def test_typical_price_counts_gifts_not_sales(monkeypatch, tmp_path):
    monkeypatch.setattr(sales, "DB_PATH", str(tmp_path / "s.db"))
    now = time.time()
    market = next(iter(sales.MARKET_CODES))
    sales.add([Sale(COL, 1, Decimal("900"), market, now - i, "Protein", "Black", None) for i in range(5)]      # один подарок сам себе
              + [Sale(COL, 2, Decimal("10"), market, now, "Protein", "Red", None),
                 Sale(COL, 3, Decimal("12"), market, now, "Protein", "Red", None)])
    got = sales.typical(COL, now - 86400)
    assert got == {"m|Protein": (3, 12.0), "b|Black": (1, 900.0), "b|Red": (2, 10.0)}


def test_prices_travel_sealed(env, make_listing, monkeypatch, tmp_path):  # noqa: F811
    led, _m, eng, _ = env
    monkeypatch.setattr(sales, "DB_PATH", str(tmp_path / "s.db"))
    led.add_strike(1, COL, 12 * NANO)
    eng.reload()
    lots = [make_listing(uid=f"g:{i}", nft_address=f"a{i}", name=f"Hoarse Horse #{i}", model="Protein",
                         price_ton=Decimal(p), attributes={"Backdrop": "Black"}) for i, p in enumerate(("9", "7", "8", "6"), 1)]
    got = cheapest_peers(lots)
    assert [p for _, p in got["m|Protein"]] == ["6", "7", "8"] == [p for _, p in got["b|Black"]]

    class R:
        kv = {}

        async def hget(self, k, f):
            return {"Hoarse Horses": "6"}.get(f)

        async def hgetall(self, k):
            return {"Hoarse Horses": "6"} if k == "nft:floor" else (
                {n: json.dumps(v) for n, v in got.items()} if k == PEERS_KEY.format(COL) else {})

        async def get(self, k): return self.kv.get(k)

        async def set(self, k, v, ex=None): self.kv[k] = v
    r = R()
    r.kv[FAIR_KEY.format(COL)] = seal(json.dumps(asyncio.run(collect(r, COL))))
    asyncio.run(eng.load_prices(r))
    assert eng.floors == {"hoarse horses": 6 * NANO} and json.loads(r.kv[WANTED_KEY]) == [COL]
    assert eng.fair.similar(offer("9")) == 6 * NANO
    r.kv[FAIR_KEY.format(COL)] = r.kv[FAIR_KEY.format(COL)].replace('"6"', '"600"')      # подменили цену в Redis
    asyncio.run(eng.load_prices(r))
    assert eng.fair.similar(offer("9")) == 6 * NANO


def test_forged_offer_is_not_opened():
    raw = Offer("portals", "JUNK", "90", "Hoarse Horse #1", COL).dumps()
    assert unseal(seal(raw)) == raw
    for bad in (raw, "x." + raw, seal(raw).replace("JUNK", "MINE"), "", None):
        with pytest.raises(ValueError):
            unseal(bad)
