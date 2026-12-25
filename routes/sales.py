"""История продаж модели, фона или модели на этом фоне (/sales) — шторка «Sales history» в Search (sales.py)."""
import asyncio
import time

from fastapi import APIRouter, HTTPException, Query

import catalog
import sales
import sales_past
from common import internal_error, orchestrator, redis
from config import tuning
from rarity import KEY as RARITY_KEY

router = APIRouter()

LIMIT = 300                # продаж в ответе: у популярной модели за месяц их тысячи


async def _known(collection: str, model: str | None, backdrop: str | None) -> bool:
    """Такие модель и фон у коллекции есть. Иначе выдуманные названия превращались бы в запросы к Portals."""
    if model and not await redis.hexists(RARITY_KEY.format(collection), model):
        return False
    if not backdrop:
        return True
    if not await orchestrator.has_copy(collection):
        return False
    return any(lot.attributes.get("Backdrop") == backdrop for lot in await orchestrator.fetch_listings(collection))


@router.get("/sales")
async def sales_history(collection: str = Query(..., max_length=100),
                        model: str | None = Query(None, max_length=100),
                        backdrop: str | None = Query(None, max_length=100),
                        days: int = Query(90, ge=1, le=90),
                        wait: float = Query(tuning.SALES_WAIT, ge=0, le=5),
                        again: bool = False):
    """Продажи, новые первыми: [{n — номер, p — цена, m — маркет, t — когда, model, bg}].
    more — прошлые продажи ещё едут, спроси снова (again=1); failed — какой-то маркет не ответил."""
    if not model and not backdrop:
        raise HTTPException(status_code=400, detail="Model or backdrop is required")
    collection = await catalog.canon_collection(collection)
    past = sales_past.Past()
    try:
        if await _known(collection, model, backdrop):
            past = await sales_past.ensure(collection, model, backdrop, wait, retry=not again)
        found = await asyncio.to_thread(sales.last, collection, model, backdrop, time.time() - days * sales.DAY, LIMIT)
    except Exception as e:
        raise internal_error(e) from e
    return {"more": past.more, "failed": past.failed,
            "items": [{"n": s.number, "p": float(s.price), "m": s.market, "t": int(s.ts), "model": s.model,
                       "bg": s.backdrop} for s in found]}
