"""Лента событий GetGems по всем коллекциям подарков — ТЕНЕВОЙ РЕЖИМ (шаг 3, 13.12.2026).

Зачем. Сейчас о новых лотах сервер узнаёт, только перекачав коллекцию целиком (Myth Masks —
~140 запросов). А у GetGems есть одна лента на все коллекции подарков,
/v1/nfts/history/gifts: выставление (putUpForSale, с ценой; смена цены — тоже оно, с
isPriceChange), снятие (cancelSale), продажа (sold), сжигание (burn). Опрос раз в
EVENTS_EVERY секунд — ~20 запросов за 5 минут на всё приложение. Лоты MRKT и Portals в эту
ленту НЕ попадают, только лоты самого GetGems (Doc «Overwatch — скорость и лимиты»).

Теневой режим: лента ничего не меняет и никому не пишет. Она только запоминает, что
увидела, а при каждой полной загрузке коллекции (orchestrator → on_store) мы сверяем:
  * полнота — сколько изменений лотов GetGems в новой копии (новый лот, другая цена,
    пропавший лот) лента показала раньше, и насколько раньше (lead);
  * точность — сколько выставлений из ленты действительно оказались в копии по той же цене.
Если полнота и точность высокие — шаг 4: лента правит копии и будит слежки сразу.
Итоги: hash ev:stats; report() — строкой (раз в REPORT_EVERY в лог, и `python events.py`).

Включается EVENTS_SHADOW=1 в .env (settings.EVENTS_SHADOW); работает в процессе api.

Шаг 3 (13.12.2026), по итогам тени: точность 99.7 %, полнота ~60 % изменений и ~78 % пропаж,
лента раньше полной загрузки в среднем на ~37 мин. Заменить загрузки лента не может, но как
быстрый сигнал годится: при EVENTS_LIVE=1 слежка накладывает несверенные события (pending)
поверх копии — новый лот / новая цена / снятие видны ей через секунды, а не после перекачки.
Остальное, как и раньше, приносят полные загрузки по расписанию (refresh.py).

Redis:
  ev:last          — мс последнего обработанного события (продолжить после перезапуска)
  ev:put:<имя>     — hash адрес → «цена|мс»: выставления из ленты, ещё не сверенные
  ev:gone:<имя>    — hash адрес → «тип|мс»: снятия, продажи, сжигания, ещё не сверенные
  ev:gg:<имя>      — hash адрес → цена: лоты GetGems из прошлой полной копии (база сверки)
  ev:stats         — счётчики
"""
import asyncio
import logging
import time
from collections import deque
from decimal import Decimal, InvalidOperation

import aiohttp
from redis.exceptions import RedisError

import net
import sales_gg
from models import Marketplace, NFTListing
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env

log = logging.getLogger("Events")

EVENTS_EVERY = tuning.EVENTS_EVERY   # с — опрос ленты
PAGE = 100                    # событий за запрос (больше GetGems не отдаёт)
MAX_PAGES = 10                # страниц за один опрос (всплеск); остальное — в следующий раз
TYPES = ("putUpForSale", "cancelSale", "sold", "burn")   # transfer и mint лотов не меняют
START_BACK = 60               # с — откуда начать, если ev:last ещё нет
SEEN_MAX = 5000               # хэшей событий помним (minTime включительно — повторы на границе)
MEMO_TTL = 6 * 3600           # = orchestrator.STALE_TTL: несверенное дольше — уже неважно
REPORT_EVERY = 600            # с — итоги в лог
PRICE_TOL = Decimal("0.005")  # цены «совпали», если разница меньше 0.5 %

LAST_KEY = "ev:last"
ACT_KEY = "ev:act:{}"     # hash коллекция → событий за час (номер часа) — живость коллекции для слежки (шаг 8)
WAKE_KEY = "watch:wake"   # set коллекций, где лента только что что-то увидела — слежка проверит их сразу (шаг 5, 14.12)
PUT_KEY = "ev:put:{}"
GONE_KEY = "ev:gone:{}"
GG_KEY = "ev:gg:{}"
STATS_KEY = "ev:stats"


def _same_price(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= PRICE_TOL * max(a, b)


def _dec(v) -> Decimal | None:
    try:
        return Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        return None


async def _page(params: list) -> tuple[list[dict], str | None]:
    await net.gg_slot()
    async with net.session().get(f"{net.GETGEMS_API}/nfts/history/gifts", params=params,
                                 headers=net.gg_headers(),
                                 timeout=aiohttp.ClientTimeout(total=15)) as resp:
        if resp.status == 429:
            net.gg_429()
        if not resp.ok:
            raise RuntimeError(f"HTTP {resp.status}")
        data = (await resp.json()).get("response") or {}
    return data.get("items") or [], data.get("cursor")


async def remember(redis, ev: dict, names: dict[str, str]) -> bool:
    """Запомнить одно событие для сверки. False — коллекции нет в нашем списке."""
    name = names.get(ev.get("collectionAddress") or "")
    td = ev.get("typeData") or {}
    kind, addr, ts = td.get("type"), ev.get("address"), int(ev.get("timestamp") or 0)
    if not name or not addr:
        return False
    if kind == "sold":
        await sales_gg.on_sold(ev, name)      # история продаж нужна по всем коллекциям, не только с базой сверки
    if not await redis.exists(GG_KEY.format(name)):
        # базы сверки нет (коллекцию целиком не загружали 6 часов) — сверять не с чем,
        # а копить события 125 коллекций впустую не будем
        await redis.hincrby(STATS_KEY, "ev_no_baseline", 1)
        return True
    put, gone = PUT_KEY.format(name), GONE_KEY.format(name)
    pipe = redis.pipeline()
    if kind == "putUpForSale":
        price = _dec(td.get("price"))
        if td.get("currency") == "TON" and price is not None:   # USDT-лоты флор не трогают
            pipe.hset(put, mapping={addr: f"{price}|{ts}"})
            pipe.hdel(gone, addr)
    else:
        pipe.hset(gone, mapping={addr: f"{kind}|{ts}"})
        pipe.hdel(put, addr)
    pipe.expire(put, MEMO_TTL)
    pipe.expire(gone, MEMO_TTL)
    pipe.hincrby(STATS_KEY, f"ev_{kind}", 1)
    pipe.sadd(WAKE_KEY, name)        # разбудить слежку этой коллекции, не дожидаясь её очереди
    hour = ACT_KEY.format(int(ts / 1000 // 3600) if ts else int(time.time() // 3600))
    pipe.hincrby(hour, name, 1)
    pipe.expire(hour, 3 * 3600)
    pipe.expire(WAKE_KEY, 600)
    await pipe.execute()
    return True


async def poll_once(redis, names: dict[str, str], seen: deque) -> int:
    """Прочитать новые события (от старых к новым, начиная с ev:last). Возвращает их число."""
    last = int(await redis.get(LAST_KEY) or 0) or int((time.time() - START_BACK) * 1000)
    base = [("limit", PAGE), ("reverse", "true"), ("minTime", last)] + [("types", t) for t in TYPES]
    after, n, unknown = None, 0, 0
    for _ in range(MAX_PAGES):
        items, cursor = await _page(base + ([("after", after)] if after else []))
        for ev in items:
            h = ev.get("hash") or f"{ev.get('address')}:{ev.get('lt')}"
            if h in seen:
                continue
            try:                        # «видели» — только после записи (как в ptfeed.poll_once)
                known = await remember(redis, ev, names)
            except RedisError:
                raise
            except Exception as e:
                log.warning(f"событие {h}: {type(e).__name__}: {e!r}")
                known = True
            seen.append(h)
            n, unknown = n + known, unknown + (not known)
            last = max(last, int(ev.get("timestamp") or 0))
        if not cursor or len(items) < PAGE:
            break
        after = cursor
    await redis.set(LAST_KEY, last)
    if unknown:
        await redis.hincrby(STATS_KEY, "ev_unknown_collection", unknown)
    return n


async def on_store(redis, name: str, lots: list[NFTListing], started: float,
                   judge: bool = True) -> None:
    """Полная загрузка `name` закончилась (её начали в `started`, unix с): сверить с лентой.
    lots — сырой ответ GetGems (до склейки «одна карточка на подарок», 13.12.2026: со склейкой
    лот GetGems исчезал, когда тот же подарок дешевле на другом маркете, — ложные «пропажи»).
    judge=False — лоты из зеркала (mirror.py), а не из загрузки: только убрать старые события, не судить."""
    now_map = {lot.nft_address: lot.price_ton for lot in lots
               if lot.marketplace == Marketplace.GETGEMS and lot.price_ton is not None}
    gg, put, gone = GG_KEY.format(name), PUT_KEY.format(name), GONE_KEY.format(name)
    pipe = redis.pipeline()
    pipe.hgetall(gg)
    pipe.hgetall(put)
    pipe.hgetall(gone)
    prev_raw, puts_raw, gones_raw = await pipe.execute()
    started_ms, now = started * 1000, time.time()

    puts = {}                                  # адрес → (цена, мс) — только то, что было до начала загрузки
    for addr, v in puts_raw.items():
        price, _, ts = v.partition("|")
        if _dec(price) is not None and int(ts) <= started_ms:
            puts[addr] = (_dec(price), int(ts))
    gones = {addr: int(v.partition("|")[2]) for addr, v in gones_raw.items()
             if int(v.partition("|")[2]) <= started_ms}

    st = {"loads": 1} if judge else {}
    if prev_raw and judge:                     # есть база — сверяем; первая загрузка только её пишет
        prev = {a: _dec(p) for a, p in prev_raw.items()}
        lead = 0.0
        for addr, price in now_map.items():
            old = prev.get(addr)
            if old is not None and _same_price(old, price):
                continue
            st["changes"] = st.get("changes", 0) + 1
            told = puts.get(addr)
            if told and _same_price(told[0], price):
                st["changes_seen"] = st.get("changes_seen", 0) + 1
                lead += now - told[1] / 1000
        for addr in prev.keys() - now_map.keys():
            st["removals"] = st.get("removals", 0) + 1
            if addr in gones:
                st["removals_seen"] = st.get("removals_seen", 0) + 1
        if lead:
            st["lead_sum"] = int(lead)
        for addr, (price, _) in puts.items():   # точность: выставление из ленты есть в копии?
            st["puts_checked"] = st.get("puts_checked", 0) + 1
            if addr in now_map and _same_price(now_map[addr], price):
                st["puts_confirmed"] = st.get("puts_confirmed", 0) + 1

    pipe = redis.pipeline()
    for k, v in st.items():
        pipe.hincrby(STATS_KEY, k, v)
    if puts:
        pipe.hdel(put, *puts)
    if gones:
        pipe.hdel(gone, *gones)
    pipe.delete(gg)
    if now_map:
        pipe.hset(gg, mapping={a: str(p) for a, p in now_map.items()})
        pipe.expire(gg, MEMO_TTL)
    await pipe.execute()


async def activity(redis) -> dict[str, int]:
    """Событий ленты по коллекциям за этот и прошлый час (для расписания слежки, шаг 8)."""
    h = int(time.time() // 3600)
    pipe = redis.pipeline()
    pipe.hgetall(ACT_KEY.format(h))
    pipe.hgetall(ACT_KEY.format(h - 1))
    out: dict[str, int] = {}
    for part in await pipe.execute():
        for name, n in (part or {}).items():
            out[name] = out.get(name, 0) + int(n)
    return out


async def pending(redis, name: str) -> tuple[dict[str, tuple[Decimal, int]], dict[str, tuple[str, int]]]:
    """События коллекции, которых ещё нет в копии (новее начала её последней полной загрузки —
    старые on_store убирает): (выставления адрес → (цена TON, мс), снятия адрес → (тип, мс)).
    Для слежки (watcher._apply_events, шаг 3)."""
    pipe = redis.pipeline()
    pipe.hgetall(PUT_KEY.format(name))
    pipe.hgetall(GONE_KEY.format(name))
    puts_raw, gones_raw = await pipe.execute()
    puts = {}
    for addr, v in puts_raw.items():
        price, _, ts = v.partition("|")
        if _dec(price) is not None and ts.isdigit():
            puts[addr] = (_dec(price), int(ts))
    gones = {}
    for addr, v in gones_raw.items():
        kind, _, ts = v.partition("|")
        if ts.isdigit():
            gones[addr] = (kind, int(ts))
    return puts, gones


def _pct(a: int, b: int) -> str:
    return f"{100 * a / b:.1f}%" if b else "—"


async def report(redis) -> str:
    s = {k: int(v) for k, v in (await redis.hgetall(STATS_KEY)).items()}
    g = s.get
    seen = g("changes_seen", 0)
    lead = f"{g('lead_sum', 0) / seen / 60:.1f} мин" if seen else "—"
    events = sum(v for k, v in s.items() if k.startswith("ev_") and k != "ev_unknown_collection")
    return (f"событий {events} (без базы сверки {g('ev_no_baseline', 0)}, чужих коллекций "
            f"{g('ev_unknown_collection', 0)}), сверок {g('loads', 0)} | "
            f"полнота: изменения {_pct(seen, g('changes', 0))} из {g('changes', 0)}, "
            f"пропажи {_pct(g('removals_seen', 0), g('removals', 0))} из {g('removals', 0)} | "
            f"точность {_pct(g('puts_confirmed', 0), g('puts_checked', 0))} из {g('puts_checked', 0)} | "
            f"лента раньше полной загрузки в среднем на {lead}")


async def events_loop(redis, get_collections) -> None:
    net.gg_watch.set(True)     # класс «слежка»: людям всегда остаётся запас (net.gg_slot)
    await asyncio.sleep(30)    # дать API подняться
    seen: deque = deque(maxlen=SEEN_MAX)
    last_report = time.monotonic()
    while True:
        try:
            names = {c["address"]: c["name"] for c in await get_collections() if c.get("address")}
            if names:
                await poll_once(redis, names, seen)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning(f"опрос ленты: {type(e).__name__}: {e!r}")
        if time.monotonic() - last_report >= REPORT_EVERY:
            last_report = time.monotonic()
            try:
                log.info(await report(redis))
            except Exception as e:
                log.warning(f"итоги: {e!r}")
        await asyncio.sleep(EVENTS_EVERY)


if __name__ == "__main__":       # итоги вручную: docker exec overwatch-api-1 python events.py
    from store import redis as _redis
    print(asyncio.run(report(_redis)))
