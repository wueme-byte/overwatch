"""Общая картинка всех моделей коллекции (спрайт) — одна на коллекцию.

Зачем: экран выбора моделей показывает сразу 50–170 иконок. По одной они грузятся
долго и тяжело: у GetGems иконка ~5 КБ, но есть не у всех моделей (у новых и
крафтовых часто нет), а запасной источник cdn.changes.tg отдаёт PNG ~300 КБ.
На 100 моделей это могло быть 10–30 МБ. Сервер один раз скачивает всё, уменьшает
и склеивает в одну webp-картинку ~100–300 КБ — телефон делает 1 запрос и кэширует.

Как устроено:
- sprite_info() — по списку моделей коллекции: готовая картинка есть → её описание
  (url, размер клетки, номер клетки каждой модели); нет → запускает сборку в фоне
  и отвечает ready=False (фронт пока показывает иконки по одной, как раньше);
- имя файла содержит отпечаток списка моделей: появилась новая модель — отпечаток
  другой, картинка пересоберётся сама; старый файл удаляется после сборки новой;
- файлы на диске сервера (SPRITES_DIR, в контейнере /data/sprites) — переживают
  пересборку контейнера; браузер кэширует их навсегда (имя меняется при изменении).
"""
import asyncio
import base64
import hashlib
import io
import json
import math
import os
import re
import time
from pathlib import Path
from urllib.parse import quote

import aiohttp
from PIL import Image

import logging
log = logging.getLogger("Sprites")

DIR = Path(os.getenv("SPRITES_DIR", "/data/sprites"))
TILE = 96            # px клетки: хватает и для лупы, и для карточки «под пальцем»
COLS = 11
QUALITY = 80         # webp: Myth Masks (134 модели) — 365 КБ
ALPHA_QUALITY = 60   # прозрачный фон без потерь весил бы на треть больше, разницы на глаз нет
CONCURRENCY = 6      # одновременных скачиваний картинок
RETRY_AFTER = 600    # сборка не удалась — не чаще раза в 10 минут
MAX_IMAGE = 5 * 1024 * 1024
FILE_RE = re.compile(r"^[a-z0-9-]+-[0-9a-f]{12}\.webp$")

GETGEMS_ICON = "https://ddejfvww7sqtk.cloudfront.net/images/attrs/{address}/{b64}.webp"
CHANGES_PNG = "https://cdn.changes.tg/gifts/models/{gift}/png/{model}.png"

_building: dict[str, asyncio.Task] = {}
_failed_at: dict[str, float] = {}


def _slug(collection: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", collection.lower()).strip("-") or "collection"


def _version(models: list[str]) -> str:
    return hashlib.sha1(f"{TILE}|{COLS}|{QUALITY}|{ALPHA_QUALITY}|".encode() + "\n".join(models).encode()).hexdigest()[:12]


def _paths(collection: str, models: list[str]) -> tuple[Path, Path]:
    stem = f"{_slug(collection)}-{_version(models)}"
    return DIR / f"{stem}.webp", DIR / f"{stem}.json"


def file_path(name: str) -> Path | None:
    """Путь к готовой картинке по имени из url — только наши файлы, без ../ и прочего."""
    if not FILE_RE.match(name):
        return None
    p = DIR / name
    return p if p.is_file() else None


async def sprite_info(collection: str, address: str, gift: str, models: list[str]) -> dict:
    """{"ready": True, "url", "tile", "cols", "rows", "models": {имя: клетка}, "missing": [...]}
    или {"ready": False} — тогда сборка уже идёт в фоне."""
    models = sorted({m for m in models if m})
    if not models:
        return {"ready": False}
    webp, meta = _paths(collection, models)
    if meta.is_file() and webp.is_file():
        return {"ready": True, **json.loads(meta.read_text())}

    key = webp.name
    task = _building.get(key)
    recently_failed = time.time() - _failed_at.get(key, 0) < RETRY_AFTER
    if (task is None or task.done()) and not recently_failed:
        task = asyncio.ensure_future(_build(collection, address, gift, models))
        _building[key] = task
        task.add_done_callback(lambda t: _building.pop(key, None))
    return {"ready": False}


async def _download(session: aiohttp.ClientSession, url: str) -> bytes | None:
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            if resp.status != 200 or (resp.content_length or 0) > MAX_IMAGE:
                return None
            # читаем до конца (content.read(n) отдаёт лишь то, что уже пришло — картинка
            # оказывалась обрезанной), но не больше MAX_IMAGE
            chunks, size = [], 0
            async for chunk in resp.content.iter_chunked(64 * 1024):
                size += len(chunk)
                if size > MAX_IMAGE:
                    return None
                chunks.append(chunk)
            return b"".join(chunks) or None
    except Exception:
        return None


async def _fetch_icons(address: str, gift: str, models: list[str]) -> list[bytes | None]:
    """Иконка каждой модели: GetGems (лёгкая webp), нет — cdn.changes.tg (большой PNG)."""
    sem = asyncio.Semaphore(CONCURRENCY)
    headers = {"User-Agent": "Mozilla/5.0"}

    async def one(session, model: str) -> bytes | None:
        async with sem:
            b64 = base64.b64encode(model.encode()).decode()
            data = await _download(session, GETGEMS_ICON.format(address=address, b64=b64))
            if data is None and gift:
                # у changes.tg в имени прямой апостроф: «Durov's Cap», а не «Durov’s Cap»
                data = await _download(session, CHANGES_PNG.format(
                    gift=quote(gift), model=quote(model.replace("’", "'"))))
            return data

    async with aiohttp.ClientSession(headers=headers) as session:
        icons = await asyncio.gather(*(one(session, m) for m in models))
        # сеть иногда сбоит — не скачавшиеся пробуем ещё раз
        for i, m in enumerate(models):
            if icons[i] is None:
                icons[i] = await one(session, m)
        return icons


def compose(icons: list[bytes | None]) -> tuple[bytes, list[int]]:
    """Склеить иконки в сетку COLS×rows по TILE px. Возвращает (webp, номера неудавшихся)."""
    rows = max(1, math.ceil(len(icons) / COLS))
    sheet = Image.new("RGBA", (COLS * TILE, rows * TILE), (0, 0, 0, 0))
    missing = []
    for i, data in enumerate(icons):
        if data is None:
            missing.append(i)
            continue
        try:
            with Image.open(io.BytesIO(data)) as im:
                im = im.convert("RGBA")
                im.thumbnail((TILE, TILE), Image.LANCZOS)
                x = (i % COLS) * TILE + (TILE - im.width) // 2
                y = (i // COLS) * TILE + (TILE - im.height) // 2
                sheet.paste(im, (x, y), im)
        except Exception:
            missing.append(i)
    out = io.BytesIO()
    sheet.save(out, "WEBP", quality=QUALITY, alpha_quality=ALPHA_QUALITY, method=6)
    return out.getvalue(), missing


async def _build(collection: str, address: str, gift: str, models: list[str]) -> None:
    webp, meta = _paths(collection, models)
    started = time.time()
    try:
        icons = await _fetch_icons(address, gift, models)
        data, missing_idx = await asyncio.to_thread(compose, icons)
        if len(missing_idx) == len(models):
            raise RuntimeError("ни одной картинки не скачалось")
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = webp.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(webp)
        info = {"url": f"/models/sprite/{webp.name}", "tile": TILE, "cols": COLS,
                "rows": max(1, math.ceil(len(models) / COLS)),
                "models": {m: i for i, m in enumerate(models)},
                "missing": [models[i] for i in missing_idx]}
        meta.write_text(json.dumps(info, ensure_ascii=False))
        # прежние картинки ЭТОЙ коллекции больше не нужны (точное имя: «pet-…» не задевает «pet-snakes-…»)
        own = re.compile(rf"^{re.escape(_slug(collection))}-[0-9a-f]{{12}}\.(webp|json)$")
        for old in DIR.iterdir():
            if own.match(old.name) and old.stem != webp.stem:
                old.unlink(missing_ok=True)
        log.info(f"{collection}: {len(models)} models, {len(data) // 1024} KB, "
                 f"missing {len(missing_idx)}, {time.time() - started:.1f}s")
    except Exception as e:
        _failed_at[webp.name] = time.time()
        log.warning(f"{collection}: sprite not built: {type(e).__name__}: {e}")
