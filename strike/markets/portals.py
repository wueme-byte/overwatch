"""Strike на Portals (21.12.2026): покупка, доставка в Telegram, касса — через Partner API.

Ключ КАССЫ (отдельный аккаунт, не тот, что читает ленту) — файл PORTALS_KEY_FILE в папке
кассира, виден только контейнеру cashier. Запись по ключу включается в мини-аппе Portals и
действует через 24 ч; без неё — 403 PARTNER_READ_ONLY.

Скорость: одна долгоживущая сессия (keep-alive) — в момент покупки не тратим время на
TLS-рукопожатие; keepwarm() раз в 25 с дёргает баланс, чтобы соединение не остыло.
Бесплатный тариф (замечено вживую 23.12.2026): 1 запрос в секунду на ВСЕ методы — доставка сразу после
покупки получала бы 429. Обычные вызовы идут через паузу GAP, покупка — без очереди; 429 значит
«не выполнено», такой вызов безопасно повторить. Ключ живёт, пока на кассе ≥ 10 GRAM (keep).
Docs: https://docs.portals.tg/ru/developers/api/
"""
import asyncio
import logging
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation

import aiohttp

from fetchers.portals import slug_of
from strike.markets.base import NO_WALLET, Delivery, Fill, Market
from models.money import NANO

log = logging.getLogger("strike.portals")

BASE = "https://portal-market.com/partners"
GAP = 1.05               # с — между вызовами (кроме покупки)
TRIES = 3                # попыток при 429
CLOCK_SKEW = 30          # с — на столько часы Portals могут расходиться с нашими


def _nano(v) -> int:
    try:
        return int(Decimal(str(v)) * NANO)
    except (InvalidOperation, TypeError, ValueError):
        return 0


class PortalsError(Exception):
    def __init__(self, status: int, code: str, text: str = ""):
        super().__init__(f"{status} {code} {text}".strip())
        self.status, self.code = status, code


class Portals(Market):
    name = "portals"

    def __init__(self, key: str):
        self.key = key
        self.delivery_fee = 60 * NANO // 100        # 0.6 GRAM (23.12.2026); точное — refresh_config
        self.keep = 10 * NANO                       # меньше — бесплатный ключ отключится
        self._last = 0.0                            # когда был последний вызов
        self._queue = asyncio.Lock()
        self._s: aiohttp.ClientSession | None = None
        self._wallet: str = ""

    def session(self) -> aiohttp.ClientSession:
        if self._s is None or self._s.closed:
            self._s = aiohttp.ClientSession(
                headers={"Authorization": f"partners {self.key}", "Accept": "application/json"},
                connector=aiohttp.TCPConnector(keepalive_timeout=60, limit=8),
                timeout=aiohttp.ClientTimeout(total=10))
        return self._s

    async def close(self) -> None:
        if self._s and not self._s.closed:
            await self._s.close()

    async def _call(self, method: str, path: str, urgent: bool = False, **kw) -> dict:
        """Вызов с учётом лимита. urgent (покупка) — сразу, без паузы и очереди."""
        for attempt in range(TRIES):
            try:
                if urgent:
                    self._last = time.monotonic()
                    return await self._send(method, path, **kw)
                async with self._queue:
                    while (left := self._last + GAP - time.monotonic()) > 0:      # noqa: ASYNC110
                        await asyncio.sleep(left)          # пока спали, могла пройти покупка — поэтому while
                    self._last = time.monotonic()
                    return await self._send(method, path, **kw)
            except PortalsError as e:
                if e.status != 429 or attempt == TRIES - 1:
                    raise
                await asyncio.sleep(GAP)

    async def _send(self, method: str, path: str, **kw) -> dict:
        async with self.session().request(method, f"{BASE}{path}", **kw) as r:
            data = await r.json(content_type=None) if r.content_length != 0 else {}
            if r.status >= 400:
                data = data or {}
                raise PortalsError(r.status, str(data.get("code") or data.get("detail") or ""), str(data.get("message") or ""))
            return data or {}

    # ── покупка ──
    async def buy(self, lot_id: str, price: str) -> Fill:
        try:
            d = await self._call("POST", "/nfts", urgent=True, json={"nft_details": [{"id": lot_id, "price": price}]})
        except PortalsError as e:
            return Fill(False, f"error: {e}", unsure=e.status >= 500)      # 4xx — точно отказ
        except aiohttp.ClientConnectorError as e:
            return Fill(False, f"error: {type(e).__name__}: {e}")          # не соединились — запрос не ушёл
        except Exception as e:                                             # таймаут, обрыв: запрос мог дойти
            return Fill(False, f"error: {type(e).__name__}: {e}", unsure=True)
        if not d:
            return Fill(False, "error: empty answer", unsure=True)
        res = (d.get("purchase_results") or [{}])[0]
        if res.get("status") == "success" or int(d.get("total_purchased") or 0) > 0:
            return Fill(True, gift_id=str(res.get("id") or res.get("nft_id") or lot_id),
                        spent=_nano(d.get("total_spent") or price))
        reason = str(res.get("reason") or "")
        low = reason.lower()
        if d.get("updated_nfts") or "price" in low:
            return Fill(False, "price_changed")
        if "balance" in low or "fund" in low:
            return Fill(False, "no_funds")
        return Fill(False, f"taken: {reason}" if reason else "taken")

    async def was_right(self, o) -> bool | None:
        """Номер подарка в Telegram → его id у Portals: тот ли, что мы купили."""
        d = await self._call("GET", "/nfts/search", params={"tg_ids": slug_of(o.gift), "limit": "1"})
        found = (d.get("results") or [{}])[0]
        return found["id"] == o.lot_id if found.get("id") and found.get("tg_id") == slug_of(o.gift) else None

    async def bought(self, lot_id: str, since: float) -> bool:
        """Есть ли среди наших последних действий покупка этого лота. initiator_user_id Portals
        присылает, только когда покупатель — владелец ключа (то есть мы)."""
        d = await self._call("GET", "/users/actions", params={"action_types": "buy", "limit": "20"})
        for a in d["actions"] or []:
            if (a.get("type") == "purchase" and a.get("nft_id") == lot_id and a.get("initiator_user_id")
                    and datetime.fromisoformat(a["created_at"].replace("Z", "+00:00")).timestamp() >= since - CLOCK_SKEW):
                return True
        return False

    # ── доставка в Telegram ──
    async def deliver(self, gift_id: str, tg_user_id: int, wallet: str | None = None, gift: str = "") -> Delivery:
        """Обычный подарок уходит в Telegram; выпущенный в блокчейне (NFT) Portals шлёт только на
        TON-адрес — wallet, кошелёк человека из Vault (первая живая покупка 23.12.2026)."""
        body = {"gift_ids": [gift_id], "recipient_id": int(tg_user_id)}
        if wallet:
            body["onchain_destination"] = wallet          # для обычных подарков Portals его не смотрит
        try:
            d = await self._call("POST", "/nfts/withdraw", json=body)
        except PortalsError as e:
            if e.code == "ONCHAIN_DESTINATION_REQUIRED" and not wallet:
                return Delivery(False, reason=NO_WALLET)
            return Delivery(False, reason=str(e))
        except Exception as e:
            return Delivery(False, reason=f"{type(e).__name__}: {e}")
        onchain = d.get("onchain_withdrawal_ids") or []
        ids = onchain or d.get("withdrawals_ids") or []
        hold = d.get("onchain_hold_until" if onchain else "hold_until")
        return Delivery(True, ref=str(ids[0]) if ids else "", hold_until=str(hold or ""), onchain=bool(onchain))

    # ── касса ──
    async def balance(self) -> int:
        d = await self._call("GET", "/users/wallets/")
        return _nano(d.get("balance"))

    async def funds(self) -> int:
        d = await self._call("GET", "/users/wallets/")
        return _nano(d.get("balance")) + _nano(d.get("frozen_funds"))

    async def refresh_config(self) -> None:
        d = await self._call("GET", "/market/config")
        self._wallet = str(d.get("deposit_wallet") or "")
        fee = _nano(d.get("withdrawal_fee"))
        if fee > 0:
            self.delivery_fee = fee

    async def deposit_target(self) -> tuple[str, str]:
        """Куда и с каким комментарием перевести GRAM, чтобы пополнить кассу Portals."""
        if not self._wallet:
            await self.refresh_config()
        d = await self._call("POST", "/deposits")
        return self._wallet, str(d["id"])

    async def keepwarm(self) -> None:
        try:
            await self.balance()
        except Exception as e:
            log.info("keepwarm: %s", e)
