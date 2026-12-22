"""Лоты Fragment — через платный прокси (IPRoyal), поэтому бережём каждый запрос (23.12.2026).

Раньше брали pyfragment.search_gifts: перед каждым запросом она заново качала страницу /gifts
(17 КБ) ради hash, хотя сами лоты весят 2.6 КБ. И «вторая страница» была копией первой: параметр
offset Fragment не понимает. Теперь один запрос на загрузку, а hash помним, пока Fragment его
принимает (замер: жив и через 7 минут; на чужой hash ответ — {"error": "Bad request"}).
Как часто спрашивать одну коллекцию — sources.FragmentSource.min_every.
"""
import re
import time
from decimal import Decimal

import httpx
from pyfragment.methods.search_gifts import HEADERS
from pyfragment.types import FragmentAPIError
from pyfragment.types.constants import DEFAULT_TIMEOUT, GIFTS_PAGE
from pyfragment.utils import fragment_request, get_fragment_hash, parse_gift_items
from models import NFTListing, Marketplace
import logging
log = logging.getLogger("Fragment")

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
    """Read-only: 60 самых дешёвых лотов коллекции на Fragment (одна страница выдачи)."""

    def __init__(self, cookies: dict):
        self.cookies = cookies

    async def _search(self, collection: str | None) -> list[dict]:
        """Один запрос выдачи. Hash устарел — берём новый и повторяем один раз."""
        global _hash
        data = {"method": "searchAuctions", "type": "gifts", "query": "", "sort": "price_asc", "filter": "sale"}
        if collection:
            data["collection"] = collection
        known = _hash
        if known is None:
            known = _hash = await get_fragment_hash(self.cookies, HEADERS, GIFTS_PAGE, DEFAULT_TIMEOUT)
            fresh = True
        else:
            fresh = False
        async with httpx.AsyncClient(cookies=self.cookies, timeout=DEFAULT_TIMEOUT) as session:
            result = await fragment_request(session, known, HEADERS, data)
            if result.get("error") and not fresh:
                log.info(f"hash устарел ({result['error']}) — беру новый")
                if _hash == known:       # параллельная загрузка могла уже обновить
                    _hash = await get_fragment_hash(self.cookies, HEADERS, GIFTS_PAGE, DEFAULT_TIMEOUT)
                result = await fragment_request(session, _hash or known, HEADERS, data)
        if result.get("error"):
            _hash = None
            raise FragmentAPIError(result["error"])
        return parse_gift_items(result.get("html") or "")[0]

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
                price_nano=int(price_ton * Decimal(10 ** 9)),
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
