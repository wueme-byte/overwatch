"""TARGET на сервере: проверка цели и сообщение (14.12.2026). Что изменилось — решает target.py.

Цель проверяется вместе со своей коллекцией (watcher._collection), из тех же лотов, что видят все
слежки: копия всех маркетов + лента событий + первая страница GetGems, плюс маркет Telegram по модели
и фону цели (watch_lots._telegram — в общей копии у Telegram только дешёвые лоты). Перед тем как
написать «подешевел / переехал / снова в продаже», лот GetGems / MRKT / Portals перепроверяется
той же проверкой, что у всех слежек (watcher._verify, общий лимит проверок).

Что знаем о подарке между проверками — в watches.meta («target:<id>»). Сообщение — карточка в цвете
TARGET (alertcard.render_lot) с подписью; не больше потолка сообщений в час, как у всех слежек.
Сожжён — слежка удаляется сама.
"""
import asyncio
import html
import json
import logging
from contextlib import suppress
from dataclasses import replace
from decimal import Decimal

import alert_send
import alertcard
import events
import markets
import sources
import watch_lots
import watches
from alert_compose import _buttons, _card_lot, _num, _pct, rarity_bits, sold_line
from alert_send import MAX_PER_USER_HOUR, MAX_PER_WATCH_HOUR
from alerts_text import t
from common import redis
from live import hidden_set
from models import Marketplace, NFTListing
from target import Event, Seen, locate, step, wanted
from models.money import NANO

log = logging.getLogger("Watch")

# Шаг 6 чек-листа (14.12.2026): дорогой лот MRKT / Portals / GetGems виден только в полной копии
# коллекции, а большие коллекции копируются раз в 1–30 минут. Поэтому каждую цель на этих маркетах
# раз в FAST_EVERY секунд проверяем напрямую — одной страницей лота (/nft, как перепроверка перед
# сообщением), не больше FAST_PER_MIN таких запросов в минуту на всех. Целей много — каждая реже.
FAST_EVERY = 150
FAST_PER_MIN = 10
_fast_at: dict[int, float] = {}         # слежка → когда проверяли её лот напрямую
_fast_slots: list[float] = []


def _fast_due(wid: int, now: float) -> bool:
    """Пора ли проверить цель напрямую и есть ли на это место в минутном бюджете."""
    if now - _fast_at.get(wid, 0) < FAST_EVERY:
        return False
    while _fast_slots and now - _fast_slots[0] > 60:
        _fast_slots.pop(0)
    if len(_fast_slots) >= FAST_PER_MIN:
        return False
    _fast_slots.append(now)
    _fast_at[wid] = now
    return True


async def _why_gone(name: str, addr: str | None) -> tuple[str, Decimal | None] | None:
    """Почему подарка нет в продаже, если это известно: лента GetGems (продажа / сжигание) или
    записи «скрыть лот» (live: s:<адрес>:<цена> — продан, b:<адрес> — сожжён). Иначе None."""
    if not addr:
        return None
    _, gones = await events.pending(redis, name)
    kind = (gones.get(addr) or ("", 0))[0]
    if kind == "burn":
        return "burned", None
    hidden = await hidden_set(redis)
    if f"b:{addr}" in hidden:
        return "burned", None
    sold = next((m for m in hidden if m.startswith(f"s:{addr}:")), None)
    if sold:
        return "sold", Decimal(sold.rsplit(":", 1)[1])
    if kind == "sold":
        return "sold", None
    return None


def _text(w: dict, gift: str, ev: Event, lot: NFTListing | None, rarity: dict | None = None,
          sold: list | None = None) -> tuple[str, str, str]:
    """(подпись, главная цифра карточки, пояснение на карточке) на языке человека.
    15.12: как у всех инструментов — модель с эмодзи и редкостью, фон."""
    lang = w.get("lang")
    k = ev.kind
    pct = _pct((ev.now - ev.was) / ev.was * 100) if ev.was and ev.now is not None else ""
    args = {"was": _num(ev.was) if ev.was is not None else "—", "now": _num(ev.now) if ev.now is not None else "—",
            "pct": pct, "a": ev.market_was or "—", "b": ev.market_now or "—", "m": ev.market_now or "—",
            "p": _num(ev.now) if ev.now is not None else "—", "cur": alertcard.CUR if ev.cur == "TON" else ev.cur}
    line = t(lang, "tg_sold_np" if k == "sold" and ev.now is None else f"tg_{k}", **args)
    big = {"drop": pct, "rise": pct, "move": "MOVED", "sold": "SOLD", "gone": "OFF SALE", "back": "BACK",
           "burned": "BURNED"}[k]
    words = (lang or "en") in alertcard.CARD_LANGS
    what = t(lang, f"tgc_{k}", **args) if words else ""
    mark = {"drop": "▼", "rise": "▲", "move": "➜", "sold": "✕", "gone": "⏸", "back": "↺", "burned": "🔥"}[k]
    name, _, icon = alertcard.tool_of("target")
    head = f"{icon} <b>{name} · {alertcard.collection_emoji(w['collection'])}{html.escape(gift)}</b>"
    model = (lot.model if lot else None) or (w.get("models") or [None])[0]
    bg = (lot.attributes.get("Backdrop") if lot else None) or (w.get("backdrops") or [None])[0]
    mine, _ = rarity_bits(rarity, model)
    who = ""
    if model:
        who = (f"\n\n{alertcard.model_emoji(w['collection'], model)}<b>{html.escape(model)}</b>"
               + (f" · {mine}" if mine else "") + (f" · {html.escape(bg)}" if bg else ""))
    past = sold_line(lang, model, sold)                    # 26.12: и у цели видно, за сколько такие продают
    where = f"\n\n💎 <b>{_num(lot.price_ton)} {args['cur']}</b> · {lot.marketplace.value}" if lot else ""
    return f"{head}{who}{where}\n<blockquote>{mark} {html.escape(line)}</blockquote>" + (f"\n{past}" if past else ""), big, what


def _market(value: str | None) -> Marketplace:
    try:
        return Marketplace(value)
    except ValueError:
        return Marketplace.GETGEMS


async def _send(w: dict, gift: str, ev: Event, lot: NFTListing | None, last: Seen, now: float) -> bool:
    """Одно сообщение о событии цели. False — писать некуда (бот заблокирован)."""
    per_watch, per_user = await asyncio.to_thread(watches.messages_last_hour, w["user_id"], w["id"], now)
    if per_watch >= MAX_PER_WATCH_HOUR or per_user >= MAX_PER_USER_HOUR:
        return True
    try:
        rarity = await redis.hgetall(f"nft:rarity:{w['collection']}")
    except Exception:
        rarity = {}
    model = (lot.model if lot else None) or (w.get("models") or [None])[0]
    backdrop = (lot.attributes.get("Backdrop") if lot else None) or (w.get("backdrops") or [None])[0]
    sold = []
    if model:
        with suppress(Exception):
            sold = await alert_send.recent_sales(w["collection"], model, backdrop)
    caption, big, what = _text(w, gift, ev, lot, rarity, sold)
    if lot:
        await alert_send.remember_lot(lot, w["collection"])     # «Открыть в Overwatch» — на этот лот
    payload = {"chat_id": w["user_id"], "parse_mode": "HTML", "reply_markup": _buttons(w, lot), "caption": caption}
    card = None
    try:
        shown = lot or NFTListing(uid="", name=gift, collection_name=w["collection"], collection_address="",
                                  nft_address=last.addr or "", price_nano=0, price_ton=last.price or Decimal(0),
                                  price_usd=None, marketplace=_market(last.market), listing_url="", image_url=None,
                                  fetched_at=now, model=(w.get("models") or [None])[0],
                                  attributes={"Backdrop": b} if (b := (w.get("backdrops") or [None])[0]) else {})
        image = await alertcard.gift_image(alertcard.lot_image_ref(shown))
        card = await asyncio.to_thread(alertcard.render_lot, alertcard.Card("target", big, what, [_card_lot(w, shown, image)]))
    except Exception as e:
        log.warning(f"карточка TARGET {w['id']}: {type(e).__name__}: {e!r}")
    await alert_send._pace(w["user_id"])
    r = await alert_send._bot_photo(payload, card) if card else {"ok": False, "error_code": 400}
    if not r.get("ok") and r.get("error_code") == 400:            # без карточки — текстом
        text = payload.pop("caption")
        r = await alert_send._bot("sendMessage", {**payload, "text": text})
    if r.get("error_code") == 403:
        await asyncio.to_thread(watches.block_user, w["user_id"])
        return False
    if not r.get("ok"):
        log.warning(f"TARGET {w['id']}: {r.get('error_code')} {r.get('description')}")
        return True
    await asyncio.to_thread(watches.log_message, w["user_id"], w["id"], now)
    await asyncio.to_thread(watches.hit, w["id"], 1)
    price = ev.now if ev.now is not None else ev.was
    await asyncio.to_thread(watches.log_hits, w["id"], w["user_id"],
                            [(gift, float(price or 0), (lot.marketplace.value if lot else ev.market_was) or "",
                              lot.listing_url if lot else "")], now)
    return True


_OFF = object()     # прямая проверка: лота нет в продаже


async def _look(w: dict, gift: str, prev: Seen | None, lot: NFTListing | None, now: float):
    """Прямая проверка лота цели (шаг 6). → (лот с ценой прямо сейчас | _OFF | None — не проверяли,
    снят ли он точно). Только у целей на GetGems / MRKT / Portals в TON, раз в FAST_EVERY."""
    if not (prev and prev.on and prev.addr and prev.cur == "TON" and prev.market in markets.MIRRORED_NAMES):
        return None, False
    base = lot if lot is not None and lot.nft_address == prev.addr else None
    if lot is not None and base is None:
        return None, False                       # подарок уже на другом маркете — это видно и так
    if not _fast_due(w["id"], now):
        return None, False
    ghost = base or NFTListing(
        uid=f"getgems:{prev.addr}", name=gift, collection_name=w["collection"], collection_address="",
        nft_address=prev.addr, price_nano=0, price_ton=prev.price or Decimal(0), price_usd=None,
        marketplace=_market(prev.market), listing_url=f"https://getgems.io/nft/{prev.addr}", image_url=None,
        fetched_at=now, model=(w.get("models") or [None])[0])
    try:
        price = await sources.checker_for(ghost.marketplace).check(ghost)
    except Exception as e:
        log.info(f"TARGET {w['id']}: прямая проверка: {type(e).__name__}")
        return None, False
    if price is None:
        return _OFF, True                        # на этих маркетах больше не продаётся
    p = Decimal(price)
    return replace(ghost, price_ton=p, price_nano=int(p * NANO), fetched_at=now), False


async def check(w: dict, name: str, lots: list[NFTListing], col_addr: str, verify, now: float) -> None:
    """Одна проверка цели. verify(lots) → (ok, failed, later) — общая проверка лотов слежки
    (watcher._verify): перепроверяем, только когда собираемся о чём-то написать."""
    p = w.get("params") or {}
    gift = p.get("name") or ""
    key = f"target:{w['id']}"
    prev = Seen.load(json.loads(await asyncio.to_thread(watches.meta_get, key) or "null"))
    lot = locate(lots + await watch_lots._telegram(w, col_addr), gift)
    looked, off = await _look(w, gift, prev, lot, now)
    if looked:
        lot = looked if looked is not _OFF else None
    if lot is not None and prev is not None and not off and looked is None and step(prev, lot)[1]:
        ok, _, later = await verify([lot])          # собираемся написать — сначала проверяем лот
        if later:
            return                                   # проверить не успели — решим в следующий раз
        lot = ok[0] if ok else None
    gone = None
    if lot is None and prev is not None and prev.on:
        gone = await _why_gone(name, prev.addr) or (("off", None) if off else None)
    state, evs = step(prev, lot, gone)
    if state != prev:
        await asyncio.to_thread(watches.meta_set, key, json.dumps(state.dump()))
    for ev in evs:
        if wanted(ev, p) and not await _send(w, gift, ev, lot, prev or state, now):
            return
    if any(ev.kind == "burned" for ev in evs):
        await asyncio.to_thread(watches.delete, w["id"], w["user_id"])
