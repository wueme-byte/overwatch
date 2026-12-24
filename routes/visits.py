"""Счётчик посетителей (stats.py)."""
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import catalog
import presence
import watches
from common import redis
from config.settings import settings
from stats import record as record_visit
from tgauth import verify_init_data

log = logging.getLogger("api")
router = APIRouter()

# 15.12.2026: куда человек доходит. Для этих событий в collection — что именно, только из списка
DETAILS = {"page": {"portfolio", "equipment", "themes", "alert"},
           "tool": set(watches.TOOLS),
           "trade": {"buy", "sell"}}
# 24.12.2026: что не вышло у приложения (lib/cloudPrefs.js) — только в журнал, не в статистику
TROUBLES = {"cloud_full", "cloud_failed"}


class Visit(BaseModel):
    event: str = Field(..., pattern="^(open|collection|page|tool|trade|trouble)$")
    collection: str | None = Field(None, max_length=100)
    # Telegram.WebApp.initData — строка, подписанная Telegram ключом нашего бота
    init_data: str | None = Field(None, max_length=4096)


@router.post("/visit")
async def visit(body: Visit, request: Request):
    """Счётчик посетителей (см. stats.py). Ошибки глотаем — статистика не должна ломать приложение.
    К4: кто зашёл, берём только из initData с верной подписью Telegram; без неё — гость по IP."""
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    user = verify_init_data(body.init_data, settings.BOT_TOKEN) if body.init_data else None
    if body.event == "trouble":
        if body.collection in TROUBLES:
            log.warning(f"приложение: настройки не сохранились в облако Telegram ({body.collection})")
        return {"ok": True}
    collection = None
    if body.event in DETAILS:
        if body.collection not in DETAILS[body.event]:
            return {"ok": True}  # незнакомое — не пишем
        collection = body.collection
    elif body.event == "collection" and body.collection:
        try:
            collection = await catalog.canon_collection(body.collection)
        except HTTPException:
            return {"ok": True}  # незнакомую коллекцию в статистику не пишем
    try:
        await record_visit(body.event, collection, user, ip, request.headers.get("user-agent"))
    except Exception as e:
        log.warning(f"visit: {type(e).__name__}: {e!r}")
    return {"ok": True}


class Here(BaseModel):
    screen: str = Field("app", max_length=20)
    detail: str | None = Field(None, max_length=100)
    init_data: str | None = Field(None, max_length=4096)


@router.post("/here")
async def here(body: Here, request: Request):
    """«Я тут» от открытого приложения раз в ~30 с (presence.py): кто сейчас в Overwatch — для «Пульта».
    Кто — только по initData с верной подписью Telegram; без неё — гость по IP. Ошибки глотаем."""
    user = verify_init_data(body.init_data, settings.BOT_TOKEN) if body.init_data else None
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")
    vid = f"tg:{int(user['id'])}" if user and user.get("id") else f"web:{ip}"
    try:
        await presence.note(redis, vid, presence.where_of(body.screen, body.detail))
    except Exception as e:
        log.warning(f"here: {type(e).__name__}: {e!r}")
    return {"ok": True}
