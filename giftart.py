"""Подарок «как в Telegram» — собираем сами (15.12.2026).

Карточке уведомления нужен сам подарок: модель на своём фоне с узором из символа. У лотов GetGems и MRKT
такая картинка есть, у Portals / Fragment / маркета Telegram — нет (Fragment нашему серверу отвечает 403,
а через прокси бывает дольше 3 с). Поэтому собираем из частей с cdn.changes.tg — быстро (~0.2 с),
без прокси:
  * фон: backdrops.json — цвета центра, края и узора (радиальный градиент центр → край);
  * узор: patterns/<подарок>/png/<символ>.png — силуэт символа, красим цветом узора; ряды вперемешку,
    у центра символы крупнее и заметнее, к краям мельче и тише (как у Telegram);
  * модель: models/<подарок>/png/<модель>.png — поверх, по центру.
Части кэшируются в памяти процесса: один и тот же фон и символ качаем один раз.
"""
import asyncio
import io
import json
import logging
import math
import time
from collections import OrderedDict
from urllib.parse import quote

import aiohttp
from PIL import Image, ImageDraw

import net

log = logging.getLogger("GiftArt")

CDN = "https://cdn.changes.tg/gifts"
SIZE = 640
TIMEOUT = 4                   # с — на каждую часть
BACKDROPS_TTL = 6 * 3600
PARTS_MAX = 120               # моделей и символов держим в памяти

_backdrops: tuple[float, dict[str, dict]] | None = None
_parts: "OrderedDict[str, bytes]" = OrderedDict()


async def _get(url: str) -> bytes | None:
    try:
        async with net.session().get(url, headers=net.BROWSER_UA, timeout=aiohttp.ClientTimeout(total=TIMEOUT)) as r:
            return await r.read() if r.status == 200 else None
    except Exception as e:
        log.info(f"{url[:70]}…: {type(e).__name__}")
        return None


async def _part(url: str) -> bytes | None:
    if url in _parts:
        _parts.move_to_end(url)
        return _parts[url]
    data = await _get(url)
    if data:
        _parts[url] = data
        while len(_parts) > PARTS_MAX:
            _parts.popitem(last=False)
    return data


async def backdrop(name: str) -> dict | None:
    """Цвета фона по имени: {"centerColor": "#899288", "edgeColor": …, "patternColor": …}."""
    global _backdrops
    if _backdrops is None or time.time() - _backdrops[0] > BACKDROPS_TTL:
        raw = await _get(f"{CDN}/backdrops.json")
        if raw:
            try:
                _backdrops = (time.time(), {b["name"]: b["hex"] for b in json.loads(raw)})
            except (ValueError, KeyError, TypeError) as e:
                log.warning(f"backdrops.json: {e!r}")
    return (_backdrops[1] if _backdrops else {}).get(name)


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def compose(model_png: bytes, colors: dict, pattern_png: bytes | None = None, size: int = SIZE) -> Image.Image:
    """Собрать подарок: градиент фона, узор из символа, модель по центру."""
    c0, c1 = _rgb(colors["centerColor"]), _rgb(colors["edgeColor"])
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    reach = size * 0.75
    for i in range(64, 0, -1):            # круги от края к центру: светлее к центру
        r = reach * i / 64
        d.ellipse((size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r), fill=int(255 * i / 64))
    img = Image.composite(Image.new("RGB", (size, size), c1), Image.new("RGB", (size, size), c0), mask).convert("RGBA")
    if pattern_png:
        pat = Image.open(io.BytesIO(pattern_png)).convert("RGBA")
        color = _rgb(colors.get("patternColor") or colors["edgeColor"])
        half = size / 2
        step_x, step_y = size * 0.24, size * 0.155
        y, row = size * 0.06, 0
        while y < size:
            x = size * 0.06 + (step_x / 2 if row % 2 else 0)
            while x < size:
                near = 1 - min(1.0, math.hypot(x - half, y - half) / (half * 1.35))   # 1 — у центра, 0 — в углу
                sz = int(size * (0.058 + 0.03 * near))
                tile = pat.resize((sz, max(1, int(sz * pat.height / pat.width))), Image.LANCZOS)
                alpha = tile.getchannel("A").point(lambda a, k=0.22 + 0.33 * near: int(a * k))
                dot = Image.new("RGBA", tile.size, (*color, 0))
                dot.putalpha(alpha)
                img.alpha_composite(dot, (int(x - tile.width / 2), int(y - tile.height / 2)))
                x += step_x
            y += step_y
            row += 1
    model = Image.open(io.BytesIO(model_png)).convert("RGBA")
    side = int(size * 0.64)
    model = model.resize((side, int(side * model.height / model.width)), Image.LANCZOS)
    img.alpha_composite(model, ((size - model.width) // 2, (size - model.height) // 2))
    return img.convert("RGB")


async def gift(name: str, model: str, backdrop_name: str, symbol: str | None = None) -> Image.Image | None:
    """Подарок по названию («Hoarse Horse #5774»), модели, фону и символу. Чего-то нет — None."""
    title = name.split(" #")[0].strip()
    if not (title and model and backdrop_name):
        return None
    model_png, colors, pattern_png = await asyncio.gather(
        _part(f"{CDN}/models/{quote(title)}/png/{quote(model)}.png"),
        backdrop(backdrop_name),
        _part(f"{CDN}/patterns/{quote(title)}/png/{quote(symbol)}.png") if symbol else asyncio.sleep(0, None),
    )
    if not model_png or not colors:
        return None
    try:
        return await asyncio.to_thread(compose, model_png, colors, pattern_png)
    except Exception as e:
        log.warning(f"сборка {name}: {type(e).__name__}: {e!r}")
        return None
