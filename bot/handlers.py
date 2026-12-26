"""Бот Overwatch: /start с кнопкой в мини-апп (сводка владельцу и /stats — bot/daily_report.py).

В7 (28.11.2026): старые текстовые команды (/collection, /models, /theme, /track,
/untrack, /mysubs) убраны. Ими никто не пользовался (подписок в Redis 0), /track
вообще ничего не присылал — рассылка (worker/) не была запущена. А /collection
ходила в GetGems и Fragment в обход белого списка коллекций API (К3).
Код остался в истории git (до коммита с В7), если понадобится для уведомлений (И1).
"""
import asyncio
import logging
from contextlib import suppress
from pathlib import Path

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes
from telegram.constants import ParseMode
from telegram.error import TelegramError

import watches

log = logging.getLogger("bot")

# Приветствие (27.12.2026): гифка владельца и коротко, что умеет Overwatch. Видит каждый, кто нажал Start.
HELLO_GIF = Path(__file__).parent.parent / "assets" / "start.mp4"
LOGO = '<tg-emoji emoji-id="5296269673304734288">👁</tg-emoji>'        # наш набор watcher_emoji_by_Overwatch_Gifts_bot
HELLO = (
    "{logo} <b>Welcome to Overwatch</b>\n\n"
    "Every gift market in one place:\n"
    "Telegram · GetGems · MRKT · Portals · Fragment\n\n"
    "🔎 <b>Search</b>\nPrices, sales history, rare models and beautiful numbers\n\n"
    "⛓️ <b>Live feed</b>\nNew listings, sales and price moves as they happen\n\n"
    "⚙️ <b>Equipment</b>\n8 tools that watch the market 24/7 and message you right here\n\n"
    "⚡️ <b>Bot Buy</b>\nYou pick the gift and the price, the bot buys it\n\n"
    "🎯 <b>Number Sniper</b>\nCalls you when your number is next\n\n"
    "<b>You choose. Overwatch is already looking.</b>"
)
_gif_id = ""                 # гифку загружаем в Telegram один раз, дальше шлём по file_id


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # человек снова запустил бота — его слежки, замершие после блокировки бота, оживают (12.12)
    with suppress(Exception):
        await asyncio.to_thread(watches.unblock_user, update.effective_user.id)
    if context.args and context.args[0] == "portfolio":
        await _portfolio_ready(update)
        return
    keyboard = InlineKeyboardMarkup([
        [
            # Ссылка на Main App, а не web_app: так приложение открывается в режиме
            # из BotFather (Fullscreen), как по синей кнопке меню
            InlineKeyboardButton(
                "Scan Whole Market",
                url="https://t.me/Overwatch_Gifts_bot?startapp&mode=fullscreen",
                style="success"
            )
        ],
    ])
    await _hello(update.message, keyboard)


async def _hello(message, keyboard) -> None:
    global _gif_id
    try:
        sent = await message.reply_animation(_gif_id or HELLO_GIF, caption=HELLO.format(logo=LOGO), parse_mode=ParseMode.HTML,
                                             reply_markup=keyboard, width=848, height=614, duration=6)
        _gif_id = sent.animation.file_id if sent.animation else ""
    except (TelegramError, OSError) as e:                  # без гифки и своего эмодзи, но человек без ответа не останется
        log.warning("приветствие без гифки: %s", type(e).__name__)
        _gif_id = ""
        await message.reply_text(HELLO.format(logo="👁"), parse_mode=ParseMode.HTML, reply_markup=keyboard)


async def _portfolio_ready(update: Update):
    """Start из Portfolio (15.12.2026): пока человек не нажал Start, Telegram не отдаёт боту его подарки.
    Теперь отдаёт — коротко об этом и кнопка обратно в Portfolio."""
    ru = (update.effective_user.language_code or "").startswith(("ru", "uk", "be"))
    text = ("✅ <b>Готово!</b> Теперь Overwatch видит подарки в вашем профиле — возвращайтесь в Portfolio."
            if ru else "✅ <b>Done!</b> Overwatch can now see the gifts on your profile — head back to Portfolio.")
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(
        "Открыть Portfolio" if ru else "Open Portfolio",
        url="https://t.me/Overwatch_Gifts_bot?startapp=portfolio&mode=fullscreen", style="success")]])
    await update.message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
