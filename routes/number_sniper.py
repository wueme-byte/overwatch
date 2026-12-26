"""Number Sniper в приложении (23.12.2026, number_sniper/): подарки, выбор номера, охота.

Открыт всем (26.12.2026, settings.NUMBER_SNIPER_OPEN), но охота у всех — репетиция. Настоящая — только людям из
settings.NUMBER_SNIPER_LIVE, через /start-live: он один ведёт к трате подарков и звёзд.
"""
import asyncio
import logging

from fastapi import APIRouter, Header, HTTPException, Path, Response
from pydantic import BaseModel, Field

import alert_send
import apilink
from config.settings import settings
from number_sniper import alert_tell, alerts, bot, hunts, numbers, shelf
from routes.watches import Auth, _user_id

log = logging.getLogger("NumberSniper")
router = APIRouter()

GIFT_ID = Field(..., pattern=r"^\d{1,20}$")
_messages: set[asyncio.Task] = set()


class GiftBody(Auth):
    gift_id: str = GIFT_ID


class PlanBody(GiftBody):
    number: int = Field(..., gt=0, le=10**7)


class StartBody(PlanBody):
    shots: int = Field(..., ge=1, le=numbers.MAX_SHOTS)


class LiveBody(StartBody):
    price: int = Field(..., ge=0, le=10**6)       # цена за подарок, которую человек видел и подтвердил


def _allowed(body: Auth) -> int:
    uid = _user_id(body)
    if not settings.SNIPER_BOT_TOKEN or not (settings.NUMBER_SNIPER_OPEN or uid in settings.NUMBER_SNIPER_USERS):
        raise HTTPException(status_code=403, detail="Not available yet")
    return uid


async def _live_state(uid: int, gift_id: str) -> dict:
    try:
        return await shelf.live_state(uid, gift_id)
    except (bot.Offline, bot.BotError) as e:
        raise HTTPException(status_code=503, detail="Telegram is not answering") from e


def _counter(gift_id: str) -> dict:
    c = hunts.counters.get(gift_id)
    if not c:
        raise HTTPException(status_code=409, detail="not_open")
    return c


def _reachable(c: dict, number: int) -> None:
    if not c["now"] < number <= c["total"]:
        raise HTTPException(status_code=409, detail="gone")


def _caught(uid: int) -> list[dict]:
    """Галерея: пойманное по-настоящему — нашей охотой или рукой человека по сигналу ALERT."""
    return sorted(hunts.caught(uid) + alerts.caught(uid), key=lambda c: -c["ended"])


def _as_if_owned(gifts: list[dict]) -> list[dict]:
    """Просмотр глазами хозяина подарка. Номер за таким сигналом не держим: в number_alerts он гость."""
    own = {g["id"] for g in gifts}
    return [{"id": c["id"], "name": c["title"], "count": 1, "ready": True, "price": None, "total": c["total"]}
            for c in hunts.opening() if c["id"] not in own] + gifts


@router.post("/number-sniper/me")
async def me(body: Auth):
    uid = _allowed(body)
    try:
        out = await shelf.state(uid)
    except (bot.Offline, bot.BotError) as e:
        raise HTTPException(status_code=503, detail="Telegram is not answering") from e
    if uid in settings.NUMBER_SNIPER_PREVIEW:
        out = out | {"gifts": _as_if_owned(out["gifts"])}
    return {**out, "hunt": await asyncio.to_thread(hunts.current, uid), "live": uid in settings.NUMBER_SNIPER_LIVE,
            "fresh": hunts.opening(),
            "practice": [],      # practice читает сайт до 26.12.2026
            "caught": await asyncio.to_thread(_caught, uid), "alerts": await asyncio.to_thread(alerts.mine, uid)}


@router.post("/number-sniper/numbers")
async def pick(body: GiftBody):
    """Счётчик коллекции: где он сейчас и сколько всего."""
    _allowed(body)
    return _counter(body.gift_id)


@router.post("/number-sniper/watch")
async def watch(body: GiftBody):
    """Терминал: где счётчик прямо сейчас. Экран спрашивает раз в секунду, пока открыт."""
    _allowed(body)
    _counter(body.gift_id)
    return hunts.watch(body.gift_id)


@router.post("/number-sniper/plan")
async def plan(body: PlanBody):
    """Шанс поймать этот номер с 1, 2, … подарками и цена. live — охота этого человека будет настоящей."""
    uid = _allowed(body)
    c = _counter(body.gift_id)
    _reachable(c, body.number)
    out = {"now": c["now"], "rate": c["rate"], "price": c["price"], "chances": numbers.chances(body.number, c["rate"]), "live": None}
    if uid in settings.NUMBER_SNIPER_LIVE:
        s = await _live_state(uid, body.gift_id)
        out["live"] = {"allowed": s["allowed"], "stars": s["stars"], "count": len(s["gifts"])}
        out["price"] = max((p for _, p in s["gifts"]), default=c["price"])
    return out


@router.post("/number-sniper/start")
async def start(body: StartBody):
    uid = _allowed(body)
    c = _counter(body.gift_id)
    _reachable(c, body.number)
    if not hunts.alive():
        raise HTTPException(status_code=503, detail="Sniper is resting")
    try:
        await asyncio.to_thread(hunts.dismiss, uid)
        return await asyncio.to_thread(hunts.start, uid, c, body.number, body.shots)
    except hunts.Busy:
        raise HTTPException(status_code=409, detail="busy") from None
    except hunts.Full:
        raise HTTPException(status_code=409, detail="full") from None


@router.post("/number-sniper/start-live")
async def start_live(body: LiveBody):
    """НАСТОЯЩАЯ охота: выбранные здесь подарки улучшатся, звёзды спишутся. Больше подтверждённого не потратим."""
    uid = _allowed(body)
    if uid not in settings.NUMBER_SNIPER_LIVE:
        raise HTTPException(status_code=403, detail="Not available yet")
    c = _counter(body.gift_id)
    _reachable(c, body.number)
    if not hunts.alive():
        raise HTTPException(status_code=503, detail="Sniper is resting")
    s = await _live_state(uid, body.gift_id)
    gifts = s["gifts"][:body.shots]
    total = sum(p for _, p in gifts)
    for bad, code in ((not s["allowed"], "rights"), (len(gifts) < body.shots, "few_gifts"),
                      (any(p > body.price for _, p in gifts), "price"), (total > s["stars"], "stars")):
        if bad:
            raise HTTPException(status_code=409, detail=code)
    live = {"conn": s["conn"], "gifts": [g for g, _ in gifts], "max_price": body.price, "max_stars": total,
            "chance": numbers.chances(body.number, c["rate"])[body.shots - 1]}
    try:
        await asyncio.to_thread(hunts.dismiss, uid)
        return await asyncio.to_thread(hunts.start, uid, c, body.number, body.shots, live)
    except hunts.Busy:
        raise HTTPException(status_code=409, detail="busy") from None
    except hunts.Taken:
        raise HTTPException(status_code=409, detail="taken") from None
    except hunts.Full:
        raise HTTPException(status_code=409, detail="full") from None


@router.post("/number-sniper/hunt")
async def hunt(body: Auth):
    uid = _allowed(body)
    return {"hunt": await asyncio.to_thread(hunts.current, uid), "alive": hunts.alive()}


@router.post("/number-sniper/stop")
async def stop(body: Auth):
    """Остановить идущую охоту."""
    await asyncio.to_thread(hunts.stop, _allowed(body))
    return {"ok": True}


@router.post("/number-sniper/dismiss")
async def dismiss(body: Auth):
    """Итог посмотрели — больше не показывать."""
    await asyncio.to_thread(hunts.dismiss, _allowed(body))
    return {"ok": True}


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


# ── снайпер (служба gift-watch на этом же сервере) ──
class Counter(BaseModel):
    id: str = GIFT_ID
    title: str = Field(..., max_length=100)
    slug: str = Field(..., pattern=r"^[A-Za-z0-9]{1,60}$")
    now: int = Field(..., ge=0)               # 0 — улучшение открыли, но номеров ещё нет
    total: int = Field(..., gt=0)
    price: int = Field(..., ge=0)
    rate: float = Field(..., ge=0)
    until: float | None = None                # цена ещё падает: до какого времени и до скольких звёзд
    floor: int | None = Field(None, ge=0)


class Report(BaseModel):
    id: int
    status: str = Field(..., pattern="^(active|hit|miss|passed|failed)$")
    now: int = Field(..., ge=0)
    rate: float = Field(0, ge=0)
    numbers: list[int] = Field(default_factory=list, max_length=numbers.MAX_SHOTS)
    spent: int = Field(0, ge=0)
    why: str = Field("", pattern="^(refused|unsure)?$")


class Live(BaseModel):
    gift_id: str = GIFT_ID
    now: int = Field(..., gt=0)
    rate: float = Field(0, ge=0)


class Seen(BaseModel):
    gift_id: str = GIFT_ID
    now: int = Field(..., ge=0)
    rate: float = Field(0, ge=0)


class SyncBody(BaseModel):
    hunts: list[Report] = Field(default_factory=list, max_length=100)
    counters: list[Counter] | None = Field(None, max_length=1000)
    live: list[Live] = Field(default_factory=list, max_length=20)
    alerts: list[Seen] = Field(default_factory=list, max_length=1000)


@router.post("/internal/number-sniper/sync", include_in_schema=False)
async def sync(body: SyncBody, x_internal_token: str | None = Header(None)):
    if not apilink.allowed(x_internal_token):
        raise HTTPException(status_code=403, detail="Forbidden")
    orders, done = await asyncio.to_thread(hunts.sync, [r.model_dump() for r in body.hunts],
                                           [c.model_dump() for c in body.counters] if body.counters else None,
                                           [r.model_dump() for r in body.live])
    for h in done:                               # не ждём Telegram: снайпер должен получить ответ сразу
        t = asyncio.create_task(_tell(h))
        _messages.add(t)
        t.add_done_callback(_messages.discard)
    wanted, news = await asyncio.to_thread(alerts.sync, [r.model_dump() for r in body.alerts])
    alert_tell.spread(news)
    return orders | {"alerts": wanted}


def end_text(h: dict) -> str:
    if h.get("live"):
        return _live_text(h)
    what = {"hit": "Cracked! You would have it.", "miss": "Missed this time. Your gifts would get "
            + ", ".join(f"#{n}" for n in h["numbers"]) + ".",
            "passed": "The number went by before we could shoot.", "failed": "Something broke, please start again."}[h["status"]]
    return f"🔐 NUMBER SNIPER · PRACTICE\n{h['title']} #{h['number']}\n{what}\nNothing was spent."


def _live_text(h: dict) -> str:
    got = ", ".join(f"#{n}" for n in h["numbers"])
    what = {"hit": f"Caught! It is in your gifts. You got {got}.", "miss": f"Missed this time. You got {got}.",
            "passed": "The number went by and we did not shoot.",
            "failed": {"refused": "Telegram refused the upgrade.",
                       "unsure": "Telegram did not confirm the upgrade. Please check your gifts and Stars."}.get(
                           h["why"], "Something broke before the shot, please start again.")}[h["status"]]
    end = "" if h["why"] == "unsure" else f"\nSpent: {h['spent']} Stars." if h["numbers"] else "\nNothing was spent."
    return f"🔐 NUMBER SNIPER\n{h['title']} #{h['number']}\n{what}{end}"


async def _tell(h: dict) -> None:
    try:
        await alert_send._bot("sendMessage", {"chat_id": h["user_id"], "text": end_text(h)})
    except Exception as e:
        log.warning("итог охоты %s не отправлен: %s", h["id"], type(e).__name__)
