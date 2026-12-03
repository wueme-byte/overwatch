"""Имя подарка в единственном числе по имени коллекции: «Myth Masks» → «Myth Mask».

Нужно там, где адреса строятся от имени подарка: t.me/nft/MythMask-1 (supply.py),
cdn.changes.tg/gifts/models/Myth Mask/... (sprites.py).

Источник — список подарков api.changes.tg/gifts; запасной путь — имя любого лота
на GetGems («Myth Mask #94303» → «Myth Mask»).
"""
import re

import aiohttp

from config.settings import settings

GETGEMS_API = "https://api.getgems.io/public-api/v1"


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("’", "'"))


async def fetch_gift_names(session: aiohttp.ClientSession) -> dict[str, str]:
    """Все подарки: норма → имя (как в ссылках t.me)."""
    async with session.get("https://api.changes.tg/gifts", timeout=aiohttp.ClientTimeout(total=15)) as resp:
        gifts: list[str] = await resp.json(content_type=None)
    return {norm(g): g for g in gifts}


async def gift_from_getgems(session: aiohttp.ClientSession, address: str) -> str | None:
    """Запасной путь: имя подарка из имени любого лота коллекции."""
    headers = {"Authorization": f"Bearer {settings.GETGEMS_API_KEY}"} if settings.GETGEMS_API_KEY else {}
    try:
        async with session.get(f"{GETGEMS_API}/nfts/on-sale/{address}", params={"limit": 1},
                               headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                return None
            items = ((await resp.json()).get("response") or {}).get("items") or []
    except Exception:
        return None
    name = (items[0].get("name") or "") if items else ""
    return name.split(" #")[0].strip() if "#" in name else None


async def resolve(session: aiohttp.ClientSession, by_norm: dict[str, str], collection: str, address: str) -> str | None:
    """"Myth Masks" → "Myth Mask", "Hex Pots" → "Hex Pot", "Jingle Bells" как есть."""
    n = norm(collection)
    return by_norm.get(n) or by_norm.get(n[:-1]) or by_norm.get(n[:-2]) \
        or await gift_from_getgems(session, address)
