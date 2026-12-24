"""Экран состояния сервера (status.py) — только владельцу (ADMIN_CHAT_ID), по подписи Telegram."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import status
from common import internal_error, orchestrator, redis
from config.settings import settings
from tgauth import verify_init_data

router = APIRouter()


class StatusRequest(BaseModel):
    init_data: str | None = Field(None, max_length=4096)


def is_admin(init_data: str | None) -> bool:
    """Владелец ли это — по initData с верной подписью (или HQ_DEV_USER при разработке)."""
    user = verify_init_data(init_data, settings.BOT_TOKEN) if init_data else None
    if not user and not init_data and settings.HQ_DEV_USER:   # локально, без Telegram
        user = {"id": settings.HQ_DEV_USER}
    return bool(user and settings.ADMIN_CHAT_ID and user["id"] == settings.ADMIN_CHAT_ID)


@router.post("/status")
async def get_status(body: StatusRequest):
    if not is_admin(body.init_data):
        raise HTTPException(status_code=403, detail="Owner only")
    try:
        return await status.collect(redis, orchestrator)
    except Exception as e:
        raise internal_error(e) from e
