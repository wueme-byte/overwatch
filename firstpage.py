"""Быстрая проверка «первой страницы» GetGems для LIVE-продаж MRKT/Portals.

Зачем: продажи MRKT/Portals GetGems в истории не показывает, и раньше мы узнавали
о них только из полного обновления коллекции (раз в CACHE_TTL = 5 мин, у крупных
коллекций это ~170 страниц). Пока коллекцию кто-то смотрит (фронт опрашивает
/listings/live), раз в FIRST_PAGE_TTL секунд берём у GetGems только первую страницу —
100 самых дешёвых лотов, один запрос (плюс по одному на коллекцию-двойника).

Как читаем. GetGems отдаёт лоты по возрастанию «ключа сортировки», а курсор следующей
страницы "2,<ключ>,<id>" несёт ключ последнего лота — это граница страницы.
Обычно ключ = цена, НО НЕ ВСЕГДА: 04.12.2026 в Snoop Doggs пачка лотов MRKT после
снижения цены (~8.13 → 7.68) стояла в списке по старой цене, на второй странице.
Поэтому по цене ничего не решаем, только по тому, что сами видели:
  лот был на первой странице при границе E, теперь его там нет,
  а граница поднялась выше E (или страница стала неполной, т.е. это вся коллекция)
  → его ключ ≤ E < новой границы, на месте он был бы на странице → пропал с продажи.
Граница не выросла (лот могли просто вытеснить более дешёвые) — ждём следующего раза.
Ложный случай один: продавец поднял цену — лот уехал дальше и сочтётся пропавшим
(так же, как и раньше считали проданным снятый лот).

Что дальше с пропавшим — решает live.py, как и для пропавших из полной выдачи:
спрашивает t.me, сгорел подарок (BURNED) или жив (SOLD). Полное обновление
(orchestrator, CACHE_TTL) этот модуль не трогает.
"""
import asyncio
import json
import time
from collections import deque

import aiohttp

from config.settings import settings
from fetchers.getgems import GETGEMS_API, GetGemsClient, _cursor_price
from models import Marketplace
import logging
log = logging.getLogger("FirstPage")

FIRST_PAGE_TTL = 30                # первая страница общая для всех зрителей, обновляем раз в 30 с
SEEN_TTL = 15 * 60                 # «видели на первой странице» помним 15 минут
# общий потолок на все коллекции: лимит GetGems — 400 запросов / 5 мин с IP, а ещё
# нужны полные обновления. 20 сверок в минуту ≈ 100 запросов / 5 мин. Сверх — пропускаем,
# остаётся обычное полное обновление (04.12.2026: «не перестарайся, чтобы не забанили»)
MAX_FETCHES_PER_MIN = 20
# эти маркеты GetGems показывает в /nfts/on-sale (MRKT/Portals — как ExternalSale)
GG_MARKETS = (Marketplace.GETGEMS, Marketplace.MRKT, Marketplace.PORTALS)

_inflight: dict[str, asyncio.Task] = {}
_recent_fetches: deque[float] = deque()


def _take_slot() -> bool:
    """Есть ли место под ещё одну сверку в этой минуте (и занять его)."""
    now = time.monotonic()
    while _recent_fetches and now - _recent_fetches[0] > 60:
        _recent_fetches.popleft()
    if len(_recent_fetches) >= MAX_FETCHES_PER_MIN:
        return False
    _recent_fetches.append(now)
    return True


def _headers() -> dict:
    h = {"Accept": "application/json"}
    if settings.GETGEMS_API_KEY:
        h["Authorization"] = f"Bearer {settings.GETGEMS_API_KEY}"
    return h


async def _one_page(session: aiohttp.ClientSession, col_addr: str) -> tuple[list[str], float | None]:
    """(адреса NFT на первой странице, граница — ключ из курсора; None — страница последняя)."""
    async with session.get(
        f"{GETGEMS_API}/nfts/on-sale/{col_addr}",
        params={"limit": 100}, headers=_headers(),
        timeout=aiohttp.ClientTimeout(total=10),
    ) as resp:
        resp.raise_for_status()
        data = await resp.json()
    response = data.get("response") or {}
    items = response.get("items") or []
    cursor = response.get("cursor")
    addrs = [i["address"] for i in items if i.get("address")]
    if not cursor or len(items) < 100:
        return addrs, None
    edge = _cursor_price(cursor)
    if edge is None:
        raise ValueError(f"незнакомый курсор {cursor!r}")
    return addrs, edge


def _compare(seen: dict, pages: dict, now: float) -> tuple[list[str], dict]:
    """Сверка с прошлым разом.

    seen: {адрес: [коллекция, граница, когда видели]} — где и при какой границе
    лот последний раз стоял на первой странице. pages: {коллекция: (адреса, граница)}.
    Граница None — страница неполная, на ней вся коллекция.
    Возвращает (пропавшие с продажи, обновлённое seen)."""
    gone = []
    for addr, (col, seen_edge, _) in seen.items():
        if col not in pages:
            continue                       # страница этой коллекции не загрузилась
        addrs, edge = pages[col]
        if addr not in addrs and (edge is None or (seen_edge is not None and edge > seen_edge)):
            gone.append(addr)
    fresh = {a: v for a, v in seen.items() if now - v[2] < SEEN_TTL}
    for col, (addrs, edge) in pages.items():
        for a in addrs:
            fresh[a] = [col, edge, now]
    return gone, fresh


async def _fetch(redis, col_addr: str) -> dict:
    """Первые страницы коллекции и её двойников → {"gone": [адреса пропавших]}."""
    async with aiohttp.ClientSession() as session:
        try:
            twins = await GetGemsClient(session, settings.GETGEMS_API_KEY).twin_addresses(col_addr)
        except Exception:
            twins = []
        cols = [col_addr, *twins]
        results = await asyncio.gather(*(_one_page(session, a) for a in cols), return_exceptions=True)
    pages = {}
    for col, r in zip(cols, results):
        if isinstance(r, Exception):
            if col == col_addr:
                raise r
            log.warning(f"первая страница двойника {col[:10]}...: {r}")
        else:
            pages[col] = (set(r[0]), r[1])

    seen_key = f"nft:fpseen:{col_addr}"
    try:
        seen = json.loads(await redis.get(seen_key) or "{}")
    except Exception:
        seen = {}
    gone, seen = _compare(seen, pages, time.time())
    try:
        await redis.setex(seen_key, SEEN_TTL, json.dumps(seen))
    except Exception:
        pass
    return {"gone": gone}


async def first_page(redis, col_addr: str) -> dict | None:
    """Свежая сверка первой страницы (кэш FIRST_PAGE_TTL, один запрос на всех). None — не вышло."""
    key = f"nft:firstpage:{col_addr}"
    try:
        cached = await redis.get(key)
        if cached:
            return json.loads(cached)
    except Exception:
        pass
    task = _inflight.get(col_addr)
    if task is None:
        if not _take_slot():
            log.info("первая страница: потолок запросов, пропускаю")
            return None
        task = asyncio.ensure_future(_fetch(redis, col_addr))
        _inflight[col_addr] = task
        task.add_done_callback(lambda t, a=col_addr: _inflight.pop(a, None))
    try:
        page = await asyncio.shield(task)
    except Exception as e:
        log.warning(f"первая страница {col_addr[:10]}... не загрузилась: {e}")
        return None
    try:
        await redis.setex(key, FIRST_PAGE_TTL, json.dumps(page))
    except Exception:
        pass
    return page


def dropped(page: dict | None, listings, screen: set[str]) -> set[str]:
    """Адреса с экрана (`screen`), которые по первой странице уже пропали с продажи.

    Если тот же подарок выставлен ещё и на Fragment/в Telegram — не трогаем:
    там он может быть жив.
    """
    if not page or not screen:
        return set()
    out = screen & set(page["gone"])
    other_market = {l.nft_address for l in listings
                    if l.nft_address in out and l.marketplace not in GG_MARKETS}
    return out - other_market
