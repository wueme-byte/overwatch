"""Недельный отчёт слежек (шаг 10; 13.12.2026: вынесено из watcher.py, п.2 списка улучшений).
"""
import asyncio
import html
import logging
import time
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo


import alertcard
import watches
from alerts_text import t
from alert_compose import _num
import alert_send

log = logging.getLogger("Watch")

KYIV = ZoneInfo("Europe/Kyiv")
WEEKLY_AT = (6, 12)               # недельный отчёт: воскресенье (weekday 6), с 12:00 по Киеву
# названия — как в приложении (frontend/src/pages/equipment/tools.js); 12.12: Model floor → Under model,
# Floor break → Floor drop
TOOL_NAMES = {"model": "Under model", "black": "Black hunter", "rares": "Rares", "numbers": "Numbers", "dip": "Floor drop", "arb": "Arbitrage",
              "target": "TARGET"}


def _week_lines(items: list[dict]) -> tuple[str, list[str]]:
    lang = items[0]["lang"]
    lines = []
    for it in items:
        name = (alertcard.collection_emoji(it["collection"]) + html.escape(it.get("target") or it["collection"])
                + (f" · {TOOL_NAMES[it['tool']]}" if it["tool"] in TOOL_NAMES else ""))
        if it["hits"]:
            lines.append(t(lang, "week_hits", name=name, n=it["hits"]))
        elif it["week_min"] is not None:
            lines.append(t(lang, "week_quiet", name=name, p=_num(Decimal(str(it["week_min"])))))
        else:
            lines.append(t(lang, "week_empty", name=name))
    return lang, lines


async def weekly_report(now: float | None = None) -> int:
    """Раз в неделю (воскресенье, с 12:00 по Киеву) — каждому: сколько сработала каждая слежка,
    а у тихих — самое дешёвое подходящее за неделю. Тихая слежка не выглядит сломанной."""
    now = now or time.time()
    local = datetime.fromtimestamp(now, KYIV)
    if local.weekday() != WEEKLY_AT[0] or local.hour < WEEKLY_AT[1]:
        return 0
    stamp = local.strftime("%G-W%V")
    if await asyncio.to_thread(watches.meta_get, "weekly_last") == stamp:
        return 0
    await asyncio.to_thread(watches.meta_set, "weekly_last", stamp)
    sent = 0
    for uid, items in (await asyncio.to_thread(watches.week_report, now)).items():
        lang, lines = _week_lines(items)
        text = f"👁 <b>{t(lang, 'week_title')}</b>\n" + "\n".join(f"• {line}" for line in lines)
        r = await alert_send._bot("sendMessage", {"chat_id": uid, "text": text, "parse_mode": "HTML"})
        if r.get("ok"):
            sent += 1
        elif r.get("error_code") == 403:
            await asyncio.to_thread(watches.block_user, uid)
        await asyncio.sleep(0.05)
    return sent
