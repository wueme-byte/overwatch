"""Strike: книга, движок (покупка, перехват, очередь, деньги, повтор), касса площадки, сверка."""
import asyncio
import functools
import itertools
import json
import time
from datetime import UTC, datetime

import aiohttp
import pytest

from strike.book import Book, Strike
from strike.engine import Engine
from strike.markets.base import Delivery, Fill, Market
from strike.markets.portals import PortalsError
from strike.offer import Offer
from vault.cashier import Cashier
from models.money import NANO
from vault.ledger import Ledger


def sync(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        return asyncio.run(fn(*a, **kw))
    return wrapper


def offer(price="10", model="Protein", backdrop="Cappuccino", lot="L1", col="Hoarse Horses", market="portals"):
    return Offer(market=market, lot_id=lot, price=price, gift="Hoarse Horse #1", collection=col,
                 model=model, backdrop=backdrop, listed_at=time.time() - 3)


class FakeMarket(Market):
    name = "portals"

    def __init__(self, ok=True, reason="taken"):
        self.delivery_fee = 35 * NANO // 100
        self.ok, self.reason = ok, reason
        self.onchain = False                        # подарок в блокчейне — нужен TON-кошелёк
        self.unsure, self.really = False, False     # ответ потерялся; купилось ли на самом деле
        self.fired, self.delivered, self.bal, self.deposits = [], [], 0, 0

    async def buy(self, lot_id, price):
        self.fired.append((lot_id, price))
        return Fill(True, gift_id="G-" + lot_id, spent=int(float(price) * NANO)) if self.ok else Fill(False, self.reason, unsure=self.unsure)

    async def bought(self, lot_id, since):
        return self.really

    async def deliver(self, gift_id, uid, wallet=None, gift=""):
        if self.onchain and not wallet:
            return Delivery(False, reason="no_wallet")
        self.delivered.append((gift_id, uid))
        return Delivery(True, ref="W1")

    async def balance(self):
        return self.bal

    async def funds(self):
        return self.bal

    async def deposit_target(self):
        self.deposits += 1
        return ("UQportals", f"dep-{self.deposits}")


def prices(eng, floor, sold=None, asks=None, col="Hoarse Horses", at=None):
    """Что api знает о ценах: флор; sold — {«m|модель»: (сколько продано, обычная цена)}; asks — {ключ: [[подарок, цена]]}."""
    eng.fair.put(json.dumps({"at": at or time.time(), "col": col.lower(), "floor": floor and str(floor),
                             "sold": sold or {}, "peers": asks or {}}))


@pytest.fixture
def env(tmp_path):
    led = Ledger(str(tmp_path / "v.db"))
    m = FakeMarket()
    said = []

    async def tell(uid, text):
        said.append((uid, text))

    async def alarm(*a, **k):
        said.append(("alarm", a[1] if len(a) > 1 else ""))
    eng = Engine(led, {"portals": m}, tell, alarm, lambda: False)
    eng.floors = {"hoarse horses": 100 * NANO}
    plain = eng.reload

    def reload():                                   # заявки уже просмотрели, что продаётся (сам просмотр — test_strike_sweep.py)
        plain()
        eng._swept = {s.id: time.time() for s in eng.book.all()}
    eng.reload, eng.plain_reload = reload, plain
    prices(eng, 100)                                # есть с чем сравнить цену (strike/fair.py)
    return led, m, eng, said


def fund(led, uid, grams):
    led.credit_deposit(f"d{uid}-{grams}-{time.time()}", led.account(uid)["code"], int(grams * NANO), "UQx")


# ── книга ──
def _shots(led, result: str) -> int:
    """Сколько выстрелов кончились этим результатом."""
    return led.db.execute("SELECT COUNT(*) n FROM shots WHERE result LIKE ?", (result + "%",)).fetchone()["n"]


def test_book_filters_and_queue():
    b = Book()
    b.load([Strike(2, 7, "Hoarse Horses", 12 * NANO, created=2.0),
            Strike(1, 8, "hoarse horses", 12 * NANO, models=["protein"], created=1.0),
            Strike(3, 9, "Hoarse Horses", 5 * NANO, created=0.5),
            Strike(4, 9, "Hoarse Horses", 50 * NANO, backdrops=["Black"], created=0.1)])
    assert [s.id for s in b.match(offer("10"))] == [1, 2]         # дешевле 10 и не тот фон — мимо; очередь по времени
    assert [s.id for s in b.match(offer("10", model="Other"))] == [2]
    assert b.match(offer("10", col="Plush Pepes")) == []
    assert b.match(offer("10", market="mrkt")) == []


# ── движок ──
@sync
async def test_buys_delivers_and_charges(env):
    led, m, eng, said = env
    fund(led, 1, 20)
    led.add_strike(1, "Hoarse Horses", 12 * NANO, qty=1)
    eng.reload()
    assert await eng.on_offer(offer("10")) == "bought"
    assert m.fired == [("L1", "10")] and m.delivered == [("G-L1", 1)]
    assert led.balance(1) == 20 * NANO - 10 * NANO - m.delivery_fee
    assert led.strikes(1)[0]["bought"] == 1
    assert eng.book.match(offer("9", lot="L2")) == []              # куплено сколько просили — Strike молчит
    assert "BOUGHT" in said[-1][1]
    assert _shots(led, "bought") == 1


@sync
async def test_taken_returns_money(env):
    led, m, eng, _ = env
    m.ok = False
    fund(led, 1, 20)
    led.add_strike(1, "Hoarse Horses", 12 * NANO)
    eng.reload()
    assert (await eng.on_offer(offer("10"))).startswith("taken")
    assert led.balance(1) == 20 * NANO
    assert led.strikes(1)[0]["bought"] == 0
    assert _shots(led, "taken") == 1


@sync
async def test_not_enough_money_goes_to_next_in_queue(env):
    led, m, eng, _ = env
    fund(led, 1, 5)                                                 # первому не хватает
    fund(led, 2, 50)
    led.add_strike(1, "Hoarse Horses", 12 * NANO)
    await asyncio.sleep(0.01)
    led.add_strike(2, "Hoarse Horses", 12 * NANO)
    eng.reload()
    assert await eng.on_offer(offer("10")) == "bought"
    assert m.delivered == [("G-L1", 2)]
    assert led.balance(1) == 5 * NANO


@sync
async def test_same_lot_same_price_once(env):
    led, m, eng, _ = env
    m.ok = False
    fund(led, 1, 50)
    led.add_strike(1, "Hoarse Horses", 12 * NANO, qty=3)
    eng.reload()
    await eng.on_offer(offer("10"))
    await eng.on_offer(offer("10"))                                 # listing и price_update об одном
    assert len(m.fired) == 1
    await eng.on_offer(offer("9.5"))                                # новая цена — новый выстрел
    assert len(m.fired) == 2


@sync
async def test_halted_does_nothing(env):
    led, m, eng, _ = env
    eng.halted = lambda: True
    fund(led, 1, 50)
    led.add_strike(1, "Hoarse Horses", 12 * NANO)
    eng.reload()
    assert await eng.on_offer(offer("10")) is None and m.fired == []


def test_need_is_capped_by_balance(env):
    led, m, eng, _ = env
    fund(led, 1, 15)
    fund(led, 2, 1000)
    led.add_strike(1, "Hoarse Horses", 10 * NANO, qty=3)           # хотел бы 3×10.35, есть 15
    led.add_strike(2, "Plush Pepes", 100 * NANO, qty=2)            # 2×100.35
    eng.reload()
    assert eng.need("portals") == 15 * NANO + 2 * (100 * NANO + m.delivery_fee)


# ── кассир: довоз на кассу площадки и сверка ──
class FakeChain:
    address = "UQtreasury"

    def __init__(self):
        self.bal, self.seq, self.sent = 500 * NANO, 1, []

    async def balance(self):
        return self.bal

    async def seqno(self):
        return self.seq

    async def send(self, to, amount, comment, seqno, valid_until):
        self.sent.append((to, amount, comment))


@sync
async def test_cashier_funds_market_from_treasury(tmp_path):
    led = Ledger(str(tmp_path / "v.db"))
    ch, m = FakeChain(), FakeMarket()
    c = Cashier(led, ch, markets={"portals": m})
    fund(led, 1, 100)
    led.add_strike(1, "Hoarse Horses", 20 * NANO, qty=2)
    c.engine.reload()
    m.bal = 10 * NANO
    await c.pay()
    need = 2 * (20 * NANO + m.delivery_fee)
    assert ch.sent == [("UQportals", need - 10 * NANO + NANO, "dep-1")]
    assert c.transit() == need - 10 * NANO + NANO
    await c.pay()                                                   # пока не подтверждён — второй не шлём
    assert len(ch.sent) == 1
    ch.seq = 2
    await c.pay()
    assert json.loads(led.get_state("fund"))["status"] == "done"


@sync
async def test_check_counts_market_cash(tmp_path):
    led = Ledger(str(tmp_path / "v.db"))
    ch, m = FakeChain(), FakeMarket()
    c = Cashier(led, ch, markets={"portals": m})
    fund(led, 1, 100)
    ch.bal, m.bal = 60 * NANO, 40 * NANO                            # 60 в казне + 40 на кассе = 100
    await c.check()
    assert not c.halted()
    m.bal = 30 * NANO
    await c.check()
    assert c.halted()


@sync
async def test_expired_strike_does_not_fire(env):
    led, m, eng, _ = env
    fund(led, 1, 50)
    led.add_strike(1, "Hoarse Horses", 12 * NANO, expires=time.time() - 1)
    eng.reload()
    assert await eng.on_offer(offer("10")) is None and m.fired == []
    assert led.strikes(1, active_only=True) == []


@sync
async def test_below_floor_rule(env):
    led, _m, eng, _ = env
    fund(led, 1, 500)
    led.add_strike(1, "Hoarse Horses", 1000 * NANO, under_pct=10)   # max_price большой — решает флор
    eng.reload()
    eng.floors = {}
    assert await eng.on_offer(offer("95")) is None                  # флора нет — не стреляем
    eng.floors = {"hoarse horses": 100 * NANO}
    eng._live.clear()                                               # 95 из ленты сам стал бы «живым флором»
    assert await eng.on_offer(offer("91", lot="L2")) is None        # всего −9%
    eng._live.clear()
    assert await eng.on_offer(offer("90", lot="L3")) == "bought"    # −10%


@sync
async def test_floor_follows_fresh_cheap_listings(env):
    led, m, eng, _ = env
    fund(led, 1, 500)
    led.add_strike(1, "Hoarse Horses", 1000 * NANO, under_pct=10)
    eng.reload()
    eng.floors = {"hoarse horses": 100 * NANO}                       # флор из Redis — старый
    eng.halted = lambda: True
    await eng.on_offer(offer("80", lot="X"))                         # кто-то выставил за 80 (мы не стреляли)
    eng.halted = lambda: False
    assert eng.floor_now("hoarse horses") == 80 * NANO
    assert await eng.on_offer(offer("85", lot="L2")) is None          # от старого флора −15%, от нового — дороже
    assert await eng.on_offer(offer("72", lot="L3")) == "bought"      # −10% от живого флора 80
    assert m.fired == [("L3", "72")]


# ── потерянный ответ и перезапуск посреди покупки (23.12.2026) ──
@pytest.fixture
def lost(env):
    """Strike на 1 подарок, Portals не ответил на покупку."""
    led, m, eng, _ = env
    m.ok, m.unsure, m.reason = False, True, "error: TimeoutError"
    fund(led, 1, 100)
    led.add_strike(1, "Hoarse Horses", 12 * NANO, qty=1)
    eng.reload()
    return env


def age_buys(led, seconds):
    led.db.execute("UPDATE entries SET created=created-? WHERE kind='buy'", (seconds,))


@sync
async def test_lost_answer_keeps_money_and_does_not_buy_more(lost):
    led, m, eng, _ = lost
    assert [await eng.on_offer(offer("10", lot=f"L{i}")) for i in range(3)] == ["unsure", None, None]
    assert len(m.fired) == 1
    assert led.balance(1) == 90 * NANO - m.delivery_fee


@sync
async def test_lost_answer_but_bought_is_delivered_once(lost):
    led, m, eng, said = lost
    await eng.on_offer(offer("10"))
    m.really = True
    await eng.resolve()
    await eng.resolve()
    assert m.delivered == [("L1", 1)]
    assert led.strikes(1)[0]["bought"] == 1 and led.balance(1) == 90 * NANO - m.delivery_fee
    assert _shots(led, "bought") == 1
    assert "BOUGHT" in said[-1][1]


@sync
async def test_lost_answer_not_bought_returns_money_only_after_waiting(lost):
    led, m, eng, _ = lost
    await eng.on_offer(offer("10"))
    await eng.resolve()
    assert led.balance(1) < 100 * NANO                               # рано: покупка могла ещё не появиться
    age_buys(led, 200)
    await eng.resolve()
    assert led.balance(1) == 100 * NANO and m.delivered == []
    assert led.strikes(1)[0]["bought"] == 0
    m.unsure, m.ok = False, True
    assert await eng.on_offer(offer("10", lot="L2")) == "bought"      # Strike снова в деле


@sync
async def test_restart_in_the_middle_of_a_buy(env):
    led, m, _, _ = env
    fund(led, 1, 100)
    sid = led.add_strike(1, "Hoarse Horses", 12 * NANO, qty=3)
    led.reserve_buy(sid, 1, price=10 * NANO, fee=m.delivery_fee, gift="Hoarse Horse #1", lot_id="L1", market="portals")
    e2 = led.reserve_buy(sid, 1, price=10 * NANO, fee=m.delivery_fee, gift="Hoarse Horse #2", lot_id="L2", market="portals")
    led.settle_buy(e2, True, gift_id="G2")                           # второй куплен, но доставить не успели

    async def quiet(*a, **k):
        return None
    eng = Engine(led, {"portals": m}, quiet, quiet, lambda: False)    # кассир поднялся заново
    prices(eng, 100)
    eng.floors = {"hoarse horses": 100 * NANO}
    m.really = True
    assert await eng.on_offer(offer("9", lot="L1")) is None          # лот без итога второй раз не берём
    await eng.resolve()
    await eng.resolve()
    assert m.delivered == [("L1", 1), ("G2", 1)]
    assert led.strikes(1)[0]["bought"] == 2 and led.open_buys() == []


def portals_with(answer):
    from strike.markets.portals import Portals
    p = Portals("k")

    async def call(method, path, **kw):
        if path == "/nfts/owned":
            return {"nfts": []}
        if isinstance(answer, Exception):
            raise answer
        return answer
    p._call = call
    return p


@pytest.mark.parametrize("answer, unsure", [
    (TimeoutError(), True), (aiohttp.ServerDisconnectedError(), True), (PortalsError(502, ""), True), ({}, True),
    (PortalsError(403, "PARTNER_READ_ONLY"), False), (PortalsError(429, "RATE_LIMITED"), False),
    ({"total_purchased": 0, "purchase_results": [{"status": "failed", "reason": "OWNER_CHANGED"}]}, False)])
def test_portals_knows_when_it_is_unsure(answer, unsure):
    fill = asyncio.run(portals_with(answer).buy("L1", "10"))
    assert not fill.ok and fill.unsure is unsure


@sync
async def test_portals_call_waits_its_turn_and_retries_429(monkeypatch):
    from strike.markets import portals
    monkeypatch.setattr(portals, "GAP", 0.05)
    p, at, answers = portals.Portals("k"), [], [{}, {"nfts": []}, PortalsError(429, "RATE_LIMITED"), {"withdrawals_ids": [7]}]

    async def send(method, path, **kw):
        at.append(time.monotonic())
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    p._send = send
    await p.buy("L1", "10")                                          # покупка — сразу
    d = await p.deliver("G1", 1)                                     # доставка — после паузы и повтора
    assert d.ok and d.ref == "7"
    assert all(b - a >= 0.045 for a, b in itertools.pairwise(at)) and len(at) == 4


@sync
async def test_cash_desk_keeps_minimum_balance(tmp_path):
    led = Ledger(str(tmp_path / "v.db"))
    ch, m = FakeChain(), FakeMarket()
    m.keep = m.bal = 10 * NANO                                       # лежит только неприкосновенный запас
    c = Cashier(led, ch, markets={"portals": m})
    fund(led, 1, 100)
    led.add_strike(1, "Hoarse Horses", 20 * NANO)
    c.engine.reload()
    await c.pay()
    assert ch.sent[0][1] == 20 * NANO + m.delivery_fee + NANO


@sync
async def test_onchain_gift_waits_for_wallet(env):
    led, m, eng, said = env
    m.onchain = True
    fund(led, 1, 100)
    led.add_strike(1, "Hoarse Horses", 12 * NANO)
    eng.reload()
    assert await eng.on_offer(offer("10")) == "bought"
    await eng.resolve()
    assert m.delivered == [] and len(said) == 1 and "connect your TON wallet" in said[0][1]
    led.set_wallet(1, "UQme")
    await eng.resolve()
    await eng.resolve()
    assert m.delivered == [("G-L1", 1)] and led.open_buys() == []


def test_portals_sends_onchain_gift_to_wallet():
    sent = []

    def deliver(answer, wallet):
        p = portals_with(answer)
        inner = p._call

        async def call(method, path, **kw):
            if "json" in kw:
                sent.append(kw["json"])
            return await inner(method, path, **kw)
        p._call = call
        return asyncio.run(p.deliver("G1", 1, wallet))
    d = deliver({"onchain_withdrawal_ids": ["w-1"], "onchain_hold_until": "2026-12-24T00:00:00Z"}, "UQme")
    assert d.ok and d.onchain and d.ref == "w-1" and d.hold_until.startswith("2026-12-24")
    assert sent[-1]["onchain_destination"] == "UQme"
    d = deliver(PortalsError(422, "ONCHAIN_DESTINATION_REQUIRED"), None)
    assert not d.ok and d.reason == "no_wallet" and "onchain_destination" not in sent[-1]


@sync
async def test_cash_desk_minimum_is_restored_after_a_buy(tmp_path):
    led = Ledger(str(tmp_path / "v.db"))
    ch, m = FakeChain(), FakeMarket()
    m.keep, m.bal = 10 * NANO, 4 * NANO                              # купили за 6 из запаса кассы
    c = Cashier(led, ch, markets={"portals": m})
    fund(led, 1, 3)
    ch.bal = 3 * NANO                                                # в казне только деньги человека — не трогаем
    await c.pay()
    assert ch.sent == []
    ch.bal = 10 * NANO                                               # и заплаченные за подарок — довозим
    await c.pay()
    assert ch.sent[0][1] == 6 * NANO


def test_portals_finds_our_purchase():
    def seen(**kw):
        a = {"type": "purchase", "nft_id": "L1", "initiator_user_id": 5, "created_at": "2026-12-23T10:00:05Z", **kw}
        since = datetime(2026, 12, 23, 10, 0, 0, tzinfo=UTC).timestamp()
        return asyncio.run(portals_with({"actions": [a]}).bought("L1", since))
    assert seen()
    assert not seen(nft_id="L2")
    assert not seen(initiator_user_id=None)                          # продали мы, купил другой
    assert not seen(created_at="2026-12-23T09:00:00Z")                # покупка была раньше


@sync
async def test_gift_waits_while_new_wallet_is_on_hold(env):
    """24.12: кошелёк сменили — подарок в блокчейне ждёт конца паузы, а не уходит на новый сразу."""
    led, m, eng, said = env
    m.onchain = True
    fund(led, 1, 100)
    led.set_wallet(1, "UQold")
    led.set_wallet(1, "UQnew", 3600)
    led.add_strike(1, "Hoarse Horses", 12 * NANO)
    eng.reload()
    assert await eng.on_offer(offer("10")) == "bought"
    await eng.resolve()
    assert m.delivered == [] and len(said) == 1 and "changed recently" in said[0][1]
    led.db.execute("UPDATE accounts SET hold_until=1")
    await eng.resolve()
    assert m.delivered == [("G-L1", 1)]


@sync
async def test_portals_over_http():
    """Настоящие запросы к (поддельному) Portals: покупка, доставка, касса, комиссия, адрес довоза."""
    from aiohttp import web
    from aiohttp.test_utils import TestServer
    import strike.markets.portals as mod
    seen = []
    now = "2099-01-01T00:00:00Z"
    answers = {
        ("POST", "/nfts"): {"purchase_results": [{"status": "success", "id": "G1"}], "total_spent": "9.5"},
        ("GET", "/users/actions"): {"actions": [{"type": "purchase", "nft_id": "L1", "initiator_user_id": 5, "created_at": now},
                                                {"type": "purchase", "nft_id": "L2", "created_at": now}]},
        ("GET", "/nfts/owned"): {"nfts": [{"id": "G1", "status": "unlisted", "import_source": "bot"}]},
        ("GET", "/nfts/withdrawals/statuses"): {"statuses": [{"id": 71, "status": "completed"}]},
        ("POST", "/nfts/withdraw"): {"withdrawals_ids": [71]},
        ("GET", "/users/wallets/"): {"balance": "12.5", "frozen_funds": "1"},
        ("GET", "/market/config"): {"deposit_wallet": "UQp", "withdrawal_fee": "0.6"},
        ("POST", "/deposits"): {"id": 77}}

    async def handler(req):
        seen.append((req.method, req.path, req.headers["Authorization"]))
        a = answers.get((req.method, req.path))
        return web.json_response(a) if a else web.json_response({"code": "NOPE"}, status=404)
    app = web.Application()
    app.router.add_route("*", "/{x:.*}", handler)
    async with TestServer(app) as srv:
        old = mod.BASE, mod.GAP
        mod.BASE, mod.GAP = str(srv.make_url("")).rstrip("/"), 0
        try:
            p = mod.Portals("k")
            fill = await p.buy("L1", "10")
            assert fill.ok and fill.gift_id == "G1" and fill.spent == 9_500_000_000
            assert await p.bought("L1", 0) and not await p.bought("L2", 0)     # L2 купили не мы
            d = await p.deliver("G1", 1)
            assert d.ok and d.ref == "71" and d.track and not d.onchain
            assert await p.landed("71") == "arrived"
            assert (await p.balance(), await p.funds()) == (12_500_000_000, 13_500_000_000)
            assert await p.deposit_target() == ("UQp", "77") and p.delivery_fee == 600_000_000
            with pytest.raises(PortalsError):
                await p._call("GET", "/none")
            assert {h for _, _, h in seen} == {"partners k"}
            await p.close()
        finally:
            mod.BASE, mod.GAP = old
