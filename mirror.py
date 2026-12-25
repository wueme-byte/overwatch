"""Зеркало GetGems: коллекция не перекачивается целиком, а правится потоком updates (24.12.2026).

Полная загрузка большой коллекции — ~130 запросов из 400 за 5 минут, и почти все лоты в ней те же,
что в прошлый раз. Поток /nfts/updates (updates.py) и так приносит каждый изменившийся подарок.
Поэтому: одна полная загрузка + изменения из потока = то же, что новая полная загрузка, но без запросов.

Как работает (UPDATES_LIVE=1, всё пишет только процесс api):
  begin()   — перед полной загрузкой: с этой секунды поток записывает изменения коллекции;
  save()    — после неё: сырой ответ GetGems сохранён, старые изменения убраны;
  read()    — вместо следующей загрузки: сохранённое + изменения. None — зеркалу нельзя верить, качаем;
  changes() — изменения отдельно: слежка кладёт их поверх копии, не дожидаясь её обновления.

Зеркалу не верим и качаем целиком, если: его нет; поток отстал больше чем на MIRROR_LAG; поток прервался
(updates.forget); Redis вытеснил часть данных; зеркалу больше MIRROR_FULL_EVERY (плановая сверка —
по ней же updates.on_store считает, сколько поток потерял).

Redis: up:lots:<имя> — сжатая копия {gen, full, lots}; up:new:<имя> — hash адрес → [мс, лот или null],
поле «» — gen, номер зеркала. Номера не совпали — между копией и изменениями дыра.
"""
import asyncio
import json
import time
from collections import deque
from dataclasses import replace

import net
from config import tuning
from config.settings import settings
from fetchers.getgems import GetGemsClient
from lotcodec import ParseMemo, copy_text, deserialize_listing, dump, pack_copy
from models import NFTListing

LOTS, NEW = "up:lots:{}", "up:new:{}"
CAUGHT = "up:caught"        # мс, до которых поток прочитан (пишет updates.poll_once)
DAY = "up:day:{}"           # hash счётчиков за день: mirror, full, saved (count_load)
PAGE_FIRST = "up:pagefirst"  # hash «маркет|адрес|цена» → когда: страница опередила поток (watch_lots._backup_page)
_memo: dict[str, ParseMemo] = {}     # адрес коллекции → разобранные изменения (changes)
GEN = ""                    # поле hash с номером зеркала
GRACE = 120                 # с — страницы GetGems бывают из кэша: изменения не старше кладём поверх загрузки
SETTLE = 300                # с — поток иногда опаздывает на минуты: новее этого событие ленты важнее потока
TTL = 24 * 3600

names: set[str] = set()     # коллекции, которые узнаёт поток (updates_loop); пусто — ещё не прочитали
_recent: deque[tuple[float, str, str, str]] = deque()    # всё за GRACE — для загрузки, начатой только что
_lock = asyncio.Lock()      # запись изменения и уборка старых не должны перемешаться


def reset() -> None:
    """Поток прервался: недавнее тоже больше не годится."""
    _recent.clear()


async def last(redis, name: str, addr: str) -> tuple[bool, NFTListing | None]:
    """Что поток говорил об этом подарке в прошлый раз: (говорил ли, лот или None)."""
    raw = await redis.hget(NEW.format(name), addr)
    return (True, _change(raw, "")[1]) if raw else (False, None)


async def record(redis, name: str, item: dict, now: float) -> bool:
    """Изменение из потока. True — у коллекции есть зеркало, изменение записано."""
    lots = GetGemsClient(net.session(), settings.GETGEMS_API_KEY).parse([item], name, "")
    value = dump([int(now * 1000), vars(lots[0]) if lots else None])
    while _recent and now - _recent[0][0] > GRACE:
        _recent.popleft()
    async with _lock:
        _recent.append((now, name, item["address"], value))
        if not await redis.exists(NEW.format(name)):
            return False
        await redis.hset(NEW.format(name), mapping={item["address"]: value})
    return True


async def begin(redis, name: str) -> str | None:
    """Начинаем полную загрузку. → номер для save(); None — поток эту коллекцию не ведёт."""
    if name not in names:
        return None
    key, now = NEW.format(name), time.time()
    async with _lock:
        gen = (await redis.hgetall(key)).get(GEN)
        if not gen:
            gen = str(int(now * 1000))
            await redis.hset(key, mapping={GEN: gen, **{a: v for t, n, a, v in _recent if n == name and now - t <= GRACE}})
        await redis.expire(key, TTL)
    return gen


async def save(redis, name: str, gen: str, lots: list[NFTListing], started: float) -> bool:
    """Полная загрузка (начата в `started`) закончилась: её сырой ответ — новое зеркало."""
    text = await asyncio.to_thread(
        lambda: pack_copy(dump({"gen": gen, "full": started, "lots": [vars(x) for x in lots]})))
    key, edge = NEW.format(name), (started - GRACE) * 1000
    async with _lock:
        new = await redis.hgetall(key)
        if new.get(GEN) != gen:
            return False                    # пока грузили, поток прервался — изменения потеряны
        await redis.setex(LOTS.format(name), TTL, text)
        if old := [a for a, v in new.items() if a != GEN and json.loads(v)[0] < edge]:
            await redis.hdel(key, *old)
        await redis.expire(key, TTL)
    return True


async def count_load(redis, saved: int) -> None:
    """Счётчик для пульта: загрузка из зеркала сберегла `saved` запросов; 0 — качали целиком."""
    key = DAY.format(time.strftime("%Y-%m-%d"))
    pipe = redis.pipeline()
    pipe.hincrby(key, "mirror" if saved else "full", 1)
    pipe.hincrby(key, "saved", saved)
    pipe.expire(key, 3 * 86400)
    await pipe.execute()


async def state(redis, cols: list[str]) -> dict:
    """Для пульта (status.py): отставание потока, какие из `cols` на зеркале, счётчики за сегодня."""
    pipe = redis.pipeline()
    pipe.get(CAUGHT)
    pipe.hgetall(DAY.format(time.strftime("%Y-%m-%d")))
    pipe.hlen(PAGE_FIRST)
    for c in cols:
        pipe.exists(LOTS.format(c))
        pipe.exists(NEW.format(c))
    at, day, first, *have = await pipe.execute()
    lag = round(time.time() - int(at) / 1000) if at else None
    return {"lag": lag, "fresh": lag is not None and lag < tuning.MIRROR_FRESH,
            "cols": [c for i, c in enumerate(cols) if have[2 * i] and have[2 * i + 1]],
            "loads": int(day.get("mirror", 0)), "full": int(day.get("full", 0)), "saved": int(day.get("saved", 0)),
            "page_first": int(first or 0)}


async def caught(redis) -> float:
    """До какого момента прочитан поток (unix с)."""
    return int(await redis.get(CAUGHT) or 0) / 1000


async def read(redis, name: str, col_addr: str) -> tuple[list[NFTListing], float] | None:
    """(сырые лоты GetGems, на какой момент они верны) без единого запроса; None — нужна полная загрузка."""
    if names and name not in names:
        return None
    at = await caught(redis)
    if time.time() - at > tuning.MIRROR_LAG:
        return None
    pipe = redis.pipeline()
    pipe.get(LOTS.format(name))
    pipe.hgetall(NEW.format(name))
    raw, new = await pipe.execute()
    if not raw or not new.get(GEN):
        return None
    as_of = at - SETTLE
    lots = await asyncio.to_thread(_build, raw, new, col_addr, as_of)
    return None if lots is None else (lots, as_of)


def _build(raw: str, new: dict[str, str], col_addr: str, as_of: float) -> list[NFTListing] | None:
    copy = json.loads(copy_text(raw))
    if copy["gen"] != new[GEN] or time.time() - copy["full"] > tuning.MIRROR_FULL_EVERY:
        return None
    # fetched_at — на какой момент верна цена: по нему live.py решает, что новее, копия или первая страница
    seen = max(as_of, copy["full"])
    by_addr = {x["nft_address"]: deserialize_listing({**x, "fetched_at": seen}) for x in copy["lots"]}
    for addr, (_, lot) in _parsed(new, col_addr).items():
        if lot is None:
            by_addr.pop(addr, None)
        else:
            by_addr[addr] = replace(lot, fetched_at=max(seen, lot.fetched_at))
    return list(by_addr.values())


def _parsed(new: dict[str, str], col_addr: str) -> dict[str, tuple[float, NFTListing | None]]:
    return {addr: _change(v, col_addr) for addr, v in new.items() if addr != GEN}


def _change(text: str, col_addr: str) -> tuple[float, NFTListing | None]:
    ms, lot = json.loads(text)
    return ms / 1000, deserialize_listing({**lot, "collection_address": col_addr}) if lot else None


async def changes(redis, name: str, col_addr: str) -> tuple[dict[str, tuple[float, NFTListing | None]], bool]:
    """(изменения после полной загрузки: адрес → (когда узнали, лот или None), поток сейчас свежий)."""
    pipe = redis.pipeline()
    pipe.hgetall(NEW.format(name))
    pipe.exists(LOTS.format(name))
    pipe.get(CAUGHT)
    new, whole, at = await pipe.execute()
    if not new or not whole:
        return {}, False
    memo = _memo.setdefault(col_addr, ParseMemo(lambda text: _change(text, col_addr), groups=1))
    new.pop(GEN, None)
    return memo.read(name, new), time.time() - int(at or 0) / 1000 < tuning.MIRROR_FRESH
