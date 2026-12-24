"""Штаб (Portfolio): подарки из профиля пользователя — только по подписи Telegram.
Плюс «поделиться портфелем» (14.12.2026): карточка sharecard → подготовленное сообщение Telegram."""
import asyncio
import base64
import logging
import secrets

import aiohttp
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

import hq
import net
import sharecard
from alert_compose import APP_LINK
from common import internal_error, orchestrator, redis
from config import tuning
from config.settings import settings
from tgauth import verify_init_data

log = logging.getLogger("api")
SHARE_TTL = 6 * 3600        # столько живёт картинка: Telegram забирает её, когда человек отправляет
SHARE_GAP = 8               # с — не чаще одной карточки на человека

router = APIRouter()

class HqRequest(BaseModel):
    # Telegram.WebApp.initData: по подписи узнаём, чей это штаб
    init_data: str | None = Field(None, max_length=4096)


@router.post("/hq")
async def get_hq(body: HqRequest):
    """Штаб — подарки из профиля пользователя (hq.py). Только по initData с верной подписью;
    пока бета — только для settings.HQ_USERS. Главная по ответу решает, показывать ли
    вход в штаб: 401/403 — плашки нет."""
    if body.init_data:
        user = verify_init_data(body.init_data, settings.BOT_TOKEN)
        if not user:
            raise HTTPException(status_code=401, detail="Open from Telegram")
        user_id = user["id"]
        if not hq.allowed(user_id):
            raise HTTPException(status_code=403, detail="Not available yet")
    elif settings.HQ_DEV_USER:       # локальная разработка без Telegram (на сервере не задан)
        user_id = settings.HQ_DEV_USER
    else:
        raise HTTPException(status_code=401, detail="Open from Telegram")
    try:
        return await hq.get_hq(redis, user_id, orchestrator)
    except hq.NotStarted:
        # не ошибка сервера: человеку надо один раз нажать Start в боте (приложение покажет кнопку)
        raise HTTPException(status_code=409, detail="start_bot") from None
    except Exception as e:
        raise internal_error(e) from e


def _who(body: HqRequest) -> dict:
    """Кто просит: по подписи Telegram (как /hq); локально — HQ_DEV_USER."""
    if body.init_data:
        user = verify_init_data(body.init_data, settings.BOT_TOKEN)
        if not user:
            raise HTTPException(status_code=401, detail="Open from Telegram")
        if not hq.allowed(user["id"]):
            raise HTTPException(status_code=403, detail="Not available yet")
        return user
    if settings.HQ_DEV_USER:
        return {"id": settings.HQ_DEV_USER, "username": "dev"}
    raise HTTPException(status_code=401, detail="Open from Telegram")


def _caption(p: sharecard.Portfolio) -> str:
    total = f"{p.total:,.0f}".replace(",", " ")
    ch = ""
    if p.change_pct is not None:
        ch = f" · {'+' if p.change_pct >= 0 else '−'}{abs(p.change_pct):.2f}% in 7 days"
    return f"💎 My Telegram gifts: {total} GRAM{ch}\nHow much are yours worth? 👇"


async def _upload(uid: int, jpg: bytes) -> str | None:
    """Загрузить карточку в Telegram и получить file_id: отправляем её человеку в чат с ботом без звука
    и сразу удаляем. По ссылке (photo_url) Telegram в отправленном сообщении показывал картинку
    с серым низом (14.12.2026) — уже загруженная приходит целой. Не вышло — None."""
    base = f"https://api.telegram.org/bot{settings.BOT_TOKEN}/"
    form = aiohttp.FormData()
    form.add_field("chat_id", str(uid))
    form.add_field("disable_notification", "true")
    form.add_field("photo", jpg, filename="overwatch.jpg", content_type="image/jpeg")
    try:
        async with net.session().post(base + "sendPhoto", data=form, timeout=aiohttp.ClientTimeout(total=30)) as r:
            ans = await r.json(content_type=None)
        if not ans.get("ok"):
            log.info(f"share upload: {ans.get('description')}")
            return None
        msg = ans["result"]
        async with net.session().post(base + "deleteMessage", json={"chat_id": uid, "message_id": msg["message_id"]}) as r:
            await r.read()
        return msg["photo"][-1]["file_id"]
    except Exception as e:
        log.warning(f"share upload: {type(e).__name__}: {e!r}")
        return None


@router.post("/hq/share")
async def share(body: HqRequest):
    """Поделиться портфелем: рисуем карточку (sharecard), кладём её по случайной ссылке
    (/share/<id>.jpg) и готовим сообщение Telegram (savePreparedInlineMessage). Приложение
    открывает по id окно «выбери чат» (WebApp.shareMessage)."""
    user = _who(body)
    uid = int(user["id"])
    if not await redis.set(f"share:gap:{uid}", "1", ex=SHARE_GAP, nx=True):
        raise HTTPException(status_code=429, detail="Too often")
    try:
        data = await hq.get_hq(redis, uid, orchestrator)
        p = await sharecard.from_hq(data, user.get("username") or user.get("first_name") or "")
        jpg = await asyncio.to_thread(sharecard.render, p)
        token = secrets.token_urlsafe(12)
        result = {"type": "photo", "id": token, "caption": _caption(p),
                  "reply_markup": {"inline_keyboard": [[{"text": "Open Overwatch", "url": APP_LINK.format(param="share"), "style": "success"}]]}}
        file_id = await _upload(uid, jpg)
        if file_id:                         # картинка уже лежит в Telegram — сообщение приходит целым
            result["photo_file_id"] = file_id
        else:                               # бот не может написать человеку — пусть Telegram скачает по ссылке
            await redis.setex(f"share:{token}", SHARE_TTL, base64.b64encode(jpg).decode())
            url = f"{tuning.PUBLIC_API_URL}/share/{token}.jpg"
            result.update(photo_url=url, thumbnail_url=url, photo_width=1080, photo_height=1080)
        api = f"https://api.telegram.org/bot{settings.BOT_TOKEN}/savePreparedInlineMessage"
        async with net.session().post(api, json={"user_id": uid, "result": result, "allow_user_chats": True,
                                                  "allow_group_chats": True, "allow_channel_chats": True}) as r:
            ans = await r.json(content_type=None)
        if not ans.get("ok"):
            raise RuntimeError(f"savePreparedInlineMessage: {ans.get('description')}")
        return {"id": ans["result"]["id"]}
    except HTTPException:
        raise
    except Exception as e:
        raise internal_error(e) from e


@router.get("/share/{token}.jpg")
async def share_image(token: str):
    """Картинка карточки — её забирает Telegram, когда человек отправляет сообщение."""
    if len(token) > 40:
        raise HTTPException(status_code=404)
    b64 = await redis.get(f"share:{token}")
    if not b64:
        raise HTTPException(status_code=404)
    return Response(base64.b64decode(b64), media_type="image/jpeg", headers={"Cache-Control": "public, max-age=3600"})
