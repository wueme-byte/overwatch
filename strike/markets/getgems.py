"""Autobuy (Strike) на GetGems (24.12.2026): покупка подарков, которые уже в блокчейне.

Касса — отдельный кошелёк TON (файл GETGEMS_KEY_FILE, виден только контейнеру cashier). Не казна:
казна шлёт переводы строго по одному, и покупка ждала бы чужой вывод; и под риском только касса.

Покупка: GetGems готовит перевод (/nfts/buy-fix-price), мы сверяем получателя и сумму, подписываем
и отправляем сами. Чем кончилось, спрашиваем у блокчейна — чей теперь подарок, а не у GetGems.
Перехватили — контракт возвращает деньги (bounce), теряем только комиссию сети (меньше 0.01 GRAM).

Берём только contractType «sale-contract». Подарки вне блокчейна («offchain», MRKT) GetGems тоже продаёт
через API; лоты MRKT покупает strike/markets/mrkt.py — та же касса, но другой перевод и доставка.
"""
import asyncio
import base64
import logging
import time

from pytoniq_core import Cell
from tonutils.contracts.nft.tlb import NFTTransferBody

from fetchers import getgems as api
from strike.markets.base import NO_WALLET, TROUBLE, Delivery, Fill, Market, Refused
from strike.offer import Offer
from vault.chain import Chain, same_address
from models.money import NANO

log = logging.getLogger("strike.getgems")

# Сверх цены в переводе не больше 0.35 GRAM: новый контракт просит 0.0048, старый (6b95…) — 0.3 и всё возвращает
# покупателю тем же заходом (26.12.2026, три настоящие покупки в сети: послано +0.3, вернулось 0.30–0.32)
MAX_EXTRA = NANO * 35 // 100
GAS = NANO // 20             # запас кошелька на комиссию самой отправки
TRANSFER = NANO // 20        # 0.05 GRAM прикладываем к передаче подарка, лишнее возвращается на кассу
VALID = 60                   # с — подписанная покупка действует столько, потом сеть её не примет никогда
LATE = 15                    # с — запас на отставание узла: раньше не говорим «не прошла»
OWNER_WAIT = 40              # с — ждём, пока подарок сменит владельца
QUOTE_TTL = 20               # с — объявление, принесённое лентой, свежее этого не перечитываем
BOUNCE_S = 90                # с — деньги за перехваченный лот ещё летят назад (для сверки)


# Код контрактов продажи GetGems (hex), увиденных вживую 26.12.2026. Появится новый — откажемся, а не поверим
SALE_CODES = frozenset(base64.b64decode(x).hex() for x in ("8k0Y8Bj2bsonmo84WeXCgQ2xUkCsKnQpJf/2jWVCtJA=",
                                                           "a5WmQYucnSNZBF0edVm41UmuDlBvJMqrWPowyPsf64Y="))


class Unknown(Exception):
    """Перевод отправлен, но сеть не отвечает — прошёл ли он, неизвестно."""


def buyable(sale: dict | None) -> bool:
    s = sale or {}
    return bool(s.get("type") == "FixPriceSale" and s.get("contractType") == "sale-contract"
                and s.get("currency") == "TON" and s.get("version") and s.get("contractAddress"))


def checked(tx: dict, sale: dict) -> tuple[int, Cell]:
    """Перевод от GetGems → (сумма, тело). ValueError — просят не то, что обещало объявление."""
    msgs = tx.get("list") or []
    if len(msgs) != 1:
        raise ValueError(f"{len(msgs)} переводов вместо одного")
    m = msgs[0]
    if not same_address(m.get("to") or "", sale["contractAddress"]):
        raise ValueError("получатель — не контракт продажи")
    price, amount = int(sale["fullPrice"]), int(m["amount"])
    if not price <= amount <= price + MAX_EXTRA:
        raise ValueError(f"сумма {amount} при цене {price}")
    if m.get("stateInit") or not m.get("payload"):
        raise ValueError("неожиданный вид перевода")
    raw = m["payload"].replace("-", "+").replace("_", "/")
    return amount, Cell.one_from_boc(base64.b64decode(raw + "=" * (-len(raw) % 4)))


class GetGems(Market):
    name = "getgems"
    extra = MAX_EXTRA + GAS

    def __init__(self, chain: Chain, poll: float = 1.0):
        self.chain, self.poll = chain, poll
        self.delivery_fee = NANO // 20               # 0.05 GRAM: комиссии покупки и передачи
        self.keep = NANO                             # запас на комиссии
        self._one = asyncio.Lock()                   # кошелёк отправляет строго по одному (seqno)
        self._quotes: dict[str, tuple[float, dict]] = {}
        self._back: list[tuple[float, int]] = []     # (до какого времени считать, сколько летит назад)

    def quote(self, lot_id: str, sale: dict) -> None:
        """Объявление, которое только что прочитала лента, — чтобы не читать его ещё раз."""
        now = time.time()
        self._quotes = {k: v for k, v in self._quotes.items() if now - v[0] < QUOTE_TTL}
        self._quotes[lot_id] = (now, sale)

    def sells(self, sale: dict) -> bool:
        return buyable(sale)

    async def _sale(self, lot_id: str) -> dict:
        at, sale = self._quotes.pop(lot_id, (0, {}))
        return sale if time.time() - at < QUOTE_TTL else (await api.nft(lot_id)).get("sale") or {}

    async def _send(self, to: str, amount: int, body: Cell, seqno: int, **kw) -> bool:
        """Отправить и дождаться сети (вызывать под self._one). True — прошёл, False — точно не пройдёт уже
        никогда, Unknown — сеть не ответила."""
        until = int(time.time()) + VALID
        try:
            # bounce обязательно: контракт отказал — деньги возвращаются
            await self.chain.send(to, amount, body, seqno=seqno, valid_until=until, bounce=True, **kw)
        except Exception as e:
            log.warning("send: %s: %s", type(e).__name__, e)      # мог и дойти — решает seqno
        while True:
            await asyncio.sleep(self.poll)
            over = time.time() - until - LATE
            try:
                if await self.chain.seqno() > seqno:
                    return True
                if over > 0:
                    return False
            except Exception as e:
                if over > LATE:
                    raise Unknown(str(e)) from e

    async def _owner(self, lot_id: str, done) -> str | None:
        """Ждать, пока владелец подарка не устроит done(владелец); None — не дождались."""
        end = time.time() + OWNER_WAIT
        while True:
            try:
                o = await self.chain.nft_owner(lot_id)
                if o and done(o):
                    return o
            except Exception as e:
                log.info("owner %s: %s", lot_id, e)
            if time.time() > end:
                return None
            await asyncio.sleep(self.poll)

    async def check(self, o: Offer) -> bool:
        """Search не знает, какой это контракт и продаст ли его GetGems через API, — читаем объявление."""
        item = await api.nft(o.lot_id)
        sale = item.get("sale") or {}
        a = {x.get("traitType"): x.get("value") for x in item.get("attributes") or []}
        if not self.sells(sale) or int(sale["fullPrice"]) != o.price_nano or (a.get("Model"), a.get("Backdrop")) != (o.model, o.backdrop):
            return False
        self.quote(o.lot_id, sale)
        return True

    # ── покупка ──
    async def buy(self, lot_id: str, price: str) -> Fill:
        want = Offer(self.name, lot_id, price, "", "").price_nano
        try:                                         # до отправки любая ошибка — точный отказ
            sale = await self._sale(lot_id)
            if not sale:
                return Fill(False, "taken: not on sale")
            if not self.sells(sale):
                return Fill(False, f"error: not a {self.name} sale")
            if int(sale["fullPrice"]) != want:
                return Fill(False, "price_changed")
            tx, _ = await asyncio.gather(api.buy_tx(lot_id, sale["version"], self.chain.address), self._known(lot_id, sale))
            to, amount, body, init = await self._prepare(tx, lot_id, sale)
        except api.ApiError as e:
            return Fill(False, "price_changed" if e.code == "SALE_PRICE_CHANGED" else f"error: {e}")
        except Exception as e:
            return Fill(False, f"error: {type(e).__name__}: {e}")
        async with self._one:
            try:
                if await self.chain.balance() < amount + GAS:
                    return Fill(False, "no_funds")
                seqno = await self.chain.seqno()
            except Exception as e:
                return Fill(False, f"error: {type(e).__name__}: {e}")
            try:
                if not await self._send(to, amount, body, seqno, **({"state_init": init} if init else {})):
                    return Fill(False, "error: not accepted by the network")
            except Unknown as e:
                return Fill(False, f"error: {e}", unsure=True)
        return await self._result(tx, lot_id, sale, amount)

    async def _known(self, lot_id: str, sale: dict) -> None:
        """Контракт продажи — настоящий: код из известных, внутри — наш подарок. ValueError — нет."""
        code, holds = await self.chain.contract(sale["contractAddress"], lot_id)
        if code not in SALE_CODES:
            raise ValueError(f"незнакомый контракт продажи {code}")
        if not holds:
            raise ValueError("контракт продаёт другой подарок")

    async def _prepare(self, tx: dict, lot_id: str, sale: dict) -> tuple:
        """Проверенный перевод: (получатель, сумма, тело, новый контракт или None)."""
        return sale["contractAddress"], *checked(tx, sale), None

    async def _result(self, tx: dict, lot_id: str, sale: dict, amount: int) -> Fill:
        """Перевод прошёл — кому достался подарок."""
        owner = await self._owner(lot_id, lambda o: not same_address(o, sale["contractAddress"]))
        if owner is None:
            return Fill(False, "error: owner unknown", unsure=True)
        if not same_address(owner, self.chain.address):
            self._back.append((time.time() + BOUNCE_S, amount))
            return Fill(False, "taken")
        return Fill(True, gift_id=lot_id, spent=int(sale["fullPrice"]))

    async def bought(self, lot_id: str, since: float) -> bool:
        return same_address(await self.chain.nft_owner(lot_id) or "", self.chain.address)

    # ── доставка на кошелёк человека ──
    async def deliver(self, gift_id: str, tg_user_id: int, wallet: str | None = None, gift: str = "") -> Delivery:
        if not wallet:
            return Delivery(False, reason=NO_WALLET)

        def ours(o: str) -> bool:
            return same_address(o, self.chain.address)

        def theirs(o: str) -> bool:
            return same_address(o, wallet)
        try:
            for _ in range(2):                       # вторая попытка — если сеть не приняла первую
                owner = await self._owner(gift_id, lambda o: ours(o) or theirs(o))
                if owner is None:
                    return self._later(gift, "подарка нет ни на кассе, ни у человека")
                if not theirs(owner):
                    body = NFTTransferBody(destination=wallet, response_address=self.chain.address,
                                           forward_amount=1).serialize()
                    async with self._one:
                        landed = await self._send(gift_id, TRANSFER, body, await self.chain.seqno())
                    if not landed or not await self._owner(gift_id, theirs):
                        continue
                return Delivery(True, ref=gift_id, onchain=True)
            return self._later(gift, "передачи не видно в сети")
        except Exception as e:
            return self._later(gift, f"{type(e).__name__}: {e}")

    @staticmethod
    def _later(gift: str, why: str) -> Delivery:
        """Повторить безопасно: deliver каждый раз сначала смотрит в сети, чей подарок."""
        log.warning("доставка %s: %s", gift, why)
        return Delivery(False, reason=TROUBLE, ask=f"GetGems: {gift} не доставлен: {why}"[:300])

    # ── касса ──
    async def balance(self) -> int:
        return await self.chain.balance()

    async def funds(self) -> int:
        now = time.time()
        self._back[:] = [b for b in self._back if b[0] > now]    # список общий с Mrkt — не подменяем
        return await self.chain.balance() + sum(a for _, a in self._back)

    async def send_back(self, amount: int, to: str) -> str:
        async with self._one:
            if not await self._send(to, amount, "Overwatch", await self.chain.seqno()):
                raise Refused("сеть не приняла")
        return ""

    async def deposit_target(self) -> tuple[str, str]:
        return self.chain.address, "Overwatch"
