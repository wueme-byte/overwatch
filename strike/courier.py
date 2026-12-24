"""Курьер Autobuy (24.12.2026): отдельный Telegram-аккаунт владельца, через который подарки с MRKT идут людям.

Касса купила подарок → он выведен из GetGems на этот аккаунт → курьер передаёт его человеку (25 Stars, без ожидания).
Чей подарок сейчас, спрашиваем у Telegram (GetUniqueStarGift), а не помним: поэтому после потерянного ответа или
перезапуска второй раз не платим и не шлём.

Сессия — в COURIER_DIR (/vault/courier, только контейнер cashier), рядом .env с TG_API_ID и TG_API_HASH.
Войти в аккаунт (один раз, владелец сам, в своём терминале):
    docker compose run --rm cashier python -m strike.courier
"""
import asyncio
import logging
import os
import re
import time

from fetchers.telegram import _load_env_file
from strike.markets.base import NO_CHAT, NOT_HERE, TROUBLE, Delivery

log = logging.getLogger("strike.courier")

DIR = os.getenv("COURIER_DIR", "/vault/courier")
NAME = "courier"
DONE = "It's in your Telegram"
MAX_STARS = 30               # дороже за передачу не платим (24.12.2026 Telegram берёт 25)
GAP = 1.2                    # с — между запросами к Telegram: бережём аккаунт
REST = 120                   # с — после ошибки не трогаем Telegram
FLOOD_SLEEP = 30             # FLOOD_WAIT короче пережидаем, длиннее — ошибка, попробуем позже


def slug(gift: str) -> str:
    """«Chill Flame #199997» → «ChillFlame-199997», как в ссылках t.me/nft/…"""
    title, _, num = gift.rpartition("#")
    if not title or not num.strip().isdigit():
        raise ValueError(f"непонятное имя подарка: {gift}")
    return f"{re.sub(r'[^A-Za-z0-9]', '', title)}-{num.strip()}"


def _client():
    from pyrogram import Client
    _load_env_file(os.path.join(DIR, ".env"))
    return Client(NAME, api_id=int(os.environ["TG_API_ID"]), api_hash=os.environ["TG_API_HASH"],
                  workdir=DIR, no_updates=True, sleep_threshold=FLOOD_SLEEP)


def ready() -> bool:
    return os.path.exists(os.path.join(DIR, f"{NAME}.session"))


class Courier:
    def __init__(self, client=None):
        self.client = client or _client()
        self.me = 0
        self.username = ""
        self._one = asyncio.Lock()
        self._last = self._rest = 0.0
        self._why = ""

    async def start(self) -> None:
        await self.client.start()
        me = await self.client.get_me()
        self.me, self.username = me.id, me.username or ""

    async def _ask(self, query):
        wait = self._last + GAP - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            return await self.client.invoke(query)
        finally:
            self._last = time.monotonic()

    async def owner(self, gift: str) -> int | None:
        """Telegram id владельца; None — подарок скрыт, в блокчейне или ещё на релеере без видимого владельца."""
        from pyrogram import raw
        r = await self._ask(raw.functions.payments.GetUniqueStarGift(slug=slug(gift)))
        return getattr(getattr(r.gift, "owner_id", None), "user_id", None)

    async def _message(self, gift: str) -> int | None:
        """Номер сообщения, которым подарок пришёл на аккаунт, — по нему его передают."""
        from pyrogram import raw
        offset = ""
        while True:
            r = await self._ask(raw.functions.payments.GetSavedStarGifts(
                peer=raw.types.InputPeerSelf(), offset=offset, limit=100, exclude_unlimited=True))
            for g in r.gifts:
                if getattr(g.gift, "slug", None) == slug(gift):
                    return g.msg_id
            offset = r.next_offset
            if not offset:
                return None

    async def _peer(self, uid: int):
        """Человек, которому Telegram разрешит нам отправить: аккаунт должен его знать."""
        try:
            return await self.client.resolve_peer(uid)
        except Exception:
            async for _ in self.client.get_dialogs(limit=200):      # написал недавно — узнаём его отсюда
                pass
            return await self.client.resolve_peer(uid)

    async def deliver(self, gift: str, uid: int) -> Delivery:
        async with self._one:
            if time.monotonic() < self._rest:
                return Delivery(False, reason=TROUBLE, ask=self._why)
            try:
                who = await self.owner(gift)
                if who == uid:
                    return Delivery(True, ref=slug(gift), note=DONE)
                msg = await self._message(gift) if who == self.me else None
                if msg is None:
                    return Delivery(False, reason=NOT_HERE)
                try:
                    peer = await self._peer(uid)
                except Exception as e:
                    log.info("человек %s аккаунту незнаком: %s", uid, type(e).__name__)
                    return Delivery(False, reason=NO_CHAT,
                                    note=f"To get it, say hi to our courier once: https://t.me/{self.username}")
                await self._pay(msg, peer)
                return Delivery(True, ref=slug(gift), note=DONE)
            except Exception as e:                   # сеть, FLOOD_WAIT, кончились Stars
                log.warning("%s → %s: %s: %s", gift, uid, type(e).__name__, e)
                self._rest = time.monotonic() + REST
                self._why = f"курьер не может передать {gift}: {type(e).__name__}: {e}"[:300]
                return Delivery(False, reason=TROUBLE, ask=self._why)

    async def _pay(self, msg: int, peer) -> None:
        from pyrogram import raw
        invoice = raw.types.InputInvoiceStarGiftTransfer(
            stargift=raw.types.InputSavedStarGiftUser(msg_id=msg), to_id=peer)
        form = await self._ask(raw.functions.payments.GetPaymentForm(invoice=invoice))
        stars = sum(p.amount for p in form.invoice.prices)
        if form.invoice.currency != "XTR" or stars > MAX_STARS:
            raise ValueError(f"за передачу просят {stars} {form.invoice.currency}")
        await self._ask(raw.functions.payments.SendStarsForm(form_id=form.form_id, invoice=invoice))


if __name__ == "__main__":
    async def _login() -> None:
        async with _client() as c:
            me = await c.get_me()
            print(f"вошли: {me.first_name} @{me.username or '—'}")
    asyncio.run(_login())
