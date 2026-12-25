"""Подтверждение кошелька (TON Proof, 24.12.2026): вывод — только на кошелёк, владение которым
человек подтвердил подписью. Лишних действий нет: кошелёк подписывает прямо при подключении.

  payload(uid)  — одноразовая строка для кошелька: до какого времени годна и наша отметка «для этого человека»
  check(...)    — подпись верна, сделана для нашего сайта, этого человека и этого адреса
Формат: docs.ton.org → TON Connect → Verifying signed-in users.
"""
import base64
import hashlib
import hmac
import secrets
import time

from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey
from pytoniq_core import Address, Cell
from pytoniq_core.tlb.account import StateInit

DOMAIN = "overwatchgifts.help"      # адрес из tonconnect-manifest.json — его подписывает кошелёк
TTL = 30 * 60                       # с — сколько ждём подпись после открытия окна кошельков
KEY_AT = (32, 64, 65)               # бит, с которого лежит ключ в данных кошелька: v1–v2, v3–v4, v5


def _mark(key: bytes, uid: int, head: str) -> str:
    return hmac.new(key, f"{uid}.{head}".encode(), hashlib.sha256).hexdigest()[:32]


def payload(key: bytes, uid: int) -> str:
    """Каждый раз новая строка: срок, случайная часть и наша отметка."""
    head = f"{int(time.time()) + TTL}.{secrets.token_hex(8)}"
    return f"{head}.{_mark(key, uid, head)}"


def _payload_ok(key: bytes, uid: int, text: str) -> bool:
    head, _, mark = text.rpartition(".")
    until = head.partition(".")[0]
    return until.isdigit() and int(until) >= time.time() and hmac.compare_digest(mark, _mark(key, uid, head))


def _key_in_state(address: Address, state_init: str, public_key: bytes) -> bool:
    """Ключ — от этого адреса: адрес кошелька и есть хеш его начального состояния, а ключ лежит внутри."""
    cell = Cell.one_from_boc(base64.b64decode(state_init))
    if cell.hash != address.hash_part:
        return False
    data = StateInit.deserialize(cell.begin_parse()).data
    for at in KEY_AT:
        s = data.begin_parse()
        if s.remaining_bits >= at + 256 and s.skip_bits(at).load_bytes(32) == public_key:
            return True
    return False


def signed_digest(address: Address, proof: dict) -> bytes:
    domain = proof["domain"]["value"].encode()
    message = (b"ton-proof-item-v2/" + address.wc.to_bytes(4, "big", signed=True) + address.hash_part
               + len(domain).to_bytes(4, "little") + domain
               + int(proof["timestamp"]).to_bytes(8, "little") + proof["payload"].encode())
    return hashlib.sha256(b"\xff\xff" + b"ton-connect" + hashlib.sha256(message).digest()).digest()


def check(key: bytes, uid: int, address: str, answer: dict | None, used: dict[str, float] | None = None) -> bool:
    """answer — {proof, public_key, state_init} из приложения. Любая неточность — False.
    used — строки, которые уже пригодились: второй раз та же не подойдёт."""
    try:
        proof, public_key, addr = answer["proof"], bytes.fromhex(answer["public_key"]), Address(address)
        if proof["domain"]["value"] != DOMAIN or not _payload_ok(key, uid, proof["payload"]):
            return False
        if not _key_in_state(addr, answer["state_init"], public_key):
            return False
        VerifyKey(public_key).verify(signed_digest(addr, proof), base64.b64decode(proof["signature"]))
        if used is not None:
            now = time.time()
            for old in [k for k, until in used.items() if until < now]:
                del used[old]
            if proof["payload"] in used:
                return False
            used[proof["payload"]] = now + TTL
        return True
    except (BadSignatureError, KeyError, TypeError, ValueError, AttributeError):
        return False
    except Exception:           # битая ячейка: pytoniq_core бросает разное
        return False
