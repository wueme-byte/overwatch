"""Штаб (Portfolio): подарки из профиля пользователя — только по подписи Telegram."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import hq
from common import internal_error, orchestrator, redis
from config.settings import settings
from stats import verify_init_data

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
    except Exception as e:
        raise internal_error(e) from e
