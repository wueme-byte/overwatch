"""Прошлое для истории продаж (25.12.2026): у модели или фона спрашиваем Portals один раз — до PAGES × 20 последних
продаж, дальше их приносит лента (ptfeed.py). Так история не пустая с первого же дня.

Запросы к Portals — общая очередь, один в секунду. Поэтому: одна работа на ключ, сразу не больше MAX_JOBS, а кто
ждёт — ждёт не дольше `wait`; не успели — ответим тем, что есть, загрузка закончится в фоне.
"""
import asyncio
import logging
import time

import sales
from config import tuning
from fetchers import portals
from jobs import start_once
from logsetup import rarely

log = logging.getLogger("Sales")

PAGES = 2                     # страниц по 20 продаж
AGAIN = 7 * 86400             # с — раз в неделю переспрашиваем: лента могла прерываться
MAX_JOBS = 6
_jobs: dict[str, asyncio.Task] = {}


async def _load(key: str, collection: str, model: str | None, backdrop: str | None) -> None:
    found = await portals.sold(collection, model, backdrop, PAGES)
    await asyncio.to_thread(sales.add, found)
    await asyncio.to_thread(sales.past_done, key)


async def ensure(collection: str, model: str | None = None, backdrop: str | None = None,
                 wait: float = tuning.SALES_WAIT) -> None:
    """Прошлые продажи модели (фона, модели на фоне) есть в истории — или мы хотя бы попробовали их взять."""
    if not portals.enabled() or not (model or backdrop):
        return
    key = f"{collection}|{model or ''}|{backdrop or ''}"
    try:
        if key not in _jobs:
            if time.time() - await asyncio.to_thread(sales.past_asked, key) < AGAIN or len(_jobs) >= MAX_JOBS:
                return
            start_once(_jobs, key, lambda: _load(key, collection, model, backdrop), log=log, what=f"прошлые продажи {key}")
        await asyncio.wait([_jobs[key]], timeout=wait)
    except Exception as e:
        rarely(log, "прошлые продажи", e)
