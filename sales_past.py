"""Прошлое для истории продаж (25.12.2026): у модели или фона спрашиваем Portals (до PAGES × 20 последних продаж)
и Fragment (до 60) — один раз, дальше их приносят ленты (ptfeed.py, events.py). Так история не пустая с первого дня.

Запросы к Portals — общая очередь, один в секунду. Fragment бережём (решение владельца, 25.12.2026): строго по одной
модели за раз на оба процесса, api и слежку, остальные ждут своей очереди. Поэтому: одна работа на ключ,
сразу не больше MAX_JOBS у маркета, а кто ждёт — ждёт не дольше `wait`; не успели — ответим тем, что есть,
загрузка закончится в фоне. Маркеты друг друга не ждут: не ответил один — второй уже в истории.
"""
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

import net
import sales
from config import tuning
from config.settings import get_fragment_cookies
from fetchers import portals
from fetchers.fragment import FragmentClient
from jobs import start_once
from logsetup import rarely
from models import Sale

log = logging.getLogger("Sales")

PAGES = 2                     # страниц Portals по 20 продаж
AGAIN = 7 * 86400             # с — раз в неделю переспрашиваем: лента могла прерываться
MAX_JOBS = 6
FRAGMENT_LOCK = "sales:fragment"      # Redis: кто-то сейчас спрашивает прошлое у Fragment
LOCK_TTL = 180                # с — процесс упал, не отпустив, — очередь пойдёт дальше
_fragment_lock = asyncio.Lock()       # без Redis — очередь только в этом процессе
_jobs: dict[str, asyncio.Task] = {}


async def _portals(collection: str, model: str | None, backdrop: str | None) -> list[Sale]:
    return await portals.sold(collection, model, backdrop, PAGES)


async def _fragment(collection: str, model: str | None, backdrop: str | None) -> list[Sale]:
    async with net._shared.lock(FRAGMENT_LOCK, timeout=LOCK_TTL) if net._shared is not None else _fragment_lock:
        return await FragmentClient(get_fragment_cookies() or {}).sold(collection, model, backdrop)


# начало ключа (в базе: у Portals его нет) → включён ли маркет, как спросить
SOURCES: dict[str, tuple[Callable[[], object], Callable[..., Awaitable[list[Sale]]]]] = {
    "": (portals.enabled, _portals),
    "fragment:": (get_fragment_cookies, _fragment),
}


async def _load(key: str, ask: Callable[..., Awaitable[list[Sale]]], what: tuple) -> None:
    oldest = time.time() - tuning.SALES_KEEP_DAYS * sales.DAY       # Fragment помнит и прошлый год
    found = [s for s in await ask(*what) if s.ts >= oldest]
    await asyncio.to_thread(sales.add, found)
    await asyncio.to_thread(sales.past_done, key)


async def _start(prefix: str, ask: Callable[..., Awaitable[list[Sale]]], what: tuple) -> asyncio.Task | None:
    """Загрузка прошлого с одного маркета; None — уже спрашивали или сейчас некогда."""
    key = prefix + "|".join(x or "" for x in what)
    if key not in _jobs:
        if time.time() - await asyncio.to_thread(sales.past_asked, key) < AGAIN or \
                sum(_market(k) == prefix for k in _jobs) >= MAX_JOBS:
            return None
        start_once(_jobs, key, lambda: _load(key, ask, what), log=log, what=f"прошлые продажи {key}")
    return _jobs.get(key)


def _market(key: str) -> str:
    return next((p for p in SOURCES if p and key.startswith(p)), "")


async def ensure(collection: str, model: str | None = None, backdrop: str | None = None,
                 wait: float = tuning.SALES_WAIT) -> None:
    """Прошлые продажи модели (фона, модели на фоне) есть в истории — или мы хотя бы попробовали их взять."""
    if not (model or backdrop):
        return
    try:
        started = [await _start(prefix, ask, (collection, model, backdrop))
                   for prefix, (enabled, ask) in SOURCES.items() if enabled()]
        if tasks := [t for t in started if t]:
            await asyncio.wait(tasks, timeout=wait)
    except Exception as e:
        rarely(log, "прошлые продажи", e)
