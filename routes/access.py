"""Технические работы (11.12.2026): кому сейчас открыто приложение.

MAINTENANCE=1 в .env сервера — открыто только MAINTENANCE_USERS (по умолчанию владелец),
остальные видят экран «идут технические работы». Кто ты — только по initData с верной
подписью Telegram: свой ID в коде сайта не светим, подделать нельзя.
Выключить — убрать MAINTENANCE из .env и перезапустить api (сайт пересобирать не нужно).
"""
from fastapi import APIRouter
from pydantic import BaseModel, Field

from config.settings import settings
from routes.status import is_admin
from tgauth import verify_init_data

router = APIRouter()


class AccessRequest(BaseModel):
    init_data: str | None = Field(None, max_length=4096)


@router.post("/access")
async def access(body: AccessRequest):
    # admin — показать владельцу кнопку экрана состояния (routes/status.py, 13.12.2026)
    admin = is_admin(body.init_data)
    if not settings.MAINTENANCE:
        return {"open": True, "admin": admin}
    user = verify_init_data(body.init_data, settings.BOT_TOKEN) if body.init_data else None
    if not user and settings.HQ_DEV_USER:          # локальная разработка без Telegram
        user = {"id": settings.HQ_DEV_USER}
    return {"open": bool(user and user["id"] in settings.MAINTENANCE_USERS), "maintenance": True, "admin": admin}
