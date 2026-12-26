"""Вход к кассиру: кто человек — из подписи Telegram; кошелёк — только подтверждённый; один запрос — один вывод."""
import asyncio
import base64
import functools
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

import tgauth
from aiohttp.test_utils import TestClient, TestServer
from nacl.signing import SigningKey
from pytoniq_core import Address, begin_cell
from pytoniq_core.tlb.account import StateInit
from vault import walletproof
from vault.cashier import Cashier, WITHDRAW_FEE
from vault.chain import friendly
from vault.http import build_app
from models.money import NANO
from vault.ledger import Ledger, NotEnough

BOT = "1:T"
H = {"X-Vault-Secret": "s3"}


def sync(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        return asyncio.run(fn(*a, **kw))
    return wrapper


TELEGRAM = SigningKey(b"T" * 32)            # «ключ Telegram» для тестов


@pytest.fixture(autouse=True)
def telegram_key(monkeypatch):
    monkeypatch.setattr(tgauth, "TELEGRAM_KEY", bytes(TELEGRAM.verify_key).hex())


def signed(uid, token=BOT, age=0, key=TELEGRAM):
    f = {"auth_date": str(int(time.time()) - age), "user": json.dumps({"id": uid})}
    text = "\n".join([f"{token.split(':')[0]}:WebAppData", *(f"{k}={v}" for k, v in sorted(f.items()))])
    f["signature"] = base64.urlsafe_b64encode(key.sign(text.encode()).signature).decode().rstrip("=")
    check = "\n".join(f"{k}={v}" for k, v in sorted(f.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return urlencode({**f, "hash": hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()})


class Wallet:
    """Настоящий кошелёк: ключ, адрес из начального состояния и подпись TON Proof."""

    def __init__(self, n, at=64):
        self.key = SigningKey(bytes([n]) * 32)
        self.pub = bytes(self.key.verify_key)
        data = begin_cell().store_bits("0" * at).store_bytes(self.pub).end_cell()
        self.state = StateInit(code=begin_cell().store_uint(n, 8).end_cell(), data=data).serialize()
        self.address = friendly(Address((0, self.state.hash)).to_str())

    def answer(self, payload, domain=walletproof.DOMAIN):
        proof = {"timestamp": int(time.time()), "payload": payload,
                 "domain": {"lengthBytes": len(domain), "value": domain}}
        proof["signature"] = base64.b64encode(
            self.key.sign(walletproof.signed_digest(Address(self.address), proof)).signature).decode()
        return {"proof": proof, "public_key": self.pub.hex(), "state_init": base64.b64encode(self.state.to_boc()).decode()}


KEY = b"k" * 32


class FakeChain:
    address = "UQtreasury"


class Client:
    def __init__(self, http, said, led=None, asked=None):
        self.http, self.said, self.led, self.asked = http, said, led, asked

    async def __call__(self, path, uid=1, age=0, **body):
        r = await self.http.post(path, json={"init_data": signed(uid, age=age), **body}, headers=H)
        return r.status, await r.json()

    async def connect(self, w, uid=1):
        _, p = await self("/proof", uid)
        return await self("/wallet", uid, address=w.address, proof=w.answer(p["payload"]))

    async def own(self, w, uid=1):
        """Кошелёк, которым человек пользуется давно: пауза прошла."""
        await self.connect(w, uid)
        self.led.db.execute("UPDATE accounts SET hold_until=NULL, safe_wallet=wallet WHERE uid=?", (uid,))
        self.said.clear()
        self.asked.clear()

    async def tap(self, what, number, uid=1, yes=True, secret="b0t"):
        r = await self.http.post("/confirm", json={"what": what, "id": number, "uid": uid, "yes": yes}, headers={"X-Bot-Secret": secret})
        return r.status, await r.json()


def with_cashier(fn):
    async def wrapper(tmp_path):
        led = Ledger(str(tmp_path / "v.db"))
        c = Cashier(led, FakeChain(), bot_token=BOT, secret="s3", users=frozenset({1, 2}), bot_secret="b0t")
        said, asked = [], []

        async def tell(chat, text):
            said.append((chat, text))
            return True

        async def ask(chat, text, what, number):
            asked.append((chat, what, number))
            return True
        c.tell, c.ask = tell, ask
        async with TestClient(TestServer(build_app(c))) as http:
            await fn(led, c, Client(http, said, led, asked))
    wrapper.__name__ = fn.__name__
    return wrapper


def put(led, uid, grams, sender="UQx"):
    led.credit_deposit(f"d{uid}{grams}{time.time()}", led.account(uid)["code"], grams * NANO, sender)


@sync
@with_cashier
async def test_person_comes_from_signature_only(led, c, call):
    put(led, 2, 5)
    r = await call.http.post("/account", json={"init_data": signed(1)})
    assert r.status == 403                                                     # без секрета API
    r = await call.http.post("/account", json={"init_data": signed(1), "uid": 2}, headers=H)
    assert r.status == 200 and (await r.json())["balance"] == 0                # «я второй» в теле не помогает
    for bad in ({"uid": 2}, {"init_data": signed(2, "9:OTHER")}, {"init_data": "x"}):
        assert (await call.http.post("/account", json=bad, headers=H)).status == 401
    assert (await call("/account", 3))[0] == 403                               # Vault не открыт
    c.users = None                                                             # VAULT_OPEN: пускаем всех, но только с подписью
    assert (await call("/account", 3))[0] == 200
    assert (await call.http.post("/account", json={"init_data": "x"}, headers=H)).status == 401
    assert (await call.http.post("/account", data="{", headers=H)).status == 400


@sync
@with_cashier
async def test_first_wallet_needs_proof_and_waits_a_day(led, c, call):
    w = Wallet(1)
    assert await call("/withdraw", amount=NANO) == (400, {"error": "no_wallet"})
    assert await call("/wallet", address=w.address) == (409, {"error": "proof"})
    status, v = await call.connect(w)                                          # атака аудита 26.12: подложенный первый кошелёк
    assert status == 200 and v["hold_until"] is None                           # денег ещё нет — пугать паузой незачем
    assert len(call.said) == 1 and "is connected" in call.said[0][1]           # человек об этом узнал
    put(led, 1, 1)                                                             # пополнили с другого кошелька
    assert (await call("/account"))[1]["hold_until"] > time.time() + 23 * 3600
    assert await call("/withdraw", amount=NANO // 2, to=w.address) == (409, {"error": "hold"})
    led.db.execute("UPDATE accounts SET hold_until=?", (time.time() - 1,))
    assert await call("/withdraw", amount=NANO) == (400, {"error": "not_enough"})
    put(led, 1, 3)
    status, v = await call("/withdraw", amount=NANO, to=w.address)
    assert status == 200 and v["balance"] == 3 * NANO - WITHDRAW_FEE and v["hold_until"] is None
    assert (await call("/wallet", address=w.address))[0] == 200                # тот же кошелёк — подпись не нужна


@sync
@with_cashier
async def test_new_person_does_not_wait(led, c, call):
    """Подключил кошелёк, пополнил с него — вывод и подарки туда сразу. Чужому кошельку это не помогает."""
    mine, thief = Wallet(1), Wallet(2)
    await call.connect(mine)
    put(led, 1, 5, mine.address)
    status, v = await call("/withdraw", amount=NANO, to=mine.address)
    assert status == 200 and v["hold_until"] is None and led.payout_wallet(1) == mine.address
    await call.connect(thief)
    assert await call("/withdraw", amount=NANO, to=thief.address) == (409, {"error": "hold"})
    put(led, 1, 1, thief.address)                                              # и свой перевод вору паузу не снимет
    assert (await call("/withdraw", amount=NANO))[1] == {"error": "hold"}


@sync
@with_cashier
async def test_planted_first_wallet_gets_nothing(led, c, call):
    """Вор подключил свой кошелёк до человека; человек подключил свой, пополнил; вор вернул свой."""
    thief, mine = Wallet(1), Wallet(2)
    await call.connect(thief)
    await call.connect(mine)
    put(led, 1, 5, mine.address)
    assert led.payout_wallet(1) == mine.address
    await call.connect(thief)
    assert (await call("/withdraw", amount=NANO))[1] == {"error": "hold"} and led.payout_wallet(1) is None


@sync
@with_cashier
async def test_changed_wallet_waits_and_person_is_told(led, c, call):
    old, new = Wallet(1), Wallet(2)
    await call.own(old)
    put(led, 1, 5)
    status, v = await call.connect(new)
    assert status == 200 and v["wallet"] == new.address and v["hold_until"] > time.time() + 23 * 3600
    assert len(call.said) == 1 and call.said[0][0] == 1 and "wallet was changed" in call.said[0][1]
    assert await call("/withdraw", amount=NANO, to=new.address) == (409, {"error": "hold"})
    assert led.payout_wallet(1) is None                                        # и подарки Autobuy туда не уходят
    await call("/wallet", address=None)                                        # отключить и подключить — не обход
    await call.connect(new)
    assert (await call("/withdraw", amount=NANO))[1] == {"error": "hold"}
    await call.connect(old)                                                    # вернул свой — сразу можно
    assert (await call("/withdraw", amount=NANO, to=old.address))[0] == 200


@sync
@with_cashier
async def test_hold_ends_by_itself(led, c, call):
    await call.connect(Wallet(1))
    await call.connect(Wallet(2))
    put(led, 1, 5)
    led.db.execute("UPDATE accounts SET hold_until=?", (time.time() - 1,))
    assert (await call("/withdraw", amount=NANO))[0] == 200


@sync
@with_cashier
async def test_same_request_twice_is_one_withdrawal(led, c, call):
    await call.own(Wallet(1))
    put(led, 1, 5)
    a = await call("/withdraw", amount=NANO, rid="r1")
    b = await call("/withdraw", amount=NANO, rid="r1")
    assert a == b and a[0] == 200 and led.balance(1) == 4 * NANO - WITHDRAW_FEE
    assert (await call("/withdraw", amount=NANO, rid="r2"))[0] == 200
    assert led.balance(1) == 3 * NANO - 2 * WITHDRAW_FEE


@sync
@with_cashier
async def test_withdraw_limits_and_bad_input(led, c, call):
    await call.own(Wallet(1))
    put(led, 1, 100)
    assert (await call("/withdraw", amount=1))[1] == {"error": "amount"}
    assert (await call("/withdraw", amount=51 * NANO))[1] == {"error": "amount"}
    assert (await call("/withdraw", amount=NANO, to=Wallet(3).address))[1] == {"error": "wallet_changed"}
    assert (await call("/withdraw", amount="x"))[0] == 400 and (await call("/withdraw"))[0] == 400
    assert (await call("/wallet", address="junk"))[0] == 400
    led.set_state("halt", "1")
    assert (await call("/withdraw", amount=NANO))[1] == {"error": "paused"}
    assert led.balance(1) == 100 * NANO


@sync
@with_cashier
async def test_strike_rules(led, c, call):
    s = {"collection": "Hoarse Horses", "max_price": NANO, "markets": ["portals"]}
    assert (await call("/strike/add", **s))[0] == 503                          # площадок нет

    class Eng:
        def reload(self): ...
    class M:
        delivery_fee = 5
    c.engine, c.markets = Eng(), {"portals": M()}
    assert (await call("/strike/add", **{**s, "max_price": 1}))[1] == {"error": "amount"}
    assert (await call("/strike/add", **{**s, "markets": ["nope"]}))[1] == {"error": "bad"}
    status, v = await call("/strike/add", **s, hours=2, under_pct=10, skip_chain=True)
    assert v["strikes"][0]["skip_chain"] == 1
    assert status == 200 and v["strikes"][0]["under_pct"] == 10 and v["strikes"][0]["expires"] > time.time()
    assert (await call("/strike/active", 2, id=v["id"], active=False))[0] == 404   # чужую заявку не тронуть
    assert not (await call("/strike/active", id=v["id"], active=False))[1]["strikes"][0]["active"]
    for i in range(10):
        status, v = await call("/strike/add", **s, rid=f"r{i}")
    again = await call("/strike/add", **s, rid="r9")                               # повтор — та же заявка, даже на пределе
    assert again[0] == 200 and again[1]["id"] == v["id"] and len(again[1]["strikes"]) == 11
    assert (await call("/strike/add", **s))[1] == {"error": "limit"}
    first = again[1]["strikes"][0]["id"]
    assert (await call("/strike/active", id=first, active=True))[1] == {"error": "limit"}   # и включением старых предел не обойти
    assert len(led.strikes(1, active_only=True)) == 10


# ── аудит 26.12.2026: каждая атака, которая тогда проходила ──
@sync
@with_cashier
async def test_bot_token_alone_does_not_open_vault(led, c, call):
    """Токен бота есть у всех наших процессов: подпись им верна, но Telegram этого не подписывал."""
    forged = signed(1, key=SigningKey(b"E" * 32))
    no_sign = signed(1, key=SigningKey(b"E" * 32)).replace("signature=", "sig=")
    for bad in (forged, no_sign):
        assert (await call.http.post("/account", json={"init_data": bad}, headers=H)).status == 401


@sync
@with_cashier
async def test_old_sign_in_only_looks(led, c, call):
    """Подпись входа, украденная час назад: смотреть можно, трогать деньги — нет."""
    w = Wallet(1)
    await call.own(w)
    put(led, 1, 5)
    old = 2 * 3600
    assert (await call("/account", age=old))[0] == 200 and (await call("/strikes", age=old))[0] == 200
    assert (await call("/withdraw", age=old, amount=NANO, to=w.address))[1] == {"error": "expired"}
    assert (await call("/wallet", age=old, address=Wallet(2).address, proof=None))[1] == {"error": "expired"}
    assert (await call("/wallet", age=old, address=w.address))[0] == 200        # свой прежний кошелёк — просто показать баланс
    assert (await call("/strike/active", age=old, id=1, active=True))[1] == {"error": "expired"}
    assert led.balance(1) == 5 * NANO


@sync
@with_cashier
async def test_big_withdraw_waits_for_the_button(led, c, call):
    w = Wallet(1)
    await call.own(w)
    put(led, 1, 200)
    for _ in range(2):
        assert (await call("/withdraw", amount=30 * NANO, to=w.address, rid="big"))[0] == 200
    assert len(call.asked) == 1 and led.next_withdraw() is None                 # не отправляем и второй раз не спрашиваем
    _, what, n = call.asked[0]
    assert (await call.tap(what, n, secret="s3"))[0] == 403                     # api со своим секретом «да» не скажет
    assert (await call.tap(what, n, uid=2))[1] == {"ok": False}
    assert (await call.tap(what, n))[1] == {"ok": True} and led.next_withdraw()["id"] == n
    assert (await call.tap(what, n, yes=False))[1] == {"ok": False}             # уже решено
    await call("/withdraw", amount=NANO, to=w.address, rid="tail")              # мелкими частями кнопку не обойти
    _, what, n = call.asked[1]
    assert (await call.tap(what, n, yes=False))[1] == {"ok": True}
    assert led.balance(1) == 170 * NANO - WITHDRAW_FEE


@sync
@with_cashier
async def test_unanswered_withdraw_returns(led, c, call):
    w = Wallet(1)
    await call.own(w)
    put(led, 1, 40)
    await call("/withdraw", amount=30 * NANO, to=w.address)
    led.db.execute("UPDATE entries SET created=created-1000 WHERE kind='withdraw'")
    assert (await call.tap("w", call.asked[0][2]))[1] == {"ok": False}
    led.drop_unconfirmed()
    assert led.balance(1) == 40 * NANO

    async def silent(*a):
        return False
    c.ask = silent                                                              # бот не может написать человеку
    assert (await call("/withdraw", amount=30 * NANO, to=w.address, rid="z"))[1] == {"error": "no_chat"}
    assert led.balance(1) == 40 * NANO


@sync
@with_cashier
async def test_day_limit(led, c, call):
    w = Wallet(1)
    await call.own(w)
    put(led, 1, 1000)
    got = [(await call("/withdraw", amount=49 * NANO, to=w.address, rid=f"r{i}"))[0] for i in range(10)]
    assert got.count(200) == 2 and led.balance(1) > 900 * NANO


@sync
@with_cashier
async def test_too_many_money_requests(led, c, call):
    await call.own(Wallet(1))
    got = [(await call("/withdraw", amount=1))[0] for _ in range(25)]
    assert got[:20] == [400] * 20 and got[20:] == [429] * 5 and (await call("/account"))[0] == 200


@sync
@with_cashier
async def test_big_strike_waits_for_the_button(led, c, call):
    class Eng:
        def reload(self): ...
    c.engine, c.markets = Eng(), {"portals": type("M", (), {"delivery_fee": 5})()}
    s = {"collection": "Hoarse Horses", "max_price": 20 * NANO}
    led.credit_deposit("dep", led.account(1)["code"], 100 * NANO, "UQx")
    a = (await call("/strike/add", **s, rid="a"))[1]["id"]
    assert len(led.strikes(1, active_only=True)) == 1 and "is on" in call.said[-1][1]        # о каждой новой заявке — сообщение
    b = (await call("/strike/add", **s, rid="b"))[1]["id"]                       # вместе уже больше предела
    assert [x["id"] for x in led.strikes(1, active_only=True)] == [a] and call.asked == [(1, "s", b)]
    await call("/strike/active", id=b, active=False)
    await call("/strike/active", id=b, active=True)                             # выключить и включить — не обход
    assert len(led.strikes(1, active_only=True)) == 1
    assert (await call.tap("s", b, uid=2))[1] == {"ok": False} and (await call.tap("s", b))[1] == {"ok": True}
    assert len(led.strikes(1, active_only=True)) == 2


def test_proof_works_once():
    w, used = Wallet(1), {}
    good = w.answer(walletproof.payload(KEY, 1))
    assert walletproof.check(KEY, 1, w.address, good, used) and not walletproof.check(KEY, 1, w.address, good, used)


# ── подпись кошелька ──


@pytest.mark.parametrize("at", walletproof.KEY_AT)
def test_proof_of_every_wallet_kind(at):
    w = Wallet(1, at)
    assert walletproof.check(KEY, 1, w.address, w.answer(walletproof.payload(KEY, 1)))


def test_proof_forgeries():
    me, other, late = Wallet(1), Wallet(2), f"{int(time.time()) - 5}.aa"
    good = me.answer(walletproof.payload(KEY, 1))
    ok = functools.partial(walletproof.check, KEY)
    assert not ok(2, me.address, good)                                         # подписано для другого человека
    assert not ok(1, other.address, good)                                      # для другого адреса
    assert not ok(1, me.address, {**good, "public_key": other.pub.hex()})      # чужой ключ
    assert not ok(1, me.address, me.answer(walletproof.payload(KEY, 1), "evil.com"))
    assert not ok(1, me.address, me.answer(f"{late}.{walletproof._mark(KEY, 1, late)}"))
    assert not ok(1, me.address, {**good, "proof": {**good["proof"], "timestamp": 1}})
    for junk in (None, {}, "x", {**good, "state_init": "!!"}, {**good, "public_key": "zz"}):
        assert not ok(1, me.address, junk)


def test_proof_of_real_wallets():
    """Настоящие V4 и V5 (их делают Tonkeeper, MyTonWallet, Telegram Wallet): ключ находим в их состоянии."""
    from tonutils.clients.http.clients.toncenter import ToncenterClient
    from tonutils.contracts.wallet.versions.v4 import WalletV4R2
    from tonutils.contracts.wallet.versions.v5 import WalletV5R1
    from tonutils.types import NetworkGlobalID
    client = ToncenterClient(NetworkGlobalID.MAINNET, rps_limit=1)
    for kind in (WalletV4R2, WalletV5R1):
        w, _pub, _priv, _words = kind.create(client)
        state = base64.b64encode(w.state_init.serialize().to_boc()).decode()
        assert walletproof._key_in_state(w.address, state, bytes(w.public_key.as_bytes)), kind.__name__


@sync
@with_cashier
async def test_deleted_order_never_buys(led, c, call):
    class Eng:
        def reload(self): ...
    c.engine, c.markets = Eng(), {"portals": type("M", (), {"delivery_fee": 5})()}
    s = {"collection": "Hoarse Horses", "qty": 2}
    put(led, 1, 100)
    a = (await call("/strike/add", **s, max_price=NANO, rid="a"))[1]["id"]
    buy = {"price": NANO, "fee": 5, "gift": "G #1", "lot_id": "L", "market": "portals"}
    e = led.reserve_buy(a, 1, **buy)                                             # покупка уже началась
    assert (await call("/strike/delete", 2, id=a))[0] == 404                     # чужую не удалить
    assert (await call("/strike/delete", id=a))[1]["strikes"] == []
    with pytest.raises(NotEnough):
        led.reserve_buy(a, 1, **{**buy, "lot_id": "M"})
    led.settle_buy(e, True)                                                      # начатая дошла до конца: деньги учтены
    assert led.balance(1) == 99 * NANO - 5 and len(led.open_buys()) == 1
    assert (await call("/strike/active", id=a, active=True))[0] == 404 and (await call("/strike/delete", id=a))[0] == 404
    b = (await call("/strike/add", **s, max_price=40 * NANO, rid="b"))[1]["id"]  # крупная, ждёт кнопку
    await call("/strike/delete", id=b)
    assert (await call.tap("s", b))[1] == {"ok": False} and led.strikes(1, active_only=True) == []


@sync
@with_cashier
async def test_order_without_gram_is_not_called_on(led, c, call):
    """Денег нет — заявка сохранена, но «is on» не пишем: человек ждал бы зря (27.12.2026)."""
    class Eng:
        def reload(self): ...
    c.engine, c.markets = Eng(), {"portals": type("M", (), {"delivery_fee": 5})()}
    s = {"collection": "Hoarse Horses", "max_price": NANO}
    await call("/strike/add", **s, rid="a")
    assert "is saved" in call.said[-1][1] and "Top up" in call.said[-1][1] and "is on" not in call.said[-1][1]
    await call("/strike/add", **s, under_pct=10, rid="b")
    assert "Top up" in call.said[-1][1]
    led.credit_deposit("dep", led.account(1)["code"], NANO + 5, "UQx")
    await call("/strike/add", **s, rid="c")
    assert "is on" in call.said[-1][1] and "Top up" not in call.said[-1][1]
