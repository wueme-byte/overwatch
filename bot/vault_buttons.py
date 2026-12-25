"""Кнопки под вопросом Vault (vault/cashier.ask): крупный вывод, крупная заявка Bot Buy, разрешение владельца.

callback_data: v:<w|s|a>:<1|0>:<номер>. Кто нажал, говорит Telegram; решает кассир — бот только передаёт, со своим
секретом VAULT_BOT_SECRET (у api его нет: взломанный api не подтвердит вывод за человека).
"""
import logging
import os
from contextlib import suppress

import aiohttp
from telegram import Update
from telegram.ext import CallbackQueryHandler, ContextTypes

from config.settings import settings

log = logging.getLogger("bot")


async def _tell_cashier(body: dict) -> bool | None:
    """True / False — ответ кассира, None — не ответил."""
    try:
        async with aiohttp.ClientSession() as s, s.post(
                f"{settings.VAULT_URL}/confirm", json=body, headers={"X-Bot-Secret": os.getenv("VAULT_BOT_SECRET", "")},
                timeout=aiohttp.ClientTimeout(total=10)) as r:
            return (await r.json())["ok"] if r.status == 200 else None
    except (aiohttp.ClientError, TimeoutError, KeyError, ValueError) as e:
        log.warning("кассир не ответил: %s", type(e).__name__)
        return None


async def on_vault_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    _, what, yes, number = q.data.split(":")
    done = await _tell_cashier({"what": what, "id": int(number), "uid": q.from_user.id, "yes": yes == "1"})
    if done is None:
        await q.answer("Vault is not answering. Try again in a minute.", show_alert=True)
        return
    note = ("✅ Confirmed" if yes == "1" else "✖ Cancelled") if done else "Too late or already answered"
    await q.answer(note)
    with suppress(Exception):
        await q.edit_message_text(f"{q.message.text}\n\n{note}")


handler = CallbackQueryHandler(on_vault_button, pattern=r"^v:[wsa]:[01]:\d+$")
