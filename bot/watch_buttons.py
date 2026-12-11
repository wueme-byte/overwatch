"""Кнопки под сообщением слежки (watcher.py): «Pause 1 h», «Stop watching», «Turn back on».

callback_data: w:p:<id> — пауза на час, w:s:<id> — выключить, w:r:<id> — включить снова.
Меняем правило в data/watches.db (та же база, что у API) и вторую строку кнопок.
Чужую слежку нажатием не тронуть: проверяется, что слежка того, кто нажал.
"""
import asyncio
import time
from contextlib import suppress

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, ContextTypes

import watches

PAUSE = 3600


def _keep_first_row(markup: InlineKeyboardMarkup | None) -> list:
    rows = list(markup.inline_keyboard) if markup else []
    return [list(rows[0])] if rows else []


async def on_watch_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    _, action, raw_id = q.data.split(":")
    watch_id, user_id = int(raw_id), q.from_user.id
    if action == "p":
        ok = await asyncio.to_thread(watches.pause, watch_id, user_id, time.time() + PAUSE)
        note, row = "Paused for 1 hour", [InlineKeyboardButton("Resume now", callback_data=f"w:r:{watch_id}")]
    elif action == "s":
        ok = await asyncio.to_thread(watches.set_active, watch_id, user_id, False)
        note, row = "Watch stopped", [InlineKeyboardButton("Turn back on", callback_data=f"w:r:{watch_id}")]
    else:
        ok = await asyncio.to_thread(watches.set_active, watch_id, user_id, True)
        note, row = "Watching again", [InlineKeyboardButton("Pause 1 h", callback_data=f"w:p:{watch_id}"),
                                        InlineKeyboardButton("Stop watching", callback_data=f"w:s:{watch_id}")]
    if not ok:
        await q.answer("This watch was deleted", show_alert=False)
        return
    await q.answer(note)
    with suppress(Exception):   # сообщение слишком старое или кнопки уже такие же
        await q.edit_message_reply_markup(InlineKeyboardMarkup([*_keep_first_row(q.message.reply_markup), row]))


handler = CallbackQueryHandler(on_watch_button, pattern=r"^w:[psr]:\d+$")
