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
Продавец мог просто поднять цену — лот уехал дальше по списку. Поэтому каждого
пропавшего проверяем одним запросом /nft/<адрес> (не больше MAX_RECHECK за раз):
ещё продаётся — это смена цены, а не продажа.

Заодно отдаём цены: первая страница несёт точную текущую цену (fullPrice) каждого
лота — по ним live.py показывает «подешевел/подорожал» на карточках (04.12.2026).

Что дальше с пропавшим — решает live.py, как и для пропавших из полной выдачи:
спрашивает t.me, сгорел подарок (BURNED) или жив (SOLD). Полное обновление
(orchestrator, CACHE_TTL) этот модуль не трогает.
"""
import asyncio
import json
import time
from collections import deque
from contextlib import suppress
from decimal import Decimal

import aiohttp

from config.settings import settings
import net
from net import GETGEMS_API
from fetchers.getgems import GetGemsClient, cursor_price
from models import Marketplace
from jobs import start_once
import logging
from models.money import NANO
log = logging.getLogger("FirstPage")

FIRST_PAGE_TTL = 30                # первая страница общая для всех зрителей, обновляем раз в 30 с
SEEN_TTL = 15 * 60                 # «видели на первой странице» помним 15 минут
# общий потолок на все коллекции: лимит GetGems — 400 запросов / 5 мин с IP, а ещё
# нужны полные обновления. 20 сверок в минуту ≈ 100 запросов / 5 мин. Сверх — пропускаем,
# остаётся обычное полное обновление (04.12.2026: «не перестарайся, чтобы не забанили»)
MAX_FETCHES_PER_MIN = 20
MAX_RECHECK = 3                    # пропавших проверяем через /nft не больше 3 за раз (тоже из потолка)
# решённое по /nft (снят / новая цена) помним дольше кэша полной выдачи (CACHE_TTL 5 мин) —
# пока полное обновление не догонит, не путаемся и не спрашиваем лот снова
MEMO_TTL = 6 * 60
# эти маркеты GetGems показывает в /nfts/on-sale (MRKT/Portals — как ExternalSale)
GG_MARKETS = (Marketplace.GETGEMS, Marketplace.MRKT, Marketplace.PORTALS)

_inflight: dict[str, asyncio.Task] = {}
_now = time.time                   # часы сверки (в тестах подменяются)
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


def _ton_price(item: dict) -> str | None:
    """Цена лота в TON строкой ('7.65'); None — нет продажи или не в TON."""
    sale = item.get("sale") or {}
    if sale.get("currency", "TON") != "TON" or not sale.get("fullPrice"):
        return None
    return str(Decimal(int(sale["fullPrice"])) / NANO)


async def _one_page(session: aiohttp.ClientSession, col_addr: str) -> tuple[list[str], float | None, dict]:
    """(адреса NFT на первой странице, граница — ключ из курсора (None — страница последняя),
    цены в TON {адрес: '7.65'})."""
    await net.gg_slot()
    async with session.get(
        f"{GETGEMS_API}/nfts/on-sale/{col_addr}",
        params={"limit": 100}, headers=net.gg_headers(),
        timeout=aiohttp.ClientTimeout(total=10),
    ) as resp:
        if resp.status == 429:
            net.gg_429()
        resp.raise_for_status()
        data = await resp.json()
    response = data.get("response") or {}
    items = response.get("items") or []
    cursor = response.get("cursor")
    addrs = [i["address"] for i in items if i.get("address")]
    prices = {i["address"]: p for i in items if i.get("address") and (p := _ton_price(i))}
    if not cursor or len(items) < 100:
        return addrs, None, prices
    edge = cursor_price(cursor)
    if edge is None:
        raise ValueError(f"незнакомый курсор {cursor!r}")
    return addrs, edge, prices


async def _sale_price(session: aiohttp.ClientSession, addr: str) -> str | None:
    """Текущая цена лота по /nft/<адрес>; None — уже не продаётся (или не в TON)."""
    await net.gg_slot()
    async with session.get(
        f"{GETGEMS_API}/nft/{addr}", headers=net.gg_headers(),
        timeout=aiohttp.ClientTimeout(total=10),
    ) as resp:
        if resp.status == 429:
            net.gg_429()
        resp.raise_for_status()
        data = await resp.json()
    return _ton_price(data.get("response") or {})


async def sale_price(session: aiohttp.ClientSession, addr: str) -> str | None:
    """Публично (13.12.2026, п.9): цена лота прямо сейчас — для проверки перед уведомлением
    (sources.GetGemsSource.check). Зовёт _sale_price в момент вызова, так что подмена в тестах работает."""
    return await _sale_price(session, addr)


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
    """Первые страницы коллекции и её двойников →
    {"gone": [адреса снятых с продажи], "prices": {адрес: цена в TON}}."""
    seen_key, memo_key = f"nft:fpseen:{col_addr}", f"nft:fpmemo:{col_addr}"
    try:
        seen = json.loads(await redis.get(seen_key) or "{}")
        memo = json.loads(await redis.get(memo_key) or "{}")    # {адрес: [цена или None, когда]}
    except Exception:
        seen, memo = {}, {}
    now = _now()
    memo = {a: v for a, v in memo.items() if now - v[1] < MEMO_TTL}
    session = net.session()
    try:
        twins = await GetGemsClient(session, settings.GETGEMS_API_KEY).twin_addresses(col_addr)
    except Exception:
        twins = []
    cols = [col_addr, *twins]
    results = await asyncio.gather(*(_one_page(session, a) for a in cols), return_exceptions=True)
    pages, prices = {}, {}
    for col, r in zip(cols, results, strict=True):
        if isinstance(r, Exception):
            if col == col_addr:
                raise r
            log.warning(f"первая страница двойника {col[:10]}...: {r}")
        else:
            pages[col] = (set(r[0]), r[1])
            prices.update(r[2])
    candidates, seen = _compare(seen, pages, now)

    # пропал со страницы — продан/снят или просто подорожал? Спрашиваем сам лот.
    # Не успели проверить (лимит) — не решаем: лот остаётся в seen, проверим в следующий раз
    for addr in candidates[:MAX_RECHECK]:
        if not _take_slot():
            break
        try:
            price = await _sale_price(session, addr)
        except Exception as e:
            log.warning(f"проверка лота {addr[:10]}...: {e}")
            break
        seen.pop(addr, None)               # решили — больше не отслеживаем
        memo[addr] = [price, now]          # None — снят с продажи, иначе новая цена
    with suppress(Exception):
        await redis.setex(seen_key, SEEN_TTL, json.dumps(seen))
        await redis.setex(memo_key, MEMO_TTL, json.dumps(memo))
    gone = [a for a, (price, _) in memo.items() if price is None and a not in prices]
    # свежая цена со страницы важнее запомненной
    return {"gone": gone, "prices": {**{a: p for a, (p, _) in memo.items() if p}, **prices}}


async def first_page(redis, col_addr: str) -> dict | None:
    """Свежая сверка первой страницы (кэш FIRST_PAGE_TTL, один запрос на всех). None — не вышло."""
    key = f"nft:firstpage:{col_addr}"
    with suppress(Exception):
        cached = await redis.get(key)
        if cached:
            return json.loads(cached)
    # новую сверку — только если есть место в потолке; идущую ждём без счёта
    if col_addr not in _inflight and not _take_slot():
        log.info("первая страница: потолок запросов, пропускаю")
        return None
    task = start_once(_inflight, col_addr, lambda: _fetch(redis, col_addr))
    try:
        page = await asyncio.shield(task)
    except Exception as e:
        log.warning(f"первая страница {col_addr[:10]}... не загрузилась: {e}")
        return None
    with suppress(Exception):
        await redis.setex(key, FIRST_PAGE_TTL, json.dumps(page))
    return page


def dropped(page: dict | None, present, screen: set[str]) -> set[str]:
    """Адреса с экрана (`screen`), которые по первой странице уже пропали с продажи.

    present — выдача коллекции: словарь {адрес: лот} (live.lot_index) или список лотов.
    Если тот же подарок выставлен ещё и на Fragment/в Telegram — не трогаем:
    там он может быть жив. Со словарём — O(|screen|), а не проход по всей выдаче.
    """
    if not page or not screen:
        return set()
    out = screen & set(page["gone"])
    if not out:
        return out
    if isinstance(present, dict):
        # в выдаче одна карточка на подарок (orchestrator._one_card_per_gift) — адреса не повторяются
        return {a for a in out if a not in present or present[a].marketplace in GG_MARKETS}
    other_market = {lot.nft_address for lot in present
                    if lot.nft_address in out and lot.marketplace not in GG_MARKETS}
    return out - other_market
