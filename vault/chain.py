"""Казна Overwatch в блокчейне TON (20.12.2026): входящие переводы и отправка выводов.

Казна — кошелёк W5 (WalletV5R1). Секретная фраза — ТОЛЬКО в контейнере cashier (файл
VAULT_KEY_FILE на сервере, chmod 600): ни в git, ни в .env общего пользования, ни в чате.

Чтение — toncenter API v3 (комментарии к переводам он уже расшифровывает), отправка —
tonutils через toncenter. Ключ toncenter (TONCENTER_KEY) — бесплатный, из бота @toncenter;
без ключа — 1 запрос в секунду, нам хватает, но с ключом надёжнее.
"""
import base64
import hashlib
import hmac
import logging
import struct

import aiohttp
from nacl.signing import SigningKey
from pytoniq_core import Address, Cell, begin_cell
from pytoniq_core.crypto.keys import mnemonic_is_valid
from pytoniq_core.tlb.account import StateInit
from tonutils.clients.http.clients.toncenter import ToncenterClient
from tonutils.contracts.wallet.versions.v5 import WalletV5R1, WalletV5Params
from tonutils.types import NetworkGlobalID, PrivateKey
from logsetup import rarely

log = logging.getLogger("vault.chain")

API = "https://toncenter.com/api/v3"
VALID_FOR = 120          # с: подписанный вывод действует столько — потом сеть его не примет никогда


def bip39_private_key(words: list[str]) -> PrivateKey:
    """12 слов из Tonkeeper (21.12.2026: казна владельца) — это BIP39, не TON-фраза:
    seed BIP39 → SLIP-10 ed25519 по пути m/44'/607'/0' (так считает Tonkeeper).
    Проверено на сервере: получается тот же адрес W5, что показывает Tonkeeper."""
    seed = hashlib.pbkdf2_hmac("sha512", " ".join(words).encode(), b"mnemonic", 2048)
    i = hmac.new(b"ed25519 seed", seed, hashlib.sha512).digest()
    k, c = i[:32], i[32:]
    for idx in (44, 607, 0):
        i = hmac.new(c, b"\x00" + k + struct.pack(">I", idx | 0x80000000), hashlib.sha512).digest()
        k, c = i[:32], i[32:]
    sk = SigningKey(k)
    return PrivateKey(bytes(sk) + bytes(sk.verify_key))


def treasury_wallet(client, phrase: str) -> WalletV5R1:
    """Кошелёк казны из секретной фразы: TON-фраза (24 слова) или BIP39 (12 слов, Tonkeeper)."""
    words = phrase.strip().lower().split()
    if mnemonic_is_valid(words):
        return WalletV5R1.from_mnemonic(client, words)[0]
    return WalletV5R1.from_private_key(client, bip39_private_key(words))


def comment_payload(text: str) -> str:
    """BOC (base64) с текстовым комментарием — для перевода через TON Connect из приложения."""
    cell = begin_cell().store_uint(0, 32).store_snake_string(text).end_cell()
    return base64.b64encode(cell.to_boc()).decode()


def friendly(addr: str) -> str:
    """Любой вид адреса → UQ… (non-bounceable, как показывают кошельки)."""
    return Address(addr).to_str(is_user_friendly=True, is_bounceable=False, is_url_safe=True)


def same_address(a: str, b: str) -> bool:
    try:
        return Address(a) == Address(b)
    except Exception:
        return False


def _comment(msg: dict) -> str:
    content = msg.get("message_content") or {}
    dec = content.get("decoded") or {}
    if dec.get("type") == "text_comment":
        return dec.get("comment") or ""
    body = content.get("body")
    if not body:
        return ""
    try:   # toncenter не расшифровал — пробуем сами: op=0 + строка
        s = Cell.one_from_boc(base64.b64decode(body)).begin_parse()
        if s.remaining_bits >= 32 and s.load_uint(32) == 0:
            return s.load_snake_string()
    except Exception as e:
        rarely(log, "комментарий перевода не прочитался", e)
    return ""


def parse_incoming(tx: dict) -> dict | None:
    """Транзакция toncenter → входящий перевод GRAM или None (не перевод, отбит, сбой)."""
    msg = tx.get("in_msg") or {}
    if not msg.get("source"):                      # внешнее сообщение (наш же вывод)
        return None
    if msg.get("bounced"):
        return None
    if (tx.get("description") or {}).get("aborted"):
        return None
    value = int(msg.get("value") or 0)
    if value <= 0:
        return None
    return {"hash": tx["hash"], "lt": int(tx["lt"]), "amount": value,
            "sender": msg["source"], "comment": _comment(msg).strip()}


class Chain:
    def __init__(self, mnemonic: str, api_key: str | None = None):
        self.api_key = api_key or None
        self.client = ToncenterClient(NetworkGlobalID.MAINNET, api_key=self.api_key, rps_limit=1 if not api_key else 8)
        self.wallet = treasury_wallet(self.client, mnemonic)
        self.address = friendly(self.wallet.address.to_str())
        self._http: aiohttp.ClientSession | None = None

    async def start(self):
        await self.client.connect()
        self._http = aiohttp.ClientSession(headers={"X-API-Key": self.api_key} if self.api_key else {})

    async def close(self):
        await self.client.close()
        if self._http:
            await self._http.close()

    async def _get(self, path: str, **params) -> dict:
        async with self._http.get(f"{API}{path}", params=params, timeout=aiohttp.ClientTimeout(total=20)) as r:
            r.raise_for_status()
            return await r.json()

    async def incoming(self, after_lt: int, limit: int = 100) -> tuple[list[dict], int | None]:
        """Одна страница транзакций казны сразу после after_lt, от старых к новым: (входящие переводы,
        до какого lt дочитали). Нового нет — ([], None). 24.12.2026: раньше читали от новых к старым не
        дальше 2000 — при потоке мелких переводов старые пополнения пропадали бы."""
        d = await self._get("/transactions", account=self.address, limit=limit, sort="asc", start_lt=after_lt + 1)
        txs = [t for t in d.get("transactions") or [] if int(t["lt"]) > after_lt]
        if not txs:
            return [], None
        found = sorted((p for p in map(parse_incoming, txs) if p), key=lambda p: p["lt"])
        return found, max(int(t["lt"]) for t in txs)

    async def latest_lt(self) -> int:
        """lt самой свежей транзакции казны (любой) — с этого места начинаем следить."""
        d = await self._get("/transactions", account=self.address, limit=1, sort="desc")
        txs = d.get("transactions") or []
        return int(txs[0]["lt"]) if txs else 0

    async def balance(self) -> int:
        await self.wallet.refresh()
        return int(self.wallet.balance or 0)

    async def seqno(self) -> int:
        await self.wallet.refresh()
        return self.wallet.state_data.seqno if self.wallet.is_active else 0

    async def nft_owner(self, nft: str) -> str | None:
        """Чей подарок сейчас — прямо у его контракта (а не у индексатора, который отстаёт)."""
        async with self._http.post(f"{API}/runGetMethod", json={"address": nft, "method": "get_nft_data", "stack": []},
                                   timeout=aiohttp.ClientTimeout(total=10)) as r:
            r.raise_for_status()
            d = await r.json()
        if d.get("exit_code") != 0:
            raise RuntimeError(f"get_nft_data: exit {d.get('exit_code')}")
        a = Cell.one_from_boc(base64.b64decode(d["stack"][3]["value"])).begin_parse().load_address()
        return a.to_str() if a else None

    async def contract(self, address: str, nft: str) -> tuple[str, bool]:
        """(хеш кода контракта, упомянут ли в его данных этот подарок) — прямо из блокчейна."""
        d = await self._get("/accountStates", address=address, include_boc="true")
        a = d["accounts"][0]
        want = format(int.from_bytes(Address(nft).hash_part, "big"), "0256b")

        def inside(cell: Cell) -> bool:
            return want in cell.bits.to01() or any(inside(r) for r in cell.refs)
        return base64.b64decode(a["code_hash"]).hex(), inside(Cell.one_from_boc(base64.b64decode(a["data_boc"])))

    async def send(self, to: str, amount: int, comment: str | Cell, *, seqno: int, valid_until: int,
                   bounce: bool = False, state_init: StateInit | None = None) -> None:
        """Подписать и отправить перевод; comment — текст или готовое тело сообщения для контракта,
        state_init — контракт, который этот перевод создаёт. После valid_until сеть его не примет никогда — поэтому «не дошёл и срок вышел» = деньги точно не ушли."""
        await self.wallet.transfer(to, amount, body=comment, bounce=bounce, state_init=state_init,
                                   params=WalletV5Params(seqno=seqno, valid_until=valid_until))

    async def find_outgoing(self, to: str, amount: int, since: float) -> str | None:
        """Хеш нашей исходящей транзакции на `to` с суммой `amount` после `since`, или None."""
        d = await self._get("/transactions", account=self.address, limit=100, sort="desc", start_utime=int(since) - 5)
        for tx in d.get("transactions") or []:
            if (tx.get("in_msg") or {}).get("source"):
                continue
            for m in tx.get("out_msgs") or []:
                if int(m.get("value") or 0) == amount and same_address(m.get("destination") or "", to):
                    return tx["hash"]
        return None
