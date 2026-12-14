"""Сторож (14.12.2026, шаг 2 чек-листа улучшений инструментов): если со слежкой беда — бот сразу
пишет владельцу (settings.ADMIN_CHAT_ID), а не люди утром.

Раз в CHECK_EVERY секунд, в процессе api (рядом, но отдельно от процесса слежки — если тот встал,
сторож жив):
  * silent — процесс слежки давно не отмечался (watch:beat «at», его пишет watcher._heartbeat):
             уведомления людям не уходят;
  * limited — GetGems отвечал «слишком много запросов» (429) больше E429_LIMIT раз за час:
             уведомления опаздывают.
Об одной и той же беде — не чаще раза в REPEAT секунд; когда прошла — «снова работает».
Состояние — Redis wd:open (что сейчас не так) и wd:told:<беда> (когда писали).
"""
import asyncio
import logging
import time

import aiohttp

import net
from config.settings import settings

log = logging.getLogger("Watchdog")

CHECK_EVERY = 60
SILENT_AFTER = 120          # с без отметки процесса слежки
E429_LIMIT = 10             # ответов 429 за час
REPEAT = 3600               # об одной беде — не чаще
BEAT_KEY = "watch:beat"
OPEN_KEY = "wd:open"

TEXT = {
    "silent": "⚠️ Overwatch: слежка молчит уже {mins} мин — уведомления людям не уходят.",
    "limited": "⚠️ Overwatch: GetGems ограничивает запросы ({n} раз за час) — уведомления опаздывают.",
}
OK_TEXT = {
    "silent": "✅ Overwatch: слежка снова работает.",
    "limited": "✅ Overwatch: GetGems больше не ограничивает запросы.",
}


def problems(beat_age: float | None, e429: int) -> dict[str, dict]:
    """Что сейчас не так: {беда: подробности для текста}. beat_age None — процесс слежки ни разу не отмечался."""
    out = {}
    if beat_age is None or beat_age > SILENT_AFTER:
        out["silent"] = {"mins": int((beat_age or 0) // 60) or "?"}
    if e429 > E429_LIMIT:
        out["limited"] = {"n": e429}
    return out


async def _tell(text: str) -> bool:
    url = f"https://api.telegram.org/bot{settings.BOT_TOKEN}/sendMessage"
    try:
        async with net.session().post(url, json={"chat_id": settings.ADMIN_CHAT_ID, "text": text},
                                      timeout=aiohttp.ClientTimeout(total=15)) as r:
            return bool((await r.json(content_type=None)).get("ok"))
    except Exception as e:
        log.warning(f"не смог написать владельцу: {type(e).__name__}: {e!r}")
        return False


async def check_once(redis, now: float | None = None) -> list[str]:
    """Одна проверка. Возвращает, что отправлено (для тестов и лога)."""
    now = now or time.time()
    at = await redis.hget(BEAT_KEY, "at")
    e429 = await redis.zcount(net.GG_429_KEY, now - 3600, "+inf")
    now_bad = problems(now - float(at) if at else None, e429)
    was_bad = set(await redis.smembers(OPEN_KEY))
    sent = []
    for key, details in now_bad.items():
        told = await redis.get(f"wd:told:{key}")
        if told and now - float(told) < REPEAT:
            continue
        if await _tell(TEXT[key].format(**details)):
            await redis.set(f"wd:told:{key}", str(now), ex=REPEAT * 2)
            await redis.sadd(OPEN_KEY, key)
            sent.append(key)
    for key in was_bad - set(now_bad):
        if await _tell(OK_TEXT[key]):
            await redis.srem(OPEN_KEY, key)
            await redis.delete(f"wd:told:{key}")
            sent.append(f"ok:{key}")
    return sent


async def watchdog_loop(redis) -> None:
    if not settings.ADMIN_CHAT_ID:
        return
    await asyncio.sleep(CHECK_EVERY * 3)          # после перезапуска дадим слежке подняться
    while True:
        try:
            sent = await check_once(redis)
            if sent:
                log.info(f"сторож: {sent}")
        except Exception as e:
            log.warning(f"сторож: {type(e).__name__}: {e!r}")
        await asyncio.sleep(CHECK_EVERY)
