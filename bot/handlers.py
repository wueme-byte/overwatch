"""Бот Overwatch: /start с кнопкой в мини-апп (сводка владельцу и /stats — bot/daily_report.py).

В7 (28.11.2026): старые текстовые команды (/collection, /models, /theme, /track,
/untrack, /mysubs) убраны. Ими никто не пользовался (подписок в Redis 0), /track
вообще ничего не присылал — рассылка (worker/) не была запущена. А /collection
ходила в GetGems и Fragment в обход белого списка коллекций API (К3).
Код остался в истории git (до коммита с В7), если понадобится для уведомлений (И1).
"""
import asyncio
from contextlib import suppress

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

import watches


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
    await update.message.reply_photo(
        photo="https://i.ibb.co/zH57cCsp/Bazaart-D52440-DF-12-C1-46-BC-A420-3-B8-C194-CC627.jpg",
        caption=(
            "<b>Welcome to Overwatch</b>\n\n"
            "We track Telegram Gift listings across <b>Fragment</b> and <b>GetGems</b> — "
            "so you always see the best available price in one place.\n\n"
            "Open the app below to browse all collections and find the gift you're looking for."
        ),
        parse_mode=ParseMode.HTML,
        reply_markup=keyboard,
    )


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
