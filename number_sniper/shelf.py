"""Полка: неулучшенные подарки человека, собранные по видам. Готовые к улучшению — первыми."""
import asyncio
import base64
import io
import logging
import time

from PIL import Image

import giftart
import giftnames
from common import redis

from . import bot, hunts, store

log = logging.getLogger("NumberSniper")

VIEW = "can_view_gifts_and_stars"
UPGRADE, STARS = "can_transfer_and_upgrade_gifts", "can_transfer_stars"     # нужны для настоящей охоты
PAGE = 100
MAX_PAGES = 20                # до 2000 подарков
CACHE = 30                    # с — повторный вход не дёргает Telegram
FILE_TTL = 30 * 86400
ART_SIZE = 256
_cache: dict[int, tuple[float, str, dict]] = {}


async def state(user_id: int) -> dict:
    """{"connected", "can_view", "gifts", "stars"} — что показать человеку прямо сейчас."""
    conn = await asyncio.to_thread(store.get, user_id)
    if not conn or not conn["enabled"]:
        return {"connected": False, "can_view": False, "gifts": [], "stars": 0}
    if VIEW not in conn["rights"]:
        return {"connected": True, "can_view": False, "gifts": [], "stars": 0}
    saved = _cache.get(user_id)
    if saved and saved[1] == conn["conn_id"] and time.time() - saved[0] < CACHE:
        return saved[2]
    try:
        raw, stars = await asyncio.gather(_all(conn["conn_id"]),
                                          bot.call("getBusinessAccountStarBalance", business_connection_id=conn["conn_id"]))
    except bot.BotError as e:
        log.info("подключение не отвечает: %s", e)
        if "BUSINESS_CONNECTION" in str(e).upper() or "business connection not found" in str(e).lower():
            await asyncio.to_thread(store.disable, user_id, conn["conn_id"])
            return {"connected": False, "can_view": False, "gifts": [], "stars": 0}
        raise
    kinds = group(raw)
    await _remember_art(raw)
    names = await giftnames.by_id()
    out = {"connected": True, "can_view": True, "stars": stars.get("amount", 0),
           "gifts": [{**k, "name": names.get(k["id"])} for k in kinds]}
    if len(_cache) > 500:
        _cache.clear()
    _cache[user_id] = (time.time(), conn["conn_id"], out)
    return out


async def upgraded(user_id: int, title: str, after: int) -> list[int]:
    """Номера улучшенных подарков этой коллекции у человека, выпущенные после номера after."""
    conn = await asyncio.to_thread(store.get, user_id)
    if not conn or not conn["enabled"] or VIEW not in conn["rights"]:
        return []
    raw = await _all(conn["conn_id"], exclude_limited_upgradable=True, exclude_limited_non_upgradable=True)
    unique = [g["gift"] for g in raw if g.get("type") == "unique"]
    return sorted(g["number"] for g in unique if g.get("base_name") == title and g["number"] > after)


async def _all(conn_id: str, **which) -> list[dict]:
    """Все подарки человека, по умолчанию — неулучшенные."""
    which = which or {"exclude_unique": True}
    out, offset = [], ""
    for _ in range(MAX_PAGES):
        r = await bot.call("getBusinessAccountGifts", business_connection_id=conn_id, exclude_unlimited=True,
                           limit=PAGE, offset=offset, **which)
        out += r.get("gifts", [])
        offset = r.get("next_offset")
        if not offset:
            break
    return out


async def live_state(user_id: int, gift_id: str) -> dict:
    """Свежая правда для настоящей охоты: {"conn", "allowed", "stars", "gifts": [(id, цена)]}; дешёвые подарки первыми."""
    conn = await asyncio.to_thread(store.get, user_id)
    if not conn or not conn["enabled"] or not {VIEW, UPGRADE, STARS} <= set(conn["rights"]):
        return {"conn": None, "allowed": False, "stars": 0, "gifts": []}
    raw, stars = await asyncio.gather(_all(conn["conn_id"]),
                                      bot.call("getBusinessAccountStarBalance", business_connection_id=conn["conn_id"]))
    gifts = [(g["owned_gift_id"], 0 if g.get("prepaid_upgrade_star_count") else g["gift"]["upgrade_star_count"])
             for g in raw if g["gift"]["id"] == gift_id and _fits(g) and g.get("can_be_upgraded")
             and g.get("owned_gift_id") and g["gift"].get("upgrade_star_count")]
    return {"conn": conn["conn_id"], "allowed": True, "stars": stars.get("amount", 0), "gifts": sorted(gifts, key=lambda g: g[1])}


def _fits(g: dict) -> bool:
    """Обычный подарок с тиражом. Номер, закреплённый аукционом, выбрать нельзя — такие не берём."""
    return g.get("type") == "regular" and bool((g.get("gift") or {}).get("total_count")) and not g.get("unique_gift_number")


def group(raw: list[dict]) -> list[dict]:
    """Подарки → виды: сколько штук и готов ли."""
    kinds: dict[str, dict] = {}
    for g in raw:
        if not _fits(g):
            continue
        gift = g["gift"]
        k = kinds.setdefault(gift["id"], {"id": gift["id"], "count": 0, "ready": False,
                                          "price": gift.get("star_count"), "total": gift["total_count"]})
        k["count"] += 1
        k["ready"] = k["ready"] or bool(g.get("can_be_upgraded"))
    return sorted(kinds.values(), key=lambda k: (not k["ready"], -k["count"]))


async def _remember_art(raw: list[dict]) -> None:
    files = {g["gift"]["id"]: ((g["gift"].get("sticker") or {}).get("thumbnail") or {}).get("file_id")
             for g in raw if g.get("gift")}
    for gift_id, file_id in files.items():
        if file_id:
            await redis.setex(f"ns:file:{gift_id}", FILE_TTL, file_id)


async def _drawn(gift_id: int) -> bytes | None:
    raw = await giftart._get(f"{giftart.CDN}/originals/{gift_id}/Original.png")

    def small() -> bytes:
        img, out = Image.open(io.BytesIO(raw)).convert("RGBA"), io.BytesIO()
        img.thumbnail((ART_SIZE, ART_SIZE))
        img.save(out, "WEBP", quality=88)
        return out.getvalue()
    return await asyncio.to_thread(small) if raw else None


async def art(gift_id: int) -> bytes | None:
    """Картинка вида подарка (webp): с чьей-то полки, а у открытых коллекций — и из общего справочника."""
    ready = await redis.get(f"ns:art:{gift_id}")
    if ready:
        return base64.b64decode(ready)
    file_id = await redis.get(f"ns:file:{gift_id}")
    if not file_id and str(gift_id) not in hunts.counters:
        return None
    data = await bot.download(file_id) if file_id else await _drawn(gift_id)
    if not data:
        return None
    await redis.setex(f"ns:art:{gift_id}", FILE_TTL, base64.b64encode(data).decode())
    return data
