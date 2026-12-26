"""Autobuy на MRKT через GetGems: проверка перевода, покупка, вывод в Telegram, курьер, касса, поток лотов.
Перевод — настоящий ответ GetGems от 24.12.2026 (getgems_offchain_tx.json), неподписанный."""
import time
import asyncio
import copy
import json
import pathlib
from types import SimpleNamespace as NS

import pytest
from pyrogram import raw

import updates
from fetchers import getgems as api
from strike import courier as cr
from strike.engine import Engine
from strike.getgems_feed import Feed
from strike.markets import getgems as gg
from strike.markets import mrkt as mk
from strike.markets import relayer
from strike.markets.base import NO_CHAT, NOT_HERE, TROUBLE, Delivery
from strike.offer import STREAM_KEY, Offer
from strike.prices import unseal
from tests.test_strike import prices
from tests.test_strike_getgems import RIVAL, US, FakeChain, FakeRedis, sync
from vault.cashier import Cashier
from models.money import NANO
from vault.ledger import Ledger

REAL = json.loads((pathlib.Path(__file__).parent / "getgems_offchain_tx.json").read_text())
GIFT = "Pretty Posy #59621"
OTHER_LOT = "EQf_tg_gift_______________________8V9WjCAABvTLKx"


class RelayerChain(FakeChain):
    def __init__(self):
        super().__init__()
        self.inits = []

    async def send(self, to, amount, body, seqno, valid_until, bounce=False, state_init=None):
        assert seqno == self.seq
        self.sent.append((to, amount, bounce))
        self.inits.append(state_init)
        if not self.dropped:
            self.seq += 1


class FakeCourier:
    """Подарок появляется у курьера, когда here=True."""
    def __init__(self):
        self.here, self.sent = False, []

    async def deliver(self, gift, uid):
        if not self.here:
            return Delivery(False, reason=NOT_HERE)
        self.sent.append((gift, uid))
        return Delivery(True, ref=cr.slug(gift), note=cr.DONE)


@pytest.fixture
def env(monkeypatch):
    for k in ("VALID", "LATE"):
        monkeypatch.setattr(gg, k, 0)
    monkeypatch.setattr(mk, "STATUS_WAIT", 0.05)
    st = {**copy.deepcopy(REAL["mrkt"]), "owner": RIVAL, "states": ["NotReady", "Ready"], "withdraw": []}

    async def nft(address):
        return {"sale": st["sale"], "ownerAddress": st["owner"]}

    async def buy_tx(address, version, buyer):
        return st["tx"]

    async def tx_status(tx):
        s = st["states"].pop(0) if len(st["states"]) > 1 else st["states"][0]
        if isinstance(s, Exception):
            raise s
        if s == "Ready":
            st["owner"] = US
        return s

    async def move_to_tg(address, owner):
        st["withdraw"].append(address)
        if not st.get("open"):
            raise api.ApiError(400, "", "This endpoint is not available")
        return st["out"]
    for f in (nft, buy_tx, tx_status, move_to_tg):
        monkeypatch.setattr(api, f.__name__, f)
    ch, hand = RelayerChain(), FakeCourier()
    m = mk.Mrkt(gg.GetGems(ch, poll=0.001), hand)
    st["price"] = format(int(st["sale"]["fullPrice"]) / 10**9, ".9f")
    return st, ch, m, hand


# ── покупка ──
@sync
async def test_buys_with_a_fresh_contract(env):
    st, ch, m, _ = env
    f = await m.buy(st["lot"], st["price"])
    assert f.ok and f.gift_id == st["lot"] and f.spent == int(st["sale"]["fullPrice"])
    msg = st["tx"]["list"][0]
    assert ch.sent == [(msg["to"], int(msg["amount"]), True)] and ch.inits[0].code is not None
    assert await m.bought(st["lot"], 0)


@sync
async def test_rival_was_first_and_money_comes_back(env):
    st, ch, m, _ = env
    st["states"] = ["NotReady", "Failed"]
    f = await m.buy(st["lot"], st["price"])
    assert f.reason == "taken" and not f.unsure
    assert await m.funds() == ch.bal + int(st["sale"]["fullPrice"])


@sync
async def test_no_answer_is_unsure_not_a_refusal(env):
    st, _, m, _ = env
    st["states"] = [TimeoutError(), "NotReady"]
    f = await m.buy(st["lot"], st["price"])
    assert not f.ok and f.unsure and not await m.bought(st["lot"], 0)


@pytest.mark.parametrize("spoil", [
    lambda s: s["tx"]["list"][0].update(to=RIVAL),
    lambda s: s["tx"]["list"][0].update(amount=str(int(s["sale"]["fullPrice"]) + 1)),
    lambda s: s["tx"]["list"][0].update(stateInit=None),
    lambda s: s["tx"].update(REAL["getgems"]["tx"]),                    # контракт другого вида
    lambda s: s["tx"]["list"].append(s["tx"]["list"][0]),
    lambda s: s.update(sale=REAL["getgems"]["sale"]),
    lambda s: s.update(lot=OTHER_LOT)])
def test_never_signs_a_wrong_transfer(env, spoil):
    st, ch, m, _ = env
    spoil(st)
    f = asyncio.run(m.buy(st["lot"], format(int(st["sale"]["fullPrice"]) / 10**9, ".9f")))
    assert not f.ok and not f.unsure and f.reason.startswith("error") and ch.sent == []


# ── вывод в Telegram ──
def test_withdrawal_is_checked_too():
    lot, tx = REAL["getgems"]["lot"], copy.deepcopy(REAL["getgems"]["tx"])   # у вывода тот же код контракта
    with pytest.raises(ValueError, match="за вывод просят"):
        relayer.withdrawal(tx, lot)
    tx["list"][0]["amount"] = str(NANO * 6 // 10)
    assert relayer.withdrawal(tx, lot)[1] == NANO * 6 // 10
    with pytest.raises(ValueError, match="другой подарок"):
        relayer.withdrawal(tx, OTHER_LOT)


@sync
async def test_closed_withdrawal_asks_the_owner_and_rests(env):
    st, ch, m, hand = env
    st["owner"] = US
    for _ in range(3):
        d = await m.deliver(st["lot"], 7, None, gift=GIFT)
        assert d.reason == NOT_HERE and GIFT in d.ask
    assert len(st["withdraw"]) == 1 and ch.sent == []                   # закрыто — не долбим
    hand.here = True
    assert (await m.deliver(st["lot"], 7, None, gift=GIFT)).ok and hand.sent == [(GIFT, 7)]


@sync
async def test_open_withdrawal_is_paid_once(env):
    st, ch, m, _ = env
    out = copy.deepcopy(REAL["getgems"]["tx"])
    out["list"][0]["amount"] = str(NANO * 6 // 10)
    st.update(owner=US, open=True, out=out)
    for _ in range(3):
        d = await m.deliver(REAL["getgems"]["lot"], 7, None, gift=GIFT)
        assert d.reason == NOT_HERE and not d.ask
    assert [a for _, a, _ in ch.sent] == [NANO * 6 // 10]


# ── от лота до Telegram ──
@sync
async def test_strike_end_to_end_with_manual_withdrawal(env, tmp_path):
    st, _, m, hand = env
    said, asked = [], []

    async def tell(uid, text):
        said.append(text)

    async def alarm(key, text, every=0):
        asked.append(text)
    led = Ledger(str(tmp_path / "v.db"))
    led.credit_deposit("d1", led.account(1)["code"], 100 * NANO, "UQx")    # кошелёк не подключён — и не нужен
    led.add_strike(1, "Pretty Posies", 12 * NANO, markets=["mrkt"])
    eng = Engine(led, {"mrkt": m}, tell, alarm, lambda: False)
    eng._swept = {s.id: 1 for s in eng.book.all()}        # что продаётся, уже просмотрено
    prices(eng, 12, col="Pretty Posies")
    o = Offer("mrkt", st["lot"], st["price"], GIFT, "Pretty Posies")
    assert await eng.on_offer(o) == "bought" and await eng.on_offer(o) is None
    await eng.resolve()
    assert len(said) == 1 and "On its way" in said[0] and GIFT in asked[0]  # ждём — и не повторяемся
    hand.here = True
    await eng.resolve()
    await eng.resolve()
    assert hand.sent == [(GIFT, 1)] and len(said) == 2 and cr.DONE in said[1]
    assert led.balance(1) == 100 * NANO - int(st["sale"]["fullPrice"]) - m.delivery_fee


# ── курьер ──
class FakeTelegram:
    """Аккаунт курьера (id 500) и один подарок."""
    def __init__(self):
        self.owner_id, self.known, self.stars, self.paid, self.fail = 500, True, 25, 0, None
        self.opens, self.names, self.history, self.said, self.spent = None, {}, [], [], []

    async def resolve_peer(self, uid):
        if isinstance(uid, str):
            return NS(user_id=self.names[uid])
        if not self.known:
            raise KeyError(uid)
        return NS(user_id=uid)

    async def get_dialogs(self, limit=0):
        for d in ():
            yield d

    async def send_message(self, chat, text):
        self.said.append((chat, text))

    async def invoke(self, q):
        if isinstance(q, raw.functions.messages.GetHistory):
            return NS(messages=self.history)
        if isinstance(q, raw.functions.payments.GetStarsTransactions):
            return NS(history=self.spent)
        if isinstance(q, raw.functions.payments.TransferStarGift):
            self.owner_id = q.to_id.user_id
            return
        if isinstance(q, raw.functions.payments.GetUniqueStarGift):
            assert q.slug == "PrettyPosy-59621"
            return NS(gift=NS(owner_id=NS(user_id=self.owner_id) if self.owner_id else None))
        if isinstance(q, raw.functions.payments.GetSavedStarGifts):
            page = {"": (["PrettyPosy-1"], "2"), "2": (["PrettyPosy-59621"], None)}[q.offset]
            return NS(gifts=[NS(gift=NS(slug=s), msg_id=int(s.split("-")[1]), transfer_stars=self.stars, can_transfer_at=self.opens) for s in page[0]], next_offset=page[1])
        if isinstance(q, raw.functions.payments.GetPaymentForm):
            assert q.invoice.stargift.msg_id == 59621
            return NS(form_id=1, invoice=NS(currency="XTR", prices=[NS(amount=self.stars)]))
        assert isinstance(q, raw.functions.payments.SendStarsForm)
        self.paid += 1
        self.owner_id = q.invoice.to_id.user_id
        if self.fail:
            raise self.fail


@pytest.fixture
def hand(monkeypatch):
    monkeypatch.setattr(cr, "GAP", 0)
    monkeypatch.setattr(cr, "REST", 0)
    c = cr.Courier(FakeTelegram())
    c.me, c.username = 500, "overwatch_courier"
    return c.client, c


@sync
async def test_courier_sends_once_even_if_the_answer_is_lost(hand):
    tg, c = hand
    tg.fail = TimeoutError()
    assert (await c.deliver(GIFT, 7)).reason == TROUBLE
    d = await c.deliver(GIFT, 7)
    assert d.ok and tg.paid == 1 and tg.owner_id == 7


@sync
async def test_lost_answer_and_hidden_owner(hand):
    """Приватность закрыта: владельца не видно. Дошло ли, решают траты Stars — свежие и этому же человеку."""
    tg, c = hand
    tg.fail = TimeoutError()
    await c.deliver(GIFT, 7)
    tg.owner_id = None

    def spent(uid=7, ago=0, failed=None):
        return NS(stargift=NS(slug="PrettyPosy-59621"), date=time.time() - ago, failed=failed, refund=None, peer=NS(peer=NS(user_id=uid)))
    for tg.spent in ([], [spent(uid=8)], [spent(ago=86400)], [spent(failed=True)]):
        assert (await c.deliver(GIFT, 7)).reason == NOT_HERE
    tg.spent = [spent()]
    assert (await c.deliver(GIFT, 7)).ok and tg.paid == 1


@sync
async def test_courier_waits_for_gift_and_for_a_hello(hand):
    tg, c = hand
    tg.owner_id = None
    assert (await c.deliver(GIFT, 7)).reason == NOT_HERE
    tg.owner_id, tg.known = 500, False
    d = await c.deliver(GIFT, 7)
    assert d.reason == NO_CHAT and "t.me/overwatch_courier" in d.note and tg.paid == 0
    tg.known = True
    assert (await c.deliver(GIFT, 7)).ok


@sync
async def test_courier_does_not_overpay_and_rests_after_an_error(hand, monkeypatch):
    tg, c = hand
    monkeypatch.setattr(cr, "REST", 60)
    tg.stars = 500
    d = await c.deliver(GIFT, 7)
    assert d.reason == TROUBLE and "500" in d.ask and tg.paid == 0
    tg.stars = 25
    assert (await c.deliver(GIFT, 7)).reason == TROUBLE and tg.paid == 0


class FakeBot:
    """Наш бот: знает имя человека и упоминает его — но только тому, кто боту уже писал."""
    def __init__(self, tg, name=""):
        self.tg, self.name = tg, name

    async def username(self, uid):
        return self.name if uid else "overwatch_bot"

    async def mention(self, chat, uid):
        if not self.tg.said:
            return False
        self.tg.history = [NS(id=3, entities=None), NS(id=4, entities=[NS(user_id=uid)])]
        return True


@sync
async def test_courier_finds_a_stranger_by_name(hand):
    tg, c = hand
    tg.known, tg.names, c.bot = False, {"vasya": 7}, FakeBot(tg, "vasya")
    assert (await c.deliver(GIFT, 7)).ok and tg.owner_id == 7 and tg.said == []


@sync
async def test_courier_meets_a_stranger_through_the_bot(hand):
    """Имени нет — или его уже занял другой: подарок чужому не уходит."""
    for name in ("", "stolen"):
        tg, c = hand
        tg.owner_id, tg.said, tg.known, tg.names = 500, [], False, {"stolen": 666, "overwatch_bot": 1}
        c.bot = FakeBot(tg, name)
        assert (await c.deliver(GIFT, 7)).ok and tg.owner_id == 7
        assert tg.said == [("overwatch_bot", "/start")]


@sync
async def test_courier_free_locked_and_forbidden(hand):
    tg, c = hand
    tg.opens = 4_000_000_000
    d = await c.deliver(GIFT, 7)
    assert d.reason == TROUBLE and d.again_at == tg.opens and tg.owner_id == 500
    tg.opens, tg.fail = None, RuntimeError("USER_DISALLOWED_STARGIFTS")
    tg.owner_id = 500

    async def refuse(q, was=tg.invoke):
        if isinstance(q, raw.functions.payments.SendStarsForm):
            raise tg.fail
        return await was(q)
    ok, tg.invoke = tg.invoke, refuse
    d = await c.deliver(GIFT, 7)
    assert d.reason == NO_CHAT and "Privacy" in d.note and c._rest == 0
    tg.invoke, tg.stars = ok, None
    assert (await c.deliver(GIFT, 7)).ok and tg.owner_id == 7 and tg.paid == 0


# ── касса на две площадки ──
def test_shared_desk_counts_money_and_strikes_once(tmp_path):
    desk = gg.GetGems(RelayerChain())
    m = mk.Mrkt(desk, None)
    led = Ledger(str(tmp_path / "v.db"))
    led.credit_deposit("d1", led.account(1)["code"], 100 * NANO, "UQx")
    led.add_strike(1, "Pretty Posies", 10 * NANO, markets=["getgems", "mrkt"])
    c = Cashier(led, None, markets={"getgems": desk, "mrkt": m})
    assert list(c.desks()) == ["getgems"]
    assert c.engine.need("getgems") == 10 * NANO + m.delivery_fee       # одна покупка, по дорогой доставке


# ── поток лотов ──
class Bus:
    def __init__(self):
        self.out = []

    async def publish(self, ch, msg):
        self.out.append(Offer.loads(unseal(msg)))


@sync
async def test_stream_offers_only_mrkt_lots():
    names, bus = {"col": "Pretty Posies"}, Bus()

    def item(sale, col="col"):
        return {"address": REAL["mrkt"]["lot"], "name": GIFT, "collectionAddress": col, "sale": sale,
                "attributes": [{"traitType": "Model", "value": "Rose"}, {"traitType": "Backdrop", "value": "Black"}]}
    sale = REAL["mrkt"]["sale"]
    for i in (item(sale), item(REAL["getgems"]["sale"]), item(None), item(sale, "чужая"), item({**sale, "version": None}),
              item({**sale, "link": "https://t.me/portals/market?x=1"}), item({**sale, "currency": "USDT"})):
        await updates.publish(bus, i, names)
    assert [o.market for o in bus.out] == ["mrkt"] and bus.out[0].price_nano == int(sale["fullPrice"])
    assert (bus.out[0].model, bus.out[0].backdrop) == ("Rose", "Black")


def test_cashier_asks_for_the_stream_only_when_needed(tmp_path):
    led = Ledger(str(tmp_path / "v.db"))
    led.credit_deposit("d1", led.account(1)["code"], 100 * NANO, "UQx")
    desk = gg.GetGems(RelayerChain())
    eng = Engine(led, {"getgems": desk, "mrkt": mk.Mrkt(desk, None)}, None, None, lambda: False)
    f = Feed(eng, desk, FakeRedis())

    async def spin():
        t = asyncio.create_task(f.loop())
        await asyncio.sleep(0.02)
        t.cancel()
    asyncio.run(spin())
    assert STREAM_KEY not in f.redis.keys
    led.add_strike(1, "Pretty Posies", 10 * NANO, markets=["mrkt"])
    eng.reload()
    asyncio.run(spin())
    assert STREAM_KEY in f.redis.keys and f.cursor is None              # ленту GetGems ради MRKT не читаем
