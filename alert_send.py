"""Отправка уведомлений в Telegram (13.12.2026: вынесено из watcher.py, п.2 списка улучшений):
Bot API, одна карточка на всех (кэш file_id), пауза между сообщениями одному человеку.

15.12.2026 (решение владельца, вариант B): сообщение об ОДНОМ лоте — текст и над ним превью самого
подарка от Telegram (ссылка t.me/nft/…, как в сообщениях маркетов): настоящий подарок с фоном и
символами и кнопкой «Показать подарок», а серверу нечего качать и рисовать — уходит быстрее.
Карточка Overwatch (alertcard) — для сводок о нескольких лотах и запасной путь, если превью не взяли.
"""
import asyncio
import json
import logging
import time
from collections import OrderedDict
from contextlib import suppress

import aiohttp

import alertcard
import net
import quiet
import sales
import watches
from common import redis
from config.settings import settings
from models import NFTListing
from watch_match import LotIndex
from alert_compose import CardSpec, _buttons, _caption, _card_spec, lot_ref
from giftnames import tme_slug
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env

log = logging.getLogger("Watch")

MAX_PER_WATCH_HOUR = tuning.MAX_PER_WATCH_HOUR   # сообщений в час на одну слежку
MAX_PER_USER_HOUR = tuning.MAX_PER_USER_HOUR   # сообщений в час на человека, все слежки вместе
TG_API = "https://api.telegram.org/bot{token}/{method}"


async def _quiet(payload: dict) -> dict:
    """Тихие часы человека (quiet.py, шаг 10): сообщение уходит без звука."""
    if "chat_id" in payload and "disable_notification" not in payload and await quiet.silent(payload["chat_id"]):
        return {**payload, "disable_notification": True}
    return payload


async def _bot(method: str, payload: dict) -> dict:
    if method in ("sendMessage", "sendPhoto"):
        payload = await _quiet(payload)
    url = TG_API.format(token=settings.BOT_TOKEN, method=method)
    async with net.session().post(url, json=payload) as resp:
        return await resp.json(content_type=None)


async def _bot_photo(payload: dict, image: bytes) -> dict:
    """sendPhoto с картинкой из памяти (карточка alertcard): multipart, поля — как у _bot."""
    payload = await _quiet(payload)
    form = aiohttp.FormData()
    for k, v in payload.items():
        form.add_field(k, json.dumps(v) if isinstance(v, (dict, list)) else str(v))
    form.add_field("photo", image, filename="overwatch.jpg", content_type="image/jpeg")
    url = TG_API.format(token=settings.BOT_TOKEN, method="sendPhoto")
    async with net.session().post(url, data=form, timeout=aiohttp.ClientTimeout(total=30)) as resp:
        return await resp.json(content_type=None)




# Одна карточка на всех (шаг 6, 13.12.2026): одинаковую картинку (тот же лот, те же цифры, тот же
# язык) рисуем и загружаем в Telegram один раз, дальше шлём по её file_id — мгновенно и без загрузки.
# Важно, когда за одним лотом следит много людей.
_card_ids: "OrderedDict[str, str]" = OrderedDict()   # ключ карточки → file_id в Telegram
CARD_IDS_MAX = 500


async def _render(spec: CardSpec) -> bytes:
    images = await asyncio.gather(*(alertcard.gift_image(u) for u in spec.urls))
    for c, img in zip(spec.card.lots, images, strict=True):
        c.image = img
    render = alertcard.render_lot if spec.kind == "lot" else alertcard.render_summary
    return await asyncio.to_thread(render, spec.card)


def _remember_card(key: str, r: dict) -> None:
    """Запомнить file_id карточки из ответа sendPhoto (берём самый крупный размер)."""
    photos = ((r.get("result") or {}).get("photo") or [])
    if photos:
        _card_ids[key] = photos[-1]["file_id"]
        _card_ids.move_to_end(key)
        while len(_card_ids) > CARD_IDS_MAX:
            _card_ids.popitem(last=False)


async def _send_card(payload: dict, spec: CardSpec) -> dict:
    """Карточка: уже загружали такую — по file_id; нет — рисуем, загружаем и запоминаем.
    Не вышло нарисовать — {"ok": False, "error_code": 400}: отправим по-старому."""
    fid = _card_ids.get(spec.key)
    if fid:
        r = await _bot("sendPhoto", {**payload, "photo": fid})
        if r.get("ok") or r.get("error_code") != 400:
            return r
        _card_ids.pop(spec.key, None)          # Telegram забыл картинку — загрузим заново
    try:
        image = await _render(spec)
    except Exception as e:
        log.warning(f"карточка: {type(e).__name__}: {e!r}")
        return {"ok": False, "error_code": 400, "description": "card not rendered"}
    r = await _bot_photo(payload, image)
    if r.get("ok"):
        _remember_card(spec.key, r)
    return r


def gift_link(name: str | None) -> str | None:
    """Ссылка на подарок в Telegram (t.me/nft/HoarseHorse-5774) — по ней Telegram сам покажет подарок."""
    return f"https://t.me/nft/{tme_slug(name)}" if name and "#" in name else None


async def send_gift(payload: dict, name: str | None, text: str) -> dict:
    """Текст с превью подарка от Telegram над ним (вариант B). Нет номера — {"ok": False, 400}."""
    link = gift_link(name)
    if not link:
        return {"ok": False, "error_code": 400, "description": "no gift link"}
    return await _bot("sendMessage", {**payload, "text": text, "link_preview_options": {
        "url": link, "prefer_large_media": True, "show_above_text": True}})


async def _send_plain(payload: dict, single: NFTListing | None, caption: str) -> dict:
    """Без карточки — как до 13.12: фото лота по ссылке или просто текст."""
    if single and single.image_url:
        r = await _bot("sendPhoto", {**payload, "photo": single.image_url, "caption": caption})
        if r.get("ok") or r.get("error_code") != 400:
            return r
    return await _bot("sendMessage", {**payload, "text": caption, "link_preview_options": {"is_disabled": True}})


CHAT_GAP = tuning.CHAT_GAP   # с — одному человеку не чаще (правило Telegram: ~1 сообщение в секунду в чат)
_chat_last: dict[int, float] = {}  # человек → когда ему последний раз писали (monotonic)


async def _pace(chat_id: int) -> None:
    """Подождать, если этому человеку только что писали (шаг 6: ровная отправка)."""
    wait = CHAT_GAP - (time.monotonic() - _chat_last.get(chat_id, -CHAT_GAP))
    if wait > 0:
        await asyncio.sleep(wait)
    _chat_last[chat_id] = time.monotonic()


async def remember_lot(lot: NFTListing, collection: str) -> None:
    """Что за лот стоит за кнопками сообщения: «TARGET» / «Не интересно» (бот, bot/watch_buttons.py) и
    «Открыть в Overwatch» (GET /lot/<ref> → приложение открывает этот лот). Не вышло запомнить —
    сообщение всё равно уходит (кнопки тогда скажут «лот уже не найти»)."""
    if not lot.nft_address:
        return
    try:
        await asyncio.to_thread(watches.meta_set, f"lot:{lot_ref(lot.nft_address)}", json.dumps({
            "addr": lot.nft_address, "name": lot.name, "collection": collection, "model": lot.model,
            "backdrop": lot.attributes.get("Backdrop"), "t": time.time()}, ensure_ascii=False))
    except Exception as e:
        log.warning(f"лот для кнопок {lot.name}: {type(e).__name__}")


async def _send(w: dict, lots: list[NFTListing], idx: LotIndex | None = None,
                checked: bool = False, also: list[str] | None = None) -> bool:
    """Одно сообщение о лотах слежки: один лот — текст с превью подарка от Telegram (send_gift),
    несколько — карточка (стиль B) с подписью. False — писать некуда (человек заблокировал бота)."""
    single = lots[0] if len(lots) == 1 else None
    payload = {"chat_id": w["user_id"], "parse_mode": "HTML", "reply_markup": _buttons(w, single)}
    if single:
        await remember_lot(single, w["collection"])
    sold = []
    if single and single.model:
        with suppress(Exception):
            sold = await sales.recent(redis, single.name, single.model)
    caption = _caption(w, lots, idx, checked, also, sold)
    gift = bool(single and gift_link(single.name))
    spec = None
    if not gift:
        try:
            spec = _card_spec(w, lots, idx)
        except Exception as e:
            log.warning(f"карточка слежки {w.get('id')}: {type(e).__name__}: {e!r}")
    await _pace(w["user_id"])
    for attempt in range(2):
        if gift:
            r = await send_gift(payload, single.name, caption)
            if not r.get("ok") and r.get("error_code") == 400:      # превью не взяли — карточкой, сейчас же
                log.warning(f"превью подарка {single.name}: {r.get('description')}")
                gift = False
                with suppress(Exception):
                    spec = _card_spec(w, lots, idx)
                r = await (_send_card({**payload, "caption": caption}, spec) if spec else _send_plain(payload, single, caption))
                if not r.get("ok") and r.get("error_code") == 400 and spec:
                    spec = None
                    r = await _send_plain(payload, single, caption)
        elif spec:
            r = await _send_card({**payload, "caption": caption}, spec)
            if not r.get("ok") and r.get("error_code") == 400:      # карточку не взял — по-старому
                log.warning(f"карточка слежки {w['id']} не принята: {r.get('description')}")
                spec = None
                r = await _send_plain(payload, single, caption)
        else:
            r = await _send_plain(payload, single, caption)
        if r.get("ok"):
            return True
        if r.get("error_code") == 403:
            return False
        if r.get("error_code") == 429 and attempt == 0:
            await asyncio.sleep(min(int((r.get("parameters") or {}).get("retry_after", 5)), 30))
            continue
        log.warning(f"сообщение слежки {w['id']}: {r.get('error_code')} {r.get('description')}")
        return True
    return True
