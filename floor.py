"""Флор (самая дешёвая цена «купить сразу») по каждой коллекции — для карточек на странице Search.

Источник: GetGems /nfts/on-sale/{адрес} — лоты идут от дешёвых к дорогим, и среди них
есть лоты MRKT и Portals (ExternalSale), так что флор общий по трём маркетам.
Плюс маркет внутри Telegram (fetchers/telegram.py): берём минимум из двух.
Fragment не учитывается (он почти никогда не дешевле).
Аукционы и лоты в USDT пропускаем: флор — только фикс-цена в TON.

Фон (floor_loop) обходит все коллекции раз в REFRESH секунд, по одному запросу
в PAUSE секунд — чтобы не съедать лимит GetGems (400 запросов / 5 мин),
который нужен для загрузки лотов.

Redis: hash nft:floor  {имя коллекции: "6.12"}

Заодно флор КАЖДОГО маркета (GetGems / MRKT / Portals / Telegram) пишется в историю
(history.py, SQLite на диске) — снимок раз в час. Проверено 03.12: в первых 100 лотах
GetGems есть лоты всех трёх маркетов, так что это тот же один запрос.
"""
import asyncio
from decimal import Decimal

import aiohttp
from redis.asyncio import Redis

import history
from config.settings import settings
from fetchers.getgems import _external_marketplace
from fetchers.telegram import telegram_market
import logging
log = logging.getLogger("Floor")

KEY = "nft:floor"
GETGEMS_API = "https://api.getgems.io/public-api/v1"
PAUSE = 2.5  # между коллекциями: и GetGems, и Telegram (125 запросов подряд к Telegram ловили FLOOD_WAIT)
REFRESH = 15 * 60
PEEK = 100  # лотов на странице
# Если на первой странице нет какого-то маркета — листаем дальше, но не больше MAX_PAGES.
# Проверено 03.12 полным обходом: у GetGems и Portals список честно по цене (их минимум всегда
# на 1-й странице), а лоты MRKT GetGems ставит не на своё место — самый дешёвый MRKT бывает
# на 3-й (Chill Flames 5.67 при флоре Portals 5.75) и даже 7-й странице (Toy Bears).
# Без этого и общий флор на карточках был завышен. Обычно листать надо ~10 коллекциям из 125.
MAX_PAGES = 8
PAGE_PAUSE = 0.5
MAIN_MARKETS = ("GetGems", "MRKT", "Portals")


def _market_of(sale: dict) -> str:
    if sale.get("type") == "FixPriceSale":
        return "GetGems"
    m = _external_marketplace(sale.get("link") or "")
    return m.value if m else "other"  # незнакомый маркет: в общий флор идёт, в историю нет


async def _floors_of(session: aiohttp.ClientSession, address: str) -> dict[str, Decimal]:
    """Флор по маркетам: {"GetGems": 6.0, "MRKT": 6.26, "Portals": 6.31}. Нет лотов — {}."""
    out: dict[str, Decimal] = {}
    cursor = None
    for page in range(MAX_PAGES):
        if page:
            await asyncio.sleep(PAGE_PAUSE)
        resp = await _on_sale_page(session, address, cursor)
        if resp is None:
            break  # ошибка: что успели собрать — то и флор
        _add_prices(out, resp.get("items") or [])
        cursor = resp.get("cursor")
        if not cursor or all(m in out for m in MAIN_MARKETS):
            break
    return out


async def _on_sale_page(session: aiohttp.ClientSession, address: str, cursor: str | None) -> dict | None:
    headers = {"Authorization": f"Bearer {settings.GETGEMS_API_KEY}"} if settings.GETGEMS_API_KEY else {}
    params = {"limit": PEEK}
    if cursor:
        params["after"] = cursor
    for attempt in range(3):
        async with session.get(f"{GETGEMS_API}/nfts/on-sale/{address}", params=params,
                               headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status == 429:
                await asyncio.sleep(5 * (attempt + 1))
                continue
            if resp.status != 200:
                log.warning(f"{address[:8]}…: HTTP {resp.status}")
                return None
            return (await resp.json()).get("response") or {}
    return None


def _add_prices(out: dict[str, Decimal], items: list[dict]) -> None:
    """Минимум фикс-цены в TON по каждому маркету (аукционы и USDT пропускаем)."""
    for s in (i.get("sale") or {} for i in items):
        if s.get("type") not in ("FixPriceSale", "ExternalSale") or s.get("currency", "TON") != "TON":
            continue
        nano = int(s.get("fullPrice") or 0)
        if nano <= 0:
            continue
        price = Decimal(nano) / Decimal(10**9)
        m = _market_of(s)
        if m not in out or price < out[m]:
            out[m] = price


async def collect(redis: Redis, collections: list[dict]) -> int:
    done = 0
    snapshots: dict[str, dict[str, Decimal]] = {}
    async with aiohttp.ClientSession() as session:
        for col in collections:
            name, address = col.get("name", ""), col.get("address", "")
            if not name or not address:
                continue
            try:
                floors = await _floors_of(session, address)
            except Exception as e:
                log.warning(f"{name}: {e!r}")
                floors = {}
            # маркет Telegram — отдельным запросом
            try:
                tg = await telegram_market.floor_ton(name)
                if tg is not None:
                    floors["Telegram"] = tg
            except Exception as e:
                log.warning(f"{name} (Telegram): {type(e).__name__}: {e!r}")
            snapshots[name] = floors
            floor = min(floors.values()) if floors else None  # общий флор = самый дешёвый маркет
            if floor is not None:
                await redis.hset(KEY, name, f"{floor.normalize():f}")
                done += 1
            await asyncio.sleep(PAUSE)
    # история: ошибка записи не должна ломать флор на карточках
    try:
        rows = await asyncio.to_thread(history.save, snapshots)
        log.info(f"history: {rows} rows")
    except Exception as e:
        log.warning(f"history not saved: {type(e).__name__}: {e!r}")
    return done


async def get_all(redis: Redis) -> dict[str, float]:
    out = {}
    for k, v in (await redis.hgetall(KEY)).items():
        try:
            out[k] = float(v)
        except ValueError:
            pass
    return out


async def floor_loop(redis: Redis, get_collections) -> None:
    while True:
        try:
            cols = await get_collections()
            n = await collect(redis, cols)
            log.info(f"updated {n}/{len(cols)} collections")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning(f"loop error: {e!r}")
        await asyncio.sleep(REFRESH)
