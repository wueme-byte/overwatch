"""Подборки (themes.json): лоты нескольких коллекций и моделей одним списком."""
import asyncio
import json
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from common import listing_dict, orchestrator
from filters import apply_filters
from orchestrator import _usd_sort_key

log = logging.getLogger("api")
router = APIRouter()

THEMES: dict = json.loads((Path(__file__).resolve().parent.parent / "themes.json").read_text())


@router.get("/themes")
async def get_themes():
    return [
        {"id": key, "name": theme["name"], "count": len(theme["items"])}
        for key, theme in THEMES.items()
    ]


@router.get("/themes/{theme_id}/listings")
async def get_theme_listings(
    theme_id: str,
    min_ton: float | None = Query(None),
    max_ton: float | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
):
    theme = THEMES.get(theme_id)
    if not theme:
        raise HTTPException(status_code=404, detail=f"Theme '{theme_id}' not found")

    async def fetch_item(item: dict):
        try:
            listings = await orchestrator.fetch_listings(item["collection"])
            return apply_filters(listings, item["model"])
        except Exception as e:
            log.warning(f"Error fetching {item['collection']}: {e}")
            return []

    results = await asyncio.gather(*[fetch_item(item) for item in theme["items"]])

    all_listings = [lot for batch in results for lot in batch]

    # по цене в долларах: лоты в USDT иначе вставали в список как будто цена в TON
    rate = orchestrator.ton_price
    all_listings.sort(key=lambda lot: _usd_sort_key(lot, rate))
    all_listings = apply_filters(all_listings, None, min_ton=min_ton, max_ton=max_ton, ton_usd=rate)

    total = len(all_listings)
    start = (page - 1) * page_size
    page_items = all_listings[start:start + page_size]

    return {
        "theme": theme["name"],
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [listing_dict(lot) for lot in page_items],
    }
