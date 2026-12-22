"""Кассир: зачисление пополнений, вывод (отправка, подтверждение, возврат по сроку), сверка, стоп."""
import asyncio
import functools
import time
import pytest
from aiohttp.test_utils import TestClient, TestServer
from vault.cashier import Cashier, WITHDRAW_FEE
from vault.ledger import Ledger, NANO

ME = "UQAABUWiSS3KbrPrNtg6ZYE3--hSORWwiNpUI7qKKV7DzXdR"


class FakeChain:
    address = "UQtreasury"

    def __init__(self):
        self.txs, self.bal, self.seq, self.sent, self.lt = [], 100 * NANO, 3, [], 50

    async def latest_lt(self):
        return self.lt

    async def incoming(self, after_lt, limit=50):
        return [t for t in self.txs if t["lt"] > after_lt]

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
async def test_http_needs_secret_and_checks_wallet(setup):
    led, _ch, c = setup
    async with TestClient(TestServer(c.app())) as cl:
        r = await cl.post("/account", json={"uid": 1})
        assert r.status == 403
        h = {"X-Vault-Secret": "s3"}
        r = await cl.post("/account", json={"uid": 1}, headers=h)
        v = await r.json()
        assert v["code"].startswith("OW-") and v["balance"] == 0 and v["treasury"] == "UQtreasury"
        r = await cl.post("/withdraw", json={"uid": 1, "amount": NANO}, headers=h)
        assert (await r.json())["error"] == "no_wallet"
        await cl.post("/wallet", json={"uid": 1, "address": ME}, headers=h)
        r = await cl.post("/withdraw", json={"uid": 1, "amount": NANO}, headers=h)
        assert (await r.json())["error"] == "not_enough"
        led.credit_deposit("d", v["code"], 3 * NANO, ME)
        r = await cl.post("/withdraw", json={"uid": 1, "amount": NANO, "to": ME}, headers=h)
        assert r.status == 200 and (await r.json())["balance"] == 2 * NANO - WITHDRAW_FEE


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
