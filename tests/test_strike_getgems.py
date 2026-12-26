"""Autobuy на GetGems: проверка перевода, покупка, перехват, пропавшая сеть, доставка, лента."""
import dataclasses
import asyncio
import base64
import functools
import json
import time

import pytest
from pytoniq_core import Address, begin_cell

import net
from fetchers import getgems as api
from strike.engine import Engine
from tests.test_strike import prices
from strike.getgems_feed import Feed
from strike.markets import getgems as gg
from models.money import NANO
from strike.offer import Offer
from vault.ledger import Ledger


def addr(n):
    return Address((0, bytes([n]) * 32)).to_str()


US, SALE, HUMAN, RIVAL, LOT, COL = (addr(i) for i in range(1, 7))
BODY = base64.b64encode(begin_cell().store_uint(0x474D0001, 32).end_cell().to_boc()).decode()


def sync(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        return asyncio.run(fn(*a, **kw))
    return wrapper


def sale(price=10, **kw):
    return {"type": "FixPriceSale", "contractType": "sale-contract", "currency": "TON", "version": "v1",
            "contractAddress": SALE, "fullPrice": str(int(price * NANO)), **kw}


def tx(price=10, **kw):
    return {"list": [{"to": SALE, "amount": str(int(price * NANO) + 4_800_000), "payload": BODY, "stateInit": None, **kw}]}


class FakeChain:
    """Кошелёк кассы и один подарок: перевод на SALE покупает его, перевод на LOT — передаёт человеку."""
    address = US

    def __init__(self):
        self.bal, self.seq, self.owner, self.sent = 50 * NANO, 5, SALE, []
        self.code, self.holds = next(iter(gg.SALE_CODES)), True      # настоящий контракт продажи с нашим подарком
        self.rival = self.dead = self.dropped = False

    async def balance(self):
        return self.bal

    async def seqno(self):
        if self.dead and self.sent:
            raise ConnectionError("нет сети")
        return self.seq

    async def nft_owner(self, nft):
        return self.owner

    async def contract(self, address, nft):
        return self.code, self.holds

    async def send(self, to, amount, body, seqno, valid_until, bounce=False):
        assert seqno == self.seq
        self.sent.append((to, amount, bounce))
        if self.dropped:
            return
        self.seq += 1
        self.owner = (RIVAL if self.rival else US) if to == SALE else HUMAN


@pytest.fixture
def env(monkeypatch):
    for k, v in {"VALID": 0, "LATE": 0, "OWNER_WAIT": 0.05}.items():
        monkeypatch.setattr(gg, k, v)
    st = {"sale": sale(), "tx": tx(), "asked": []}

    async def nft(address):
        return {"sale": st["sale"], "attributes": [{"traitType": "Model", "value": "Protein"},
                                                   {"traitType": "Backdrop", "value": "Black"}]}

    async def buy_tx(address, version, buyer):
        st["asked"].append((address, version, buyer))
        if isinstance(st["tx"], Exception):
            raise st["tx"]
        return st["tx"]
    monkeypatch.setattr(api, "nft", nft)
    monkeypatch.setattr(api, "buy_tx", buy_tx)
    ch = FakeChain()
    return st, ch, gg.GetGems(ch, poll=0.001)


@sync
async def test_buys_and_money_can_bounce_back(env):
    st, ch, m = env
    f = await m.buy(LOT, "10")
    assert f.ok and f.gift_id == LOT and f.spent == 10 * NANO
    assert ch.sent == [(SALE, 10 * NANO + 4_800_000, True)]           # bounce: отказ контракта вернёт деньги
    assert st["asked"] == [(LOT, "v1", US)]


@sync
async def test_taken_by_rival_counts_money_on_its_way_back(env):
    _, ch, m = env
    ch.rival = True
    f = await m.buy(LOT, "10")
    assert not f.ok and f.reason == "taken" and not f.unsure
    assert await m.funds() == ch.bal + 10 * NANO + 4_800_000 and await m.balance() == ch.bal


@pytest.mark.parametrize("bad", [
    tx(to=RIVAL), tx(amount=str(11 * NANO)), tx(amount=str(9 * NANO)), tx(stateInit="x"), tx(payload=None),
    {"list": tx()["list"] * 2}, {}])
def test_never_signs_a_wrong_transfer(env, bad):
    st, ch, m = env
    st["tx"] = bad
    f = asyncio.run(m.buy(LOT, "10"))
    assert not f.ok and not f.unsure and ch.sent == []


@pytest.mark.parametrize("s, reason", [
    (sale(12), "price_changed"), (None, "taken"), (sale(contractType="offchain"), "error"),
    (sale(contractType="telemint"), "error"), (sale(currency="USDT"), "error"), (sale(type="ExternalSale"), "error")])
def test_skips_what_it_cannot_buy(env, s, reason):
    st, ch, m = env
    st["sale"] = s
    f = asyncio.run(m.buy(LOT, "10"))
    assert not f.ok and f.reason.startswith(reason) and ch.sent == []


@sync
async def test_api_refusal_and_empty_desk(env):
    st, ch, m = env
    st["tx"] = api.ApiError(400, "SALE_PRICE_CHANGED")
    assert (await m.buy(LOT, "10")).reason == "price_changed"
    st["tx"], ch.bal = tx(), 10 * NANO
    assert (await m.buy(LOT, "10")).reason == "no_funds" and ch.sent == []


@sync
async def test_transfer_dropped_by_network_is_a_sure_no(env):
    _, ch, m = env
    ch.dropped = True
    f = await m.buy(LOT, "10")
    assert not f.ok and not f.unsure


@sync
async def test_silent_network_is_unsure(env):
    _, ch, m = env
    ch.dead = True
    f = await m.buy(LOT, "10")
    assert not f.ok and f.unsure
    assert await m.bought(LOT, 0)                                       # потом выяснится, что купили


@sync
async def test_delivers_once_to_the_wallet(env):
    _, ch, m = env
    ch.owner = US
    assert (await m.deliver(LOT, 1, None)).reason == "no_wallet"
    d = await m.deliver(LOT, 1, HUMAN)
    assert d.ok and d.onchain and ch.sent == [(LOT, gg.TRANSFER, True)]
    assert (await m.deliver(LOT, 1, HUMAN)).ok and len(ch.sent) == 1    # уже у человека — второй раз не шлём


@sync
async def test_two_buys_do_not_share_a_seqno(env):
    _, ch, m = env
    await asyncio.gather(m.buy(LOT, "10"), m.buy(LOT, "10"))            # FakeChain.send проверяет seqno
    assert len(ch.sent) == 2


# ── лента ──
class FakeRedis:
    def __init__(self):
        self.keys = {}

    async def get(self, k):
        return json.dumps([{"address": COL, "name": "Hoarse Horses"}])

    async def set(self, k, v, ex=None):
        self.keys[k] = v


def event(price="10", **kw):
    return {"address": LOT, "name": "Hoarse Horse #7", "collectionAddress": COL, "hash": f"h{price}", "isOffchain": False,
            "timestamp": int(time.time() * 1000), "typeData": {"type": "putUpForSale", "price": price, "currency": "TON"}, **kw}


@pytest.fixture
def feed(env, tmp_path, monkeypatch):
    st, ch, m = env
    led = Ledger(str(tmp_path / "v.db"))
    led.credit_deposit("d1", led.account(1)["code"], 100 * NANO, "UQx")
    led.set_wallet(1, HUMAN)

    async def say(*a, **k):
        return None
    eng = Engine(led, {"getgems": m}, say, say, lambda: False)
    prices(eng, 100)
    eng.fair.similar = lambda o: o.price_nano      # цены такие же — здесь проверяем не их
    st["events"], st["read"] = [], []

    async def history(**p):
        return st["events"], "c1"

    inner = api.nft

    async def nft(address):
        st["read"].append(address)
        return await inner(address)
    monkeypatch.setattr(api, "gifts_history", history)
    monkeypatch.setattr(api, "nft", nft)
    f = Feed(eng, m, FakeRedis())
    f.cursor = "c0"
    return st, ch, led, eng, f


async def run(f):
    await f.poll()
    await asyncio.gather(*f._tasks)


@sync
async def test_feed_buys_a_fitting_lot_end_to_end(feed):
    st, ch, led, eng, f = feed
    led.add_strike(1, "Hoarse Horses", 12 * NANO, models=["Protein"], markets=["getgems"])
    eng.reload()
    eng._swept = {s.id: 1 for s in eng.book.all()}        # что продаётся, уже просмотрено
    st["events"] = [event()]
    await run(f)
    await run(f)                                                        # то же событие второй раз
    assert ch.owner == HUMAN and led.strikes(1)[0]["bought"] == 1
    assert led.balance(1) == 90 * NANO - f.market.delivery_fee
    assert st["read"] == [LOT]                                          # объявление прочитали один раз


@sync
async def test_feed_saves_requests_and_skips_strangers(feed):
    st, ch, led, eng, f = feed
    led.add_strike(1, "Hoarse Horses", 12 * NANO, models=["Other"], markets=["getgems"])
    eng.reload()
    st["events"] = [event("50"), event("9", isOffchain=True), event("8", timestamp=1), event("7", collectionAddress=RIVAL)]
    await run(f)
    assert st["read"] == []                                             # дорого или не наше — второго запроса нет
    assert eng.floor_now("hoarse horses") == 50 * NANO                  # но для живого флора цену запомнили
    st["events"] = [event()]
    await run(f)
    assert st["read"] == [LOT] and ch.sent == []                        # модель не та


def test_feed_sleeps_without_getgems_strikes(feed):
    _, _, led, eng, f = feed
    assert not f.armed()
    led.add_strike(1, "Hoarse Horses", 12 * NANO, markets=["portals"])
    eng.reload()
    assert not f.armed()
    led.add_strike(1, "Hoarse Horses", 12 * NANO, markets=["getgems"])
    eng.reload()
    assert f.armed()


def test_same_money_is_not_promised_to_two_desks(tmp_path):
    class Desk:
        def __init__(self, fee):
            self.delivery_fee = fee
    led = Ledger(str(tmp_path / "v.db"))
    led.credit_deposit("d1", led.account(1)["code"], 15 * NANO, "UQx")
    led.add_strike(1, "Hoarse Horses", 10 * NANO, markets=["portals", "getgems"])
    eng = Engine(led, {"portals": Desk(0), "getgems": Desk(0)}, None, None, lambda: False)
    assert eng.need("portals") == eng.need("getgems") == 0               # ещё не смотрели, где дешевле, — не везём никуда
    sid = eng.book.all()[0].id
    eng._swept[sid] = 1
    assert eng.need("portals") == 10 * NANO and eng.need("getgems") == 0
    eng._seat[sid] = "getgems"
    assert eng.need("portals") == 0 and eng.need("getgems") == 10 * NANO


def test_autobuy_has_its_own_class_in_the_limit():
    async def run_():
        net.gg_strike.set(True)
        return net._klass()
    assert asyncio.run(run_()) == "s"


@sync
async def test_lot_from_search_is_checked(env):
    st, _, m = env
    o = Offer("getgems", LOT, "10", "Hoarse Horse #1", "Hoarse Horses", "Protein", "Black")
    assert await m.check(o)
    for bad in ({"price": "9"}, {"model": "Zorro"}, {"backdrop": "Rosewood"}):
        assert not await m.check(dataclasses.replace(o, **bad))
    st["sale"] = {**st["sale"], "contractType": "offchain"}                # через API не продаётся
    assert not await m.check(o)


@sync
async def test_unknown_sale_contract_is_not_paid(env):
    """Объявление ведёт на чужой контракт или контракт продаёт другой подарок — деньги не уходят."""
    ch = FakeChain()
    m = gg.GetGems(ch)
    ch.code = "ab" * 32
    fill = await m.buy(LOT, "10")
    assert not fill.ok and "незнакомый контракт" in fill.reason
    ch.code, ch.holds = next(iter(gg.SALE_CODES)), False
    fill = await m.buy(LOT, "10")
    assert not fill.ok and "другой подарок" in fill.reason and ch.sent == []
