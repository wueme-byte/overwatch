"""Слежки «Следить» (watches.py): создать, список, включить/выключить, удалить.

Кто ты — только по initData с верной подписью Telegram (как /hq). Без неё — 401.
Все запросы — POST: initData передаётся в теле, а не в адресе (адреса пишутся в логи nginx).
"""
import asyncio
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import catalog
import watcher
import watches
from config.settings import settings
from stats import verify_init_data

router = APIRouter()


class Auth(BaseModel):
    # Telegram.WebApp.initData: по подписи узнаём, чьи это слежки
    init_data: str | None = Field(None, max_length=4096)


class NewWatch(Auth):
    collection: str = Field(..., max_length=100)
    models: list[str] = Field(default_factory=list, max_length=50)
    backdrops: list[str] = Field(default_factory=list, max_length=50)
    markets: list[str] = Field(default_factory=lambda: list(watches.MARKETS), max_length=5)
    mode: str = Field(..., pattern="^(cheaper|price|any)$")
    price: float | None = Field(None, gt=0, lt=1_000_000)   # только для mode=price


class WatchState(Auth):
    active: bool


def _user_id(body: Auth) -> int:
    if body.init_data:
        user = verify_init_data(body.init_data, settings.BOT_TOKEN)
        if not user:
            raise HTTPException(status_code=401, detail="Open from Telegram")
        return user["id"]
    if settings.HQ_DEV_USER:          # локальная разработка без Telegram (на сервере не задан)
        return settings.HQ_DEV_USER
    raise HTTPException(status_code=401, detail="Open from Telegram")


def _clean(values: list[str]) -> list[str]:
    out = []
    for v in values:
        v = (v or "").strip()[:100]
        if v and v not in out:
            out.append(v)
    return out


@router.post("/watches/list")
async def list_watches(body: Auth):
    return {"items": await asyncio.to_thread(watches.of_user, _user_id(body)),
            "max": watches.MAX_PER_USER}


@router.post("/watches")
async def create_watch(body: NewWatch):
    user_id = _user_id(body)
    name = await catalog.canon_collection(body.collection)
    models, backdrops = _clean(body.models), _clean(body.backdrops)
    markets = [m for m in watches.MARKETS if m in body.markets]
    if not markets:
        raise HTTPException(status_code=422, detail="Pick at least one market")
    price = None
    if body.mode == "price":
        if body.price is None:
            raise HTTPException(status_code=422, detail="Set your price")
        price = round(body.price, 4)
    elif body.mode == "cheaper":
        # «дешевле, чем сейчас»: порог — самый дешёвый подходящий лот прямо сейчас
        cheapest = await watcher.cheapest_now(name, models, backdrops, markets)
        price = float(cheapest) if isinstance(cheapest, Decimal) else None
    try:
        w = await asyncio.to_thread(watches.add, user_id, name, models, backdrops, markets, body.mode, price)
    except watches.LimitReached:
        raise HTTPException(status_code=409, detail=f"Up to {watches.MAX_PER_USER} watches") from None
    return w


@router.post("/watches/unblock")
async def unblock(body: Auth):
    """Человек снова разрешил сообщения в приложении — его слежки оживают (12.12)."""
    await asyncio.to_thread(watches.unblock_user, _user_id(body))
    return {"ok": True}


@router.post("/watches/{watch_id}/state")
async def set_state(watch_id: int, body: WatchState):
    if not await asyncio.to_thread(watches.set_active, watch_id, _user_id(body), body.active):
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}


@router.post("/watches/{watch_id}/delete")
async def delete_watch(watch_id: int, body: Auth):
    if not await asyncio.to_thread(watches.delete, watch_id, _user_id(body)):
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}
