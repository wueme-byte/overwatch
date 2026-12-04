"""Supply подарка — сколько всего выпущено (Telegram: «135 120/181 231 issued» → 181231).

Ни GetGems, ни changes.tg этого не отдают, источник — публичная страница
t.me/nft/<Slug>-<номер>, строка Quantity.

Как устроено (как с редкостью):
- supply_seed.json в репозитории — грузится в Redis при старте API (load_supply_seed),
  на проде цифры есть сразу;
- фоновый цикл (supply_loop) раз в сутки обходит все коллекции и обновляет числа
  (у подарков, которые ещё продаются, выпуск растёт), новые коллекции дописывает сам.
  Ходит медленно, по одному запросу, чтобы t.me не включал заглушку.

Redis: hash nft:supply  {имя коллекции: число}
"""
import asyncio
import json
import re
from pathlib import Path

import aiohttp
from redis.asyncio import Redis

import giftnames
import net
import logging
log = logging.getLogger("Supply")

KEY = "nft:supply"
SEED_FILE = "supply_seed.json"

PAUSE = 1.5            # между запросами к t.me
COOLDOWN = 90          # t.me отдал заглушку — ждём
REFRESH_EVERY = 86400  # полный обход раз в сутки

_QTY = re.compile(r"<th>Quantity</th><td>([^<]*)")


def _slug(gift: str) -> str:
    # "B-Day Candle" → "BDayCandle", "Durov's Cap" → "DurovsCap"
    # (03.12.2026 функцию удалили, а вызов остался — суточное обновление упало бы; вернул 04.12)
    return re.sub(r"[^A-Za-z0-9]", "", gift)


async def _fetch_supply(session: aiohttp.ClientSession, gift: str) -> tuple[str, int | None]:
    """("ok", 181231) | ("missing", None) | ("throttled", None).
    Конкретный номер может быть сожжён/скрыт (302) — пробуем несколько."""
    for num in (1, 2, 3, 10, 100):
        url = f"https://t.me/nft/{_slug(gift)}-{num}"
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False) as resp:
                if resp.status == 302:
                    continue
                html = await resp.text()
        except Exception:
            continue
        m = _QTY.search(html)
        if not m:
            # 200 без таблицы — заглушка «Collectible Gift», t.me притормаживает
            return "throttled", None
        total = m.group(1).split("/")[-1]
        digits = re.sub(r"\D", "", total)
        return ("ok", int(digits)) if digits else ("missing", None)
    return "missing", None


async def collect(redis: Redis, collections: list[dict], only_missing: bool = False) -> dict[str, int]:
    """Обойти коллекции и записать supply в Redis. Возвращает то, что собрали."""
    known = await redis.hgetall(KEY)
    found: dict[str, int] = {}
    session = net.session()
    try:
        by_norm = await giftnames.fetch_gift_names(session)
    except Exception as e:
        log.warning(f"changes.tg gifts: {e}")
        by_norm = {}

    for col in collections:
        name, address = col.get("name", ""), col.get("address", "")
        if not name or (only_missing and name in known):
            continue
        gift = await giftnames.resolve(session, by_norm, name, address)
        if not gift:
            log.warning(f"{name}: gift name not resolved")
            continue

        for _ in range(5):
            status, value = await _fetch_supply(session, gift)
            if status != "throttled":
                break
            log.warning(f"t.me throttles — pause {COOLDOWN}s")
            await asyncio.sleep(COOLDOWN)

        if status == "ok":
            found[name] = value
            await redis.hset(KEY, name, value)
        else:
            log.info(f"{name} ({gift}): {status}")
        await asyncio.sleep(PAUSE)
    return found


async def get_all(redis: Redis) -> dict[str, int]:
    return {k: int(v) for k, v in (await redis.hgetall(KEY)).items() if v.isdigit()}


async def load_supply_seed(redis: Redis, path: str = SEED_FILE) -> None:
    """Заранее собранные числа → Redis (свежие из Redis не затираем)."""
    p = Path(path)
    if not p.exists():
        return
    seed: dict[str, int] = json.loads(p.read_text())
    known = await redis.hgetall(KEY)
    missing = {k: v for k, v in seed.items() if k not in known}
    if missing:
        await redis.hset(KEY, mapping=missing)
    log.info(f"seed: {len(seed)} in file, {len(missing)} added")


async def supply_loop(redis: Redis, get_collections) -> None:
    """Фон: сразу дописать недостающие, дальше раз в сутки обновить все."""
    first = True
    while True:
        try:
            cols = await get_collections()
            got = await collect(redis, cols, only_missing=first)
            log.info(f"updated {len(got)} collections")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning(f"loop error: {e}")
        first = False
        await asyncio.sleep(REFRESH_EVERY)
