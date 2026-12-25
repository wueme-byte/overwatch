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

Лоты Portals (15.12.2026): продан, снят и новая цена — точно, из ленты событий Portals
(ptfeed.py, pt_events: подарок → последнее событие), а не по догадке «пропал — значит продан».

Пропавшие лоты сервер запоминает в Redis (zset nft:hidden) и больше не отдаёт
в /listings: сгоревшие — навсегда, проданные/снятые — на 30 минут и только
по той же цене (если подарок снова выставят, новый лот покажется).
"""
import asyncio
import json
import time
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from contextlib import suppress

import aiohttp

import justnow
import markets
import net
from net import GETGEMS_API
from firstpage import first_page, dropped
from giftnames import tme_slug
from jobs import start_once
import logging
import parsehealth
from logsetup import rarely
from models import Marketplace

log = logging.getLogger("Live")


BURNED, SOLD, GONE = "burned", "sold", "gone"

HIDDEN_KEY = "nft:hidden"          # zset: член → до какого времени (unix) скрывать
FOREVER = 4102444800.0             # 2100 год — «навсегда» для сгоревших
HIDE_GONE = 30 * 60                # проданные/снятые прячем на 30 минут
HIST_TTL = 20                      # история коллекции кэшируется на 20 с
ALIVE_TTL = 2 * 60                 # «подарок жив» по t.me помним 2 минуты — сгорание на экране видно не позже (общая память для всех)
TME_PER_CALL = 4                   # не больше 4 запросов к t.me на один опрос
TME_GAP = 0.5                      # между запросами к t.me не меньше 0.5 с
TME_COOLDOWN = 90                  # t.me начал отказывать — пауза 90 с
SHOWN_KEY = "nft:shown:"           # + адрес: имя и цена лота, когда сервер его показал
SHOWN_TTL = 6 * 60 * 60            # карточка на экране дольше 6 часов — пропажу уже не проверим
REPRICE_TTL = 6 * 60              # новую цену с первой страницы помним, пока полная выдача не догонит (5 мин)

_tme_lock = asyncio.Lock()
_tme_last = 0.0
_tme_pause_until = 0.0
_hist_inflight: dict[str, asyncio.Task] = {}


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


def visible(lots: list, hidden: set[str]) -> list:
    """Лоты без скрытых. Записей десятки, лотов тысячи: сначала сверяем адрес, а целиком (is_hidden) —
    только тех, чей адрес есть в записях."""
    if not hidden:
        return lots
    # «b:адрес» или «g:адрес:цена»: адрес сам бывает с двоеточием (pt:…), цена — нет
    addrs = {part for m in hidden for part in (m[2:], m[2:].rpartition(":")[0])}
    return [lot for lot in lots if lot.nft_address not in addrs or not is_hidden(lot, hidden)]


def is_hidden(listing, hidden: set[str]) -> bool:
    price = str(listing.price_ton)
    return (_burned_member(listing.nft_address) in hidden
            or _gone_member(listing.nft_address, price) in hidden
            or _sold_member(listing.nft_address, price) in hidden)


# Адрес → лот по выдаче коллекции. Раньше каждый опрос (раз в 6 с на пользователя) строил
# этот словарь заново три раза и ещё раз проходил выдачу в firstpage.dropped: у Myth Masks
# (~14 тыс. лотов) это ~17 мс CPU на проде, и всё это время сервер не отвечал никому
# (perf-аудит live-режима, 10.12.2026). orchestrator отдаёт тот же объект списка, пока данные
# те же, поэтому индекс строится один раз на версию; держим несколько последних коллекций.
_INDEX_MAX = 8
_indexes: dict[int, tuple[list, dict]] = {}


def lot_index(listings) -> dict:
    """{адрес: лот} для выдачи `listings`; O(1) при повторных опросах той же версии."""
    hit = _indexes.get(id(listings))
    if hit is not None and hit[0] is listings:
        return hit[1]
    idx = {lot.nft_address: lot for lot in listings}
    _indexes[id(listings)] = (listings, idx)       # список держим — его id не займёт другой
    while len(_indexes) > _INDEX_MAX:
        _indexes.pop(next(iter(_indexes)))
    return idx


def _lot_info(listing) -> dict:
    """То, что живому опросу нужно знать о лоте, — из данных сервера."""
    return {"address": listing.nft_address, "name": listing.name,
            "price_ton": str(listing.price_ton), "model": listing.model, "backdrop": listing.attributes.get("Backdrop")}


async def remember_shown(redis, lots: list) -> None:
    """Запомнить лоты, которые сервер отдал на экран (/listings).
    Пропадёт лот из выдачи — его имя и цену живой опрос возьмёт отсюда, а не у клиента."""
    if not lots:
        return
    try:
        pipe = redis.pipeline()
        for lot in lots:
            pipe.setex(f"{SHOWN_KEY}{lot.nft_address}", SHOWN_TTL, json.dumps(_lot_info(lot)))
        await pipe.execute()
    except Exception as e:
        log.warning(f"shown: {type(e).__name__}: {e!r}")


async def trusted_items(redis, listings, addresses: list[str]) -> list[dict]:
    """Карточки с экрана — по данным сервера, а не клиента.

    Имя подарка решает, какую страницу t.me спросить, а ответ «сгорел» прячет лот
    у всех навсегда. Поэтому имя и цену берём из текущей выдачи, а для пропавших —
    из запомненного при показе (remember_shown). Адрес, которого сервер не знает,
    пропускаем: про него ничего не проверяем и ничего не прячем.
    """
    present = lot_index(listings)
    unknown = [a for a in dict.fromkeys(addresses) if a not in present]
    shown: dict[str, dict] = {}
    if unknown:
        try:
            raw = await redis.mget([f"{SHOWN_KEY}{a}" for a in unknown])
        except Exception:
            raw = [None] * len(unknown)
        for addr, val in zip(unknown, raw, strict=True):
            with suppress(ValueError, TypeError):
                info = json.loads(val)
                if info.get("address") == addr:
                    shown[addr] = info
    items = []
    for addr in dict.fromkeys(addresses):
        if addr in present:
            items.append(_lot_info(present[addr]))
        elif addr in shown:
            items.append(shown[addr])
    return items


async def _fetch_history(col_addr: str) -> dict[str, str]:
    """Последнее событие по каждому подарку из ~100 свежих событий коллекции."""
    await net.gg_slot()
    async with net.session().get(
        f"{GETGEMS_API}/collection/history/{col_addr}",
        params={"limit": 100}, headers=net.gg_headers(),
        timeout=aiohttp.ClientTimeout(total=10),
    ) as resp:
        if not resp.ok:
            if resp.status == 429:
                net.gg_429()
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
    with suppress(Exception):
        cached = await redis.get(key)
        if cached:
            return json.loads(cached)
    task = start_once(_hist_inflight, col_addr, lambda: _fetch_history(col_addr))
    try:
        latest = await asyncio.shield(task)
    except Exception as e:
        log.warning(f"история {col_addr[:10]}... не загрузилась: {e}")
        return {}
    with suppress(Exception):
        await redis.setex(key, HIST_TTL, json.dumps(latest))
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
                        await parsehealth.note("tme_page", True)
                        return False               # настоящая страница подарка — жив
                    # заглушка «Collectible Gift»: t.me тормозит (или поменял разметку — п.13)
                    await parsehealth.note("tme_page", False)
                    _tme_pause_until = time.monotonic() + TME_COOLDOWN
                    log.info(f"t.me stub — pause {TME_COOLDOWN}s")
                    return None
                if resp.status in (301, 302) and "telegram.org" in resp.headers.get("Location", ""):
                    await parsehealth.note("tme_page", True)
                    return True
                if resp.status == 429 or resp.status >= 500:
                    _tme_pause_until = time.monotonic() + TME_COOLDOWN
                return None
        except Exception as e:
            rarely(log, "страница подарка t.me", e)
            return None


# Кого спрашивать у t.me и в каком порядке (меньше — раньше):
EYE = -1       # нажали глазик — сразу, вне лимита и без памяти «жив»
MISSING = 0    # пропал из выдачи — сгорел или продан?
ROUTINE = 1    # на месте, но мог сгореть (MRKT/Portals: в истории GetGems не видно)


@dataclass
class _Snapshot:
    """Что известно о коллекции на этот опрос."""
    present: dict          # адрес → лот из полной выдачи
    history: dict          # адрес → последнее событие GetGems (sold/burn/cancelSale)
    hidden: set            # действующие записи «скрыть лот»
    gone_now: set          # пропали из первой страницы GetGems (firstpage)
    also_present: set      # лоты маркета Telegram, показанные вне общей выдачи
    crafted: set           # крафтовые модели — они не сгорают
    check_now: set         # адреса, где нажали глазик
    just: dict = field(default_factory=dict)   # адрес → что случилось только что (justnow.py)
    pt: dict | None = None  # лента Portals: подарок → последнее событие (ptfeed.pending)


def _feed_event(it: dict, present: dict, pt: dict | None) -> dict | None:
    """Последнее событие ленты маркета для карточки — если карточка и правда лот этого маркета."""
    if not pt:
        return None
    lot = present.get(it["address"])
    e = pt.get(lot.name if lot is not None else it.get("name") or "")
    return e if e and markets.is_from(markets.event_market(e), it["address"], lot) else None


def _just(addr: str, present: dict, just: dict) -> justnow.Event | None:
    """Последнее событие карточки, если копия коллекции его ещё не знает и маркет тот же."""
    e, lot = just.get(addr), present.get(addr)
    if e is None or (lot is not None and (lot.fetched_at > e.at or (e.lot and e.lot.marketplace is not lot.marketplace))):
        return None
    if e.kind == justnow.LEFT and lot is not None and markets.has_feed(lot.marketplace):
        return None                            # карточка маркета со своей лентой — поток ей не указ
    return e


def _classify(it: dict, snap: _Snapshot) -> tuple[str | None, int | None]:
    """(статус, None) — уже известно; (None, приоритет) — спросить t.me; (None, None) — всё в порядке."""
    addr, price = it["address"], it["price_ton"]
    ev = snap.history.get(addr)
    crafted = it.get("model") in snap.crafted
    if _burned_member(addr) in snap.hidden or ev == "burn":
        return BURNED, None
    if _sold_member(addr, price) in snap.hidden:
        return SOLD, None
    if _gone_member(addr, price) in snap.hidden:
        return GONE, None
    if ev == "sold":
        return SOLD, None
    pe = _feed_event(it, snap.present, snap.pt)
    if pe is not None:
        if pe.get("k") == "sold":
            return SOLD, None                  # купили на Portals — точно, из ленты
        if pe.get("k") == "gone":
            return GONE, None                  # сняли с Portals
        if addr not in snap.check_now:
            return None, None                  # в продаже по ленте: сгореть, лёжа на Portals, нельзя
    now = _just(addr, snap.present, snap.just)
    if now is not None and now.kind in (justnow.SOLD, justnow.GONE):
        return now.kind, None                  # маркет сказал точно (tgfeed.py)
    left = now is not None and now.kind == justnow.LEFT
    if left and addr in snap.present and snap.present[addr].marketplace is Marketplace.GETGEMS:
        # продан или снят — скажет история GetGems; ей нужно до HIST_TTL с, раньше не гадаем
        if ev == "cancelSale":
            return GONE, None
        left = time.time() - now.at > HIST_TTL + 5
    listed = now is not None and now.lot is not None      # в продаже, хотя в копии его может ещё не быть
    missing = left or ((addr not in snap.present or addr in snap.gone_now) and addr not in snap.also_present and not listed)
    if missing and addr.startswith("tg:"):
        # в копии только самые дешёвые лоты Telegram: нет в ней — ещё не продан. Продан ли, скажет tgfeed.py
        return (None, None) if crafted else (None, ROUTINE)
    if missing:
        # крафтовые не сгорают — пропал, значит продан/снят; остальных проверим в t.me
        return (SOLD, None) if crafted else (None, MISSING)
    if ev == "cancelSale":
        return GONE, None                  # снят, а выдача ещё не обновилась
    if crafted:
        return None, None
    return None, (EYE if addr in snap.check_now else ROUTINE)


async def _ask_tme(redis, queue: list[tuple[int, dict]]) -> dict[str, str]:
    """Спросить t.me про карточки из очереди [(приоритет, item)] → {адрес: статус}.
    Недавно живых не спрашиваем (общая память ALIVE_TTL), кроме глазика.
    Не больше TME_PER_CALL запросов за опрос, глазик — вне лимита."""
    queue = sorted(queue, key=lambda x: x[0])
    try:
        alive_flags = await redis.mget([f"nft:tme:alive:{it['address']}" for _, it in queue])
    except Exception:
        alive_flags = [None] * len(queue)
    result: dict[str, str] = {}
    budget = TME_PER_CALL
    session = net.session()
    for (prio, it), alive in zip(queue, alive_flags, strict=True):
        addr = it["address"]
        if alive and prio != EYE:
            if prio == MISSING:
                result[addr] = SOLD        # жив, но пропал из выдачи — считаем проданным
            continue
        if prio != EYE:
            if budget <= 0:
                continue                   # не успели — проверим на следующем опросе
            budget -= 1
        burned = await _tme_burned(session, it["name"])
        if burned is True:
            result[addr] = BURNED
        elif burned is False:
            with suppress(Exception):
                await redis.setex(f"nft:tme:alive:{addr}", ALIVE_TTL, "1")
            if prio == MISSING:
                result[addr] = SOLD
    return result


async def _remember_hidden(redis, items: list[dict], result: dict[str, str]) -> None:
    """Пропавшие — в nft:hidden, чтобы /listings их больше не отдавал."""
    until = time.time() + HIDE_GONE
    mapping = {}
    for it in items:
        addr, price = it["address"], it["price_ton"]
        st = result.get(addr)
        if st == BURNED:
            mapping[_burned_member(addr)] = FOREVER
        elif st == SOLD:
            mapping[_sold_member(addr, price)] = until
        elif st == GONE:
            mapping[_gone_member(addr, price)] = until
    try:
        await redis.zadd(HIDDEN_KEY, mapping)
        await redis.zremrangebyscore(HIDDEN_KEY, 0, time.time())
    except Exception as e:
        log.warning(f"не удалось запомнить пропавшие: {e}")


async def live_status(redis, listings, items: list[dict], also_present: set[str] | None = None,
                      crafted: set[str] | None = None, check_now: set[str] | None = None,
                      pt_events: dict | None = None, just: dict | None = None) -> dict[str, str]:
    """{адрес: burned|sold|gone} для пропавших из показанных `items`.

    items: [{"address", "name", "price_ton", "model"?}] — карточки с экрана по данным
    сервера (trusted_items), не клиента: от имени зависит, какую страницу t.me спросить.
    listings: текущая выдача коллекции (orchestrator.fetch_listings).
    crafted: крафтовые модели коллекции — они не сгорают: t.me про них не спрашиваем,
    пропал с продажи — сразу SOLD.
    check_now: адреса, по которым пользователь только что нажал глазик, — спрашиваем t.me
    сразу, вне очереди и без памяти «жив» (сгорел — карточка сгорит у всех).
    pt_events: лента Portals коллекции {подарок: событие} (ptfeed.pending) — продажи и снятия Portals.
    """
    if not items:
        return {}
    col_addr = listings[0].collection_address if listings else ""
    present = lot_index(listings)
    history = await _history(redis, col_addr) if col_addr else {}
    # пропали из первой страницы GetGems — уже не на продаже, хотя полная выдача ещё старая
    page = await first_page(redis, col_addr) if col_addr else None
    snap = _Snapshot(
        present=present,
        history=history,
        hidden=await hidden_set(redis),
        gone_now=dropped(page, present, {it["address"] for it in items}),
        also_present=also_present or set(),
        crafted=crafted or set(),
        check_now=check_now or set(),
        pt=pt_events,
        just=just or {},
    )

    result: dict[str, str] = {}
    queue: list[tuple[int, dict]] = []
    for it in items:
        status, prio = _classify(it, snap)
        if status:
            result[it["address"]] = status
        elif prio is not None:
            queue.append((prio, it))
    if queue:
        result.update(await _ask_tme(redis, queue))

    # замер: как быстро первая страница замечает продажи MRKT/Portals
    for addr in snap.gone_now:
        if result.get(addr):
            log.info(f"first page: {addr[:10]}... {result[addr]} (в полной выдаче ещё висит)")

    if result:
        await _remember_hidden(redis, items, result)
    return result


def _current_price(page_price: str | None, remembered: str | None, lot) -> str | None:
    """Самая свежая известная цена лота (аудит, шаг 13: вынесено из live_prices).

    page_price — с первой страницы GetGems (свежее всего); remembered — «цена|когда»,
    увиденная там раньше (nft:reprice); lot — лот полной выдачи или None.
    Полная выдача, обновлённая позже запомненного, важнее памяти."""
    if page_price is not None:
        return page_price
    full = str(lot.price_ton) if lot is not None else None
    if remembered:
        price, at = remembered.split("|")
        return full if lot is not None and lot.fetched_at > float(at) else price
    return full


def _differs(new: str | None, shown: str) -> bool:
    """Цена сменилась? Непонятные строки — «нет»: лучше не тронуть карточку, чем ошибиться."""
    if new is None:
        return False
    try:
        return Decimal(new) != Decimal(shown)
    except (InvalidOperation, TypeError):
        return False


async def live_prices(redis, listings, items: list[dict], skip: set[str],
                      pt_events: dict | None = None, just: dict | None = None) -> dict[str, str]:
    """{адрес: новая цена} для карточек с экрана, у которых цена сменилась.

    skip — адреса, у которых уже есть статус (сгорел/продан/снят): им цена не нужна.
    Первая страница (firstpage) свежее полной выдачи, поэтому её цена важнее; у лотов Portals
    главнее всего лента Portals (pt_events) — она свежее и страницы, и выдачи; у остальных — justnow.py.
    """
    if not items or not listings:
        return {}
    present = lot_index(listings)
    page = await first_page(redis, listings[0].collection_address)   # уже в кэше после live_status
    fresh = (page or {}).get("prices") or {}
    # цену, увиденную на первой странице, помним REPRICE_TTL: лот могут вытеснить со страницы
    # раньше, чем полная выдача обновится, — тогда без памяти «вернулась» бы старая цена
    try:
        remembered = await redis.mget([f"nft:reprice:{it['address']}" for it in items])
    except Exception:
        remembered = [None] * len(items)
    out: dict[str, str] = {}
    for it, mem in zip(items, remembered, strict=True):
        addr = it["address"]
        if addr in skip:
            continue
        new = _current_price(fresh.get(addr), mem, present.get(addr))
        pe = _feed_event(it, present, pt_events)
        if pe is not None and pe.get("k") == "put" and pe.get("price"):
            new = pe["price"]
        elif (e := _just(addr, present, just or {})) is not None and e.lot is not None and e.lot.currency == "TON":
            new = str(e.lot.price_ton)
        if _differs(new, it["price_ton"]):
            out[addr] = new
            if addr in fresh:
                with suppress(Exception):
                    await redis.setex(f"nft:reprice:{addr}", REPRICE_TTL, f"{new}|{time.time()}")
    return out


NEW_BACK = 30          # с — новые лоты не старше этого (первый опрос экрана и после паузы)
NEW_MAX = 5            # новых лотов за один ответ — не больше (падают на экране по очереди)


def new_lots(listings, pt_events: dict | None, since: float, shown: set[str], pick, just: dict | None = None) -> list[tuple]:
    """Новые лоты для экрана Search (15.12.2026, этап 3; с 25.12 — со всех маркетов): узнали о них после since
    (не раньше NEW_BACK с назад), подходят под фильтры экрана (pick: список лотов → подходящие),
    их подарка ещё нет на экране и нигде он не дешевле. → [(лот, через сколько с заметили или None — неизвестно)]
    по возрастанию цены. Только новое выставление, не смена цены.
    Считаем от «когда узнали», а не «когда выставили»: лента опаздывает на 3–5 с, экран спрашивает раз в 3 с —
    почти все новые лоты оказывались «старыми» и терялись (25.12.2026)."""
    edge = max(since, time.time() - NEW_BACK)
    cands = _new_portals(pt_events or {}, edge) + [
        (e.lot, None, e.sure) for e in (just or {}).values()
        if e.kind == justnow.NEW and e.at > edge and e.lot.currency == "TON"]
    cands = [c for c in cands if c[0].name not in shown]
    ok = {id(x) for x in pick([c[0] for c in cands])} if cands else set()
    cands = [c for c in cands if id(c[0]) in ok]
    if not cands:
        return []
    new = {lot.name: (lot, sure) for lot, _, sure in cands}
    skip = set()
    for x in listings:
        if x.name not in new:
            continue
        lot, sure = new[x.name]
        if x.marketplace is lot.marketplace:
            old = not sure                     # давно продаётся, просто поток вспомнил о нём впервые
        else:
            old = x.currency == "TON" and x.price_ton <= lot.price_ton      # есть дешевле на другом маркете
        if old:
            skip.add(x.name)
    out = [(lot, lag) for lot, lag, _ in cands if lot.name not in skip]
    return sorted(out, key=lambda c: c[0].price_ton)[:NEW_MAX]


def _new_portals(pt_events: dict, edge: float) -> list[tuple]:
    """Выставленные на Portals (ptfeed.py): [(лот, через сколько с заметили, точно новый)]."""
    from orchestrator import deserialize_listing
    out = []
    for e in pt_events.values():
        got = float(e.get("got") or 0)
        if e.get("k") != "put" or e.get("ev") != "listing" or got <= edge or not e.get("lot"):
            continue
        with suppress(TypeError, ValueError, KeyError):
            out.append((deserialize_listing(e["lot"]), max(0.0, got - float(e["ts"])), True))
    return out
