"""Лента событий Portals (15.12.2026, этап 2): что случилось на маркете — за секунды.

Portals отдаёт одну ленту на весь маркет (/market/actions/after): новый лот, смена цены,
снятие, продажа — по всем коллекциям сразу, с задержкой ~3 с. Опрашиваем её раз в
PT_FEED_EVERY секунд (процесс api) — это ~половина бесплатного лимита (1 запрос в секунду);
остальное — загрузкам коллекций и проверкам лотов (fetchers/portals.py).

Что делаем с событием (по коллекциям из нашего списка):
  * listing / price_update — лот в продаже по цене из события (put);
  * purchase / lucky_buy_win — продан (sold): цена сделки — в «последние продажи» (sales.py);
  * delist — снят (gone).
Последнее событие подарка лежит в Redis (FEED_KEY, подарок → JSON) час, и коллекция
попадает в watch:wake — слежка проверяет её сразу (watch_lots._apply_feeds), а живой опрос
экрана Search видит продажу, снятие и новую цену (live.py, pt_events).

Адрес лота Portals у нас постоянный (ADDR_KEY, подарок → адрес): по адресу слежка помнит, о чём
уже писала, и, если бы адрес лота сменился (сначала «pt:…», потом адрес из зеркала GetGems),
человек получил бы второе сообщение о том же лоте. Кто первым дал адрес — лента или загрузка
коллекции (orchestrator → sources.replace_mirror) — тот и остаётся.
"""
import asyncio
import json
import logging
import time
from collections import deque
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from redis.exceptions import RedisError

import events
import sales
from config import tuning
from fetchers import portals
from lotcodec import ParseMemo
from models import Marketplace
from strike.offer import CHANNEL, Offer

log = logging.getLogger("PortalsFeed")

FEED_KEY = "ptev:{}"          # hash: подарок («Hoarse Horse #9710») → JSON {k, ts, price, lot?}
ADDR_KEY = "pt:addr:{}"       # hash: подарок → адрес его лота Portals у нас (не меняется)
CURSOR_KEY = "pt:feed:after"  # курсор ленты — продолжить после перезапуска
STATS_KEY = "pt:feed:stats"   # счётчики событий
EV_TTL = 3600                 # событие старше часа уже есть в копии (обновляется чаще)
ADDR_TTL = 2 * 86400
CURSOR_MAX_AGE = 14 * 60      # Portals помнит курсор 15 мин
MAX_PAGES = 5                 # страниц за один опрос (всплеск); остальное — в следующий раз
COLMAP_TTL = 3600
MARGIN = 600                  # с — события чуть старше копии тоже накладываем (копия собирается с начала
                              # загрузки, а не с момента записи; повтор события ничего не портит)

KIND = {"listing": "put", "price_update": "put", "purchase": "sold", "lucky_buy_win": "sold", "delist": "gone"}


def _ts(raw: str | None) -> float:
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return time.time()


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _dec(v) -> Decimal | None:
    try:
        d = Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return d if d > 0 else None


async def sticky(redis, collection: str, gift: str, addr: str) -> str:
    """Постоянный адрес лота подарка: уже есть — он, нет — `addr` (и запомнить)."""
    k = ADDR_KEY.format(collection)
    if await redis.hsetnx(k, gift, addr):
        await redis.expire(k, ADDR_TTL)
        return addr
    return await redis.hget(k, gift) or addr


async def known_addresses(redis, collection: str) -> dict[str, str]:
    """Постоянные адреса лотов Portals коллекции {подарок: адрес}."""
    return await redis.hgetall(ADDR_KEY.format(collection)) or {}


async def remember_addresses(redis, collection: str, lots, known: dict[str, str]) -> None:
    """Адреса лотов Portals из свежей копии, которых ещё нет в known, — запомнить."""
    new = {lot.name: lot.nft_address for lot in lots
           if lot.marketplace is Marketplace.PORTALS and lot.name not in known}
    k = ADDR_KEY.format(collection)
    if new:
        await redis.hset(k, mapping=new)
    await redis.expire(k, ADDR_TTL)


async def strike_publish(redis, ev: dict, nft: dict, collection: str, lot, ts: float) -> None:
    """Новый лот или новая цена → предложение для Strike (strike/offer.py) в Redis-канал.
    Цена — РОВНО строкой из события: Portals покупает только по точной цене."""
    raw = ev.get("amount")
    if not raw or not nft.get("id"):
        return
    a = lot.attributes or {}
    try:
        await redis.publish(CHANNEL, Offer(
            market="portals", lot_id=str(nft["id"]), price=str(raw), gift=lot.name, collection=collection,
            model=a.get("Model"), backdrop=a.get("Backdrop"), symbol=a.get("Symbol"),
            number=int(nft.get("external_collection_number") or 0) or None, listed_at=ts).dumps())
    except Exception as e:
        log.info(f"strike publish: {e!r}")


async def handle(redis, ev: dict, cols: dict[str, tuple[str, str]]) -> str | None:
    """Одно событие ленты → Redis. cols: id коллекции Portals → (наше имя, адрес коллекции).
    → что записали (put/sold/gone) или None — событие не про нас."""
    kind = KIND.get(ev.get("type") or "")
    nft = ev.get("nft") or {}
    col = cols.get(nft.get("collection_id") or "")
    num = nft.get("external_collection_number")
    if not kind or not col or not num:
        return None
    name, col_addr = col
    gift = f"{nft.get('name') or name} #{num}"
    ts = _ts(ev.get("created_at"))
    price = _dec(ev.get("amount"))
    # ev — что именно было (listing — новый лот, price_update — новая цена: экран Search показывает
    # падение «нового лота» только для listing); got — когда узнали мы (на значке «NEW · 4 с»)
    entry: dict = {"k": kind, "m": Marketplace.PORTALS.value, "ev": ev.get("type"), "ts": ts, "got": time.time(), "price": str(price) if price else None}
    if kind == "put":
        lot = portals.to_listing({**nft, "price": str(price) if price else None, "status": "listed"}, name, col_addr)
        if lot is None:
            return None
        # Strike (21.12.2026): кассиру — сразу, до всей остальной записи: на счету каждая доля секунды
        await strike_publish(redis, ev, nft, name, lot, ts)
        addr = await sticky(redis, name, lot.name, lot.nft_address)
        lot = replace(lot, uid=f"portals:{addr}", nft_address=addr, fetched_at=ts,
                      attributes={**lot.attributes, "listed_at": ts, "pt_feed": ts})
        entry["lot"] = vars(lot)
    elif kind == "sold" and price:
        model = next((a.get("value") for a in nft.get("attributes") or [] if a.get("type") == "model"), None)
        await sales.record(redis, gift, model, price, ts)
    pipe = redis.pipeline()
    pipe.hset(FEED_KEY.format(name), mapping={gift: json.dumps(entry, default=str)})
    pipe.expire(FEED_KEY.format(name), EV_TTL)
    pipe.sadd(events.WAKE_KEY, name)            # слежка проверит коллекцию сейчас же
    pipe.expire(events.WAKE_KEY, 600)
    hour = events.ACT_KEY.format(int(ts // 3600))
    pipe.hincrby(hour, name, 1)                 # живость коллекции — для расписания слежки
    pipe.expire(hour, 3 * 3600)
    pipe.hincrby(STATS_KEY, kind, 1)
    await pipe.execute()
    return kind


def _event(text: str) -> dict | None:
    try:
        return json.loads(text)
    except ValueError:
        return None


_events = ParseMemo(_event)


async def pending(redis, collection: str, since: float = 0) -> dict[str, dict]:
    """Последние события подарков коллекции новее `since` (unix с): {подарок: {k, ts, price, lot?}}.
    since — начало последней полной загрузки (что раньше — уже в копии)."""
    try:
        raw = await redis.hgetall(FEED_KEY.format(collection)) or {}
    except Exception as e:
        log.warning(f"события {collection}: {e!r}")
        return {}
    out, old = {}, []
    edge = time.time() - EV_TTL
    for gift, e in _events.read(collection, raw).items():
        if e is None:
            old.append(gift)
            continue
        ts = float(e.get("ts") or 0)
        if ts < edge:
            old.append(gift)          # срок ключа продлевает каждое событие — старые убираем сами
        elif ts >= since:
            out[gift] = e
    if old:
        try:
            await redis.hdel(FEED_KEY.format(collection), *old)
        except Exception as e:
            log.info(f"чистка событий {collection}: {e!r}")
    return out


async def poll_once(redis, cols: dict[str, tuple[str, str]], seen: deque) -> int:
    """Прочитать новые события (от старых к новым, после курсора). Возвращает, сколько про нас."""
    after = await redis.get(CURSOR_KEY)
    if not after or time.time() - _ts(after) > CURSOR_MAX_AGE:
        after = _iso(time.time() - 10)
    n = 0
    for _ in range(MAX_PAGES):
        try:
            actions, nxt = await portals.feed(after)
        except portals.PortalsError as e:
            if e.code == "MARKET_CURSOR_EXPIRED":
                await redis.delete(CURSOR_KEY)
            raise
        for ev in actions:
            key = f"{(ev.get('nft') or {}).get('id')}|{ev.get('type')}|{ev.get('created_at')}"
            if key in seen:
                continue
            # «видели» — только после записи: сбой Redis прервёт опрос, и событие прочтём снова;
            # событие, которое не разобрать, пропускаем — иначе лента встала бы на нём навсегда
            try:
                n += bool(await handle(redis, ev, cols))
            except RedisError:
                raise
            except Exception as e:
                log.warning(f"событие Portals {key}: {type(e).__name__}: {e!r}")
            seen.append(key)
        after = nxt
        await redis.set(CURSOR_KEY, after, ex=CURSOR_MAX_AGE)
        if len(actions) < 100:
            break
    return n


async def collections(get_collections) -> dict[str, tuple[str, str]]:
    """id коллекции у Portals → (наше имя, адрес коллекции) для всего нашего списка."""
    out = {}
    for c in await get_collections():
        if c.get("name") and c.get("address"):
            cid = await portals.collection_id(c["name"])
            if cid:
                out[cid] = (c["name"], c["address"])
    return out


async def feed_loop(redis, get_collections) -> None:
    portals.quiet.set(True)                    # не «человек ждёт» — см. fetchers/portals.pt_slot
    await asyncio.sleep(20)                    # дать API подняться
    seen: deque = deque(maxlen=5000)
    cols: dict = {}
    cols_at = 0.0
    while True:
        t0 = time.monotonic()
        try:
            if not cols or time.monotonic() - cols_at > COLMAP_TTL:
                cols, cols_at = await collections(get_collections), time.monotonic()
            if cols:
                await poll_once(redis, cols, seen)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning(f"лента Portals: {type(e).__name__}: {e!r}")
        await asyncio.sleep(max(0.2, tuning.PT_FEED_EVERY - (time.monotonic() - t0)))
