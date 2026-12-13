"""Внутренние адреса для процесса слежки (apilink.py, шаг 8 чек-листа уведомлений, 12.12.2026).

Слежка живёт отдельно, но загрузку коллекций и маркет Telegram делает только API —
здесь она об этом просит. Без верного X-Internal-Token — 403 (адреса видны и снаружи).
"""
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

import apilink
import catalog
import net
from common import orchestrator
from routes.listings import telegram_filtered

router = APIRouter(prefix="/internal", include_in_schema=False)


def _check(value: str | None) -> None:
    if not apilink.allowed(value):
        raise HTTPException(status_code=403, detail="Forbidden")


class LoadRequest(BaseModel):
    collection: str = Field(max_length=200)
    max_age: int | None = Field(None, ge=30, le=7200)   # с — расписание слежки (refresh.py); нет — CACHE_TTL


class TelegramRequest(BaseModel):
    collection: str = Field(max_length=200)
    col_addr: str = Field("", max_length=100)
    models: list[str] = Field(default_factory=list, max_length=200)
    backdrops: list[str] = Field(default_factory=list, max_length=200)


@router.post("/load")
async def load(body: LoadRequest, x_internal_token: str | None = Header(None)):
    """Загрузить коллекцию, если свежей копии в Redis нет; ответ — когда она там."""
    _check(x_internal_token)
    name = await catalog.canon_collection(body.collection)
    # Загрузка для слежки — фон: уступает лимит GetGems людям (net.gg_slot). Пометка ставится
    # здесь, потому что из процесса watcher контекст (net.gg_background) сюда не доходит
    # (13.12.2026: без неё слежки ночью съедали «людскую» часть лимита, коллекции открывались минутами).
    token = net.gg_background.set(True)
    try:
        await orchestrator.ensure_fresh(name, body.max_age)
    except ValueError:
        raise HTTPException(status_code=404, detail="Unknown collection") from None
    finally:
        net.gg_background.reset(token)
    return {"ok": True}


@router.post("/telegram")
async def telegram(body: TelegramRequest, x_internal_token: str | None = Header(None)):
    """Лоты маркета Telegram по моделям и фону (как в /listings)."""
    _check(x_internal_token)
    name = await catalog.canon_collection(body.collection)
    lots = await telegram_filtered(name, body.col_addr, body.models, body.backdrops)
    return [{**vars(lot), "price_ton": str(lot.price_ton),
             "price_usd": str(lot.price_usd) if lot.price_usd is not None else None,
             "marketplace": lot.marketplace.value} for lot in lots]
