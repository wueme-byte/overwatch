"""Bot Buy берёт самое дешёвое из того, что уже продаётся, и только потом ловит новое (26.12.2026).
Живой тест: заявка «до 9» купила новый лот за 8.95, хотя рядом продавались по 8.00."""
import json
import time
from dataclasses import replace
from types import SimpleNamespace as NS

import pytest

from models import Marketplace, NFTListing
from models.money import NANO
from strike.markets.base import Refused
from strike.markets.portals import Portals
from strike.prices import seal
from strike.shelf import SHELF_KEY, WANT_KEY, Shelf, pick, want
from vault.cashier import Cashier
from vault.ledger import Ledger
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


def second_desk(shop, cash=1000):
    """Вторая касса (GetGems): сама не ищет, лоты — из Search."""
    gg = FakeMarket()
    gg.name, gg.delivery_fee, gg.bal, gg.sellable, gg.checked = "getgems", NANO // 20, cash * NANO, True, []

    async def check(o):
        gg.checked.append(o.lot_id)
        return gg.sellable
    gg.check = check
    shop.m.searches = True
    shop.eng.markets["getgems"] = gg
    return gg


def on_shelf(shop, s, *lots):
    w = want(s, ["getgems"])
    shop.eng.shelf.data[s.id] = {"at": time.time(), "want": w, "lots": [vars(o) for o in lots]}


BOTH = ["portals", "getgems"]


@sync
async def test_compares_all_markets_with_delivery(shop):
    from decimal import Decimal as D
    gg = second_desk(shop)
    s = shop.order(9, markets=BOTH)
    shop.m.lots = [offer("8")]                                             # с доставкой 8.35
    r = Redis()
    await shop.eng.shelf.load(r, [s], shop.eng.markets)
    await shop.eng.sweep(s)
    assert s.id not in shop.eng._swept and shop.m.fired == []              # GetGems ещё не знаем — не торопимся
    w = json.loads(r[WANT_KEY])[0]
    assert w["markets"] == ["getgems"]
    lots = pick([lot("1", Marketplace.GETGEMS, D("8.2")), lot("2", Marketplace.GETGEMS, D("3"), currency="USDT"),
                 lot("3", Marketplace.MRKT, D("4")), lot("4", Marketplace.GETGEMS, D("5"), model="Zorro")], {**w, "models": ["Protein"]})
    assert [(o.market, o.lot_id, o.price) for o in lots] == [("getgems", "A1", "8.2")]
    r[SHELF_KEY.format(s.id)] = seal(json.dumps({"at": time.time(), "want": w, "lots": [vars(o) for o in lots]}))
    await shop.eng.shelf.load(r, [s], shop.eng.markets)
    await shop.eng.sweep(s)
    assert gg.fired == [("A1", "8.2")] and shop.m.fired == []              # 8.25 с доставкой против 8.35


@sync
async def test_silent_search_and_unsellable_lots(shop):
    gg = second_desk(shop)
    s = shop.order(9, markets=BOTH)
    shop.m.lots = [offer("8")]
    gg.sellable = False
    on_shelf(shop, s, offer("7", lot="G", market="getgems"))
    await shop.eng.sweep(s)
    assert gg.fired == [] and shop.m.fired == [("L1", "8")]                # GetGems не продаст — берём следующий
    s = shop.order(9, markets=BOTH)
    shop.m.lots = [offer("8.1", lot="L2")]
    shop.eng._since[s.id] = time.time() - 61                               # Search молчит минуту — выбираем без него
    await shop.eng.sweep(s)
    assert shop.m.fired[-1] == ("L2", "8.1")


@sync
async def test_small_gain_is_not_worth_moving_money(shop):
    gg = second_desk(shop, cash=0)
    s = shop.order(9, markets=BOTH)
    shop.m.lots = [offer("8")]                                             # 8.35 с доставкой, деньги здесь есть
    on_shelf(shop, s, offer("8.25", lot="G", market="getgems"))            # 8.30: выгода 0.05
    await shop.eng.sweep(s)
    assert shop.m.fired == [("L1", "8")] and gg.fired == []


@sync
async def test_new_lot_where_there_is_no_money_moves_it(shop):
    second_desk(shop, cash=0)
    s = shop.order(9, markets=BOTH)
    on_shelf(shop, s)
    await shop.eng.sweep(s)
    assert shop.eng.seat(s) == "portals"
    new = offer("7", lot="G", market="getgems")
    assert await shop.eng.on_offer(new) == "elsewhere" and shop.said == []
    await shop.eng.sweep(s)                                                # лота ещё нет в Search, но мы его запомнили
    assert shop.eng.seat(s) == "getgems" and shop.eng.need("portals") == 0 and shop.eng.need("getgems") > 0
    shop.eng._since[s.id] -= 301                                           # деньги не приехали за 5 минут
    shop.m.lots = [offer("8")]
    await shop.eng.sweep(s)
    assert shop.m.fired == [("L1", "8")]


@sync
async def test_money_travels_to_the_cheaper_market(tmp_path):
    """Деньги человека на Portals, дешевле — на GetGems: касса → казна → касса GetGems → покупка. Сверка сходится всё время."""
    from tests.test_strike import FakeChain
    led, chain, pt, gg = Ledger(str(tmp_path / "v.db")), FakeChain(), FakeMarket(), FakeMarket()
    c = Cashier(led, chain, markets={"portals": pt, "getgems": gg})
    shop = NS(eng=c.engine, m=pt)
    c.engine.markets["getgems"] = gg = second_desk(shop, cash=0)
    c.markets = c.engine.markets
    pt.keep, pt.bal, chain.bal, pt.lots, pt.asked, back = 2 * NANO, 12 * NANO, NANO, [], 0, []

    async def on_sale(_s, _cap):
        return []

    async def send_back(amount, to):
        back.append((amount, to))
        pt.bal -= amount
        return "R"
    pt.on_sale, pt.send_back = on_sale, send_back
    fund(led, 1, 10)
    fund(led, 2, 1)                                                        # чужой GRAM в казне — его не трогаем
    led.set_away("portals", {1: 10 * NANO})
    prices(c.engine, 8)
    led.add_strike(1, COL, 9 * NANO, markets=BOTH)
    c.engine.reload()
    s = c.engine.book.all()[0]
    cheap = offer("7", lot="G", market="getgems")
    on_shelf(shop, s, cheap)
    await c.engine.sweep(s)
    await c.pay()
    assert back == [(9 * NANO + gg.delivery_fee, "UQtreasury")] and chain.sent == []       # сначала — домой
    await c.pay()
    await c.check()
    assert len(back) == 1 and not c.halted()                               # в пути — второй раз не просим, сверка сходится
    chain.bal += back[0][0]
    await c._credit([{"hash": "x", "lt": 1, "amount": back[0][0] - NANO // 100, "sender": "0:" + "0" * 64, "comment": ""}])
    assert c.coming() == 0 and led.away("portals") == {1: 10 * NANO - back[0][0]} and led.balance(1) == 10 * NANO
    await c.pay()
    to, amount, _ = chain.sent[0]
    assert to == "UQportals" and amount == back[0][0]                      # фальшивая касса GetGems с тем же адресом
    chain.bal -= amount
    chain.seq += 1
    gg.bal += amount
    await c.pay()
    await c.check()
    assert not c.halted() and led.away("getgems") == {1: amount}
    await c.engine.sweep(s)
    assert gg.fired == [("G", "7")] and led.balance(1) == 10 * NANO - 7 * NANO - gg.delivery_fee


@sync
async def test_withdraw_brings_money_back_by_itself(tmp_path):
    from tests.test_strike import FakeChain
    led, chain, pt = Ledger(str(tmp_path / "v.db")), FakeChain(), FakeMarket()
    c = Cashier(led, chain, markets={"portals": pt})
    pt.keep, pt.bal, chain.bal, back = 2 * NANO, 12 * NANO, NANO // 10, []
    fund(led, 1, 10)
    led.set_away("portals", {1: 10 * NANO})
    led.set_wallet(1, "UQx", 0)
    led.request_withdraw(1, 5 * NANO, NANO // 100, "UQx", "r")

    async def refuse(amount, to):
        back.append(amount)
        raise Refused("no")
    pt.send_back = refuse
    await c.pay()
    await c.pay()
    assert len(back) == 1 and c.coming() == 0                              # отказ: сразу снова не просим

    async def lost(amount, to):
        back.append(amount)
        raise TimeoutError
    pt.send_back = lost
    led.set_state("back:portals", "0")
    await c.pay()
    await c.pay()
    assert len(back) == 2 and c.coming() == back[1]                        # ответа нет — могли уйти: ждём, не повторяем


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
