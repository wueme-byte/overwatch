"""Тихие часы и утренняя сводка (14.12.2026, шаг 10 чек-листа улучшений инструментов).

Человек в Equipment включает тихие часы (по умолчанию 23:00–08:00 по его времени; часовой пояс
присылает приложение). В эти часы:
  * сообщения слежек приходят без звука (disable_notification — alert_send._bot / _bot_photo);
  * утром, в час конца тишины, — одна сводка «за ночь»: что нашли, со ссылками (morning).
Настройки — watches.user_prefs; что нашли — watches.watch_hits (туда пишет каждая отправка).
"""
import asyncio
import html
import logging
import time
from datetime import datetime, timedelta, timezone

import watches
from alerts_text import t
from logsetup import rarely

log = logging.getLogger("Watch")

CACHE_SEC = 60                    # настройки человека помним минуту (ночью на каждое сообщение — не в базу)
MORNING_LINES = 10
_cache: dict[int, tuple[float, dict]] = {}


def local_hour(now: float, tz_min: int) -> int:
    return int(((now / 60 + tz_min) // 60) % 24)


def in_quiet(prefs: dict, now: float) -> bool:
    """Сейчас тихие часы у этого человека?"""
    if not prefs.get("quiet_on"):
        return False
    h, a, b = local_hour(now, prefs["tz_min"]), prefs["quiet_from"], prefs["quiet_to"]
    if a == b:
        return False
    return a <= h < b if a < b else (h >= a or h < b)


def prefs_cached(user_id: int, now: float | None = None) -> dict:
    now = now or time.time()
    hit = _cache.get(user_id)
    if hit and now - hit[0] < CACHE_SEC:
        return hit[1]
    p = watches.prefs_of(user_id)
    _cache[user_id] = (now, p)
    return p


async def silent(chat_id, now: float | None = None) -> bool:
    """Отправлять этому человеку без звука? Сбой — со звуком, как раньше."""
    try:
        return in_quiet(await asyncio.to_thread(prefs_cached, int(chat_id), now), now or time.time())
    except Exception as e:
        rarely(log, "тихие часы не прочитались", e)
        return False


def summary_text(lang: str | None, hits: list[dict]) -> str:
    lines = []
    for h in hits[:MORNING_LINES]:
        name = html.escape(h.get("name") or "")
        url = h.get("url") or ""
        what = f'<a href="{html.escape(url)}">{name}</a>' if url.startswith("https://") else name
        price = f"{h['price']:g} GRAM" if h.get("price") else ""
        lines.append(f"• {what} — {price}{' · ' + html.escape(h['market']) if h.get('market') else ''}")
    more = f"\n{t(lang, 'more', n=len(hits) - MORNING_LINES)}" if len(hits) > MORNING_LINES else ""
    return f"🌙 <b>{t(lang, 'night_title', n=len(hits))}</b>\n" + "\n".join(lines) + more


async def morning(send, now: float | None = None) -> int:
    """Утренние сводки: у кого сейчас час конца тишины и сводку сегодня ещё не слали — шлём, если ночью
    что-то нашли. send(chat_id, text) → ok. Возвращает, скольким отправили."""
    now = now or time.time()
    sent = 0
    for p in await asyncio.to_thread(watches.quiet_users):
        if local_hour(now, p["tz_min"]) != p["quiet_to"] or p["quiet_from"] == p["quiet_to"]:
            continue
        local = datetime.fromtimestamp(now, timezone(timedelta(minutes=p["tz_min"])))
        key = f"morning:{p['user_id']}"
        if await asyncio.to_thread(watches.meta_get, key) == local.strftime("%F"):
            continue
        await asyncio.to_thread(watches.meta_set, key, local.strftime("%F"))
        hours = (p["quiet_to"] - p["quiet_from"]) % 24
        start = local.replace(minute=0, second=0, microsecond=0) - timedelta(hours=hours)
        hits = await asyncio.to_thread(watches.hits_between, p["user_id"], start.timestamp(), now)
        if not hits:
            continue
        lang = (await asyncio.to_thread(watches.of_user, p["user_id"]) or [{}])[0].get("lang")
        if await send(p["user_id"], summary_text(lang, hits)):
            sent += 1
    return sent
