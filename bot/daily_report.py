"""Ежедневная сводка посетителей — только владельцу (ADMIN_CHAT_ID).

Каждый день в REPORT_HOUR по Киеву бот присылает итог вчерашнего дня из счётчика
stats.py (data/stats.db): кто из Telegram заходил, что смотрел, сколько новых, сколько было заходов
из браузера (почти всегда боты). Самого владельца в сводке не считаем.
Та же сводка по команде /stats — отвечает только владельцу, остальным молчит.

ADMIN_CHAT_ID не задан → сводка выключена, бот работает как раньше.
"""
import asyncio
import html
import logging
from datetime import datetime, timedelta

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

import stats

log = logging.getLogger("bot.report")

MAX_ROWS = 15     # дальше — «и ещё N», чтобы сообщение не разрасталось
MAX_COLS = 4      # коллекций на человека в строке


def _who(v: dict) -> str:
    name = html.escape(v["name"].strip())
    if v["username"]:
        at = f"@{html.escape(v['username'])}"
        return f"{at} ({name})" if name else at
    return name or v["id"]


def _row(v: dict) -> str:
    cols = dict(sorted(v["cols"].items(), key=lambda c: -c[1])[:MAX_COLS])
    more = len(v["cols"]) - len(cols)
    seen = html.escape(stats.cols_text(cols)) + (f" и ещё {more}" if more > 0 else "")
    tag = " 🆕" if v["new"] else ""
    did = stats.steps_text(v.get("did") or {})
    return f"• {_who(v)}{tag} — заходов {v['opens']}\n   {seen}" + (f"\n   ↳ {html.escape(did)}" if did else "")


def format_summary(day: str, summary: dict, week: int) -> str:
    """Текст сводки (HTML для Telegram). day — 'YYYY-MM-DD'."""
    tg = summary["visitors"]
    new = sum(1 for v in tg if v["new"])
    date = datetime.strptime(day, "%Y-%m-%d").strftime("%d.%m")
    lines = [f"<b>Overwatch · {date}</b>",
             f"Людей из Telegram: <b>{len(tg)}</b> (новых {new}) · за 7 дней: {week}"]
    if tg:
        lines.append("")
        lines += [_row(v) for v in tg[:MAX_ROWS]]
        if len(tg) > MAX_ROWS:
            lines.append(f"…и ещё {len(tg) - MAX_ROWS}")
    else:
        lines.append("Никто, кроме тебя, не заходил.")
    if summary["web"]:
        lines.append(f"\nИз браузера: {summary['web']} (в основном боты)")
    return "\n".join(lines)


async def build(day: str, admin_id: int) -> str:
    exclude = {f"tg:{admin_id}"}
    summary = await stats.day_summary(day, exclude)
    week = await stats.unique_tg_visitors(day, 7, exclude)
    return format_summary(day, summary, week)


def _yesterday() -> str:
    return (datetime.now(stats.KYIV) - timedelta(days=1)).strftime("%Y-%m-%d")


def seconds_until(hour: int, now: datetime | None = None) -> float:
    """Сколько ждать до ближайшего hour:00 по Киеву."""
    now = now or datetime.now(stats.KYIV)
    run = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if run <= now:
        run += timedelta(days=1)
    return (run - now).total_seconds()


async def daily_loop(bot, admin_id: int, hour: int):
    """Фоновая задача бота: раз в сутки шлёт сводку. Ошибка одного дня не останавливает цикл."""
    while True:
        await asyncio.sleep(seconds_until(hour))
        try:
            text = await build(_yesterday(), admin_id)
            await bot.send_message(admin_id, text, parse_mode=ParseMode.HTML)
            log.info("Daily report sent")
        except Exception as e:
            log.error(f"Daily report failed: {type(e).__name__}: {e!r}")


def make_stats_command(admin_id: int):
    """/stats [сегодня] — сводка за вчера (или за сегодня до текущего момента). Только владельцу."""
    async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user is None or update.effective_user.id != admin_id:
            return
        today = context.args and context.args[0].lower() in ("today", "сегодня")
        day = datetime.now(stats.KYIV).strftime("%Y-%m-%d") if today else _yesterday()
        await update.message.reply_text(await build(day, admin_id), parse_mode=ParseMode.HTML)
    return cmd_stats
