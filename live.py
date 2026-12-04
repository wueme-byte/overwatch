"""Живые статусы лотов, которые сейчас на экране у пользователя.

Фронт раз в несколько секунд присылает адреса показанных карточек, а сервер
отвечает, какие из них пропали и почему:
  burned — подарок сожгли в крафте;
  sold   — продан. Точно — когда GetGems пишет «sold» в истории; для MRKT/Portals
           (их сделки GetGems не видит) — когда подарок жив, но пропал с продажи.
           Иногда это на самом деле снятый лот — пользователь согласился (28.11.2026);
  gone   — снят с продажи (GetGems прямо пишет «cancelSale»).

Откуда знаем:
  * История коллекции GetGems (/v1/collection/history) — события sold / burn /
    cancelSale для лотов на самом GetGems. Один запрос на коллекцию раз в 20 с,
    общий для всех пользователей.
  * Страница t.me/nft/<slug>: у сгоревшего подарка t.me отвечает редиректом на
    telegram.org, у живого — 200 со страницей подарка (таблица Model/Backdrop/…).
    Осторожно: когда t.me притормаживает, он и на сгоревший отдаёт 200 — заглушку
    «Collectible Gift» без таблицы. Её за «жив» не считаем (03.12.2026: сгоревший
    Myth Mask #84387 из-за этого висел, а потом ушёл как «продан»). Это нужно для MRKT/Portals: их подарки
    лежат внутри Telegram, в истории GetGems их сжигание не видно, а лот
    после сжигания ещё долго висит в выдаче GetGems.
  * Первая страница GetGems (firstpage.py) — 100 самых дешёвых лотов раз в 30 с.
    Лот, который мы там видели, а теперь его нет (и граница страницы выросла), —
    пропал с продажи, не дожидаясь полного обновления (5 мин). Дальше — как с любым
    пропавшим: t.me решает, сгорел он или продан (04.12.2026).

Смена цены (live_prices): карточка на экране, а цена у лота уже другая —
по первой странице (свежая, раз в 30 с) или по полной выдаче (раз в 5 мин).
Фронт показывает «подешевел/подорожал» и переставляет карточку (04.12.2026).

Пропавшие лоты сервер запоминает в Redis (zset nft:hidden) и больше не отдаёт
в /listings: сгоревшие — навсегда, проданные/снятые — на 30 минут и только
по той же цене (если подарок снова выставят, новый лот покажется).
"""
import asyncio
import json
import time
from decimal import Decimal, InvalidOperation

import aiohttp

from config.settings import settings
from firstpage import first_page, dropped
import logging
log = logging.getLogger("Live")

GETGEMS_API = "https://api.getgems.io/public-api/v1"

BURNED, SOLD, GONE = "burned", "sold", "gone"

HIDDEN_KEY = "nft:hidden"          # zset: член → до какого времени (unix) скрывать
FOREVER = 4102444800.0             # 2100 год — «навсегда» для сгоревших
HIDE_GONE = 30 * 60                # проданные/снятые прячем на 30 минут
HIST_TTL = 20                      # история коллекции кэшируется на 20 с
ALIVE_TTL = 2 * 60                 # «подарок жив» по t.me помним 2 минуты — сгорание на экране видно не позже (общая память для всех)
TME_PER_CALL = 4                   # не больше 4 запросов к t.me на один опрос
TME_GAP = 0.5                      # между запросами к t.me не меньше 0.5 с
TME_COOLDOWN = 90                  # t.me начал отказывать — пауза 90 с
REPRICE_TTL = 6 * 60               # новую цену с первой страницы помним, пока полная выдача не догонит (5 мин)

_tme_lock = asyncio.Lock()
_tme_last = 0.0
_tme_pause_until = 0.0
_hist_inflight: dict[str, asyncio.Task] = {}


def tme_slug(name: str) -> str:
    """'Hoarse Horse #9321' → 'HoarseHorse-9321' (так же, как глазик на фронте)."""
    return name.replace(" ", "").replace("'", "").replace("#", "-")


def _burned_member(addr: str) -> str:
    return f"b:{addr}"


def _gone_member(addr: str, price_ton: str) -> str:
    return f"g:{addr}:{price_ton}"


def _sold_member(addr: str, price_ton: str) -> str:
    return f"s:{addr}:{price_ton}"


async def hidden_set(redis) -> set[str]:
    """Действующие записи «скрыть лот» (просроченные не берём)."""
    try:
        return set(await redis.zrangebyscore(HIDDEN_KEY, time.time(), "+inf"))
    except Exception as e:
        log.warning(f"hidden set недоступен: {e}")
        return set()


def is_hidden(listing, hidden: set[str]) -> bool:
    price = str(listing.price_ton)
    return (_burned_member(listing.nft_address) in hidden
            or _gone_member(listing.nft_address, price) in hidden
            or _sold_member(listing.nft_address, price) in hidden)


async def _fetch_history(col_addr: str) -> dict[str, str]:
    """Последнее событие по каждому подарку из ~100 свежих событий коллекции."""
    headers = {"Accept": "application/json"}
    if settings.GETGEMS_API_KEY:
        headers["Authorization"] = f"Bearer {settings.GETGEMS_API_KEY}"
    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"{GETGEMS_API}/collection/history/{col_addr}",
            params={"limit": 100}, headers=headers,
            timeout=aiohttp.ClientTimeout(total=10),
        ) as resp:
            if not resp.ok:
                log.warning(f"история {col_addr[:10]}...: HTTP {resp.status}")
                return {}
            data = await resp.json()
    latest: dict[str, str] = {}
    for ev in (data.get("response") or {}).get("items") or []:   # от новых к старым
        addr = ev.get("address")
        kind = (ev.get("typeData") or {}).get("type")
        if addr and kind and addr not in latest:
            latest[addr] = kind
    return latest


async def _history(redis, col_addr: str) -> dict[str, str]:
    key = f"nft:history:{col_addr}"
    try:
        cached = await redis.get(key)
        if cached:
            return json.loads(cached)
    except Exception:
        pass
    task = _hist_inflight.get(col_addr)
    if task is None:
        task = asyncio.ensure_future(_fetch_history(col_addr))
        _hist_inflight[col_addr] = task
        task.add_done_callback(lambda t, a=col_addr: _hist_inflight.pop(a, None))
    try:
        latest = await asyncio.shield(task)
    except Exception as e:
        log.warning(f"история {col_addr[:10]}... не загрузилась: {e}")
        return {}
    try:
        await redis.setex(key, HIST_TTL, json.dumps(latest))
    except Exception:
        pass
    return latest


async def _tme_burned(session: aiohttp.ClientSession, name: str) -> bool | None:
    """True — сгорел, False — жив, None — t.me не ответил толком (проверим позже)."""
    global _tme_last, _tme_pause_until
    async with _tme_lock:
        now = time.monotonic()
        if now < _tme_pause_until:
            return None
        if now - _tme_last < TME_GAP:
            await asyncio.sleep(TME_GAP - (now - _tme_last))
        _tme_last = time.monotonic()
        try:
            async with session.get(
                f"https://t.me/nft/{tme_slug(name)}",
                allow_redirects=False,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=aiohttp.ClientTimeout(total=8),
            ) as resp:
                if resp.status == 200:
                    page = await resp.content.read(200_000)
                    if b"<th>Model</th>" in page:
                        return False               # настоящая страница подарка — жив
                    # заглушка «Collectible Gift»: t.me тормозит, ничего не знаем
                    _tme_pause_until = time.monotonic() + TME_COOLDOWN
                    log.info(f"t.me stub — pause {TME_COOLDOWN}s")
                    return None
                if resp.status in (301, 302) and "telegram.org" in resp.headers.get("Location", ""):
                    return True
                if resp.status == 429 or resp.status >= 500:
                    _tme_pause_until = time.monotonic() + TME_COOLDOWN
                return None
        except Exception:
            return None


async def live_status(redis, listings, items: list[dict], also_present: set[str] | None = None,
                      crafted: set[str] | None = None, check_now: set[str] | None = None) -> dict[str, str]:
    """{адрес: burned|sold|gone} для пропавших из показанных `items`.

    items: [{"address", "name", "price_ton", "model"?}] — то, что сейчас на экране.
    listings: текущая выдача коллекции (orchestrator.fetch_listings).
    crafted: крафтовые модели коллекции — они не сгорают: t.me про них не спрашиваем,
    пропал с продажи — сразу SOLD.
    check_now: адреса, по которым пользователь только что нажал глазик, — спрашиваем t.me
    сразу, вне очереди и без памяти «жив» (сгорел — карточка сгорит у всех).
    """
    check_now = check_now or set()
    if not items:
        return {}
    present = {l.nft_address: l for l in listings}
    col_addr = listings[0].collection_address if listings else ""
    history = await _history(redis, col_addr) if col_addr else {}
    # пропали из первой страницы GetGems — уже не на продаже, хотя полная выдача ещё старая
    page = await first_page(redis, col_addr) if col_addr else None
    fp_gone = dropped(page, listings, {it["address"] for it in items})
    hidden = await hidden_set(redis)

    result: dict[str, str] = {}
    need_tme: list[tuple[int, dict]] = []      # (приоритет, item): пропавшие проверяем первыми
    for it in items:
        addr = it["address"]
        ev = history.get(addr)
        if _burned_member(addr) in hidden or ev == "burn":
            result[addr] = BURNED
        elif _sold_member(addr, it["price_ton"]) in hidden:
            result[addr] = SOLD
        elif _gone_member(addr, it["price_ton"]) in hidden:
            result[addr] = GONE
        elif ev == "sold":
            result[addr] = SOLD
        elif (addr not in present or addr in fp_gone) and addr not in (also_present or ()):
            if it.get("model") in (crafted or ()):
                result[addr] = SOLD            # крафтовые не сгорают — пропал, значит продан/снят
            else:
                need_tme.append((0, it))       # пропал из выдачи: сгорел или продан/снят?
        elif ev == "cancelSale":
            result[addr] = GONE                # снят, а выдача ещё не обновилась
        elif it.get("model") not in (crafted or ()):
            need_tme.append((-1 if addr in check_now else 1, it))   # на месте, но мог сгореть (MRKT/Portals)

    if need_tme:
        # «жив» недавно проверяли — t.me не дёргаем
        need_tme.sort(key=lambda x: x[0])
        keys = [f"nft:tme:alive:{it['address']}" for _, it in need_tme]
        try:
            alive_flags = await redis.mget(keys)
        except Exception:
            alive_flags = [None] * len(keys)
        budget = TME_PER_CALL
        async with aiohttp.ClientSession() as session:
            for (prio, it), alive in zip(need_tme, alive_flags):
                addr = it["address"]
                if alive and prio >= 0:
                    if prio == 0:
                        result[addr] = SOLD    # жив, но пропал из выдачи — считаем проданным
                    continue
                if prio >= 0:
                    if budget <= 0:
                        continue               # не успели — проверим на следующем опросе
                    budget -= 1
                burned = await _tme_burned(session, it["name"])
                if burned is True:
                    result[addr] = BURNED
                elif burned is False:
                    try:
                        await redis.setex(f"nft:tme:alive:{addr}", ALIVE_TTL, "1")
                    except Exception:
                        pass
                    if prio == 0:
                        result[addr] = SOLD

    # замер: как быстро первая страница замечает продажи MRKT/Portals
    for addr in fp_gone:
        if result.get(addr):
            log.info(f"first page: {addr[:10]}... {result[addr]} (в полной выдаче ещё висит)")

    # запоминаем, чтобы /listings их больше не отдавал
    if result:
        mapping = {}
        for it in items:
            st = result.get(it["address"])
            if st == BURNED:
                mapping[_burned_member(it["address"])] = FOREVER
            elif st == SOLD:
                mapping[_sold_member(it["address"], it["price_ton"])] = time.time() + HIDE_GONE
            elif st == GONE:
                mapping[_gone_member(it["address"], it["price_ton"])] = time.time() + HIDE_GONE
        try:
            await redis.zadd(HIDDEN_KEY, mapping)
            await redis.zremrangebyscore(HIDDEN_KEY, 0, time.time())
        except Exception as e:
            log.warning(f"не удалось запомнить пропавшие: {e}")
    return result


async def live_prices(redis, listings, items: list[dict], skip: set[str]) -> dict[str, str]:
    """{адрес: новая цена} для карточек с экрана, у которых цена сменилась.

    skip — адреса, у которых уже есть статус (сгорел/продан/снят): им цена не нужна.
    Первая страница (firstpage) свежее полной выдачи, поэтому её цена важнее.
    """
    if not items or not listings:
        return {}
    present = {l.nft_address: l for l in listings}
    page = await first_page(redis, listings[0].collection_address)   # уже в кэше после live_status
    fresh = (page or {}).get("prices") or {}
    # цену, увиденную на первой странице, помним REPRICE_TTL: лот могут вытеснить со страницы
    # раньше, чем полная выдача обновится, — тогда без памяти «вернулась» бы старая цена
    try:
        remembered = await redis.mget([f"nft:reprice:{it['address']}" for it in items])
    except Exception:
        remembered = [None] * len(items)
    out: dict[str, str] = {}
    for it, mem in zip(items, remembered):
        addr = it["address"]
        if addr in skip:
            continue
        lot = present.get(addr)
        new = fresh.get(addr)
        if new is None and mem:
            price, at = mem.split("|")
            # полная выдача свежее запомненного — верим ей
            new = str(lot.price_ton) if lot is not None and lot.fetched_at > float(at) else price
        if new is None and lot is not None:
            new = str(lot.price_ton)
        if new is None:
            continue
        try:
            changed = Decimal(new) != Decimal(it["price_ton"])
        except (InvalidOperation, TypeError):
            continue
        if changed:
            out[addr] = new
            if addr in fresh:
                try:
                    await redis.setex(f"nft:reprice:{addr}", REPRICE_TTL, f"{new}|{time.time()}")
                except Exception:
                    pass
    return out
