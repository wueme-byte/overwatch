"""Лоты Fragment — через платный прокси (IPRoyal), поэтому бережём каждый запрос (23.12.2026).

Раньше брали pyfragment.search_gifts: перед каждым запросом она заново качала страницу /gifts
(17 КБ) ради hash, хотя сами лоты весят 2.6 КБ. И «вторая страница» была копией первой: параметр
offset Fragment не понимает (следующая страница — offset_id). Теперь один запрос на страницу
(~2 КБ за 60 лотов), страниц не больше FRAG_PAGES, а hash помним, пока Fragment его
принимает (замер: жив и через 7 минут; на чужой hash ответ — {"error": "Bad request"}).
Как часто спрашивать одну коллекцию — sources.FragmentSource.min_every.
"""
import asyncio
import re
import time
from decimal import Decimal

import httpx
from pyfragment.methods.search_gifts import HEADERS
from pyfragment.types import FragmentAPIError
from pyfragment.types.constants import DEFAULT_TIMEOUT, GIFTS_PAGE
from pyfragment.utils import fragment_request, get_fragment_hash, parse_gift_items
from config import tuning
from models import NFTListing, Marketplace
import logging
from models.money import NANO
log = logging.getLogger("Fragment")

BAD_HASH = "Bad request"     # так Fragment отвечает на негодный hash
RETRY_AFTER = 2.0            # с — перед повтором после сбоя Fragment

_hash: str | None = None     # последний рабочий hash (один на процесс: cookies одни)


def _collection_slug(name: str) -> str:
    """Best-effort: 'Durov\'s Cap' → 'durovscap'."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _slug_matches_collection(nft_id: str, col_slug: str) -> bool:
    """Проверяет принадлежность подарка к коллекции по slug.

    Fragment gift slugs: 'durovscap-143', 'evileyestop-55' и т.д.
    Проверяем и col_slug и col_slug без trailing 's' (для 'Durov's Caps' → 'durovscaps' → 'durovscap').
    """
    candidates = {col_slug}
    if col_slug.endswith("s"):
        candidates.add(col_slug[:-1])
    return any(nft_id.startswith(c + "-") for c in candidates)


class FragmentClient:
    """Read-only: самые дешёвые лоты коллекции на Fragment (до FRAG_PAGES страниц по 60)."""

    def __init__(self, cookies: dict):
        self.cookies = cookies

    async def _search(self, collection: str | None) -> list[dict]:
        """Лоты страница за страницей, по возрастанию цены. Не ответила вторая и дальше — отдаём,
        что успели: самые дешёвые уже есть."""
        items: dict[str, dict] = {}      # по slug: выдача сдвигается, пока листаем
        offset = None
        async with httpx.AsyncClient(cookies=self.cookies, timeout=DEFAULT_TIMEOUT) as session:
            for page in range(tuning.FRAG_PAGES):
                try:
                    found, following = await self._page(session, collection, offset)
                except Exception as e:
                    if page == 0:
                        raise
                    log.warning(f"страница {page + 1} ({collection}): {type(e).__name__}: {e!r}")
                    break
                before = len(items)
                for item in found:
                    items.setdefault(item.get("slug", ""), item)
                if following is None or len(items) == before:
                    break
                offset = following
        return list(items.values())

    async def _page(self, session: httpx.AsyncClient, collection: str | None,
                    offset: int | None) -> tuple[list[dict], int | None]:
        """Одна страница выдачи: (лоты, с какого места следующая или None). Hash устарел — берём новый и повторяем один раз."""
        global _hash
        data = {"method": "searchAuctions", "type": "gifts", "query": "", "sort": "price_asc", "filter": "sale"}
        if collection:
            data["collection"] = collection
        if offset is not None:
            data["offset_id"] = offset
        known = _hash
        if known is None:
            known = _hash = await get_fragment_hash(self.cookies, HEADERS, GIFTS_PAGE, DEFAULT_TIMEOUT)
            fresh = True
        else:
            fresh = False
        result = await fragment_request(session, known, HEADERS, data)
        if result.get("error") and result["error"] != BAD_HASH:
            # «Server error» — сбой самого Fragment: hash ни при чём (новый стоит 17 КБ), ждём и повторяем
            await asyncio.sleep(RETRY_AFTER)
            result = await fragment_request(session, known, HEADERS, data)
        elif result.get("error") and not fresh:
            log.info(f"hash устарел ({result['error']}) — беру новый")
            if _hash == known:           # параллельная загрузка могла уже обновить
                _hash = await get_fragment_hash(self.cookies, HEADERS, GIFTS_PAGE, DEFAULT_TIMEOUT)
            result = await fragment_request(session, _hash or known, HEADERS, data)
        if result.get("error"):
            if result["error"] == BAD_HASH:
                _hash = None
            raise FragmentAPIError(result["error"])
        # первая страница приходит в html, следующие — в body (лоты) и foot (кнопка «ещё»)
        return parse_gift_items("".join(result.get(k) or "" for k in ("html", "body", "foot")))

    async def get_listings(self, collection_address: str, collection_name: str = "") -> list[NFTListing]:
        listings: list[NFTListing] = []
        col_slug = _collection_slug(collection_name) if collection_name else None
        # Fragment slugs не имеют trailing 's': "Durov's Caps" → "durovscaps" → "durovscap"
        frag_collection = col_slug.rstrip("s") if col_slug else None

        for item in await self._search(frag_collection):
            try:
                price_ton = Decimal(str(item.get("price") or ""))
            except ArithmeticError:
                continue                     # цены нет или не число

            slug = item.get("slug", "")
            # slug is "gift/durovscap-1821" → nft_id = "durovscap-1821"
            nft_id = slug.removeprefix("gift/")
            # отсеиваем подарки не из нашей коллекции
            if col_slug and not _slug_matches_collection(nft_id, col_slug):
                continue

            status = item.get("status") or ""
            listings.append(NFTListing(
                uid=f"fragment:{nft_id}",
                name=item.get("name", "Unknown"),
                collection_name=collection_name or "Fragment Gift",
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
