"""Подогрев коллекций из категории NEW.

Чтобы первый открывший не ждал загрузку с нуля (~27 с у Myth Masks), сервер сам
обновляет эти коллекции раз в WARM_EVERY секунд. Запасная копия (stale, 6 ч) всегда есть,
поэтому список открывается сразу, а свежие данные догружаются в фоне.

Это ЕДИНСТВЕННОЕ место, где задаётся категория NEW (В7): /collections отдаёт по этому
списку поля is_new и new_rank, приложение берёт плашку NEW и порядок оттуда.
Порядок в списке = порядок на экране.

Ещё подогреваем коллекции, подарки из которых лежат в штабах (hq.WATCH_KEY, не больше
MAX_HQ): при каждой загрузке считается флор по фонам, и штаб показывает цены сразу.
"""
import asyncio
import logging

import net
log = logging.getLogger("Warm")

NEW_COLLECTIONS = ["Hoarse Horses", "Resistance Dogs", "Myth Masks"]
WARM_COLLECTIONS = NEW_COLLECTIONS
WARM_EVERY = 20 * 60
HQ_WATCH_KEY = "hq:collections"   # = hq.WATCH_KEY (не импортируем hq, чтобы не тянуть Telegram)
MAX_HQ = 15                       # потолок: лимит GetGems общий с поиском (штаб открыт всем —
                                  # коллекций много; остальные оцениваются по запасной копии)


async def _hq_collections(redis) -> list[str]:
    try:
        names = sorted(await redis.smembers(HQ_WATCH_KEY))
    except Exception as e:
        log.warning(f"hq collections: {type(e).__name__}: {e!r}")
        return []
    return [n for n in names if n not in WARM_COLLECTIONS][:MAX_HQ]


async def warm_loop(orchestrator):
    net.gg_background.set(True)   # фон: уступает лимит GetGems людям (net.gg_slot)
    await asyncio.sleep(15)  # дать API подняться
    while True:
        for name in WARM_COLLECTIONS + await _hq_collections(orchestrator.redis):
            try:
                listings = await orchestrator.fetch_listings(name, force_refresh=True)
                log.info(f"{name}: {len(listings)} лотов")
            except Exception as e:
                log.warning(f"{name}: {type(e).__name__}: {e!r}")
        await asyncio.sleep(WARM_EVERY)
