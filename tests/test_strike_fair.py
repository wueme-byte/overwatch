"""Autobuy не переплачивает (24.12.2026): лот сравнивается с другими такими же (strike/fair.py)."""
import asyncio
import json
from decimal import Decimal

from filters import cheapest_peers
from models.money import NANO
from strike.fair import PEERS_KEY, WANTED_KEY
from tests.test_strike import env, fund, offer, sync  # noqa: F401

COL = "Hoarse Horses"


def peers(eng, **lots):
    eng.fair.put(COL, {k.replace("_", "|", 1): json.dumps(v) for k, v in lots.items()})


@sync
async def test_overpriced_lot_is_skipped_and_said_once(env):  # noqa: F811
    led, m, eng, said = env
    fund(led, 1, 5000)
    led.add_strike(1, COL, 1000 * NANO, qty=5)
    eng.reload()
    eng.floors = {"hoarse horses": 10 * NANO}
    assert await eng.on_offer(offer("900", lot="L1")) == "pricey"
    assert await eng.on_offer(offer("800", lot="L2")) == "pricey"
    assert m.fired == [] and led.balance(1) == 5000 * NANO
    assert len(said) == 1 and "SKIPPED" in said[0][1] and "10.00" in said[0][1]      # пишем раз в сутки
    assert await eng.on_offer(offer("20", lot="L3")) == "bought"                     # ровно вдвое — можно


@sync
async def test_rare_lot_compares_with_same_model_or_backdrop(env):  # noqa: F811
    led, _m, eng, _ = env
    fund(led, 1, 5000)
    led.add_strike(1, COL, 1000 * NANO, qty=5)
    eng.reload()
    eng.floors = {"hoarse horses": 10 * NANO}
    peers(eng, m_Protein=[["Hoarse Horse #5", "200"]], b_Black=[["Hoarse Horse #6", "150"]])
    assert await eng.on_offer(offer("350", lot="L1")) == "bought"                                  # модель от 200
    assert await eng.on_offer(offer("290", lot="L2", model="Plain", backdrop="Black")) == "bought"  # фон от 150
    assert await eng.on_offer(offer("290", lot="L3", model="Plain")) == "pricey"


@sync
async def test_lot_is_not_compared_with_itself(env):  # noqa: F811
    led, _m, eng, _ = env
    fund(led, 1, 5000)
    led.add_strike(1, COL, 1000 * NANO)
    eng.reload()
    eng.floors = {"hoarse horses": 10 * NANO}
    peers(eng, m_Protein=[["Hoarse Horse #1", "900"]])       # единственный «такой же» — сам этот лот
    assert await eng.on_offer(offer("900")) == "pricey"


@sync
async def test_no_prices_no_purchase(env):  # noqa: F811
    led, m, eng, said = env
    fund(led, 1, 50)
    led.add_strike(1, COL, 12 * NANO)
    eng.reload()
    eng.floors = {}
    assert await eng.on_offer(offer("10")) == "pricey" and m.fired == [] and said == []


def test_prices_come_from_collection_copy(env, make_listing):  # noqa: F811
    led, _m, eng, _ = env
    led.add_strike(1, COL, 12 * NANO)
    eng.reload()
    lots = [make_listing(uid=f"g:{i}", nft_address=f"a{i}", name=f"Hoarse Horse #{i}", model="Protein",
                         price_ton=Decimal(p), attributes={"Backdrop": "Black"}) for i, p in enumerate(("9", "7", "8", "6"), 1)]
    got = cheapest_peers(lots)
    assert [p for _, p in got["m|Protein"]] == ["6", "7", "8"] == [p for _, p in got["b|Black"]]

    class R:
        kv = {}

        async def hgetall(self, k):
            return {"Hoarse Horses": "6"} if k == "nft:floor" else (
                {n: json.dumps(v) for n, v in got.items()} if k == PEERS_KEY.format(COL) else {})

        async def set(self, k, v, ex=None): self.kv[k] = v
    asyncio.run(eng.load_prices(R()))
    assert eng.floors == {"hoarse horses": 6 * NANO} and json.loads(R.kv[WANTED_KEY]) == [COL]
    assert eng.fair.similar(offer("9"), eng.floors["hoarse horses"]) == 6 * NANO
