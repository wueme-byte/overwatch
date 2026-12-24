"""Флор (самая дешёвая цена «купить сразу») по каждой коллекции — для карточек на странице Search.
То же определение, что у слежки и бота (watch_match.floor_of, 13.12.2026): самый дешёвый лот в TON.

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
from contextlib import suppress
from decimal import Decimal

import aiohttp
from redis.asyncio import Redis

import history
import net
from net import GETGEMS_API
from fetchers.getgems import marketplace_of
from fetchers.telegram import telegram_market
from live import hidden_set
import logging
from models.money import NANO
log = logging.getLogger("Floor")

KEY = "nft:floor"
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
    m = marketplace_of(sale.get("link") or "")
    return m.value if m else "other"  # незнакомый маркет: в общий флор идёт, в историю нет


async def _floors_of(session: aiohttp.ClientSession, address: str,
                     skip: frozenset[str] = frozenset()) -> dict[str, Decimal]:
    """Флор по маркетам: {"GetGems": 6.0, "MRKT": 6.26, "Portals": 6.31}. Нет лотов — {}.
    skip — адреса лотов, скрытых навсегда (сгоревшие, live.py): их «призрачные» объявления
    на маркетах флор не задают (10.12: сгоревший Myth Mask #52312 висел на Portals за 11.95)."""
    out: dict[str, Decimal] = {}
    cursor = None
    for page in range(MAX_PAGES):
        if page:
            await asyncio.sleep(PAGE_PAUSE)
        resp = await _on_sale_page(session, address, cursor)
        if resp is None:
            break  # ошибка: что успели собрать — то и флор
        _add_prices(out, resp.get("items") or [], skip)
        cursor = resp.get("cursor")
        if not cursor or all(m in out for m in MAIN_MARKETS):
            break
    return out


async def _on_sale_page(session: aiohttp.ClientSession, address: str, cursor: str | None) -> dict | None:
    params = {"limit": PEEK}
    if cursor:
        params["after"] = cursor
    for attempt in range(3):
        await net.gg_slot()
        async with session.get(f"{GETGEMS_API}/nfts/on-sale/{address}", params=params,
                               headers=net.gg_headers(), timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status == 429:
                net.gg_429()
                await asyncio.sleep(5 * (attempt + 1))
                continue
            if resp.status != 200:
                log.warning(f"{address[:8]}…: HTTP {resp.status}")
                return None
            return (await resp.json()).get("response") or {}
    return None


def _add_prices(out: dict[str, Decimal], items: list[dict], skip: frozenset[str] = frozenset()) -> None:
    """Минимум фикс-цены в TON по каждому маркету (аукционы, USDT и скрытые навсегда пропускаем)."""
    for s in ((i.get("sale") or {}) for i in items if i.get("address") not in skip):
        if s.get("type") not in ("FixPriceSale", "ExternalSale") or s.get("currency", "TON") != "TON":
            continue
        nano = int(s.get("fullPrice") or 0)
        if nano <= 0:
            continue
        price = Decimal(nano) / NANO
        m = _market_of(s)
        if m not in out or price < out[m]:
            out[m] = price


async def collect(redis: Redis, collections: list[dict]) -> int:
    done = 0
    snapshots: dict[str, dict[str, Decimal]] = {}
    session = net.session()
    # лоты, скрытые навсегда (live.py: «b:<адрес>»), флор не задают — их нет и в выдаче
    skip = frozenset(m[2:] for m in await hidden_set(redis) if m.startswith("b:"))
    for col in collections:
        name, address = col.get("name", ""), col.get("address", "")
        if not name or not address:
            continue
        try:
            floors = await _floors_of(session, address, skip)
        except Exception as e:
            log.warning(f"{name}: {e!r}")
            floors = {}
        # маркет Telegram — отдельным запросом
        try:
            tg = await telegram_market.floor_ton(name, skip)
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
        with suppress(ValueError):
            out[k] = float(v)
    return out


async def floor_loop(redis: Redis, get_collections) -> None:
    net.gg_background.set(True)   # фон: уступает лимит GetGems людям (net.gg_slot)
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
