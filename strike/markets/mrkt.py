"""Autobuy на MRKT — через GetGems, без ключа MRKT (24.12.2026).

  касса платит на контракт GetGems (relayer.py) → подарок наш, лежит на релеере GetGems
  → вывод на отдельный Telegram-аккаунт владельца → курьер передаёт его человеку (strike/courier.py).
Человек не заходит на GetGems и не подключает кошелёк.

Вывод. Метод GetGems /gifts/offchain/move-to-tg 24.12.2026 закрыт. Пробуем его; не открыт — владельцу приходит
сообщение, он выводит подарок на GetGems руками, а доставка сама продолжится, как только подарок придёт.

Касса та же, что у GetGems: один кошелёк, одна очередь отправки (desk = 'getgems') — кассир пополняет и сверяет
её один раз. Цена лота — с 2 % GetGems, как в объявлении.
"""
import asyncio
import logging
import time

from fetchers import getgems as api
from strike.markets import relayer
from strike.markets.base import NOT_HERE, Delivery, Fill
from strike.markets.getgems import GetGems
from strike.offer import NANO
from vault.chain import same_address

log = logging.getLogger("strike.mrkt")

DELIVERY = NANO * 13 // 10   # 1.3 GRAM: вывод 0.6 + 25 Stars (прикидка по курсу 24.12.2026 — сверить перед запуском)
STATUS_WAIT = 60             # с — ждём от GetGems итог покупки
REFUND_S = 600               # с — деньги за перехваченный лот ещё летят назад (для сверки): их возвращает GetGems
WITHDRAW_AGAIN = 900         # с — вывод оплачен, а подарка нет: раньше второй раз не платим
CLOSED_S = 3600              # с — вывод через API закрыт: столько не спрашиваем снова


class Mrkt(GetGems):
    name = "mrkt"
    desk = "getgems"
    give_up = 900            # с — контракт покупки может закрыться не сразу

    def __init__(self, gg: GetGems, courier):
        super().__init__(gg.chain, gg.poll)
        self._one, self._back = gg._one, gg._back    # общий кошелёк: seqno и деньги «в пути» одни на двоих
        self.courier = courier
        self.delivery_fee = DELIVERY
        self._closed = 0.0                           # до этого времени move-to-tg не спрашиваем
        self._asked: dict[str, float] = {}           # подарок → когда оплатили вывод

    # ── покупка ──
    async def honest(self, o) -> bool:
        """Лента пришла через Redis: имя, модель и фон спрашиваем у GetGems сами. Объявление заодно пригодится buy."""
        item = await api.nft(o.lot_id)
        a = {x.get("traitType"): x.get("value") for x in item.get("attributes") or []}
        self.quote(o.lot_id, item.get("sale") or {})
        return (item.get("name") or o.gift, a.get("Model"), a.get("Backdrop")) == (o.gift, o.model, o.backdrop)

    def sells(self, sale: dict) -> bool:
        return api.is_mrkt_sale(sale)

    async def _known(self, lot_id: str, sale: dict) -> None:
        """Контракт создаётся самой покупкой — его сверяет relayer.purchase."""

    async def _prepare(self, tx: dict, lot_id: str, sale: dict) -> tuple:
        return relayer.purchase(tx, lot_id, sale)

    async def _result(self, tx: dict, lot_id: str, sale: dict, amount: int) -> Fill:
        """Деньги ушли на контракт — дождаться, что решит GetGems: в блокчейне такого подарка нет."""
        end, state = time.time() + STATUS_WAIT, ""
        while state != "Ready":
            try:
                state = await api.tx_status(tx)
            except Exception as e:                   # сеть, лимит — деньги уже отправлены, спрашиваем дальше
                log.info("status %s: %s: %s", lot_id, type(e).__name__, e)
            if state == "Failed":
                self._back.append((time.time() + REFUND_S, amount))
                return Fill(False, "taken")
            if state != "Ready":
                if time.time() > end:
                    return Fill(False, "error: no result from GetGems", unsure=True)
                await asyncio.sleep(self.poll * 1.5)     # чаще раза в секунду GetGems просит не спрашивать
        return Fill(True, gift_id=lot_id, spent=amount)

    async def bought(self, lot_id: str, since: float) -> bool:
        return same_address(await relayer.owner(lot_id) or "", self.chain.address)

    # ── доставка в Telegram ──
    async def deliver(self, gift_id: str, tg_user_id: int, wallet: str | None = None, gift: str = "") -> Delivery:
        d = await self.courier.deliver(gift, tg_user_id)
        if d.reason == NOT_HERE:
            try:
                sent = await self._withdraw(gift_id)
            except Exception as e:
                log.warning("вывод %s: %s: %s", gift, type(e).__name__, e)
                sent = False
            if not sent:
                d.ask = f"выведи {gift} из GetGems на аккаунт курьера — человеку подарок потом уйдёт сам"
        return d

    async def _withdraw(self, gift_id: str) -> bool:
        """Вывести подарок с релеера на аккаунт курьера. False — через API нельзя, выводить руками."""
        now = time.time()
        if now - self._asked.get(gift_id, 0) < WITHDRAW_AGAIN:
            return True
        if now < self._closed:
            return False
        if not same_address(await relayer.owner(gift_id) or "", self.chain.address):
            return True                              # уже выведен, идёт на аккаунт
        try:
            tx = await api.move_to_tg(gift_id, self.chain.address)
        except api.ApiError as e:
            if "not available" in str(e):
                self._closed = now + CLOSED_S
            raise
        to, amount, body, init = relayer.withdrawal(tx, gift_id)
        async with self._one:
            self._asked[gift_id] = now               # до отправки: ответ может потеряться, а деньги — уйти
            if not await self._send(to, amount, body, await self.chain.seqno(), state_init=init):
                del self._asked[gift_id]             # сеть точно не приняла — можно пробовать снова
        return True
