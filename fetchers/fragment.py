"""Лоты Fragment — через платный прокси (IPRoyal), поэтому бережём каждый запрос (23.12.2026).

Раньше брали pyfragment.search_gifts: перед каждым запросом она заново качала страницу /gifts
(17 КБ) ради hash, хотя сами лоты весят 2.6 КБ. И «вторая страница» была копией первой: параметр
offset Fragment не понимает (следующая страница — offset_id). Теперь один запрос на страницу
(~2 КБ за 60 лотов), страниц не больше FRAG_PAGES, а hash помним, пока Fragment его
принимает (замер: жив и через 7 минут; на чужой hash ответ — {"error": "Bad request"}).

Проданное (sold) — только прошлое для истории (sales_past.py). Новые продажи отсюда не берём: 25.12.2026
сверили 60 подряд — все уже есть в ленте GetGems (telemintAuction), секунда в секунду и по той же цене.
Как часто спрашивать одну коллекцию — sources.FragmentSource.min_every.
"""
import asyncio
import json
import time
from datetime import datetime
from decimal import Decimal

import httpx
from pyfragment.methods.search_gifts import HEADERS
from pyfragment.types import FragmentAPIError
from pyfragment.types.constants import DEFAULT_TIMEOUT, GIFTS_PAGE
from pyfragment.utils import fragment_request, get_fragment_hash, parse_gift_items
from config import tuning
from giftnames import gift_key
from models import NFTListing, Marketplace, Sale
import logging
from models.money import NANO
log = logging.getLogger("Fragment")

BAD_HASH = "Bad request"     # так Fragment отвечает на негодный hash
RETRY_AFTER = 2.0            # с — перед повтором после сбоя Fragment
FOR_SALE = {"sort": "price_asc", "filter": "sale"}     # что искать: лоты, дешёвые первыми
SOLD = {"sort": "ending", "filter": "sold"}            # …проданное, новое первым

_hash: str | None = None     # последний рабочий hash (один на процесс: cookies одни)


class FragmentClient:
    """Read-only: самые дешёвые лоты коллекции на Fragment (до FRAG_PAGES страниц по 60) и её прошлые продажи."""

    def __init__(self, cookies: dict):
        self.cookies = cookies

    async def _search(self, query: dict, pages: int) -> list[dict]:
        """Подарки страница за страницей. Не ответила вторая и дальше — отдаём, что успели: нужные — первые."""
        items: dict[str, dict] = {}      # по slug: выдача сдвигается, пока листаем
        offset = None
        async with httpx.AsyncClient(cookies=self.cookies, timeout=DEFAULT_TIMEOUT) as session:
            for page in range(pages):
                try:
                    found, following = await self._page(session, query, offset)
                except Exception as e:
                    if page == 0:
                        raise
                    log.warning(f"страница {page + 1} ({query['collection']}): {type(e).__name__}: {e!r}")
                    break
                before = len(items)
                for item in found:
                    items.setdefault(item.get("slug", ""), item)
                if following is None or len(items) == before:
                    break
                offset = following
        return list(items.values())

    async def _page(self, session: httpx.AsyncClient, query: dict,
                    offset: int | None) -> tuple[list[dict], int | None]:
        """Одна страница выдачи: (лоты, с какого места следующая или None). Hash устарел — берём новый и повторяем один раз."""
        global _hash
        data = {"method": "searchAuctions", "type": "gifts", "query": "", **query}
        if offset is not None:
            data["offset_id"] = offset
        # общая страница /gifts с 25.12.2026 перенаправляет на главную (800 КБ) — hash берём со страницы коллекции (10 КБ)
        page = f"{GIFTS_PAGE}/{query['collection']}"
        known = _hash
        if known is None:
            known = _hash = await get_fragment_hash(self.cookies, HEADERS, page, DEFAULT_TIMEOUT)
            fresh = True
        else:
            fresh = False
        result = await fragment_request(session, known, HEADERS, data)
        if result.get("error") and result["error"] != BAD_HASH:
            # «Server error» — сбой самого Fragment: hash ни при чём (новый стоит 10 КБ), ждём и повторяем
            await asyncio.sleep(RETRY_AFTER)
            result = await fragment_request(session, known, HEADERS, data)
        elif result.get("error") and not fresh:
            log.info(f"hash устарел ({result['error']}) — беру новый")
            if _hash == known:           # параллельная загрузка могла уже обновить
                _hash = await get_fragment_hash(self.cookies, HEADERS, page, DEFAULT_TIMEOUT)
            result = await fragment_request(session, _hash or known, HEADERS, data)
        if result.get("error"):
            if result["error"] == BAD_HASH:
                _hash = None
            raise FragmentAPIError(result["error"])
        # первая страница приходит в html, следующие — в body (лоты) и foot (кнопка «ещё»)
        return parse_gift_items("".join(result.get(k) or "" for k in ("html", "body", "foot")))

    async def get_listings(self, collection_address: str, collection_name: str) -> list[NFTListing]:
        listings: list[NFTListing] = []
        key = await gift_key(collection_name)
        for item in await self._search({**FOR_SALE, "collection": key}, tuning.FRAG_PAGES):
            try:
                price_ton = Decimal(str(item.get("price") or ""))
            except ArithmeticError:
                continue                     # цены нет или не число

            slug = item.get("slug", "")
            # slug is "gift/durovscap-1821" → nft_id = "durovscap-1821"
            nft_id = slug.removeprefix("gift/")
            # отсеиваем подарки не из нашей коллекции
            if not nft_id.startswith(key + "-"):
                continue

            status = item.get("status") or ""
            listings.append(NFTListing(
                uid=f"fragment:{nft_id}",
                name=item.get("name", "Unknown"),
                collection_name=collection_name,
                collection_address=collection_address,
                nft_address=nft_id,
                price_nano=int(price_ton * NANO),
                price_ton=price_ton,
                price_usd=None,
                marketplace=Marketplace.FRAGMENT,
                listing_url=f"https://fragment.com/{slug}",
                image_url=None,
                attributes={"fragment_status": status} if status else {},
                fetched_at=time.time(),
            ))

        log.info(f"total listings: {len(listings)}")
        return listings

    async def sold(self, collection_name: str, model: str | None, backdrop: str | None) -> list[Sale]:
        """Последние 60 продаж модели и/или фона, новые первыми. Признаков в выдаче нет — знаем только те,
        по которым искали (чего не искали — None)."""
        key = await gift_key(collection_name)
        attrs = {f"attr[{k}]": json.dumps([v], ensure_ascii=False) for k, v in (("Model", model), ("Backdrop", backdrop)) if v}
        out = []
        for item in await self._search({**SOLD, "collection": key, **attrs}, 1):
            gift, _, number = item["slug"].removeprefix("gift/").rpartition("-")
            if gift != key or not number.isdigit() or not item.get("price") or not item.get("date"):
                continue
            out.append(Sale(collection_name, int(number), Decimal(item["price"]), Marketplace.FRAGMENT.value,
                            datetime.fromisoformat(item["date"]).timestamp(), model, backdrop))
        return out
