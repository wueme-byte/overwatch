"""Откуда слежка берёт лоты (13.12.2026: вынесено из watcher.py, п.2 списка улучшений).

Копия коллекции (orchestrator, обновляется по расписанию refresh.py) + события ленты, которых
ещё нет в копии (events.pending) + события ленты Portals (ptfeed.pending, 15.12.2026) + свежая
первая страница GetGems поверх; сломанные подарки (badgifts) и скрытые (live.hidden_set)
убираются. Плюс маркет Telegram по фильтру слежки.
"""
import asyncio
import logging
import time
from collections import OrderedDict
from dataclasses import replace
from decimal import Decimal

import aiohttp

import apilink
import badgifts
import events
import mirror
import net
import ptfeed
import refresh
import sales
import sources
from common import orchestrator, redis
from config.settings import settings
from fetchers import portals
from fetchers.getgems import GetGemsClient
from jobs import start_once
from live import hidden_set, is_hidden
from models import Marketplace, NFTListing
from orchestrator import deserialize_listing
from watch_match import LotIndex, matching
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env

log = logging.getLogger("Watch")

FAST_EVERY = tuning.FAST_EVERY   # с — коллекция, за которой следит быстрый инструмент (шаг 12)   # с; здесь — защита первой страницы от двойного запроса подряд
_fp_last: dict[str, float] = {}      # коллекция → когда брали её первую страницу
_fp_at: dict[str, float] = {}        # коллекция → когда первая страница ответила (unix с)
_fp_lots: dict[str, list] = {}       # коллекция → лоты с первой страницы (до следующего раза)
DETAILS_PER_MIN = tuning.DETAILS_PER_MIN   # новых лотов из ленты дозапрашиваем (/nft: модель, фон, картинка) в минуту
DETAILS_MAX = 3000                   # их помним (адрес → лот без цены; цену даёт событие)
PAGE_FIRST = "up:pagefirst"          # hash «маркет|адрес|цена» → когда: страница опередила поток
_details_at: list[float] = []
_details: OrderedDict[str, NFTListing | None] = OrderedDict()


async def _first_page(name: str, col_addr: str) -> list[NFTListing]:
    """Первая страница GetGems. Расписание задаёт check_once (`intervals`); здесь — только
    защита от двойного запроса подряд (например, слежку создали во время проверки)."""
    now = time.monotonic()
    if now - _fp_last.get(name, 0) < FAST_EVERY - 1:
        return _fp_lots.get(name, [])
    _fp_last[name] = now
    gg = GetGemsClient(net.session(), settings.GETGEMS_API_KEY)
    try:
        items = await gg.first_page(col_addr)
    except net.GGBusy:
        return _fp_lots.get(name, [])        # лимит занят — проверяем по копии и лентам, не ждём
    except Exception as e:
        log.warning(f"первая страница {name}: {type(e).__name__}: {e!r}")
        return _fp_lots.get(name, [])
    lots = gg.parse(items, name, col_addr)
    _fp_lots[name], _fp_at[name] = lots, time.time()
    return lots


_sizes: dict[str, int] = {}             # коллекция → лотов GetGems в копии (цена перекачки, refresh.cost)
_refreshing: dict[str, asyncio.Task] = {}   # идущие обновления копий по расписанию
GG_SIDE = {"GetGems", "MRKT", "Portals"}    # эти лоты приходят из выдачи GetGems — их число и есть цена


async def _lots(name: str, fresh_page: bool = True) -> list[NFTListing]:
    """Все известные лоты коллекции: копия как есть (обновляет её расписание — _refresh_due) +
    свежая первая страница поверх. fresh_page=False — проверка, которую разбудила лента (шаг 5):
    новые события уже в копии через _apply_events, первую страницу берём прошлую, без запроса."""
    full = await orchestrator.read_copy(name)
    _sizes[name] = sum(1 for lot in full if lot.marketplace.value in GG_SIDE)
    col_addr = full[0].collection_address if full else ""
    by_addr = {lot.nft_address: lot for lot in full}
    pt_on = portals.enabled()
    fresh = False                        # поток свежий — первая страница только для страховки
    told: dict[str, float] = {}          # что уже сказал поток updates: адрес → когда
    if col_addr and settings.UPDATES_LIVE:
        try:
            told, fresh = await _apply_stream(name, col_addr, by_addr, pt_on)
        except Exception as e:                       # поток — только ускорение
            log.warning(f"поток {name}: {type(e).__name__}: {e!r}")
    if col_addr and settings.EVENTS_LIVE:
        try:
            await _apply_events(name, col_addr, by_addr, told)
        except Exception as e:                       # лента — только ускорение: без неё как раньше
            log.warning(f"лента {name}: {type(e).__name__}: {e!r}")
    if pt_on:
        try:
            await _apply_portals(name, by_addr)
        except Exception as e:                       # лента Portals — только ускорение
            log.warning(f"лента Portals {name}: {type(e).__name__}: {e!r}")
    if col_addr and fresh:
        await _backup_page(name, col_addr, by_addr, told, fresh_page, pt_on)
    elif col_addr:
        for lot in (await _first_page(name, col_addr) if fresh_page else _fp_lots.get(name, [])):
            if pt_on and lot.marketplace is Marketplace.PORTALS:
                continue                              # Portals свой (копия + лента) свежее зеркала GetGems
            by_addr[lot.nft_address] = lot            # цена с первой страницы свежее
    hidden = await hidden_set(redis)
    return [lot for lot in badgifts.clean(list(by_addr.values())) if not (hidden and is_hidden(lot, hidden))]


async def _backup_page(name: str, col_addr: str, by_addr: dict[str, NFTListing], told: dict[str, float],
                       fresh_page: bool, pt_on: bool) -> None:
    """Страховка по скорости (24.12.2026): поток иногда опаздывает на минуты, поэтому раз в FP_BACKUP
    смотрим и первую страницу. Берём с неё только то, чего поток ещё не сказал; страница бывает из кэша
    GetGems, и о недавно изменившемся подарке верим потоку. PAGE_FIRST копит лоты, которые страница
    показала раньше потока: пусто — страховка не нужна (увеличить FP_BACKUP)."""
    if fresh_page and time.monotonic() - _fp_last.get(name, -1e9) >= tuning.FP_BACKUP - 1:
        await _first_page(name, col_addr)
    at = _fp_at.get(name, 0)
    if time.time() - at > mirror.GRACE:
        return
    for lot in _fp_lots.get(name, []):
        cur = by_addr.get(lot.nft_address)
        if (pt_on and lot.marketplace is Marketplace.PORTALS) or told.get(lot.nft_address, 0) > at - mirror.GRACE:
            continue
        if cur is not None and (cur.marketplace, cur.currency, cur.price_ton) == (
                lot.marketplace, lot.currency, lot.price_ton):
            continue
        by_addr[lot.nft_address] = lot
        if not any(x.name == lot.name and x is not lot for x in by_addr.values()):    # не вторая карточка того же подарка
            key = f"{lot.marketplace.value}|{lot.nft_address}|{lot.price_nano}"
            await redis.hset(PAGE_FIRST, mapping={key: f"{at:.0f}"})
            await redis.expire(PAGE_FIRST, 7 * 86400)


async def _apply_stream(name: str, col_addr: str, by_addr: dict[str, NFTListing],
                        pt_on: bool) -> tuple[dict[str, float], bool]:
    """Поток updates поверх копии (mirror.py): все лоты GetGems и MRKT, на любой цене. Лоты Portals —
    только если своей ленты Portals нет. → (адрес → когда узнали, поток сейчас свежий)."""
    new, fresh = await mirror.changes(redis, name, col_addr)
    by_name = {lot.name: addr for addr, lot in by_addr.items() if "#" in (lot.name or "")}
    ours = {Marketplace.GETGEMS, Marketplace.MRKT} | (set() if pt_on else {Marketplace.PORTALS})
    rank = sources.priority_of
    for addr, (_, lot) in new.items():
        cur = by_addr.get(addr)
        if lot is None or lot.marketplace not in ours:       # не продаётся или ушёл на Portals
            if cur is not None and cur.marketplace in ours:
                del by_addr[addr]
                by_name.pop(cur.name, None)
            continue
        if cur is not None and (cur.marketplace, cur.currency, cur.price_nano) == (
                lot.marketplace, lot.currency, lot.price_nano):
            continue
        other = by_addr.get(by_name.get(lot.name, addr))
        if other is not None and (other.marketplace not in ours or other.nft_address != addr):
            # тот же подарок есть и на другом маркете: одна карточка, как в копии (_one_card_per_gift)
            a, b = rank(lot.marketplace), rank(other.marketplace)
            if b < a or (a == b and other.currency == lot.currency and other.price_ton <= lot.price_ton):
                if cur is not None and cur is not other and cur.marketplace in ours:
                    del by_addr[addr]
                continue
            del by_addr[other.nft_address]
        by_addr[addr] = lot
        by_name[lot.name] = addr
    return {addr: at for addr, (at, _) in new.items()}, fresh


def _details_slot(now: float) -> bool:
    while _details_at and now - _details_at[0] > 60:
        _details_at.pop(0)
    if len(_details_at) >= DETAILS_PER_MIN:
        return False
    _details_at.append(now)
    return True


async def _lot_details(addr: str, name: str, col_addr: str) -> NFTListing | None:
    """Лот, которого нет в копии: модель, фон, картинку берём одним запросом /nft/<адрес>.
    None — не разобрать / лимит запросов на эту минуту (тогда спросим в следующий проход)."""
    if addr in _details:
        return _details[addr]
    if not _details_slot(time.monotonic()):
        return None
    await net.gg_slot()
    async with net.session().get(f"{net.GETGEMS_API}/nft/{addr}", headers=net.gg_headers(),
                                 timeout=aiohttp.ClientTimeout(total=10)) as resp:
        if resp.status == 429:
            net.gg_429()
        resp.raise_for_status()
        item = (await resp.json()).get("response") or {}
    if not item.get("address"):
        return None
    # нужны только модель, фон, картинка: продажа в ответе /nft может ещё не появиться (или быть
    # лотом MRKT) — цену и маркет всё равно ставит событие (_apply_events)
    item = {**item, "sale": {"fullPrice": "1", "currency": "TON"}}
    lots = GetGemsClient(net.session(), settings.GETGEMS_API_KEY).parse([item], name, col_addr)
    lot = lots[0] if lots else None
    _details[addr] = lot
    while len(_details) > DETAILS_MAX:
        _details.popitem(last=False)
    return lot


async def _apply_events(name: str, col_addr: str, by_addr: dict[str, NFTListing],
                        told: dict[str, float] | None = None) -> None:
    """Лента событий поверх копии (шаг 3): то, что случилось после начала её последней загрузки.
    Снятие / продажа / сжигание — лот убираем; выставление и новая цена — лот GetGems по цене
    из ленты. Ошибётся лента (0.3 %) — лот GetGems перед сообщением всё равно проверяется (_verify),
    а следующая полная загрузка всё выправит.
    told — что об этих подарках сказал поток updates: намного позже события — верим потоку."""
    puts, gones = await events.pending(redis, name)
    if told:
        puts, gones = ({a: v for a, v in d.items() if told.get(a, 0) < v[1] / 1000 + mirror.SETTLE}
                       for d in (puts, gones))
    for addr, (kind, ts) in gones.items():
        lot = by_addr.get(addr)
        if lot and kind == "sold" and lot.currency == "TON":
            await sales.record(redis, lot.name, lot.model, lot.price_ton, ts / 1000)   # шаг 11
        # снятие с GetGems не трогает лот того же подарка на MRKT/Portals; продажа и сжигание — трогают
        if lot and (kind != "cancelSale" or lot.marketplace is Marketplace.GETGEMS):
            del by_addr[addr]
    if not puts:
        return
    by_name = {lot.name: addr for addr, lot in by_addr.items() if "#" in (lot.name or "")}
    for addr, (price, ts) in puts.items():
        base = by_addr.get(addr)
        if base is None:
            try:
                base = await _lot_details(addr, name, col_addr)
            except Exception as e:
                log.info(f"лот из ленты {addr[:10]}…: {type(e).__name__}")
                continue
            if base is None:
                continue
        if base.marketplace is Marketplace.GETGEMS and base.price_ton == price:
            continue
        other = by_name.get(base.name)
        if other and other != addr and other in by_addr:
            if by_addr[other].currency == "TON" and by_addr[other].price_ton <= price:
                continue                              # тот же подарок уже есть дешевле на другом маркете
            del by_addr[other]                        # одна карточка на подарок, как в копии
        by_name[base.name] = addr
        by_addr[addr] = replace(base, uid=f"getgems:{addr}", price_ton=price, price_nano=int(price * 10**9),
                                price_usd=None, currency="TON", marketplace=Marketplace.GETGEMS,
                                listing_url=f"https://getgems.io/nft/{addr}", fetched_at=ts / 1000,
                                attributes={**base.attributes, "listed_at": ts / 1000})   # для «нашли через N с» (шаг 9)


async def _apply_portals(name: str, by_addr: dict[str, NFTListing]) -> None:
    """Лента Portals поверх копии: продан / снят — лот Portals убираем; новый лот или новая цена —
    лот Portals по цене из ленты (одна карточка на подарок: дешевле на другом маркете — не трогаем).
    Адрес у лота прежний (ptfeed.sticky) — слежка не напишет о нём второй раз."""
    ver = await redis.get(orchestrator.ver_key(name))
    evs = await ptfeed.pending(redis, name, float(ver) - ptfeed.MARGIN if ver else 0)
    if not evs:
        return
    by_name = {lot.name: addr for addr, lot in by_addr.items() if "#" in (lot.name or "")}
    for gift, e in sorted(evs.items(), key=lambda kv: float(kv[1].get("ts") or 0)):
        addr = by_name.get(gift)
        cur = by_addr.get(addr) if addr else None
        if e.get("k") != "put":
            if cur is not None and cur.marketplace is Marketplace.PORTALS:
                del by_addr[addr]
                by_name.pop(gift, None)
            continue
        if not e.get("lot"):
            continue
        lot = deserialize_listing(e["lot"])
        if cur is not None and cur.marketplace is not Marketplace.PORTALS:
            if cur.currency == "TON" and cur.price_ton <= lot.price_ton:
                continue                              # тот же подарок дешевле на другом маркете
            del by_addr[addr]
        elif cur is not None:
            if cur.price_ton == lot.price_ton:
                continue                              # уже в копии по этой цене
            del by_addr[addr]
            lot = replace(lot, uid=cur.uid, nft_address=cur.nft_address, image_url=cur.image_url or lot.image_url)
        by_addr[lot.nft_address] = lot
        by_name[gift] = lot.nft_address


async def _refresh(name: str, every: float) -> None:
    """Обновить копию, если она старше `every` (фон — уступает людям в лимите GetGems)."""
    token = net.gg_background.set(True)
    try:
        if apilink.remote:
            await apilink.load_collection(name, max_age=int(every))
        else:
            await orchestrator.ensure_fresh(name, every)
    finally:
        net.gg_background.reset(token)


async def _refresh_due(by_col: dict[str, list[dict]]) -> None:
    """Расписание обновлений копий (refresh.py): у каждой коллекции свой интервал по формуле."""
    known = {n: g for n, g in by_col.items() if n in _sizes}
    every = refresh.intervals({n: refresh.cost(_sizes[n]) for n in known},
                              {n: refresh.weight([w.get("tool", "sniper") for w in g]) for n, g in known.items()})
    for name, limit in every.items():
        age = await orchestrator.copy_age(name)
        if age is not None and age > limit:
            start_once(_refreshing, name, lambda name=name, limit=limit: _refresh(name, limit),
                       log=log, what=f"обновление копии {name}")


async def _telegram(w: dict, col_addr: str) -> list[NFTListing]:
    """Маркет Telegram по моделям и фону слежки (в общей выдаче — только дешёвые)."""
    if "Telegram" not in w["markets"] or not (w["models"] or w["backdrops"]):
        return []
    if apilink.remote:                  # мы отдельный процесс: аккаунт Telegram подключён в API
        try:
            return await apilink.telegram_filtered(w["collection"], col_addr, w["models"], w["backdrops"])
        except Exception as e:
            log.warning(f"Telegram через API ({w['collection']}): {type(e).__name__}: {e!r}")
            return []
    from fetchers.telegram import telegram_market
    from routes.listings import telegram_filtered
    if not telegram_market.enabled:
        return []
    return await telegram_filtered(w["collection"], col_addr, w["models"], w["backdrops"])


async def cheapest_now(name: str, models: list[str], backdrops: list[str], markets: list[str]) -> Decimal | None:
    """Самый дешёвый подходящий лот прямо сейчас — порог режима «дешевле, чем сейчас»."""
    w = {"collection": name, "models": models, "backdrops": backdrops, "markets": markets,
         "mode": "any", "price": None, "tool": "sniper"}
    lots = await _lots(name)
    col_addr = lots[0].collection_address if lots else ""
    idx = await asyncio.to_thread(LotIndex, lots)
    _, cheapest = matching(w, idx, await _telegram(w, col_addr))
    return cheapest
