"""Кассир: зачисление пополнений, вывод (отправка, подтверждение, возврат по сроку), сверка, стоп."""
import asyncio
import functools
import json
import time
import pytest
from strike.offer import Offer
from vault.cashier import Cashier, WITHDRAW_FEE
from models.money import NANO
from vault.ledger import Ledger

ME = "UQAABUWiSS3KbrPrNtg6ZYE3--hSORWwiNpUI7qKKV7DzXdR"


class FakeChain:
    address = "UQtreasury"

    def __init__(self):
        self.txs, self.bal, self.seq, self.sent, self.lt = [], 100 * NANO, 3, [], 50

    async def latest_lt(self):
        return self.lt

    async def incoming(self, after_lt, limit=50):
        found = sorted((t for t in self.txs if t["lt"] > after_lt), key=lambda t: t["lt"])[:limit]
        return found, found[-1]["lt"] if found else None

    async def balance(self):
        return self.bal

    async def seqno(self):
        return self.seq

    async def send(self, to, amount, comment, seqno, valid_until):
        self.sent.append((to, amount, seqno))

    async def find_outgoing(self, to, amount, since):
        return "OUTHASH"


@pytest.fixture
def setup(tmp_path):
    led = Ledger(str(tmp_path / "v.db"))
    ch = FakeChain()
    return led, ch, Cashier(led, ch, secret="s3")


def sync(fn):
    """Как в остальных тестах проекта: асинхронное — через asyncio.run, без плагинов pytest."""
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        return asyncio.run(fn(*a, **kw))
    return wrapper


def dep(code, amount, lt, h=None):
    return {"hash": h or f"h{lt}", "lt": lt, "amount": amount, "sender": ME, "comment": code}


@sync
async def test_first_scan_skips_old_history(setup):
    led, ch, c = setup
    code = led.account(1)["code"]
    ch.txs = [dep(code, NANO, 40)]                  # было до запуска кассира
    await c.scan()
    await c.scan()
    assert led.balance(1) == 0 and led.get_state("lt") == "50"


@sync
async def test_deposit_credited_once(setup):
    led, ch, c = setup
    code = led.account(1)["code"]
    await c.scan()
    ch.txs = [dep(code, 5 * NANO, 60)]
    await c.scan()
    led.set_state("lt", "0")                        # даже если место потерялось — дважды не зачислит
    await c.scan()
    assert led.balance(1) == 5 * NANO


@sync
async def test_withdraw_sent_then_confirmed(setup):
    led, ch, c = setup
    led.credit_deposit("d", led.account(1)["code"], 5 * NANO, ME)
    led.set_wallet(1, ME)
    led.request_withdraw(1, 2 * NANO, WITHDRAW_FEE, ME)
    await c.pay()
    assert ch.sent == [(ME, 2 * NANO, 3)]
    await c.pay()                                   # seqno ещё не сдвинулся, срок не вышел — ждём
    assert led.in_flight()
    ch.seq = 4
    await c.pay()
    assert led.in_flight() is None
    assert led.history(1)[0]["status"] == "done" and led.history(1)[0]["meta"]["tx"] == "OUTHASH"
    assert led.balance(1) == 3 * NANO - WITHDRAW_FEE


@sync
async def test_withdraw_expired_is_refunded(setup):
    led, ch, c = setup
    led.credit_deposit("d", led.account(1)["code"], 5 * NANO, ME)
    wid = led.request_withdraw(1, 2 * NANO, WITHDRAW_FEE, ME)
    await c.pay()
    led.mark(wid, "sent", valid_until=time.time() - 60)
    await c.pay()
    assert led.balance(1) == 5 * NANO
    assert len(ch.sent) == 1                        # и второй раз не отправлял


@sync
async def test_low_treasury_waits(setup):
    led, ch, c = setup
    led.credit_deposit("d", led.account(1)["code"], 5 * NANO, ME)
    led.request_withdraw(1, 2 * NANO, 0, ME)
    ch.bal = NANO
    await c.pay()
    assert ch.sent == [] and led.next_withdraw()


@sync
async def test_shortfall_halts(setup):
    led, ch, c = setup
    led.credit_deposit("d", led.account(1)["code"], 5 * NANO, ME)
    ch.bal = 4 * NANO
    await c.check()
    assert c.halted()
    led.request_withdraw(1, NANO, 0, ME)
    await c.pay()
    assert ch.sent == []


@sync
async def test_whole_balance_can_leave(setup):
    """21.12: в казне ровно деньги человека (+ копейки) — вывод всего баланса проходит."""
    led, ch, c = setup
    led.credit_deposit("d", led.account(1)["code"], NANO, ME)
    led.request_withdraw(1, NANO - WITHDRAW_FEE, WITHDRAW_FEE, ME)
    ch.bal = 1_008_917_993
    await c.pay()
    assert ch.sent == [(ME, NANO - WITHDRAW_FEE, 3)]


@sync
async def test_one_network_hiccup_is_not_alarmed(setup):
    """21.12: разовый «Cannot write to closing transport» — без сообщения владельцу; три подряд — с ним."""
    _led, _ch, c = setup
    said, calls = [], {"n": 0}

    async def alarm(key, text, every=3600):
        said.append(text)
    c.alarm = alarm

    async def flaky():
        calls["n"] += 1
        if calls["n"] in (1, 3, 4, 5):
            raise ConnectionError("Cannot write to closing transport")
        if calls["n"] == 6:
            raise asyncio.CancelledError
    flaky.__name__ = "scan"
    import vault.cashier as vc
    real_sleep = vc.asyncio.sleep
    vc.asyncio.sleep = lambda s: real_sleep(0)
    try:
        with pytest.raises(asyncio.CancelledError):
            await c.loop(flaky, 10)
    finally:
        vc.asyncio.sleep = real_sleep
    assert len(said) == 1 and "3 раз подряд" in said[0]


@sync
async def test_foreign_transfer_does_not_confirm_withdraw(setup):
    """Seqno сдвинул чужой перевод казны: вывод не «выполнен», второй раз не шлём, владельцу — сообщение."""
    led, ch, c = setup
    led.credit_deposit("d", led.account(1)["code"], 5 * NANO, ME)
    wid = led.request_withdraw(1, 2 * NANO, WITHDRAW_FEE, ME)
    await c.pay()
    ch.seq = 4
    said = []

    async def nothing(*a):
        return None

    async def alarm(key, text, every=3600):
        said.append(key)
    ch.find_outgoing, c.alarm = nothing, alarm
    await c.pay()
    assert led.in_flight() and said == []                             # сеть могла ещё не показать — ждём
    led.mark(wid, "sent", valid_until=time.time() - 60)
    await c.pay()
    assert led.in_flight() and said == [f"lost:{wid}"] and len(ch.sent) == 1


@sync
async def test_deposits_flood_loses_nothing(setup):
    """24.12: сотни мелких чужих переводов вокруг пополнения — оно зачислено, владельцу одно сообщение."""
    led, ch, c = setup
    code = led.account(1)["code"]
    said = []

    async def tell(chat, text):
        said.append(text)
    c.tell = tell
    await c.scan()
    ch.txs = [dep("", 1, 100 + i) for i in range(350)] + [dep(code, 5 * NANO, 60)] + [dep("", 1, 1000 + i) for i in range(350)]
    await c.scan()
    assert led.balance(1) == 5 * NANO and led.get_state("lt") == "1349"
    assert len([t for t in said if "спам" in t]) == 1


@sync
async def test_scan_stops_where_it_broke(setup):
    """Сеть упала посередине: место — после зачисленной страницы, следующий проход продолжает."""
    led, ch, c = setup
    code = led.account(1)["code"]
    await c.scan()
    ch.txs = [dep(code, NANO, 60), dep(code, NANO, 70)]
    real, calls = ch.incoming, []

    async def one_then_down(after_lt, limit=50):
        calls.append(after_lt)
        if len(calls) == 2:
            raise ConnectionError
        return await real(after_lt, 1)
    ch.incoming = one_then_down
    with pytest.raises(ConnectionError):
        await c.scan()
    assert led.balance(1) == NANO and led.get_state("lt") == "60"
    await c.scan()
    assert led.balance(1) == 2 * NANO


@sync
async def test_send_error_keeps_withdraw_until_expiry(setup):
    """Сеть не ответила на отправку: перевод мог уйти — не шлём второй раз и не возвращаем раньше срока."""
    led, ch, c = setup
    led.credit_deposit("d", led.account(1)["code"], 5 * NANO, ME)
    led.request_withdraw(1, NANO, WITHDRAW_FEE, ME)
    tries = []

    async def broken(*a, **kw):
        tries.append(a)
        raise TimeoutError
    ch.send = broken
    await c.pay()
    await c.pay()
    assert len(tries) == 1 and led.in_flight() and led.balance(1) == 4 * NANO - WITHDRAW_FEE


@sync
async def test_halt_still_confirms_what_was_sent(setup):
    """Стоп не бросает отправленный вывод на полпути, но новый не начинает."""
    led, ch, c = setup
    led.credit_deposit("d", led.account(1)["code"], 5 * NANO, ME)
    led.request_withdraw(1, NANO, WITHDRAW_FEE, ME)
    await c.pay()
    led.request_withdraw(1, NANO, WITHDRAW_FEE, ME)
    led.set_state("halt", "1")
    ch.seq = 4
    await c.pay()
    await c.pay()
    assert led.in_flight() is None and led.next_withdraw() and len(ch.sent) == 1


@sync
async def test_fund_transfer_confirms_or_expires(setup):
    led, ch, c = setup
    fund = {"market": "portals", "amount": NANO, "seqno": 3, "valid_until": time.time() + 60, "status": "sent"}
    led.set_state("fund", json.dumps(fund))
    assert c.transit() == NANO                                       # в пути — для сверки деньги не пропали
    await c.pay()
    assert c._fund_state()["status"] == "sent"
    ch.seq = 4
    await c.pay()
    assert c._fund_state()["status"] == "done" and c.transit() == NANO
    led.set_state("fund", json.dumps({**fund, "seqno": 4, "valid_until": time.time() - 60}))
    await c.pay()
    assert c._fund_state()["status"] == "failed" and c.transit() == 0


@sync
async def test_listen_survives_garbage_and_lost_redis(setup, monkeypatch):
    """Битое сообщение и обрыв Redis не останавливают ленту предложений."""
    _led, _ch, c = setup
    got = []

    class Eng:
        async def on_offer(self, o):
            got.append(o.lot_id)
    c.engine = Eng()
    good = Offer("portals", "L1", "10", "Gift #1", "Col", "M", "B", 0).dumps()

    class PubSub:
        n = 0

        async def subscribe(self, _ch):
            PubSub.n += 1
            if PubSub.n == 1:
                raise ConnectionError
            if PubSub.n == 3:
                raise asyncio.CancelledError

        async def listen(self):
            for m in ({"type": "subscribe"}, {"type": "message", "data": "{"}, {"type": "message", "data": good}):
                yield m
            await real_sleep(0)

    class Redis:
        def pubsub(self):
            return PubSub()
    real_sleep = asyncio.sleep
    monkeypatch.setattr("vault.cashier.asyncio.sleep", lambda s: real_sleep(0))
    with pytest.raises(asyncio.CancelledError):
        await c.listen(Redis())
    await real_sleep(0)
    assert got == ["L1"]
