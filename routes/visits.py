"""Счётчик посетителей (stats.py)."""
import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import catalog
from common import redis
from config.settings import settings
from stats import record as record_visit, verify_init_data

log = logging.getLogger("api")
router = APIRouter()

class Visit(BaseModel):
    event: str = Field(..., pattern="^(open|collection)$")
    collection: str | None = Field(None, max_length=100)
    # Telegram.WebApp.initData — строка, подписанная Telegram ключом нашего бота
    init_data: str | None = Field(None, max_length=4096)


@router.post("/visit")
async def visit(body: Visit, request: Request):
    """Счётчик посетителей (см. stats.py). Ошибки глотаем — статистика не должна ломать приложение.
    К4: кто зашёл, берём только из initData с верной подписью Telegram; без неё — гость по IP."""
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    user = verify_init_data(body.init_data, settings.BOT_TOKEN) if body.init_data else None
    collection = None
    if body.event == "collection" and body.collection:
        try:
            collection = await catalog.canon_collection(body.collection)
        except HTTPException:
            return {"ok": True}  # незнакомую коллекцию в статистику не пишем
    try:
        await record_visit(redis, body.event, collection, user, ip, request.headers.get("user-agent"))
    except Exception as e:
        log.warning(f"visit: {type(e).__name__}: {e!r}")
    return {"ok": True}
