"""Доставка купленного: повтор после сбоя, слежка до получения, возврат, чего ждём от человека (26.12.2026)."""
import asyncio
import dataclasses
import time

import pytest

from strike.markets.base import AT_MARKET, NOT_HERE, RETURNED, STUCK, TROUBLE, Delivery, Fill
from strike.markets.portals import Portals, PortalsError, when
from tests.test_strike import env, fund, offer, sync  # noqa: F401 — env это фикстура
from models.money import NANO
from vault.cashier import Cashier
from vault.ledger import Ledger


async def buy(env, *answers):  # noqa: F811
    """Купить подарок у площадки, которая на отправку отвечает answers по очереди (последний — дальше всегда)."""
    led, m, eng, said = env
    left, m.asked, m.isgone, m.end = list(answers), 0, False, ""

    async def deliver(gift_id, uid, wallet=None, gift=""):
        m.asked += 1
        return left.pop(0) if len(left) > 1 else left[0]

    async def gone(gift_id):
        return m.isgone

    async def landed(ref):
        if isinstance(m.end, Exception):
            raise m.end
        return m.end
    m.deliver, m.gone, m.landed = deliver, gone, landed
    fund(led, 1, 100)
    led.add_strike(1, "Hoarse Horses", 12 * NANO)
    eng.reload()
    assert await eng.on_offer(offer("10")) == "bought"
    return led, m, eng, said


def soon(led):
    """Пауза между попытками прошла."""
    led.db.execute("UPDATE entries SET meta=json_set(meta, '$.again_at', 0) WHERE kind='buy'")


OK, BAD = Delivery(True, ref="7", track=True), Delivery(False, reason=TROUBLE, ask="Portals не отправляет")


@sync
async def test_failed_delivery_is_retried_after_a_pause(env):  # noqa: F811
    led, m, eng, said = await buy(env, BAD, OK)
    await eng.resolve()
    assert m.asked == 1                                              # сразу не долбим
    soon(led)
    await eng.resolve()
    await eng.resolve()
    assert m.asked == 2 and led.open_buys() == []
    assert led.balance(1) == 90 * NANO - m.delivery_fee              # за доставку берём один раз
    assert not [t for who, t in said if who == "alarm"]              # одиночный сбой — владельца не трогаем


@sync
async def test_owner_hears_about_the_third_failure(env):  # noqa: F811
    led, _, eng, said = await buy(env, BAD)
    for _ in range(2):
        assert not [t for who, t in said if who == "alarm"]
        soon(led)
        await eng.resolve()
    assert [t for who, t in said if who == "alarm"]
    assert len([t for who, t in said if who == 1]) == 1              # человеку одно и то же не повторяем


@sync
async def test_lost_answer_but_gift_left_is_not_sent_again(env):  # noqa: F811
    led, m, eng, _ = await buy(env, Delivery(False, reason=TROUBLE, unsure=True))
    m.isgone = True
    soon(led)
    await eng.resolve()
    assert m.asked == 1 and led.open_buys() == []


@sync
async def test_lost_answer_and_gift_still_here_is_sent(env):  # noqa: F811
    led, m, eng, _ = await buy(env, Delivery(False, reason=TROUBLE, unsure=True), OK)
    soon(led)
    await eng.resolve()
    assert m.asked == 2 and led.open_buys() == []


@sync
async def test_follows_until_the_gift_arrives(env):  # noqa: F811
    led, m, eng, said = await buy(env, OK)
    for m.end in ("", TimeoutError()):
        soon(led)
        await eng.resolve()
        assert led.on_the_way()
    m.end = "arrived"
    soon(led)
    await eng.resolve()
    await eng.resolve()
    assert led.on_the_way() == [] and m.asked == 1
    assert len([t for _, t in said if "is in your Telegram" in t]) == 1


@sync
async def test_returned_gift_is_sent_again(env):  # noqa: F811
    led, m, eng, said = await buy(env, OK)
    m.end = RETURNED
    soon(led)
    await eng.resolve()
    assert led.on_the_way() == [] and len(led.open_buys()) == 1 and "didn't get through" in said[-1][1]
    await eng.resolve()
    assert m.asked == 1                                              # ждём паузу
    m.end = "arrived"
    soon(led)
    await eng.resolve()
    assert m.asked == 2
    soon(led)
    await eng.resolve()
    assert led.on_the_way() == [] and led.open_buys() == []
    assert led.balance(1) == 90 * NANO - m.delivery_fee


@sync
async def test_gift_left_in_persons_market_account(env):  # noqa: F811
    led, m, eng, said = await buy(env, OK)
    m.end = AT_MARKET
    soon(led)
    await eng.resolve()
    assert led.on_the_way() == [] and led.open_buys() == [] and "Portals account" in said[-1][1]


@sync
async def test_stuck_gift_goes_to_owner(env):  # noqa: F811
    led, m, eng, said = await buy(env, OK)
    m.end = STUCK
    soon(led)
    await eng.resolve()
    assert said[-1][0] == "alarm" and led.on_the_way()


@sync
async def test_hold_is_explained_and_not_polled(env):  # noqa: F811
    hold = time.strftime("%Y-%m-%dT%H:%M:%S.123456789Z", time.gmtime(time.time() + 6 * 3600))
    _, m, eng, said = await buy(env, Delivery(True, ref="7", track=True, hold_until=hold))
    assert "in about 6 h" in said[-1][1]
    m.end = "arrived"
    await eng.resolve()
    assert "is in your Telegram" not in said[-1][1]


# ── Portals ──
def portals(owned=None, user=None, withdraw=None, statuses=None):
    p, p.posts = Portals("k"), []

    async def call(method, path, **kw):
        if path == "/nfts/owned":
            a = {"nfts": [{"id": "G1", "status": "unlisted", **owned}] if owned is not None else []}
        elif path == "/users/1":
            a = user
        elif path == "/nfts/withdrawals/statuses":
            a = {"statuses": statuses}
        else:
            p.posts.append(kw["json"])
            a = withdraw or {"withdrawals_ids": [7]}
        if isinstance(a, Exception):
            raise a
        return a
    p._call = call
    return p


def send(p, wallet=None):
    return asyncio.run(p.deliver("G1", 1, wallet, "Hoarse Horse #1"))


def test_relayer_gift_waits_for_a_sticker():
    p = portals({"import_source": "user_bot"}, {"exists": True, "relayer": "GiftsToPortals", "relayer_chat": False})
    d = send(p)
    assert d.reason == "no_chat" and "t.me/GiftsToPortals" in d.note and p.posts == []
    d = send(portals({"import_source": "user_bot"}, {"exists": False, "relayer_chat": False}))
    assert "t.me/portals once" in d.note and "sticker" in d.note     # не на Portals — «незнаком» всегда
    d = send(portals({"import_source": "user_bot"}, {"relayer_chat": True}))
    assert d.ok and d.track


@sync
async def test_person_is_told_about_the_sticker_before_buying(tmp_path):
    c = Cashier(Ledger(str(tmp_path / "v.db")), None, markets={"portals": portals(user={"exists": True, "relayer_chat": False})})
    assert "sticker" in await c.before_first_gift(1, ["portals"])
    for user in ({"relayer_chat": True}, TimeoutError()):
        c.markets = {"portals": portals(user=user)}
        assert await c.before_first_gift(1, ["portals"]) == ""


# ── Portals через курьера: человеку ничего делать не нужно ──
class Hand:
    me = 500

    def __init__(self):
        self.answer, self.sent = Delivery(False, reason=NOT_HERE), []

    async def deliver(self, gift, uid):
        if self.answer.ok:
            self.sent.append((gift, uid))
        return self.answer


def by_courier(known=(500,), **kw):
    """Portals с курьером; known — кого знает релеер Portals."""
    p = portals({"import_source": "user_bot"}, **kw)
    p.courier, was = Hand(), p._call

    async def call(method, path, **k):
        if path.startswith("/users/"):
            return {"exists": True, "relayer_chat": int(path[7:]) in known}
        return await was(method, path, **k)
    p._call = call
    return p


def left(p):
    """Подарок ушёл с кассы Portals."""
    async def ours(_):
        return None
    p._ours = ours


def test_stranger_gets_the_gift_through_the_courier():
    p = by_courier()
    assert asyncio.run(p.first(1)) == ""                             # ни стикера, ни захода на Portals
    assert send(p).reason == NOT_HERE and send(p).reason == NOT_HERE
    assert [x["recipient_id"] for x in p.posts] == [500]             # просим один раз, пока идёт
    left(p)
    assert send(p).reason == NOT_HERE and p.courier.sent == []
    p.courier.answer = Delivery(True, ref="x")
    assert send(p).ok and p.courier.sent == [("Hoarse Horse #1", 1)] and len(p.posts) == 1


def test_person_known_to_portals_gets_it_directly():
    p = by_courier(known=(1, 500))
    assert send(p).track and p.posts[0]["recipient_id"] == 1


def test_courier_unknown_to_portals_and_failures():
    p = by_courier(known=())
    d = send(p)
    assert d.reason == TROUBLE and "курьера" in d.ask and p.posts == []
    p = by_courier(withdraw=PortalsError(422, "NO"))
    assert send(p).reason == send(p).reason == TROUBLE and len(p.posts) == 2      # точно не ушло — просим снова
    p = by_courier(withdraw=TimeoutError())
    d = send(p)
    assert d.reason == TROUBLE and not d.unsure and send(p).reason == NOT_HERE and len(p.posts) == 1
    left(p)
    p._hand["G1"] -= 3600
    assert "не приходит" in send(p).ask


@sync
async def test_whole_way_through_the_courier(env):  # noqa: F811
    led, _, eng, said = env
    p = by_courier()

    async def bought(lot, price):
        return Fill(True, gift_id="G1", spent=10 * NANO)

    async def right(o):
        return True
    p.buy, p.was_right, eng.markets["portals"] = bought, right, p
    fund(led, 1, 100)
    led.add_strike(1, "Hoarse Horses", 12 * NANO)
    eng.reload()
    assert await eng.on_offer(offer("10")) == "bought"
    left(p)
    await eng.resolve()
    p.courier.answer = Delivery(True, ref="x", note="It's in your Telegram")
    await eng.resolve()
    await eng.resolve()
    assert p.courier.sent == [("Hoarse Horse #1", 1)] and led.open_buys() == led.on_the_way() == []
    assert [who for who, _ in said] == [1, 1] and "in your Telegram" in said[-1][1]
    assert led.balance(1) == 90 * NANO - p.delivery_fee              # Stars платим мы, с человека — как раньше


@sync
async def test_onchain_lots_are_bought_unless_switched_off(env):  # noqa: F811
    led, m, eng, _ = env
    fund(led, 1, 100)
    led.add_strike(1, "Hoarse Horses", 12 * NANO, skip_chain=True)
    eng.reload()
    chain = dataclasses.replace(offer("10"), onchain=True)
    assert await eng.on_offer(chain) is None and m.fired == []
    assert await eng.on_offer(offer("10", lot="L2")) == "bought"     # обычный — берём
    led.add_strike(1, "Hoarse Horses", 12 * NANO)                    # по умолчанию — любые, даже без кошелька
    eng.reload()
    assert await eng.on_offer(chain) == "bought"


@sync
async def test_bot_introduces_a_person_to_the_courier(tmp_path):
    c = Cashier(Ledger(str(tmp_path / "v.db")), None, bot_token="t")
    asked = []

    async def bot(method, **kw):
        asked.append((method, kw))
        return {"username": "vasya"} if method != "sendMessage" else {}
    c._bot = bot
    assert await c.username(7) == await c.username(0) == "vasya" and await c.mention(500, 7)
    assert [m for m, _ in asked] == ["getChat", "getMe", "sendMessage"]
    assert asked[-1][1]["chat_id"] == 500 and asked[-1][1]["entities"][0]["user"]["id"] == 7


def test_onchain_without_wallet_and_locked_gift_are_not_sent():
    p = portals({"import_source": "onchain"})
    assert send(p).reason == "no_wallet" and p.posts == []
    p = portals({"import_source": "bot", "unlocks_at": "2099-03-04T00:00:00Z"})
    d = send(p)
    assert d.reason == TROUBLE and "Mar 4" in d.note and d.again_at > time.time() and p.posts == []


@pytest.mark.parametrize("answer, unsure", [(TimeoutError(), True), (PortalsError(502, ""), True), ({"x": 1}, True),
                                            (PortalsError(422, "NO"), False), (PortalsError(429, "RATE"), False)])
def test_portals_knows_when_delivery_is_unsure(answer, unsure):
    d = send(portals({"import_source": "bot"}, withdraw=answer))
    assert not d.ok and d.reason == TROUBLE and d.unsure is unsure


@pytest.mark.parametrize("status, details, end", [
    ("pending", "withdrawal is on hold", ""), ("completed", "", "arrived"), ("errored", "", STUCK), ("unknown", "", ""),
    ("recovered", "gift could not be sent inside app; recipient not registered; gift returned to sender", RETURNED),
    ("recovered", "gift could not be sent inside app; recipient registered; gift returned to recipient", AT_MARKET)])
def test_portals_delivery_outcome(status, details, end):
    p = portals(statuses=[{"id": 7, "status": status, "details": details}])
    assert asyncio.run(p.landed("7")) == end


def test_portals_gone_and_time():
    assert asyncio.run(portals().gone("G1")) and not asyncio.run(portals({}).gone("G1"))
    assert asyncio.run(portals({"status": "withdrawn"}).gone("G1"))
    assert when("2026-12-23T06:30:38.403382651Z") > 0 and when(None) == when("") == when("x") == 0
