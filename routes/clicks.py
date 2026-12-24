"""Переходы к покупке (clicks.py): отметка из приложения и переход из уведомления."""
import asyncio
import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

import clicks
import watches
from config.settings import settings
from tgauth import verify_init_data
from logsetup import rarely

log = logging.getLogger("api")
router = APIRouter()


class Click(BaseModel):
    market: str = Field(..., max_length=20)
    collection: str = Field("", max_length=100)
    init_data: str | None = Field(None, max_length=4096)


@router.post("/click")
async def click(body: Click):
    """Нажали на лот в приложении. Ошибки глотаем — счётчик не должен мешать человеку."""
    user = verify_init_data(body.init_data, settings.BOT_TOKEN) if body.init_data else None
    vid = f"tg:{int(user['id'])}" if user and user.get("id") else ""
    await clicks.record("app", body.market, body.collection, vid)
    return {"ok": True}


@router.get("/go")
async def go(u: str = Query(..., max_length=2000), m: str = Query("", max_length=20),
             c: str = Query("", max_length=100), w: int = Query(0)):
    """Кнопка «Открыть лот» в уведомлении: записать переход и сразу перекинуть на маркет.
    Только на адреса маркетов (clicks.ALLOWED) — иначе это была бы открытая переадресация."""
    if not clicks.safe_target(u):
        raise HTTPException(status_code=400, detail="Unknown link")
    vid = tool = ""
    if w:
        try:
            watch = await asyncio.to_thread(watches.get, w)
            if watch:
                vid, tool = f"tg:{watch['user_id']}", watch.get("tool") or "sniper"
        except Exception as e:
            rarely(log, "клик: слежка не нашлась", e)
    await clicks.record("bot", m, c, vid, tool)
    return RedirectResponse(u, status_code=302)
