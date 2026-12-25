"""Кассир: зачисление пополнений, вывод (отправка, подтверждение, возврат по сроку), сверка, стоп."""
import asyncio
import functools
import json
import time
import pytest
from strike.offer import Offer
from strike.prices import seal
from vault import admin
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
    good = Offer("portals", "L1", "10", "Gift #1", "Col", "M", "B")
    late = Offer("portals", "OLD", "10", "Gift #1", "Col", seen_at=time.time() - 600)

    class PubSub:
        n = 0

        async def subscribe(self, _ch):
            PubSub.n += 1
            if PubSub.n == 1:
                raise ConnectionError
            if PubSub.n == 3:
                raise asyncio.CancelledError

        async def listen(self):
            for m in ({"type": "subscribe"}, {"type": "message", "data": "{"},
                      {"type": "message", "data": good.dumps()}, {"type": "message", "data": seal(late.dumps())},   # без подписи; старый
                      {"type": "message", "data": seal(good.dumps())}):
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


# ── аудит 26.12.2026 ──
class Desk:
    """Касса площадки: деньги приходят, когда их довезли."""
    desk, keep, delivery_fee = "", 0, 0

    def __init__(self):
        self.bal, self.to = 0, ME

    async def balance(self):
        return self.bal

    funds = balance

    async def deposit_target(self):
        return self.to, "memo"


def with_desk(tmp_path):
    led, ch, m = Ledger(str(tmp_path / "v.db")), FakeChain(), Desk()
    c = Cashier(led, ch, owner=99, secret="s3", markets={"portals": m})
    told = []

    async def tell(chat, text, **kw):
        told.append((chat, text))
        return True

    async def arrive():
        """Последний перевод дошёл: из казны ушло, у кассы появилось (если вёз ей)."""
        to, amount, _ = ch.sent[-1]
        ch.bal -= amount
        ch.seq += 1
        if to == m.to:
            m.bal += amount
        await c.pay()
    c.tell, c.told, c.arrive = tell, told, arrive
    return led, ch, m, c


def put(led, uid, grams):
    led.credit_deposit(f"d{uid}{grams}{time.time()}", led.account(uid)["code"], int(grams * NANO), ME)


THEM = "UQThem"


@sync
async def test_one_person_cannot_freeze_the_others(tmp_path):
    """Заявка увезла деньги на кассу, человек передумал и просит вывод: ждёт он один, а не все."""
    led, ch, m, c = with_desk(tmp_path)
    put(led, 1, 90)
    put(led, 2, 90)
    ch.bal = 181 * NANO
    sid = led.add_strike(1, "Col", 89 * NANO)
    c.engine.reload()
    await c.pay()
    await c.arrive()
    assert m.bal >= 89 * NANO
    led.set_strike_active(1, sid, False)
    c.engine.reload()
    led.request_withdraw(1, 50 * NANO, WITHDRAW_FEE, ME)
    led.request_withdraw(2, 50 * NANO, WITHDRAW_FEE, THEM)
    n = len(ch.sent)
    await c.pay()
    assert len(ch.sent) == n + 1 and ch.sent[-1][0] == THEM                 # второй прошёл вперёд, деньги — его
    assert any(chat == 1 and "on its way back" in text for chat, text in c.told)
    await c.arrive()
    ch.bal, m.bal = ch.bal + m.bal, 0                                       # владелец вернул деньги с кассы
    await c.pay()                                                           # учёт это видит…
    await c.pay()
    assert ch.sent[-1][:2] == (ME, 50 * NANO)                               # …и первый тоже получил своё


@sync
async def test_fund_takes_only_the_money_of_those_who_buy(tmp_path):
    led, ch, _m, c = with_desk(tmp_path)
    put(led, 1, 20)
    put(led, 2, 80)
    ch.bal = 100 * NANO                                                     # запаса Overwatch нет
    led.add_strike(1, "Col", 20 * NANO)
    c.engine.reload()
    await c.pay()
    assert ch.sent[-1][1] <= 20 * NANO and led.away("portals") == {1: ch.sent[-1][1]}
    await c.arrive()
    assert sum(led.at_home().values()) <= ch.bal                                          # 80 второго на месте
    led.spend_away("portals", 1, 20 * NANO)
    assert led.away("portals") == {}


@sync
async def test_check_runs_before_every_payout(setup):
    """Индексатор солгал о пополнении — вывод не уходит, всё стоит."""
    led, ch, c = setup
    put(led, 2, 100)
    led.set_state("lt", "1")
    ch.txs = [dep(led.account(1)["code"], 40 * NANO, 5)]                    # в казне ровно 100 чужих
    await c.scan()
    led.request_withdraw(1, 39 * NANO, WITHDRAW_FEE, ME)
    await c.pay()
    assert ch.sent == []                                                    # на это ушли бы деньги второго
    put(led, 3, 2)
    led.request_withdraw(3, NANO, WITHDRAW_FEE, ME)
    ch.bal = 1418 * NANO // 10                                              # чужое цело, но в сумме не сходится
    await c.pay()
    assert ch.sent == [] and c.halted()


@sync
async def test_money_waiting_in_the_queue_is_not_spent_on_others(tmp_path):
    """Двое попросили вывод, деньги первого на кассе: за счёт второго первый не уйдёт."""
    led, ch, _m, c = with_desk(tmp_path)
    put(led, 1, 50)
    put(led, 2, 50)
    ch.bal = 51 * NANO
    led.set_away("portals", {1: 50 * NANO})
    c.engine.shares = lambda name: {}
    led.request_withdraw(1, 40 * NANO, WITHDRAW_FEE, ME)
    led.request_withdraw(2, 49 * NANO, WITHDRAW_FEE, THEM)

    async def fine():
        pass
    c.check = fine                                                          # здесь важна только очередь
    await c.pay()
    assert [to for to, _, _ in ch.sent] == [THEM]


@sync
async def test_house_day_limit_asks_the_owner(tmp_path, monkeypatch):
    led, ch, _m, c = with_desk(tmp_path)
    monkeypatch.setattr("vault.cashier.HOUSE_DAY_LIMIT", 60 * NANO)
    asked = []

    async def ask(chat, text, what, number):
        asked.append((chat, what, number))
        return True
    c.ask, ch.bal = ask, 201 * NANO
    for uid in (1, 2):
        put(led, uid, 100)
        led.request_withdraw(uid, 40 * NANO, WITHDRAW_FEE, ME)
    await c.pay()
    await c.arrive()
    await c.pay()
    await c.pay()
    assert len(ch.sent) == 1 and len(asked) == 1 and asked[0][:2] == (99, "a")
    assert not await c.answer("a", asked[0][2], 1, True)                     # не владелец
    assert await c.answer("a", asked[0][2], 99, True)
    await c.pay()
    assert len(ch.sent) == 2


@sync
async def test_changed_desk_address_stops_funding(tmp_path):
    led, ch, m, c = with_desk(tmp_path)
    put(led, 1, 90)
    ch.bal = 200 * NANO
    led.set_state("pin:portals", ME)
    m.to = "UQattacker"
    led.add_strike(1, "Col", 80 * NANO)
    c.engine.reload()
    await c.pay()
    assert ch.sent == [] and any("ДРУГОЙ адрес" in t for _, t in c.told)


def test_owner_commands(tmp_path):
    led = Ledger(str(tmp_path / "v.db"))
    assert "СТОИТ" in admin.run(led, "halt") and "работает" in admin.run(led, "go")
    assert ME in admin.run(led, "pin", "portals", ME) and "docker" in admin.run(led, "чушь")
