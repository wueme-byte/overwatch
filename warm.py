"""Подогрев коллекций из категории NEW.

Чтобы первый открывший не ждал загрузку с нуля (~27 с у Myth Masks), сервер сам
обновляет эти коллекции раз в WARM_EVERY секунд. Запасная копия (stale, 6 ч) всегда есть,
поэтому список открывается сразу, а свежие данные догружаются в фоне.

Это ЕДИНСТВЕННОЕ место, где задаётся категория NEW (В7): /collections отдаёт по этому
списку поля is_new и new_rank, приложение берёт плашку NEW и порядок оттуда.
Порядок в списке = порядок на экране.

Ещё подогреваем коллекции, подарки из которых лежат в штабах (Portfolio), не больше
MAX_HQ: при каждой загрузке считается флор по фонам, и штаб показывает цены сразу.
С 13.12.2026 (Doc «Overwatch — скорость и лимиты», шаг 2):
* коллекцию со свежей копией (моложе CACHE_TTL) не качаем — её уже обновил кто-то другой
  (слежка, человек). Раньше Myth Masks качали и подогрев, и слежка;
* штабы — zset HQ_SEEN_KEY «коллекция<TAB>id человека» → когда он открывал Portfolio.
  Берём коллекции, которые открывали за HQ_KEEP; первыми — у кого больше людей, потом
  свежее. Старое удаляется. Раньше был общий set, который только рос, и 15 по алфавиту.
"""
import asyncio
import json
import logging
import time

import net
from config import tuning   # «ручки» — в одном месте (п.10)
from strike.prices import WANTED_KEY
log = logging.getLogger("Warm")

NEW_COLLECTIONS = ["Hoarse Horses", "Resistance Dogs", "Myth Masks"]
WARM_COLLECTIONS = NEW_COLLECTIONS
WARM_EVERY = tuning.WARM_EVERY
HQ_SEEN_KEY = "hq:seen"           # = hq.SEEN_KEY (не импортируем hq, чтобы не тянуть Telegram)
HQ_OLD_KEY = "hq:collections"     # прежний общий set (до 13.12.2026) — переносится один раз
HQ_KEEP = 7 * 86400               # Portfolio не открывали неделю — коллекцию не греем
READY_RETRY = 15 * 60              # с — коллекция не загрузилась: раньше не повторяем
MAX_HQ = 15                       # потолок: лимит GetGems общий с поиском (штаб открыт всем —
                                  # коллекций много; остальные оцениваются по запасной копии)


async def _migrate_old(redis) -> None:
    """Прежний set коллекций штабов → в zset, как будто их открыли сейчас (один раз)."""
    old = await redis.smembers(HQ_OLD_KEY)
    if old:
        now = time.time()
        await redis.zadd(HQ_SEEN_KEY, {f"{n}\tlegacy": now for n in old})
        await redis.delete(HQ_OLD_KEY)
        log.info(f"штабы: {len(old)} коллекций перенесено в {HQ_SEEN_KEY}")


def rank_hq(entries: list[tuple[str, float]]) -> list[str]:
    """[(«коллекция<TAB>id», когда)] → коллекции: больше людей — раньше, при равенстве — свежее."""
    people: dict[str, int] = {}
    last: dict[str, float] = {}
    for member, ts in entries:
        name = member.split("\t", 1)[0]
        people[name] = people.get(name, 0) + 1
        last[name] = max(last.get(name, 0.0), ts)
    return sorted(people, key=lambda n: (-people[n], -last[n], n))


async def _hq_collections(redis) -> list[str]:
    try:
        await _migrate_old(redis)
        await redis.zremrangebyscore(HQ_SEEN_KEY, "-inf", time.time() - HQ_KEEP)
        entries = await redis.zrange(HQ_SEEN_KEY, 0, -1, withscores=True)
    except Exception as e:
        log.warning(f"hq collections: {type(e).__name__}: {e!r}")
        return []
    return [n for n in rank_hq(entries) if n not in WARM_COLLECTIONS][:MAX_HQ]


async def _autobuy_collections(redis) -> list[str]:
    """Коллекции с включённым Autobuy: по их лотам он сверяет цену перед покупкой (strike/fair.py)."""
    try:
        return json.loads(await redis.get(WANTED_KEY) or "[]")
    except Exception as e:
        log.warning(f"autobuy collections: {type(e).__name__}: {e!r}")
        return []


def next_cold(names: list[str], ages: dict[str, float | None], tried: dict[str, float], now: float) -> str | None:
    """Кого догрузить: сначала тех, у кого копии нет совсем, потом самую старую. Недавно пробовали — подождёт."""
    due = [n for n in names if (ages[n] is None or ages[n] > tuning.READY_EVERY) and now - tried.get(n, 0) > READY_RETRY]
    return max(due, key=lambda n: float("inf") if ages[n] is None else ages[n], default=None)


async def ready_loop(orchestrator) -> None:
    """Все коллекции всегда наготове (27.12.2026): у 71 из 125 копии не было, и первый открывший ждал 20–30 с, а в
    толпе минуты. По одной и только когда лимит GetGems свободен. Дальше копию держит зеркало — без запросов к GetGems."""
    net.gg_background.set(True)
    await asyncio.sleep(90)
    r, tried = orchestrator.redis, {}
    while True:
        name = None
        try:
            names = [c["name"] for c in json.loads(await r.get("nft:collections") or "[]")]
            ages = {n: await orchestrator.copy_age(n) for n in names}
            name = next_cold(names, ages, tried, time.time())
            if name and sum((await net.gg_usage(r)).values()) > tuning.READY_BELOW:
                name = None                       # лимит сейчас нужнее людям
            if name:
                tried[name] = time.time()
                await orchestrator.ensure_fresh(name, tuning.READY_EVERY)
        except Exception as e:
            log.warning(f"наготове {name}: {type(e).__name__}: {e!r}")
        await asyncio.sleep(3 if name else 20)


async def warm_loop(orchestrator):
    net.gg_background.set(True)   # фон: уступает лимит GetGems людям (net.gg_slot)
    await asyncio.sleep(15)  # дать API подняться
    while True:
        r = orchestrator.redis
        # dict.fromkeys — без повторов, порядок тот же
        for name in dict.fromkeys(WARM_COLLECTIONS + await _autobuy_collections(r) + await _hq_collections(r)):
            try:
                if await orchestrator.is_fresh(name):
                    continue                      # копию уже обновили слежка или человек
                listings = await orchestrator.fetch_listings(name, force_refresh=True)
                log.info(f"{name}: {len(listings)} лотов")
            except Exception as e:
                log.warning(f"{name}: {type(e).__name__}: {e!r}")
        await asyncio.sleep(WARM_EVERY)
