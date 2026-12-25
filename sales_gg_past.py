"""Прошлые продажи GetGems и аукционов Fragment для истории (sales.py), 25.12.2026.

Лента продаж всех подарков листается от новых к старым: страница — 100 продаж, вторым запросом — модели и фоны этих
ста подарков. Отдельно Fragment (его платный прокси) не спрашиваем: его аукционы в этой же ленте.

Дело не срочное, а лимит GetGems один на всех, поэтому шаг делаем, только когда за окно занято меньше GG_PAST_BELOW
запросов, и не чаще GG_PAST_EVERY. Где остановились — в Redis (KEY): перезапуск продолжает с того же места.
Дошли до GG_PAST_DAYS — всё, дальше продажи приносит лента (sales_gg.py). Увеличили GG_PAST_DAYS — листаем дальше.
"""
import asyncio
import json
import logging
import time

import net
import sales
import sales_gg
from config import tuning
from fetchers import getgems
from logsetup import rarely

log = logging.getLogger("Sales")

KEY = "sales:gg:past"         # {"after": курсор, "at": до какой продажи дошли (unix, с), "n": записано}
START_AGO = 11 * 60           # с — историю GetGems отдаёт не новее 10 минут назад
WAIT_BUSY = 30
PAUSE = 300                   # с — GetGems ответил ошибкой


async def step(redis, names: dict[str, str]) -> bool:
    """Одна страница. False — дошли до конца."""
    st = json.loads(await redis.get(KEY) or "{}")
    oldest = time.time() - tuning.GG_PAST_DAYS * sales.DAY
    if st and (st["at"] < oldest or not st["after"]):
        return False
    since = {"after": st["after"]} if st else {"maxTime": int((time.time() - START_AGO) * 1000)}
    page = await getgems._call("GET", "/nfts/history/gifts", params={"types": "sold", "limit": 100, **since})
    events = [e for e in page.get("items") or [] if e.get("address") and names.get(e.get("collectionAddress") or "")]
    traits = {}
    if events:
        gifts = await getgems._call("POST", "/nfts/list", json={"addressList": list({e["address"] for e in events})})
        traits = {g["address"]: sales_gg.traits_of(g) for g in gifts.get("items") or []}
    found = [s for e in events if (s := sales_gg.to_sale(e, names[e["collectionAddress"]], traits.get(e["address"])))]
    added = await asyncio.to_thread(sales.add, [s for s in found if s.ts >= oldest])
    last = min((int(e["timestamp"]) / 1000 for e in page.get("items") or []), default=0)
    await redis.set(KEY, json.dumps({"after": page.get("cursor"), "at": last, "n": st.get("n", 0) + added}))
    return True


async def gg_past_loop(redis, get_collections) -> None:
    net.gg_background.set(True)
    await asyncio.sleep(120)                 # после запуска лимит нужен загрузкам
    while True:
        pause = tuning.GG_PAST_EVERY
        try:
            if sum((await net.gg_usage(redis)).values()) >= tuning.GG_PAST_BELOW:
                pause = WAIT_BUSY
            else:
                names = {c["address"]: c["name"] for c in await get_collections() if c.get("address")}
                if names and not await step(redis, names):
                    log.info(f"прошлые продажи GetGems загружены: {await redis.get(KEY)}")
                    return
        except Exception as e:
            rarely(log, "прошлые продажи GetGems", e)
            pause = PAUSE
        await asyncio.sleep(pause)
