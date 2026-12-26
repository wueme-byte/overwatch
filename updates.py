"""Поток изменений GetGems /v1/nfts/updates — ТЕНЕВОЙ РЕЖИМ и лоты для Autobuy (24.12.2026).

Зачем. Мы узнаём о лотах MRKT и Portals, перекачивая коллекции целиком (~135 запросов из 400 за 5 минут),
а в /nfts/history/gifts есть только лоты самого GetGems. Поток updates отдаёт каждый изменившийся NFT с
объявлением (sale), моделью и фоном, по всем маркетам, и стоит ~30 запросов за 5 минут.
13.12.2026 его сочли бесполезным: без курсора (after) он отдаёт один последний элемент.

Теневой режим ничего не меняет и никому не пишет. Проверяем ровно то, на что хотим перейти:
    прошлая полная загрузка + изменения из потока = следующая полная загрузка?
Расхождения по маркетам и видам (new — новый лот, price — другая цена или маркет, gone — пропал):
  seen   — поток показал то же, что и полная загрузка;
  late   — показал уже после неё; missed — не показал и за LATE_S (примеры — up:missed);
  wrong  — показал другое; false — в загрузке ничего не изменилось, а поток говорит, что изменилось.
Лоты, которые менялись прямо во время загрузки, не судим: она длится минуты, и ответы GetGems из кэша.
Задержка — по Portals: у их ленты (ptfeed.py) точное время того же события.

Лоты для Autobuy: пока кассир держит STREAM_KEY, лоты MRKT сразу уходят в канал
strike:offers (publish), а поток опрашивается чаще. Работает и без теневого режима.

Зеркало (UPDATES_LIVE=1, mirror.py): те же изменения заменяют полные загрузки.

Теневой режим включается UPDATES_SHADOW=1; всё работает в процессе api. Итоги — в лог раз в REPORT_EVERY и
`docker exec overwatch-api-1 python updates.py`.

Redis: up:cursor; up:caught — мс, до которых поток точно прочитан; up:on:<имя> — коллекцию пишем;
up:base:<имя> — hash адрес → состояние из полной загрузки; up:chg:<имя> — адрес → «состояние@мс» из потока;
up:miss:<имя> — расхождения, которых поток пока не показал; up:stats — счётчики.
"""
import asyncio
import json
import logging
import time
from collections import Counter
from decimal import Decimal

import aiohttp

import markets
import justnow
import mirror
import net
import ptfeed
import sales_gg
from config import tuning
from config.settings import settings
from fetchers import getgems as api
from events import WAKE_KEY
from models import Marketplace, NFTListing
from strike.offer import CHANNEL, NANO, STREAM_KEY, Offer
from strike.prices import seal

log = logging.getLogger("Updates")

PAGE = 100
MAX_PAGES = 30              # страниц за один опрос (догоняем после перезапуска); остальное — в следующий раз
PATIENCE = 5                # с — ждём место в лимите не дольше: курсор ничего не теряет
GRACE_MS = 120_000          # лот менялся позже «начало загрузки − столько» — не судим (кэш GetGems)
LATE_S = 600                # с — столько ждём, что поток ещё покажет расхождение
TTL = 24 * 3600
NAMES_TTL = 3600
IDLE = 5                    # с — без теневого режима: как часто смотрим, не ждёт ли лоты Autobuy
REPORT_EVERY = 600
GONE = "-"                  # состояние «не продаётся»
LAGS = (10, 30, 60, 300)    # с — границы для задержки

CURSOR, CAUGHT, STATS, MISSED = "up:cursor", "up:caught", "up:stats", "up:missed"
ON, BASE, CHG, MISS = "up:on:{}", "up:base:{}", "up:chg:{}", "up:miss:{}"


def state_of(item: dict) -> str:
    """Подарок из потока → «маркет|валюта|цена» или GONE. Правила — как у GetGemsClient._parse_items."""
    s = item.get("sale") or {}
    price = int(s.get("fullPrice") or 0)
    if not price:                                # не продаётся или аукцион
        return GONE
    market = Marketplace.GETGEMS
    if s.get("type") == "ExternalSale":
        market = api.marketplace_of(s.get("link") or "") or market
    return f"{market.value}|{s.get('currency', 'TON')}|{price}"


def state_of_lot(lot: NFTListing) -> str:
    return f"{lot.marketplace.value}|{lot.currency}|{lot.price_nano}"


def _split(v: str) -> tuple[str, int]:
    state, _, ms = v.rpartition("@")
    return state, int(ms)


# ── поток ──
async def record(redis, item: dict, names: dict[str, str], now: float) -> bool:
    """Запомнить изменение. False — не подарок из нашего списка или коллекцию сейчас не сверяем."""
    name, addr = names.get(item.get("collectionAddress") or ""), item.get("address")
    if not name or not addr or not await redis.exists(ON.format(name)):
        return False
    state = state_of(item)
    waiting = await redis.hget(MISS.format(name), addr)
    pipe = redis.pipeline()
    pipe.hset(CHG.format(name), mapping={addr: f"{state}@{int(now * 1000)}"})
    pipe.expire(CHG.format(name), TTL)
    pipe.hincrby(STATS, "items", 1)
    if waiting:
        want = json.loads(waiting)
        if want["state"] == state:
            pipe.hincrby(STATS, f"{want['key']}:late", 1)
            pipe.hdel(MISS.format(name), addr)
    await pipe.execute()
    if state != GONE and markets.has_feed(state.split("|")[0]):
        await _lag(redis, name, item, now)
    return True


async def publish(redis, item: dict, names: dict[str, str]) -> None:
    """Лот MRKT → Autobuy. Лоты самого GetGems кассир читает из истории продаж (getgems_feed)."""
    name = names.get(item.get("collectionAddress") or "")
    if not name or not item.get("address") or not api.is_mrkt_sale(item.get("sale")):
        return
    a = {x.get("traitType"): x.get("value") for x in item.get("attributes") or []}
    await redis.publish(CHANNEL, seal(Offer(
        "mrkt", item["address"], format(Decimal(item["sale"]["fullPrice"]) / NANO, "f"), item.get("name") or name,
        name, a.get("Model"), a.get("Backdrop"), a.get("Symbol")).dumps()))


async def to_mirror(redis, item: dict, names: dict[str, str], now: float) -> None:
    """Изменение → зеркало (mirror.py); новый лот или цена на GetGems и MRKT будит слежку коллекции.
    У Portals своя лента (ptfeed.py), она быстрее."""
    name, state = names.get(item.get("collectionAddress") or ""), state_of(item)
    if not name or not item.get("address"):
        return
    told, before = await mirror.last(redis, name, item["address"])
    if not await mirror.record(redis, name, item, now):
        return
    to_screen(name, item, told, before, now)
    if state != GONE and not markets.has_feed(state.split("|")[0]):
        await redis.sadd(WAKE_KEY, name)
        await redis.expire(WAKE_KEY, 600)


def to_screen(name: str, item: dict, told: bool, before: NFTListing | None, now: float) -> None:
    """Изменение → экран Search (justnow.py). told, before — что поток говорил об этом подарке раньше."""
    addr = item["address"]
    lot = next(iter(api.GetGemsClient(net.session(), settings.GETGEMS_API_KEY).parse(
        [item], name, item.get("collectionAddress") or "")), None)
    if lot is None:
        # лот маркета со своей лентой: он расскажет сам и точнее
        if before is None or before.marketplace not in markets.fed():
            justnow.note(name, addr, justnow.Event(justnow.LEFT, now))
    elif lot.marketplace not in markets.fed():
        same = before is not None and before.marketplace is lot.marketplace
        justnow.note(name, addr, justnow.Event(justnow.PRICE if same else justnow.NEW, now, lot, sure=told))


async def _lag(redis, name: str, item: dict, now: float) -> None:
    """Насколько поток позже ленты самого Portals (то же событие: тот же подарок и та же цена)."""
    raw = await redis.hget(ptfeed.FEED_KEY.format(name), item.get("name") or "")
    ev = json.loads(raw) if raw else {}
    if ev.get("k") != "put" or not ev.get("price"):
        return
    price = int(item["sale"]["fullPrice"]) / NANO
    lag = now - float(ev["ts"])
    if abs(float(ev["price"]) - price) > 0.005 * price or not 0 <= lag < 3600:
        return
    await redis.hincrby(STATS, "lag:" + next((f"<{x}" for x in LAGS if lag < x), "more"), 1)


async def drop_mirrors(redis) -> None:
    mirror.reset()
    for mask in (mirror.LOTS, mirror.NEW):
        async for k in redis.scan_iter(mask.format("*")):
            await redis.delete(k)


async def forget(redis) -> None:
    """Поток прервался (курсор не принят или его нет) — всё, что накопили, не годится ни для сверки, ни для зеркала."""
    await drop_mirrors(redis)
    for mask in (ON, BASE, CHG, MISS):
        async for k in redis.scan_iter(mask.format("*")):
            await redis.delete(k)
    await redis.delete(CURSOR)


async def poll_once(redis, names: dict[str, str], strike: bool = False) -> int:
    """Прочитать новое с курсора. Возвращает число прочитанных NFT (всех, не только подарков)."""
    cursor, n = await redis.get(CURSOR), 0
    if not cursor:
        await forget(redis)
        _, cursor = await api.updates(limit=1)
        await redis.set(CURSOR, cursor)
        return 0
    for _ in range(MAX_PAGES):
        asked = time.time()
        try:
            items, after = await api.updates(limit=PAGE, after=cursor)
        except api.ApiError as e:
            if e.status == 400:
                await forget(redis)
            raise
        for item in items:
            if (item.get("collectionAddress") or "") in names:
                await sales_gg.on_item(item)     # модель и фон — для истории продаж
            if strike:
                try:
                    await publish(redis, item, names)
                except Exception as e:
                    log.warning("лот для Autobuy %s: %r", item.get("address"), e)
            if settings.UPDATES_LIVE:
                await to_mirror(redis, item, names, time.time())
            await record(redis, item, names, time.time())
        cursor, n = after or cursor, n + len(items)
        await redis.set(CURSOR, cursor)          # после записи: сбой Redis — прочтём страницу снова
        await redis.hincrby(STATS, "requests", 1)
        if len(items) < PAGE:
            await redis.set(CAUGHT, int(asked * 1000))
            break
    return n


# ── сверка с полной загрузкой ──
async def on_store(redis, name: str, lots: list[NFTListing], started: float) -> None:
    """Полная загрузка `name` закончилась (начали в `started`). lots — сырой ответ GetGems, все маркеты.
    Первая загрузка только включает запись, вторая даёт снимок, с третьей — сверка."""
    now, on = time.time(), ON.format(name)
    first = not await redis.exists(on)
    await redis.set(on, "1", ex=TTL)
    if first:
        return
    if int(await redis.get(CAUGHT) or 0) < started * 1000:
        await redis.hincrby(STATS, "skipped", 1)     # поток отстал — судить рано, снимок оставляем прежний
        return
    keys = BASE.format(name), CHG.format(name), MISS.format(name)
    pipe = redis.pipeline()
    for k in keys:
        pipe.hgetall(k)
    base, chg_raw, miss = await pipe.execute()
    chg = {a: _split(v) for a, v in chg_raw.items()}
    real = {lot.nft_address: state_of_lot(lot) for lot in lots}
    edge = started * 1000 - GRACE_MS
    late = {a: w for a, v in miss.items() if now - (w := json.loads(v))["at"] > LATE_S}
    stats, pend = _judge(base, real, chg, edge, now)
    stats["loads"] = 1
    for w in late.values():
        stats[f"{w['key']}:missed"] += 1
    stale = [a for a, (_, ms) in chg.items() if ms < edge]
    await _write_verdict(redis, name, keys, stats=stats, late=late, pend=pend, stale=stale, real=real)


def _judge(base: dict, real: dict, chg: dict, edge: float, now: float) -> tuple[Counter, dict[str, str]]:
    """Сравнить: что было (base), что на самом деле (real) и что сказал поток (chg). Возвращает счётчики
    и то, о чём поток промолчал, — ждём его ещё LATE_S. Изменения моложе edge судить рано."""
    st, pend = Counter(), {}
    if not base:
        return st, pend
    for addr in base.keys() | real.keys() | chg.keys():
        told = chg.get(addr)
        if told and told[1] >= edge:
            continue
        was, is_ = base.get(addr, GONE), real.get(addr, GONE)
        said = told[0] if told else was
        if was == is_ == said:
            continue
        market = next(x for x in (is_, was, said) if x != GONE).split("|")[0]
        if was == is_:
            st[f"{market}:false"] += 1
            continue
        key = f"{market}:{_kind(was, is_)}"
        if said == is_:
            st[f"{key}:seen"] += 1
        elif told and said != was:
            st[f"{key}:wrong"] += 1
        else:
            pend[addr] = json.dumps({"state": is_, "key": key, "at": now})
    return st, pend


def _kind(was: str, is_: str) -> str:
    if was == GONE:
        return "new"
    return "gone" if is_ == GONE else "price"


async def _write_verdict(redis, name: str, keys: tuple[str, str, str], *, stats: Counter, late: dict, pend: dict,
                         stale: list[str], real: dict) -> None:
    base_k, chg_k, miss_k = keys
    pipe = redis.pipeline()
    for k, v in stats.items():
        pipe.hincrby(STATS, k, v)
    if late:
        pipe.hdel(miss_k, *late)
        pipe.lpush(MISSED, *(json.dumps({"collection": name, "nft": a, **w}) for a, w in late.items()))
        pipe.ltrim(MISSED, 0, 49)
    if pend:
        pipe.hset(miss_k, mapping=pend)
        pipe.expire(miss_k, TTL)
    if stale:
        pipe.hdel(chg_k, *stale)
    pipe.delete(base_k)
    if real:
        pipe.hset(base_k, mapping=real)
        pipe.expire(base_k, TTL)
    await pipe.execute()


async def report(redis) -> str:
    s = {k: int(v) for k, v in (await redis.hgetall(STATS)).items()}
    out = [f"запросов {s.get('requests', 0)}, изменений {s.get('items', 0)}, сверок {s.get('loads', 0)} "
           f"(пропущено {s.get('skipped', 0)})"]
    for m in sorted({k.split(":")[0] for k in s if k.count(":") >= 1 and not k.startswith("lag:")}):
        for kind in ("new", "price", "gone"):
            r = {x: s.get(f"{m}:{kind}:{x}", 0) for x in ("seen", "late", "missed", "wrong")}
            if total := sum(r.values()):
                ok = 100 * (r["seen"] + r["late"]) / total
                out.append(f"{m} {kind}: {ok:.1f}% из {total} (позже {r['late']}, потеряно {r['missed']}, "
                           f"неверно {r['wrong']})")
        if f := s.get(f"{m}:false"):
            out.append(f"{m} ложных {f}")
    lags = [f"<{x}" for x in LAGS] + ["more"]
    if any(f"lag:{x}" in s for x in lags):
        out.append("задержка Portals, с: " + ", ".join(f"{x}: {s.get(f'lag:{x}', 0)}" for x in lags))
    return " | ".join(out)


async def collection_names() -> dict[str, str]:
    """Адрес коллекции → наше имя; двойники — под именем основной, как в полной загрузке."""
    mains, twins = api.split_twins(await api.fetch_gift_collections(settings.GETGEMS_API_KEY))
    out = {}
    for c in mains:
        for a in (c["address"], *twins.get(c["address"], ())):
            out[a] = c.get("name") or ""
    return out


async def updates_loop(redis) -> None:
    net.gg_watch.set(True)                       # в учёте — вместе со слежкой
    net.gg_stream.set(True)                      # а место в лимите у потока своё (net.gg_slot)
    net.gg_patience.set(PATIENCE)
    await asyncio.sleep(25)                      # дать API подняться
    names: dict[str, str] = {}
    names_at, reported = 0.0, time.monotonic()
    if not settings.UPDATES_LIVE:                # зеркало выключали — без записи оно устарело, включат — соберём новое
        try:
            await drop_mirrors(redis)
        except Exception as e:
            log.warning("старое зеркало не убрано: %r", e)
    while True:
        strike = False
        try:
            strike = bool(await redis.exists(STREAM_KEY))
            net.gg_strike.set(strike)
            if not strike and not settings.UPDATES_SHADOW and not settings.UPDATES_LIVE:
                await redis.delete(CURSOR)       # поток никому не нужен; понадобится — начнём со свежего
                await asyncio.sleep(IDLE)
                continue
            if not names or time.monotonic() - names_at > NAMES_TTL:
                names, names_at = await collection_names() or names, time.monotonic()
                mirror.names = set(names.values())
            if names:
                await poll_once(redis, names, strike)
        except asyncio.CancelledError:
            raise
        except (net.GGBusy, aiohttp.ClientError, TimeoutError, api.ApiError) as e:
            log.info("%s: %s", type(e).__name__, e)
        except Exception as e:
            log.warning("%s: %r", type(e).__name__, e)
        if settings.UPDATES_SHADOW and time.monotonic() - reported >= REPORT_EVERY:
            reported = time.monotonic()
            try:
                log.info(await report(redis))
            except Exception as e:
                log.warning("итоги: %r", e)
        await asyncio.sleep(tuning.GG_STRIKE_EVERY if strike else tuning.UPDATES_EVERY)


if __name__ == "__main__":
    from store import redis as _redis
    print(asyncio.run(report(_redis)).replace(" | ", "\n"))
