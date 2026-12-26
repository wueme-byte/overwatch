"""Курьер Autobuy (24.12.2026): отдельный Telegram-аккаунт владельца, через который подарки с MRKT и Portals идут людям.

Касса купила подарок → площадка вывела его на этот аккаунт → курьер передаёт его человеку (25 Stars, без ожидания).
Человеку для этого никуда заходить не нужно (26.12.2026): Telegram не даёт аккаунту писать незнакомым, поэтому
курьер находит его по имени пользователя, а если имени нет — по упоминанию, которое присылает ему наш бот (_meet).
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
from strike.markets.base import NO_CHAT, NOT_HERE, TROUBLE, Delivery, locked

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
        self._tried: dict[tuple, float] = {}     # (подарок, человек) → когда отправляли, а ответа не дождались
        self.bot = None          # vault.cashier.Cashier: знает имя человека (username) и умеет его упомянуть (mention)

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

    async def _saved(self, gift: str):
        """Подарок в профиле аккаунта: msg_id (по нему передают), цена передачи и с какого времени её разрешат."""
        from pyrogram import raw
        offset = ""
        while True:
            r = await self._ask(raw.functions.payments.GetSavedStarGifts(
                peer=raw.types.InputPeerSelf(), offset=offset, limit=100, exclude_unlimited=True))
            for g in r.gifts:
                if getattr(g.gift, "slug", None) == slug(gift):
                    return g
            offset = r.next_offset
            if not offset:
                return None

    async def _peer(self, uid: int):
        """Человек, которому Telegram разрешит нам отправить: аккаунт должен его знать."""
        for meet in (self._known, self._by_name, self._meet, self._wrote):
            try:
                peer = await meet(uid)
            except Exception as e:
                log.info("%s %s: %s", meet.__name__, uid, type(e).__name__)
                continue
            if peer is not None and peer.user_id == uid:     # имя мог занять другой — подарок только ему самому
                return peer
        raise LookupError(uid)

    async def _known(self, uid: int):
        return await self.client.resolve_peer(uid)

    async def _by_name(self, uid: int):
        name = await self.bot.username(uid) if self.bot else ""
        return await self.client.resolve_peer(name) if name else None

    async def _meet(self, uid: int):
        """Бот присылает нам сообщение с упоминанием человека — так Telegram и знакомит (core.telegram.org/api/min)."""
        from pyrogram import raw
        if not self.bot:
            return None
        me = await self.bot.username(0)
        if not await self.bot.mention(self.me, uid):                 # боту нельзя писать нам первым — открываем чат
            await self.client.send_message(me, "/start")
            if not await self.bot.mention(self.me, uid):
                return None
        chat = await self.client.resolve_peer(me)
        r = await self._ask(raw.functions.messages.GetHistory(
            peer=chat, offset_id=0, offset_date=0, add_offset=0, limit=10, max_id=0, min_id=0, hash=0))
        for m in r.messages:
            if any(getattr(e, "user_id", None) == uid for e in getattr(m, "entities", None) or []):
                return raw.types.InputPeerUserFromMessage(peer=chat, msg_id=m.id, user_id=uid)
        return None

    async def _wrote(self, uid: int):
        async for _ in self.client.get_dialogs(limit=200):           # написал недавно — узнаём его отсюда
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
                tried = self._tried.get((gift, uid))
                if who != self.me and tried and await self._paid(gift, uid, tried):
                    del self._tried[gift, uid]
                    return Delivery(True, ref=slug(gift), note=DONE)
                saved = await self._saved(gift) if who == self.me else None
                if saved is None:
                    return Delivery(False, reason=NOT_HERE)
                if (opens := getattr(saved, "can_transfer_at", None) or 0) > time.time():
                    return Delivery(False, reason=TROUBLE, again_at=opens, note=locked(opens))
                try:
                    peer = await self._peer(uid)
                except Exception as e:
                    log.info("человек %s аккаунту незнаком: %s", uid, type(e).__name__)
                    return Delivery(False, reason=NO_CHAT,
                                    note=f"To get it, say hi to our courier once: https://t.me/{self.username}")
                self._tried[gift, uid] = time.time()
                await self._send(saved, peer)
                del self._tried[gift, uid]
                return Delivery(True, ref=slug(gift), note=DONE)
            except Exception as e:                   # сеть, FLOOD_WAIT, кончились Stars
                if "DISALLOWED" in str(e):           # дело в настройках человека — других не задерживаем
                    return Delivery(False, reason=NO_CHAT, note="Your Telegram doesn't accept gifts. Allow them in "
                                    "Settings → Privacy → Gifts and we'll send it")
                log.warning("%s → %s: %s: %s", gift, uid, type(e).__name__, e)
                self._rest = time.monotonic() + REST
                self._why = f"курьер не может передать {gift}: {type(e).__name__}: {e}"[:300]
                return Delivery(False, reason=TROUBLE, ask=self._why)

    async def _paid(self, gift: str, uid: int, since: float) -> bool:
        """Передача этому человеку прошла — видно по тратам Stars. Владельца Telegram показывает не всегда: у кого
        закрыта приватность, там только имя (26.12.2026, живой тест)."""
        from pyrogram import raw
        r = await self._ask(raw.functions.payments.GetStarsTransactions(
            peer=raw.types.InputPeerSelf(), offset="", limit=30, outbound=True))
        return any(getattr(getattr(t, "stargift", None), "slug", None) == slug(gift) and t.date >= since - 60
                   and not (t.failed or t.refund) and getattr(getattr(t.peer, "peer", None), "user_id", None) == uid
                   for t in r.history or [])

    async def _send(self, saved, peer) -> None:
        from pyrogram import raw
        gift = raw.types.InputSavedStarGiftUser(msg_id=saved.msg_id)
        if not getattr(saved, "transfer_stars", None):               # цены нет — Telegram передаёт бесплатно
            await self._ask(raw.functions.payments.TransferStarGift(stargift=gift, to_id=peer))
            return
        invoice = raw.types.InputInvoiceStarGiftTransfer(stargift=gift, to_id=peer)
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
