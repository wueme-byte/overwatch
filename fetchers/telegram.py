"""Маркет перепродажи подарков внутри самого Telegram (покупка за ⭐ / TON).

Читается только обычным аккаунтом Telegram (не ботом): MTProto-метод
payments.getResaleStarGifts. Используется отдельный технический аккаунт Overwatch;
его сессия лежит на сервере в TG_SESSION_DIR (по умолчанию /tg), наружу не выходит.

Бережём аккаунт: один общий клиент на весь API, не чаще одного запроса раз в
MIN_GAP секунд, FLOOD_WAIT до FLOOD_SLEEP секунд пережидаем, больше — отдаём ошибку
(оркестратор тогда возьмёт прошлый удачный ответ). Внутреннюю ошибку Telegram (500) повторяем только RETRIES
раз: очередь одна на всех, и 10 повторов библиотеки держали её по 15 с (25.12.2026, Hoarse Horses).

Берём только самые дешёвые лоты (MAX_LISTINGS): список в приложении отсортирован
по цене, а у крупных коллекций лотов десятки тысяч.
"""
import asyncio
import logging
import os
import time
from decimal import Decimal
from contextlib import suppress

from giftnames import candidates, norm
from models import NFTListing, Marketplace
from models.money import NANO

log = logging.getLogger("Telegram")

MAX_LISTINGS = 300          # самых дешёвых лотов на коллекцию
PAGE = 100                  # лотов за один запрос
MIN_GAP = 1.2               # секунд между запросами к Telegram (при 0.35 на подсчёте флора ловили FLOOD_WAIT 9–13 с)
FLOOD_SLEEP = 60            # FLOOD_WAIT короче — подождать, длиннее — ошибка
RETRIES = 2                 # повторов при ошибке 500 (у библиотеки — 10)
BROKEN_FOR = 600            # с — страница после первой не отдаётся: столько не спрашиваем дальше первой
CATALOG_TTL = 6 * 3600      # каталог подарков (название → id) обновляем раз в 6 ч


def _load_env_file(path: str) -> None:
    """KEY=VALUE построчно; уже заданные переменные окружения не трогаем."""
    try:
        with open(path) as f:
            for line in f:
                k, sep, v = line.strip().partition("=")
                if sep and k and not k.startswith("#"):
                    os.environ.setdefault(k, v)
    except OSError:
        pass


class TelegramMarket:
    def __init__(self):
        self._client = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._catalog: dict[str, int] = {}      # нормализованное название → gift_id
        self._catalog_at = 0.0
        # gift_id → {"models": {имя: document_id}, "backdrops": {имя: backdrop_id}, "at": время}
        self._attrs: dict[int, dict] = {}
        self._broken: dict[int, float] = {}     # gift_id → до какого времени берём только первую страницу
        self.enabled = False

    async def start(self) -> None:
        """Запуск при старте API. Нет ключей/сессии — маркет просто выключен."""
        workdir = os.getenv("TG_SESSION_DIR", "/tg")
        _load_env_file(os.path.join(workdir, ".env"))   # TG_API_ID / TG_API_HASH лежат рядом с сессией
        api_id, api_hash = os.getenv("TG_API_ID"), os.getenv("TG_API_HASH")
        session = os.path.join(workdir, "overwatch_market.session")
        if not (api_id and api_hash and os.path.exists(session)):
            log.info("нет ключей или сессии — маркет Telegram выключен")
            return
        try:
            from pyrogram import Client
            self._client = Client(
                "overwatch_market", api_id=int(api_id), api_hash=api_hash,
                workdir=workdir, no_updates=True, sleep_threshold=FLOOD_SLEEP,
            )
            await self._client.start()
            self.enabled = True
            log.info("маркет Telegram подключён")
        except Exception as e:
            log.warning(f"не удалось подключиться: {type(e).__name__}: {e!r}")
            self._client = None

    async def stop(self) -> None:
        if self._client and self.enabled:
            with suppress(Exception):
                await self._client.stop()
        self.enabled = False

    async def _invoke(self, query):
        """Один запрос к Telegram с паузой между запросами (общей на весь API)."""
        async with self._lock:
            wait = self._last + MIN_GAP - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                return await self._client.invoke(query, retries=RETRIES)
            finally:
                self._last = time.monotonic()

    async def _gift_id(self, collection_name: str) -> int | None:
        from pyrogram.raw import functions as F
        if time.time() - self._catalog_at > CATALOG_TTL or not self._catalog:
            cat = await self._invoke(F.payments.GetStarGifts(hash=0))
            self._catalog = {norm(g.title): g.id for g in cat.gifts if getattr(g, "title", None)}
            self._catalog_at = time.time()
        for cand in candidates(collection_name):
            if cand in self._catalog:
                return self._catalog[cand]
        return None

    async def get_listings(self, collection_address: str, collection_name: str,
                           limit: int = MAX_LISTINGS) -> list[NFTListing]:
        """Самые дешёвые лоты. Дальние страницы Telegram иногда не отдаёт — тогда меньше limit, но свежие."""
        if not self.enabled:
            return []
        from pyrogram.errors import InternalServerError
        from pyrogram.raw import functions as F
        gift_id = await self._gift_id(collection_name)
        if gift_id is None:
            log.info(f"{collection_name}: нет в каталоге Telegram")
            return []

        listings: list[NFTListing] = []
        offset = ""
        now = time.time()
        while len(listings) < limit:
            try:
                r = await self._invoke(F.payments.GetResaleStarGifts(
                    gift_id=gift_id, offset=offset, limit=min(PAGE, limit - len(listings)), sort_by_price=True,
                ))
            except InternalServerError as e:
                if not listings:
                    raise
                self._broken[gift_id] = time.time() + BROKEN_FOR
                log.warning(f"{collection_name}: дальше {len(listings)} лотов Telegram не отдаёт ({type(e).__name__})")
                break
            for g in r.gifts:
                lst = _to_listing(g, collection_name, collection_address, now)
                if lst:
                    listings.append(lst)
            offset = r.next_offset or ""
            if not offset or not r.gifts or self._broken.get(gift_id, 0) > time.time():
                break
        log.info(f"{collection_name}: {len(listings)} лотов (всего на маркете {getattr(r, 'count', '?')})")
        return listings

    async def newest(self, collection_address: str, collection_name: str, limit: int = 50) -> list[NFTListing]:
        """Лоты, у которых последними трогали цену (выставили, сменили или поставили ту же): так — без сортировки."""
        from pyrogram.raw import functions as F
        gift_id = await self._gift_id(collection_name) if self.enabled else None
        if gift_id is None:
            return []
        r = await self._invoke(F.payments.GetResaleStarGifts(gift_id=gift_id, offset="", limit=limit))
        now = time.time()
        return [lot for lot in (_to_listing(g, collection_name, collection_address, now) for g in r.gifts) if lot]

    async def last_sale(self, slug: str) -> float | None:
        """Когда подарок последний раз продали внутри Telegram (unix с); не продавали или продали на Fragment — None."""
        v = await self.value_info(slug)
        log.info(f"{slug}: последняя продажа {v['sold_at']}, {v['paid']} {v['currency']}, в блокчейне: {v['on_chain']}")
        return None if v["on_chain"] or not v["sold_at"] else float(v["sold_at"])

    async def value_info(self, slug: str) -> dict:
        """Последняя продажа подарка, как её помнит Telegram; цены — в копейках валюты аккаунта."""
        from pyrogram.raw import functions as F
        v = await self._invoke(F.payments.GetUniqueStarGiftValueInfo(slug=slug))
        return {"sold_at": v.last_sale_date, "paid": v.last_sale_price, "currency": v.currency,
                "on_chain": bool(v.last_sale_on_fragment), "floor": v.floor_price}

    async def _attr_index(self, gift_id: int) -> dict:
        """Номера моделей и фонов коллекции: фильтр Telegram принимает не имена, а id.
        Telegram отдаёт полный список атрибутов в ответе при attributes_hash=0."""
        from pyrogram.raw import functions as F
        cur = self._attrs.get(gift_id)
        if cur and time.time() - cur["at"] < CATALOG_TTL:
            return cur
        r = await self._invoke(F.payments.GetResaleStarGifts(
            gift_id=gift_id, offset="", limit=1, sort_by_price=True, attributes_hash=0))
        models, backdrops = {}, {}
        for a in getattr(r, "attributes", None) or []:
            kind = type(a).__name__
            if kind == "StarGiftAttributeModel" and getattr(a, "document", None):
                models[a.name] = a.document.id
            elif kind == "StarGiftAttributeBackdrop":
                backdrops[a.name] = a.backdrop_id
        cur = {"models": models, "backdrops": backdrops, "at": time.time()}
        self._attrs[gift_id] = cur
        log.info(f"атрибуты gift {gift_id}: моделей {len(models)}, фонов {len(backdrops)}")
        return cur

    async def get_filtered(self, collection_address: str, collection_name: str,
                           models: list[str], backdrops: list[str], limit: int = 100) -> list[NFTListing]:
        """Самые дешёвые лоты Telegram с выбранными моделями/фонами (фильтр делает сам Telegram).
        Нужно, потому что в общей выдаче только MAX_LISTINGS самых дешёвых лотов коллекции,
        а редкие модели обычно дороже и туда не попадают."""
        if not self.enabled or not (models or backdrops):
            return []
        from pyrogram.raw import functions as F, types as T
        gift_id = await self._gift_id(collection_name)
        if gift_id is None:
            return []
        idx = await self._attr_index(gift_id)
        attrs = [T.StarGiftAttributeIdModel(document_id=idx["models"][m]) for m in models if m in idx["models"]]
        attrs += [T.StarGiftAttributeIdBackdrop(backdrop_id=idx["backdrops"][b]) for b in backdrops if b in idx["backdrops"]]
        # выбранного нет в Telegram (например, модель только на других маркетах) — нечего спрашивать
        if (models and not any(m in idx["models"] for m in models)) or \
           (backdrops and not any(b in idx["backdrops"] for b in backdrops)):
            return []
        r = await self._invoke(F.payments.GetResaleStarGifts(
            gift_id=gift_id, offset="", limit=limit, sort_by_price=True, attributes=attrs))
        now = time.time()
        out = [lot for lot in (_to_listing(g, collection_name, collection_address, now) for g in r.gifts) if lot]
        log.info(f"{collection_name}: по фильтру {len(out)} лотов (models={len(models)}, backdrops={len(backdrops)})")
        return out

    async def floor_ton(self, collection_name: str, skip: frozenset[str] = frozenset()) -> Decimal | None:
        """Самая дешёвая цена коллекции на маркете Telegram (в TON) — для флора.
        skip — адреса лотов (tg:<slug>), скрытых навсегда (nft:hidden, например «некупимый»
        Myth Mask #2825, 10.12.2026): такой лот не задаёт флор, берём следующий.
        Просим 50: на 5 Telegram 26.12.2026 отвечал пустой страницей (Vice Cream, 27 816 лотов)."""
        if not self.enabled:
            return None
        from pyrogram.raw import functions as F
        gift_id = await self._gift_id(collection_name)
        if gift_id is None:
            return None
        r = await self._invoke(F.payments.GetResaleStarGifts(gift_id=gift_id, offset="", limit=50, sort_by_price=True))
        for g in r.gifts:
            if f"tg:{getattr(g, 'slug', '')}" in skip:
                continue
            ton = _ton_price(g)
            if ton is not None:
                return ton
        return None


def _ton_price(g) -> Decimal | None:
    """Цена в TON: Telegram сам отдаёт эквивалент в TON рядом с ценой в ⭐."""
    for a in getattr(g, "resell_amount", None) or []:
        if type(a).__name__ == "StarsTonAmount":
            return Decimal(a.amount) / NANO
    return None


def _to_listing(g, collection_name: str, collection_address: str, now: float) -> NFTListing | None:
    slug = getattr(g, "slug", None)
    price_ton = _ton_price(g)
    if not slug or price_ton is None:
        return None
    attrs: dict = {}
    for a in g.attributes or []:
        kind = type(a).__name__
        name = getattr(a, "name", None)
        if not name:
            continue
        if kind == "StarGiftAttributeModel":
            attrs["Model"] = name
        elif kind == "StarGiftAttributeBackdrop":
            attrs["Backdrop"] = name
        elif kind == "StarGiftAttributePattern":
            attrs["Symbol"] = name
    stars = next((a.amount for a in (g.resell_amount or []) if type(a).__name__ != "StarsTonAmount"), None)
    if stars is not None:
        attrs["tg_stars"] = int(stars)
    if getattr(g, "resale_ton_only", False):
        attrs["tg_ton_only"] = True
    return NFTListing(
        uid=f"telegram:{slug}",
        name=f"{g.title} #{g.num}",
        collection_name=collection_name,
        collection_address=collection_address,
        # у подарка внутри Telegram нет адреса в блокчейне — свой ключ по slug
        nft_address=f"tg:{slug}",
        price_nano=int(price_ton * NANO),
        price_ton=price_ton,
        price_usd=None,
        marketplace=Marketplace.TELEGRAM,
        listing_url=f"https://t.me/nft/{slug}",
        image_url=None,
        model=attrs.get("Model"),
        attributes=attrs,
        fetched_at=now,
    )


# один клиент на весь процесс API
telegram_market = TelegramMarket()
