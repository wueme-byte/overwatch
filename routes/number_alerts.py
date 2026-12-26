"""ALERT в Number Sniper (number_sniper/alerts.py): человек просит позвать его к номеру и улучшает подарок сам.

Подарки и звёзды здесь не тратятся и тратиться не могут: нужно только право смотреть.
"""
import asyncio
import logging

from fastapi import APIRouter, HTTPException
from pydantic import Field

from number_sniper import alert_tell, alert_text, alerts, bot, hunts, shelf
from routes import number_sniper as sniper
from routes.watches import Auth

log = logging.getLogger("NumberSniper")
router = APIRouter()


class AlertBody(sniper.PlanBody):
    lang: str = Field("en", max_length=5)


class CloseBody(Auth):
    id: int = Field(..., gt=0)


@router.post("/number-sniper/alert/plan")
async def plan(body: sniper.PlanBody):
    sniper._allowed(body)
    c = sniper._counter(body.gift_id)
    sniper._reachable(c, body.number)
    return {"now": c["now"], "left": body.number - 1 - c["now"], "rate": c["rate"], "price": c["price"],
            "chance": alerts.chance(body.number, c["rate"]), **hunts.falling(c)}


@router.post("/number-sniper/alert/start")
async def start(body: AlertBody):
    uid = sniper._allowed(body)
    c = sniper._counter(body.gift_id)
    sniper._reachable(c, body.number)
    if not hunts.alive():
        raise HTTPException(status_code=503, detail="Sniper is resting")
    try:                                         # номер держим только за тем, кому есть что улучшать (аудит, 26.12.2026)
        mine = (await shelf.state(uid))["gifts"]
    except (bot.Offline, bot.BotError) as e:
        raise HTTPException(status_code=503, detail="Telegram is not answering") from e
    fresh = any(c["id"] == body.gift_id for c in hunts.opening())     # только что открыли: можно ждать и до покупки подарка
    has = any(g["id"] == body.gift_id and (g["ready"] or fresh) for g in mine)
    if not has and not fresh:
        raise HTTPException(status_code=409, detail="no_gift")
    lang = body.lang if body.lang in alert_text.LANGS else "en"
    try:
        a = await asyncio.to_thread(alerts.add, uid, c, body.number, lang, not has)
    except hunts.Taken:
        raise HTTPException(status_code=409, detail="taken") from None
    except alerts.Many:
        raise HTTPException(status_code=409, detail="many") from None
    try:                                         # не можем написать человеку — сигнал бесполезен, скажем об этом сразу
        ok = (await alert_tell.say("set", a | {"user_id": uid, "lang": lang})).get("ok")
    except Exception as e:
        log.warning("сигнал %s: %s", a["id"], type(e).__name__)
        ok = False
    if not ok:
        await asyncio.to_thread(alerts.close, uid, a["id"])
        raise HTTPException(status_code=409, detail="no_chat")
    return a


@router.post("/number-sniper/alert/list")
async def items(body: Auth):
    return {"items": await asyncio.to_thread(alerts.mine, sniper._allowed(body)), "alive": hunts.alive()}


@router.post("/number-sniper/alert/close")
async def close(body: CloseBody):
    await asyncio.to_thread(alerts.close, sniper._allowed(body), body.id)
    return {"ok": True}
