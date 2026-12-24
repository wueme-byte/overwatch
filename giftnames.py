"""Имя подарка в единственном числе по имени коллекции: «Myth Masks» → «Myth Mask»,
и адрес подарка на t.me (tme_slug).

Нужно там, где адреса строятся от имени подарка: t.me/nft/MythMask-1 (supply.py),
cdn.changes.tg/gifts/models/Myth Mask/... (sprites.py).

Источник — список подарков api.changes.tg/gifts; запасной путь — имя любого лота
на GetGems («Myth Mask #94303» → «Myth Mask»).
"""
import logging
import re

import aiohttp

import net
from net import GETGEMS_API
from logsetup import rarely
from kept import Kept

log = logging.getLogger("Giftnames")


def tme_slug(name: str) -> str:
    """Имя подарка → адрес на t.me/nft: только латиница и цифры, «#» → «-».
    «Hoarse Horse #9321» → HoarseHorse-9321, «Durov’s Cap #5» → DurovsCap-5,
    «B-Day Candle» → BDayCandle. Одно правило для всего сервера и для глазика на сайте
    (07.12.2026: раньше в трёх местах убирали только пробел и прямой апостроф — у Durov’s Caps
    кривой апостроф ’, у B-Day Candle дефис; t.me на кривой адрес уводит на telegram.org,
    и live.py считал такой лот сгоревшим)."""
    return re.sub(r"[^A-Za-z0-9#]", "", name).replace("#", "-")


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("’", "'"))


async def fetch_gift_names(session: aiohttp.ClientSession) -> dict[str, str]:
    """Все подарки: норма → имя (как в ссылках t.me)."""
    async with session.get("https://api.changes.tg/gifts", timeout=aiohttp.ClientTimeout(total=15)) as resp:
        gifts: list[str] = await resp.json(content_type=None)
    return {norm(g): g for g in gifts}


async def gift_from_getgems(session: aiohttp.ClientSession, address: str) -> str | None:
    """Запасной путь: имя подарка из имени любого лота коллекции."""
    try:
        await net.gg_slot()
        async with session.get(f"{GETGEMS_API}/nfts/on-sale/{address}", params={"limit": 1},
                               headers=net.gg_headers(), timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                return None
            items = ((await resp.json()).get("response") or {}).get("items") or []
    except Exception as e:
        rarely(log, "имя подарка у GetGems", e)
        return None
    name = (items[0].get("name") or "") if items else ""
    return name.split(" #")[0].strip() if "#" in name else None


async def resolve(session: aiohttp.ClientSession, by_norm: dict[str, str], collection: str, address: str) -> str | None:
    """"Myth Masks" → "Myth Mask", "Hex Pots" → "Hex Pot", "Jingle Bells" как есть."""
    n = norm(collection)
    return by_norm.get(n) or by_norm.get(n[:-1]) or by_norm.get(n[:-2]) \
        or await gift_from_getgems(session, address)


_ids = Kept(3600, {})


async def by_id() -> dict[str, str]:
    """id вида подарка в Telegram → имя. Есть только у коллекций с открытым улучшением;
    источник не ответил — прежний список (или пустой): имя на экране не обязательно."""
    if not _ids.fresh():
        names = _ids.value
        try:
            async with net.session().get("https://cdn.changes.tg/gifts/id-to-name.json",
                                         timeout=aiohttp.ClientTimeout(total=5)) as resp:
                got = await resp.json(content_type=None) if resp.status == 200 else None
                names = got if isinstance(got, dict) and got else names
        except (TimeoutError, aiohttp.ClientError, ValueError):
            pass
        _ids.put(names)
        if not names:
            _ids.at -= 3300                      # неудача — ещё раз через 5 минут
    return _ids.value
