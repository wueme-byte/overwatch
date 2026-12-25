"""Кнопки под сообщением слежки (watcher.py): «Pause 1 h», «Stop watching», «Turn back on»,
с 14.12 — «🔴 TARGET» и «Не интересно» под лотом (on_lot_button). С 14.12 (вечер) в новых
сообщениях только TARGET и «остановить»; пауза и «Не интересно» работают у старых сообщений.

callback_data: w:p:<id> — пауза на час, w:s:<id> — выключить, w:r:<id> — включить снова.
Меняем правило в data/watches.db (та же база, что у API) и вторую строку кнопок.
Чужую слежку нажатием не тронуть: проверяется, что слежка того, кто нажал.
"""
import asyncio
import json
import time
from contextlib import suppress

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, ContextTypes

import target
import watches
from alerts_text import lang_of, t

PAUSE = 3600


def _keep_first_row(markup: InlineKeyboardMarkup | None) -> list:
    rows = list(markup.inline_keyboard) if markup else []
    return [list(rows[0])] if rows else []


def _eye(markup) -> list:
    """Кнопки-ссылки о подарке: «👁 Показать подарок» (15.12) и «📈 История продаж» (25.12) — остаются,
    каждая своим рядом, когда кнопки меняются."""
    rows = list(markup.inline_keyboard) if markup else []
    return [b for r in rows[1:] for b in r if (b.url or "").startswith("https://t.me/nft/") or "startapp=h" in (b.url or "")]


async def on_watch_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    _, action, raw_id = q.data.split(":")
    watch_id, user_id = int(raw_id), q.from_user.id
    lang = lang_of(q.from_user.language_code)          # подписи — на языке того, кто нажал (12.12)
    if action == "p":
        ok = await asyncio.to_thread(watches.pause, watch_id, user_id, time.time() + PAUSE)
        note, row = t(lang, "paused"), [InlineKeyboardButton(t(lang, "resume"), callback_data=f"w:r:{watch_id}")]
    elif action == "s":
        ok = await asyncio.to_thread(watches.set_active, watch_id, user_id, False)
        note, row = t(lang, "stopped"), [InlineKeyboardButton(t(lang, "turn_on"), callback_data=f"w:r:{watch_id}")]
    else:
        ok = await asyncio.to_thread(watches.set_active, watch_id, user_id, True)
        note, row = t(lang, "again"), [InlineKeyboardButton(t(lang, "btn_stop"), callback_data=f"w:s:{watch_id}")]
    if not ok:
        await q.answer(t(lang, "deleted"), show_alert=False)
        return
    await q.answer(note)
    with suppress(Exception):   # сообщение слишком старое или кнопки уже такие же
        eye = _eye(q.message.reply_markup)
        await q.edit_message_reply_markup(InlineKeyboardMarkup([*_keep_first_row(q.message.reply_markup), row,
                                                                *([b] for b in eye)]))


handler = CallbackQueryHandler(on_watch_button, pattern=r"^w:[psr]:\d+$")


# ── шаг 9 (14.12.2026): «🔴 TARGET» и «Не интересно» под лотом ─────────────────────
# callback_data: w:t:<id>:<ref> — взять лот в цель, w:x:<id>:<ref> — больше не писать о нём.
# ref — короткая ссылка на лот (alert_compose.lot_ref); что за лот — в watches.meta «lot:<ref>»,
# его записывает отправка сообщения (alert_send._send).

def _lot(ref: str) -> dict | None:
    raw = watches.meta_get(f"lot:{ref}")
    return json.loads(raw) if raw else None


def _target_for(user_id: int, lot: dict, lang: str) -> str:
    """Создать цель на этот подарок (как «LOCK TARGET» в Search). → ключ текста ответа."""
    mine = watches.of_user(user_id)
    if any(w.get("tool") == "target" and (w.get("params") or {}).get("name") == lot["name"] for w in mine):
        return "targeted"                                  # уже стоит — просто подтверждаем
    try:
        watches.add(user_id, lot["collection"], [lot["model"]] if lot.get("model") else [],
                    [lot["backdrop"]] if lot.get("backdrop") else [], list(watches.MARKETS), "tool", None,
                    tool="target", params={"name": lot["name"], "addr": lot["addr"],
                                           "events": list(target.EVENTS), "under": None}, lang=lang)
    except watches.LimitReached:
        return "target_full"
    return "targeted"


async def on_lot_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    _, action, raw_id, ref = q.data.split(":")
    watch_id, user_id = int(raw_id), q.from_user.id
    lang = lang_of(q.from_user.language_code)
    lot = await asyncio.to_thread(_lot, ref)
    w = await asyncio.to_thread(watches.get, watch_id)
    if not lot or not w or w["user_id"] != user_id:
        await q.answer(t(lang, "gone_lot"))
        return
    if action == "x":
        await asyncio.to_thread(watches.mute_lot, watch_id, user_id, lot["addr"])
        note = "muted"
    else:
        note = await asyncio.to_thread(_target_for, user_id, lot, lang)
    await q.answer(t(lang, note), show_alert=note == "target_full")
    if note != "target_full":
        with suppress(Exception):   # кнопки этого ряда больше не нужны
            rows = [list(r) for r in (q.message.reply_markup.inline_keyboard if q.message.reply_markup else [])]
            # убираем только TARGET и «Не интересно» (в старых сообщениях); «остановить» в том же ряду остаётся
            rows = [[b for b in r if not (b.callback_data or "").startswith(("w:t:", "w:x:"))] for r in rows]
            keep = [r for r in rows if r]
            await q.edit_message_reply_markup(InlineKeyboardMarkup(keep))


lot_handler = CallbackQueryHandler(on_lot_button, pattern=r"^w:[tx]:\d+:[0-9a-f]{12}$")
