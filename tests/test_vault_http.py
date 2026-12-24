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
from aiohttp.test_utils import TestClient, TestServer
from nacl.signing import SigningKey
from pytoniq_core import Address, begin_cell
from pytoniq_core.tlb.account import StateInit
from vault import walletproof
from vault.cashier import Cashier, WITHDRAW_FEE
from vault.chain import friendly
from vault.http import build_app
from models.money import NANO
from vault.ledger import Ledger

BOT = "1:T"
H = {"X-Vault-Secret": "s3"}


def sync(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        return asyncio.run(fn(*a, **kw))
    return wrapper


def signed(uid, token=BOT):
    f = {"auth_date": str(int(time.time())), "user": json.dumps({"id": uid})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(f.items()))
    key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return urlencode({**f, "hash": hmac.new(key, check.encode(), hashlib.sha256).hexdigest()})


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


class FakeChain:
    address = "UQtreasury"


class Client:
    def __init__(self, http, said):
        self.http, self.said = http, said

    async def __call__(self, path, uid=1, **body):
        r = await self.http.post(path, json={"init_data": signed(uid), **body}, headers=H)
        return r.status, await r.json()

    async def connect(self, w, uid=1):
        _, p = await self("/proof", uid)
        return await self("/wallet", uid, address=w.address, proof=w.answer(p["payload"]))


def with_cashier(fn):
    async def wrapper(tmp_path):
        led = Ledger(str(tmp_path / "v.db"))
        c = Cashier(led, FakeChain(), bot_token=BOT, secret="s3", users=frozenset({1, 2}))
        said = []

        async def tell(chat, text):
            said.append((chat, text))
        c.tell = tell
        async with TestClient(TestServer(build_app(c))) as http:
            await fn(led, c, Client(http, said))
    wrapper.__name__ = fn.__name__
    return wrapper


def put(led, uid, grams):
    led.credit_deposit(f"d{uid}{grams}{time.time()}", led.account(uid)["code"], grams * NANO, "UQx")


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
    assert (await call.http.post("/account", data="{", headers=H)).status == 400


@sync
@with_cashier
async def test_first_wallet_needs_proof_and_withdraws_at_once(led, c, call):
    w = Wallet(1)
    assert await call("/withdraw", amount=NANO) == (400, {"error": "no_wallet"})
    assert await call("/wallet", address=w.address) == (409, {"error": "proof"})
    assert (await call.connect(w))[0] == 200 and call.said == []
    assert await call("/withdraw", amount=NANO) == (400, {"error": "not_enough"})
    put(led, 1, 3)
    status, v = await call("/withdraw", amount=NANO, to=w.address)
    assert status == 200 and v["balance"] == 2 * NANO - WITHDRAW_FEE and v["hold_until"] is None
    assert (await call("/wallet", address=w.address))[0] == 200                # тот же кошелёк — подпись не нужна


@sync
@with_cashier
async def test_changed_wallet_waits_and_person_is_told(led, c, call):
    old, new = Wallet(1), Wallet(2)
    await call.connect(old)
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
    await call.connect(Wallet(1))
    put(led, 1, 5)
    a = await call("/withdraw", amount=NANO, rid="r1")
    b = await call("/withdraw", amount=NANO, rid="r1")
    assert a == b and a[0] == 200 and led.balance(1) == 4 * NANO - WITHDRAW_FEE
    assert (await call("/withdraw", amount=NANO, rid="r2"))[0] == 200
    assert led.balance(1) == 3 * NANO - 2 * WITHDRAW_FEE


@sync
@with_cashier
async def test_withdraw_limits_and_bad_input(led, c, call):
    await call.connect(Wallet(1))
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
    status, v = await call("/strike/add", **s, hours=2, under_pct=10)
    assert status == 200 and v["strikes"][0]["under_pct"] == 10 and v["strikes"][0]["expires"] > time.time()
    assert (await call("/strike/active", 2, id=v["id"], active=False))[0] == 404   # чужую заявку не тронуть
    assert not (await call("/strike/active", id=v["id"], active=False))[1]["strikes"][0]["active"]
    for i in range(10):
        status, v = await call("/strike/add", **s, rid=f"r{i}")
    again = await call("/strike/add", **s, rid="r9")                               # повтор — та же заявка, даже на пределе
    assert again[0] == 200 and again[1]["id"] == v["id"] and len(again[1]["strikes"]) == 11
    assert (await call("/strike/add", **s))[1] == {"error": "limit"}


# ── подпись кошелька ──
KEY = b"k" * 32


@pytest.mark.parametrize("at", walletproof.KEY_AT)
def test_proof_of_every_wallet_kind(at):
    w = Wallet(1, at)
    assert walletproof.check(KEY, 1, w.address, w.answer(walletproof.payload(KEY, 1)))


def test_proof_forgeries():
    me, other = Wallet(1), Wallet(2)
    good = me.answer(walletproof.payload(KEY, 1))
    ok = functools.partial(walletproof.check, KEY)
    assert not ok(2, me.address, good)                                         # подписано для другого человека
    assert not ok(1, other.address, good)                                      # для другого адреса
    assert not ok(1, me.address, {**good, "public_key": other.pub.hex()})      # чужой ключ
    assert not ok(1, me.address, me.answer(walletproof.payload(KEY, 1), "evil.com"))
    assert not ok(1, me.address, me.answer(f"{int(time.time()) - 5}.{walletproof._mark(KEY, 1, int(time.time()) - 5)}"))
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
