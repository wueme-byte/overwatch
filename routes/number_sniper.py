"""Number Sniper в приложении: подключён ли бот и какие подарки готовы (23.12.2026, number_sniper/).

Только чтение. Кто видит — settings.NUMBER_SNIPER_USERS (по умолчанию владелец).
Перед тем как открыть всем: сообщение «улучшение открыли» пока приходит только владельцу
(gift-sniper, служба gift-watch), а окошко на экране обещает его каждому.
"""
from fastapi import APIRouter, HTTPException, Path, Response

from config.settings import settings
from number_sniper import bot, shelf
from routes.watches import Auth, _user_id

router = APIRouter()


@router.post("/number-sniper/me")
async def me(body: Auth):
    uid = _user_id(body)
    if not settings.SNIPER_BOT_TOKEN or uid not in settings.NUMBER_SNIPER_USERS:
        raise HTTPException(status_code=403, detail="Not available yet")
    try:
        return await shelf.state(uid)
    except (bot.Offline, bot.BotError) as e:
        raise HTTPException(status_code=503, detail="Telegram is not answering") from e


@router.get("/number-sniper/art/{gift_id}")
async def art(gift_id: int = Path(..., gt=0, lt=2**63)):
    """Картинка подарка — не личное, поэтому обычный <img>."""
    try:
        data = await shelf.art(gift_id) if settings.SNIPER_BOT_TOKEN else None
    except (bot.Offline, bot.BotError) as e:
        raise HTTPException(status_code=503, detail="Telegram is not answering") from e
    if not data:
        raise HTTPException(status_code=404, detail="Unknown gift")
    return Response(data, media_type="image/webp", headers={"Cache-Control": "public, max-age=604800"})
