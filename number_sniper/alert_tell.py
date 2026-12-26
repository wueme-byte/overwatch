"""Кому и что сказать по сигналам ALERT, и чем всё кончилось: какой номер достался человеку."""
import asyncio
import logging
import time

import alert_send
from alert_compose import APP_LINK

from . import alert_text, alerts, bot, hunts, shelf

log = logging.getLogger("NumberSniper")

LOOK = (2, 60)                # с после того, как номер вышел: смотрим подарки сразу и ещё раз — вдруг нажал с опозданием
LOUD = ("ready", "now", "passed")                  # человек сам просил позвать — тихие часы их не глушат
_jobs: set[asyncio.Task] = set()


async def say(kind: str, a: dict) -> dict:
    text, c = alert_text.text(kind, a), hunts.counters.get(a.get("gift_id"))
    if kind in ("set", "ready", "now") and hunts.falling(c):       # цена сначала огромная: человек должен видеть её до нажатия
        text += f"\n\n{c['price']:,} ⭐ ↘ {c['floor']} ⭐"
    body = {"chat_id": a["user_id"], "text": text}
    if kind in LOUD:
        body["disable_notification"] = False
    if kind in ("set", "ready"):
        body["reply_markup"] = {"inline_keyboard": [[{"text": "NUMBER SNIPER", "url": APP_LINK.format(param="sniper")}]]}
    began = time.monotonic()
    r = await alert_send._bot("sendMessage", body)
    alerts.sent(time.monotonic() - began)
    if not r.get("ok"):
        log.warning("сигнал %s (%s): Telegram отказал: %s", a.get("id"), kind, r.get("error_code"))
    return r


def spread(news: list[tuple[str, dict]]) -> None:
    """Не ждём Telegram: снайпер должен получить ответ сразу."""
    for kind, a in news:
        t = asyncio.create_task(_finish(a) if kind == "passed" else _tell(kind, a))
        _jobs.add(t)
        t.add_done_callback(_jobs.discard)


async def _tell(kind: str, a: dict) -> None:
    try:
        await say(kind, a)
    except Exception as e:
        log.warning("сигнал %s (%s) не отправлен: %s", a["id"], kind, type(e).__name__)


async def _finish(a: dict) -> None:
    """Номер вышел: достался он человеку, соседний или никакой."""
    began = time.monotonic()
    for i, after in enumerate(LOOK):
        await asyncio.sleep(max(0, began + after - time.monotonic()))
        try:
            got = await shelf.upgraded(a["user_id"], a["title"], a["start"])
        except (bot.Offline, bot.BotError) as e:
            log.info("сигнал %s: подарки не читаются: %s", a["id"], type(e).__name__)
            got = []
        if got:
            best = min(got, key=lambda n: abs(n - a["number"]))
            kind = "hit" if best == a["number"] else "miss"
            await asyncio.to_thread(alerts.result, a["id"], kind, best)
            return await _tell(kind, a | {"got": best})
        if i == 0:
            await _tell("passed", a)
