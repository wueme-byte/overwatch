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
from telegram.error import NetworkError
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


def portals_line(use: dict[str, int]) -> str | None:
    """Сколько запросов к Portals ушло за день: хватает ли бесплатного тарифа (1 запрос в секунду)."""
    n = use.get("n", 0)
    if not n:
        return None
    line = f"Portals: {n} запросов ({100 * n / 86400:.0f}% бесплатного лимита)"
    if use.get("e429"):
        line += f", «слишком часто» — {use['e429']} раз"
    if use.get("denied"):
        line += f", отказ по ключу — {use['denied']} раз"
    return line


async def build(day: str, admin_id: int) -> str:
    exclude = {f"tg:{admin_id}"}
    summary = await stats.day_summary(day, exclude)
    week = await stats.unique_tg_visitors(day, 7, exclude)
    text = format_summary(day, summary, week)
    line = None
    try:
        from redis.asyncio import from_url

        from config.settings import settings
        from fetchers import portals
        r = from_url(settings.REDIS_URL, decode_responses=True)
        try:
            line = portals_line(await portals.usage(r, day))
        finally:
            await r.aclose()
    except Exception as e:                 # нет Redis — отчёт без этой строки
        log.info(f"Portals в отчёте: {type(e).__name__}")
    return text + (f"\n\n{line}" if line else "")


def _yesterday() -> str:
    return (datetime.now(stats.KYIV) - timedelta(days=1)).strftime("%Y-%m-%d")


def seconds_until(hour: int, now: datetime | None = None) -> float:
    """Сколько ждать до ближайшего hour:00 по Киеву."""
    now = now or datetime.now(stats.KYIV)
    run = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if run <= now:
        run += timedelta(days=1)
    return (run - now).total_seconds()


# паузы перед повторами, если Telegram не ответил (TimedOut / Bad Gateway): всего ~30 минут
RETRY_DELAYS = (30, 60, 120, 300, 600, 900)


async def send_report(bot, admin_id: int, day: str, delays=RETRY_DELAYS) -> bool:
    """Собрать сводку за day и отправить; при сетевом сбое Telegram — повторить с паузами."""
    for attempt, pause in enumerate((0, *delays), start=1):
        await asyncio.sleep(pause)
        try:
            text = await build(day, admin_id)
            await bot.send_message(admin_id, text, parse_mode=ParseMode.HTML)
            log.info(f"Daily report sent (attempt {attempt})")
            return True
        except NetworkError as e:          # TimedOut тоже сюда — сбой связи, пробуем ещё
            log.warning(f"Daily report attempt {attempt} failed: {type(e).__name__}: {e!r}")
        except Exception as e:             # ошибка в самой сводке — повтор не поможет
            log.error(f"Daily report failed: {type(e).__name__}: {e!r}")
            return False
    log.error("Daily report failed: Telegram не ответил ни на одну попытку")
    return False


async def daily_loop(bot, admin_id: int, hour: int):
    """Фоновая задача бота: раз в сутки шлёт сводку. Ошибка одного дня не останавливает цикл."""
    while True:
        await asyncio.sleep(seconds_until(hour))
        await send_report(bot, admin_id, _yesterday())


def make_stats_command(admin_id: int):
    """/stats [сегодня] — сводка за вчера (или за сегодня до текущего момента). Только владельцу."""
    async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user is None or update.effective_user.id != admin_id:
            return
        today = context.args and context.args[0].lower() in ("today", "сегодня")
        day = datetime.now(stats.KYIV).strftime("%Y-%m-%d") if today else _yesterday()
        await update.message.reply_text(await build(day, admin_id), parse_mode=ParseMode.HTML)
    return cmd_stats
