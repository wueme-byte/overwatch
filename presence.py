"""Кто сейчас в Overwatch (15.12.2026, для «Пульта» владельца).

Приложение, пока оно на экране (не свёрнуто), раз в ~30 с говорит серверу «я тут, на таком-то
экране» (POST /here, routes/visits.py). Здесь это запоминается в Redis: кто (tg:<id> по подписи
Telegram или web:<ip>), когда и где. «Сейчас в Overwatch» — кто отметился за последние ONLINE секунд.
"""
import time

KEY = "here"                  # zset: посетитель → когда последний раз отмечался
WHERE_KEY = "here:where"      # hash: посетитель → экран («search · Hoarse Horses»)
ONLINE = 75                   # с — отметка раз в 30 с: две пропущенные подряд — уже не здесь
SCREENS = {"home", "portfolio", "search", "equipment", "themes", "status"}


def where_of(screen: str | None, detail: str | None) -> str:
    """Экран из списка (чужое — «app») и, для Search, коллекция."""
    s = screen if screen in SCREENS else "app"
    d = (detail or "").strip()[:60]
    return f"{s} · {d}" if d and s == "search" else s


async def note(redis, vid: str, where: str, now: float | None = None) -> None:
    now = now or time.time()
    pipe = redis.pipeline()
    pipe.zadd(KEY, {vid: now})
    pipe.zremrangebyscore(KEY, "-inf", now - 3600)
    pipe.hset(WHERE_KEY, mapping={vid: where})
    pipe.expire(KEY, 3600)
    pipe.expire(WHERE_KEY, 3600)
    await pipe.execute()


async def online(redis, now: float | None = None) -> list[tuple[str, float, str]]:
    """Кто сейчас здесь: [(посетитель, сколько секунд назад отметился, экран)], свежие первыми."""
    now = now or time.time()
    rows = await redis.zrangebyscore(KEY, now - ONLINE, "+inf", withscores=True)
    if not rows:
        return []
    wheres = await redis.hmget(WHERE_KEY, [v for v, _ in rows])
    out = [(v, round(now - t), w or "app") for (v, t), w in zip(rows, wheres, strict=True)]
    return sorted(out, key=lambda r: r[1])
