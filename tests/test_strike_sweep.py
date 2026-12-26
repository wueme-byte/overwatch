"""Bot Buy берёт самое дешёвое из того, что уже продаётся, и только потом ловит новое (26.12.2026).
Живой тест: заявка «до 9» купила новый лот за 8.95, хотя рядом продавались по 8.00."""
import json
import time
from dataclasses import replace
from types import SimpleNamespace as NS

import pytest

from models import Marketplace, NFTListing
from models.money import NANO
from strike.markets.portals import Portals
from strike.prices import seal
from strike.shelf import SHELF_KEY, WANT_KEY, Shelf, pick, want
from tests.test_strike import FakeMarket, env, fund, offer, prices, sync  # noqa: F401

COL = "Hoarse Horses"


@pytest.fixture
def shop(env):  # noqa: F811
    led, m, eng, said = env
    eng.reload = eng.plain_reload
    m.lots, m.bal, m.asked = [], 1000 * NANO, 0

    async def on_sale(s, cap):
        m.asked += 1
        if isinstance(m.lots, Exception):
            raise m.lots
        return [o for o in m.lots if o.price_nano <= cap]
    m.on_sale = on_sale
    fund(led, 1, 100)

    def order(price=9, **kw):
        sid = led.add_strike(1, COL, int(price * NANO), **kw)
        eng.reload()
        return next(s for s in eng.book.all() if s.id == sid)
    prices(eng, 8)
    return NS(led=led, m=m, eng=eng, said=said, order=order)


@sync
async def test_takes_cheapest_on_sale_not_first_new(shop):
    s = shop.order(9)
    shop.m.lots = [offer("8.5", lot="B"), offer("8", lot="A"), offer("8.9", lot="C")]
    assert await shop.eng.on_offer(offer("8.95", lot="NEW")) is None       # ещё не смотрели, что продаётся
    await shop.eng.sweep(s)
    assert shop.m.fired == [("A", "8")] and s.left == 0


@sync
async def test_nothing_on_sale_then_new_one_is_taken_at_once(shop):
    s = shop.order(9)
    await shop.eng.sweep(s)
    asked = shop.m.asked
    assert await shop.eng.on_offer(offer("8.95", lot="NEW")) == "bought" and shop.m.asked == asked   # без лишних вопросов


@sync
async def test_several_and_taken_by_others(shop):
    s = shop.order(9, qty=2)
    shop.m.lots = [offer(p, lot=p) for p in ("8", "8.1", "8.2", "8.3")]
    plain = shop.m.buy

    async def buy(lot, price):
        shop.m.ok = lot != "8.1"
        return await plain(lot, price)
    shop.m.buy = buy
    await shop.eng.sweep(s)
    assert [x for x, _ in shop.m.fired] == ["8", "8.1", "8.2"] and s.left == 0


@sync
async def test_filters_pricey_and_chain_are_respected(shop):
    s = shop.order(100, models=["Protein"], skip_chain=True)
    shop.m.lots = [offer("5", lot="other", model="Zorro"), replace(offer("6", lot="chain"), onchain=True), offer("90", lot="pricey")]
    await shop.eng.sweep(s)
    assert shop.m.fired == [] and shop.said == [] and s.id in shop.eng._swept


@sync
async def test_waits_for_prices_and_for_desk_money(shop):
    s = shop.order(9)
    shop.m.lots = [offer("8")]
    shop.eng.fair.data.clear()
    await shop.eng.sweep(s)
    assert s.id not in shop.eng._swept                                     # не с чем сравнить — повторим
    prices(shop.eng, 8)
    shop.m.bal = NANO
    await shop.eng.sweep(s)
    assert s.id not in shop.eng._swept and shop.m.fired == [] and shop.said == []    # деньги ещё едут, владельца не будим
    shop.m.bal = 50 * NANO
    await shop.eng.sweep(s)
    assert shop.m.fired == [("L1", "8")]


@sync
async def test_market_silent_does_not_block_order_forever(shop):
    s = shop.order(9)
    shop.m.lots = TimeoutError()
    for left in (True, True, False):
        await shop.eng.sweep(s)
        assert (s.id not in shop.eng._swept) is left
    assert await shop.eng.on_offer(offer("8.5")) == "bought"


@sync
async def test_paused_order_looks_again_when_resumed(shop):
    s = shop.order(9)
    await shop.eng.sweep(s)
    shop.led.set_strike_active(1, s.id, False)
    shop.eng.reload()
    shop.led.set_strike_active(1, s.id, True)
    shop.eng.reload()
    assert s.id not in shop.eng._swept


# ── все маркеты: то, что знает Search ──
class Redis(dict):
    async def get(self, k):
        return dict.get(self, k)

    async def set(self, k, v, ex=None):
        self[k] = v


def lot(name, market, price, model="Protein", currency="TON"):
    return NFTListing(uid=name, name=name, collection_name=COL, collection_address="C", nft_address="A" + name, price_nano=0,
                      price_ton=price, price_usd=None, marketplace=market, listing_url="", image_url=None, fetched_at=0,
                      model=model, currency=currency)


@sync
async def test_compares_all_markets_with_delivery(shop):
    from decimal import Decimal as D
    gg = FakeMarket()
    gg.name, gg.delivery_fee, gg.bal = "getgems", NANO // 20, 1000 * NANO
    shop.m.searches = True
    shop.eng.markets["getgems"] = gg
    s = shop.order(9, markets=["portals", "getgems"])
    shop.m.lots = [offer("8")]                                             # с доставкой 8.35
    r = Redis()
    await shop.eng.shelf.load(r, [s], shop.eng.markets)
    await shop.eng.sweep(s)
    assert s.id not in shop.eng._swept and shop.m.fired == []              # GetGems ещё не знаем — не торопимся
    w = json.loads(r[WANT_KEY])[0]
    lots = pick([lot("1", Marketplace.GETGEMS, D("8.2")), lot("2", Marketplace.GETGEMS, D("3"), currency="USDT"),
                 lot("3", Marketplace.MRKT, D("4")), lot("4", Marketplace.GETGEMS, D("5"), model="Zorro")], {**w, "models": ["Protein"]})
    assert [(o.market, o.lot_id, o.price) for o in lots] == [("getgems", "A1", "8.2")]
    r[SHELF_KEY.format(s.id)] = seal(json.dumps({"at": time.time(), "want": w, "lots": [vars(o) for o in lots]}))
    await shop.eng.shelf.load(r, [s], shop.eng.markets)
    await shop.eng.sweep(s)
    assert gg.fired == [("A1", "8.2")] and shop.m.fired == []              # 8.25 с доставкой против 8.35


@sync
async def test_forged_and_old_shelf_are_ignored():
    s, r, sh = NS(id=1, collection=COL, models=[], backdrops=[], markets=["getgems"]), Redis(), Shelf()
    d = {"at": time.time(), "want": want(s, ["getgems"]), "lots": []}
    r[SHELF_KEY.format(1)] = "0" * 64 + "." + json.dumps(d)
    await sh.load(r, [s], {"getgems": FakeMarket()})
    assert sh.of(s, "getgems") is None
    r[SHELF_KEY.format(1)] = seal(json.dumps({**d, "at": time.time() - 999}))
    await sh.load(r, [s], {"getgems": FakeMarket()})
    assert sh.of(s, "getgems") is None


@sync
async def test_portals_search():
    p, asked = Portals("k"), []

    async def call(_method, path, **kw):
        if path == "/collections/preview":
            return {"collections": [{"id": "c1", "name": "Hoarse Horse", "short_name": "hoarsehorse"}]}
        asked.append(kw["params"])
        one = {"id": "x", "name": "Hoarse Horse", "external_collection_number": 7, "price": "7.98", "status": "listed",
               "import_source": "onchain", "attributes": [{"type": "model", "value": "Protein"}, {"type": "backdrop", "value": "Black"}]}
        return {"results": [one, {**one, "is_owned": True}, {**one, "status": "unlisted"}]}
    p._call = call
    got = await p.on_sale(NS(collection=COL, models=["Protein", "Zorro"], backdrops=["Black"], skip_chain=False), 9 * NANO)
    assert [(o.lot_id, o.price, o.gift, o.model, o.backdrop, o.onchain) for o in got] == [
        ("x", "7.98", "Hoarse Horse #7", "Protein", "Black", True)]
    assert asked[0]["collection_id"] == "c1" and asked[0]["max_price"] == "9" and asked[0]["filter_by_models"] == "Protein,Zorro"


@sync
async def test_portals_search_goes_on_past_onchain_lots():
    p, pages = Portals("k"), []
    p._cols = {"hoarse horse": "c1", "hoarsehorse": "c1"}

    async def call(_method, _path, **kw):
        pages.append(kw["params"]["offset"])
        return {"results": [{"id": f"{len(pages)}-{i}", "name": "Hoarse Horse", "external_collection_number": i, "price": "8",
                             "status": "listed", "import_source": "onchain" if len(pages) == 1 else "user_bot"} for i in range(50)]}
    p._call = call
    s = NS(collection=COL, models=[], backdrops=[], skip_chain=True)
    assert any(not o.onchain for o in await p.on_sale(s, 9 * NANO)) and pages == ["0", "50"]
    pages.clear()
    await p.on_sale(NS(collection=COL, models=[], backdrops=[], skip_chain=False), 9 * NANO)
    assert pages == ["0"]


def test_best_price_on_each_market():
    from decimal import Decimal as D

    from routes.listings import _best
    lots = [lot("1", Marketplace.PORTALS, D("8")), lot("2", Marketplace.MRKT, D("7.9")), lot("3", Marketplace.PORTALS, D("7.98")),
            lot("4", Marketplace.GETGEMS, D("1"), currency="USDT")]
    assert list(_best(lots).items()) == [("MRKT", "7.9"), ("Portals", "7.98")]
