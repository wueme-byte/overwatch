"""Сторож (14.12.2026, шаг 2 чек-листа улучшений инструментов): если со слежкой беда — бот сразу
пишет владельцу (settings.ADMIN_CHAT_ID), а не люди утром.

Раз в CHECK_EVERY секунд, в процессе api (рядом, но отдельно от процесса слежки — если тот встал,
сторож жив):
  * silent — процесс слежки давно не отмечался (watch:beat «at», его пишет watcher._heartbeat):
             уведомления людям не уходят;
  * limited — GetGems отвечал «слишком много запросов» (429) больше чем в E429_MINUTES разных
             минутах за час: уведомления опаздывают. Считаем минуты, а не ответы (14.12.2026: одна
             пачка — 14 ответов в одну секунду, через 5 с всё прошло — подняла ложную тревогу);
  * portals — Portals дольше PT_DENIED_AFTER секунд не пускает по ключу (fetchers/portals.py пишет
             pt:denied): лоты Portals снова идут только через GetGems. Короткие отказы не в счёт —
             после вывода денег Portals закрывает бесплатный ключ минуты на две (15.12.2026);
  * sniper  — снайпер номеров (служба gift-watch) дольше SNIPER_AFTER не отмечался: охоты людей стоят, а
             открытие улучшений никто не ждёт;
  * getgems — GetGems дольше GG_DENIED_AFTER не пускает по ключу (net.gg_answer пишет gg:denied):
             обычно кончилась оплата (22.12.2026). Срока в ключе нет — заранее не узнать.
  * stream  — поток изменений GetGems отстал дольше STREAM_AFTER: зеркалам не верим, коллекции качаются целиком;
  * crowded — лимит GetGems занят целиком дольше CROWDED_AFTER: у людей новые коллекции открываются минутами
             (27.12.2026: так и было, а узнали от людей).
Об одной и той же беде — не чаще раза в REPEAT секунд (getgems — раз в 6 ч); когда прошла — «снова работает».
Состояние — Redis wd:open (что сейчас не так) и wd:told:<беда> (когда писали).
"""
import asyncio
import logging
import time

import aiohttp

import mirror
import net
from config.settings import settings
from number_sniper import hunts

log = logging.getLogger("Watchdog")

CHECK_EVERY = 60
SILENT_AFTER = 120          # с без отметки процесса слежки
E429_MINUTES = 3            # минут с ответами 429 за час
PT_DENIED_AFTER = 300       # с — сколько Portals должен не пускать, чтобы написать
GG_DENIED_AFTER = 120       # с — то же для GetGems (один случайный отказ — не тревога)
SNIPER_AFTER = 300          # с — служба сама перезапускается за минуту; дольше — беда
STREAM_AFTER = 600          # с
CROWDED_AFTER = 300         # с — целое окно лимита: короткий всплеск не в счёт
REPEAT = 3600               # об одной беде — не чаще
REPEAT_FOR = {"getgems": 6 * 3600}   # продлить ключ — дело не минутное, каждый час не дёргаем
BEAT_KEY = "watch:beat"
OPEN_KEY = "wd:open"
FULL_KEY = "wd:full"         # с какого времени лимит GetGems занят целиком

TEXT = {
    "sniper": "⚠️ Overwatch: снайпер номеров молчит уже {mins} мин — охоты стоят, об открытии улучшений не узнаем.",
    "silent": "⚠️ Overwatch: слежка молчит уже {mins} мин — уведомления людям не уходят.",
    "limited": "⚠️ Overwatch: GetGems ограничивал запросы в {n} мин за последний час — уведомления опаздывают.",
    "portals": "⚠️ Overwatch: Portals не пускает по ключу ({code}) — лоты Portals снова идут через GetGems, "
               "с опозданием. Проверь, что на балансе Portals не меньше 10 GRAM и ключ не перевыпущен.",
    "getgems": "⚠️ Overwatch: GetGems не принимает наш ключ — {why}. Новых лотов GetGems и MRKT нет, "
               "показываю прошлые (до суток). Продли ключ GetGems — всё подхватится само.",
}
TEXT |= {
    "stream": "⚠️ Overwatch: поток изменений GetGems отстал на {mins} мин — цены и продажи обновляются медленнее.",
    "crowded": "⚠️ Overwatch: лимит GetGems занят целиком уже {mins} мин — коллекции, которых нет в памяти, "
               "открываются медленно. Обычно проходит само; повторяется — ищем, кто его тратит (экран SERVER).",
}
GG_WHY = {"402": "похоже, кончилась оплата (402)"}
OK_TEXT = {
    "sniper": "✅ Overwatch: снайпер номеров снова на связи.",
    "silent": "✅ Overwatch: слежка снова работает.",
    "stream": "✅ Overwatch: поток изменений GetGems догнал.",
    "crowded": "✅ Overwatch: лимит GetGems освободился, коллекции открываются как обычно.",
    "limited": "✅ Overwatch: GetGems больше не ограничивает запросы.",
    "portals": "✅ Overwatch: Portals снова отвечает по ключу.",
    "getgems": "✅ Overwatch: GetGems снова принимает ключ, свежие лоты загружаются.",
}


def minutes_with(stamps: list[float]) -> int:
    """В скольких разных минутах были ответы 429."""
    return len({int(t // 60) for t in stamps})


def problems(beat_age: float | None, e429: int, pt_denied: dict | None = None, now: float = 0,
             gg_denied: dict | None = None, sniper_age: float = 0, stream_lag: float = 0,
             full_for: float = 0) -> dict[str, dict]:
    """Что сейчас не так: {беда: подробности для текста}. beat_age None — процесс слежки ни разу не отмечался;
    e429 — минут с ответами 429 за час; pt_denied — {code, since}, если Portals не пускает по ключу;
    gg_denied — то же для GetGems; sniper_age — сколько секунд молчит снайпер;
    stream_lag — на сколько отстал поток; full_for — сколько лимит GetGems занят целиком."""
    out = {}
    if stream_lag > STREAM_AFTER:
        out["stream"] = {"mins": int(stream_lag // 60)}
    if full_for > CROWDED_AFTER:
        out["crowded"] = {"mins": int(full_for // 60)}
    if sniper_age > SNIPER_AFTER:
        out["sniper"] = {"mins": int(sniper_age // 60)}
    if gg_denied and now - float(gg_denied.get("since") or now) > GG_DENIED_AFTER:
        code = gg_denied.get("code") or "?"
        out["getgems"] = {"why": GG_WHY.get(code, f"ответ {code}")}
    if pt_denied and now - float(pt_denied.get("since") or now) > PT_DENIED_AFTER:
        out["portals"] = {"code": pt_denied.get("code") or "?"}
    if beat_age is None or beat_age > SILENT_AFTER:
        out["silent"] = {"mins": int((beat_age or 0) // 60) or "?"}
    if e429 > E429_MINUTES:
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


async def _stream_lag(redis, now: float) -> float:
    at = await redis.get(mirror.CAUGHT) if settings.UPDATES_LIVE else None
    return now - int(at) / 1000 if at else 0


async def _full_for(redis, now: float) -> float:
    """Сколько секунд подряд людям не остаётся запросов к GetGems."""
    if await redis.zcount(net.GG_KEY, now - net.GG_WINDOW, "+inf") < net.GG_USER_CAP - 5:
        await redis.delete(FULL_KEY)
        return 0
    since = float(await redis.get(FULL_KEY) or now)
    await redis.set(FULL_KEY, str(since), ex=CHECK_EVERY * 5)
    return now - since


async def check_once(redis, now: float | None = None) -> list[str]:
    """Одна проверка. Возвращает, что отправлено (для тестов и лога)."""
    now = now or time.time()
    at = await redis.hget(BEAT_KEY, "at")
    e429 = minutes_with([float(m) for m in await redis.zrangebyscore(net.GG_429_KEY, now - 3600, "+inf")])
    now_bad = problems(now - float(at) if at else None, e429, await redis.hgetall("pt:denied"), now,
                       await redis.hgetall(net.GG_DENIED_KEY),
                       hunts.silent_for() if settings.SNIPER_BOT_TOKEN else 0,
                       await _stream_lag(redis, now), await _full_for(redis, now))
    was_bad = set(await redis.smembers(OPEN_KEY))
    sent = []
    for key, details in now_bad.items():
        told, repeat = await redis.get(f"wd:told:{key}"), REPEAT_FOR.get(key, REPEAT)
        if told and now - float(told) < repeat:
            continue
        if await _tell(TEXT[key].format(**details)):
            await redis.set(f"wd:told:{key}", str(now), ex=repeat * 2)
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
