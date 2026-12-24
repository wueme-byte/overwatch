"""Общая картинка всех моделей коллекции (спрайт) — одна на коллекцию.

Зачем: экран выбора моделей показывает сразу 50–170 иконок. По одной они грузятся
долго и тяжело: у GetGems иконка ~5 КБ, но есть не у всех моделей (у новых и
крафтовых часто нет), а запасной источник cdn.changes.tg отдаёт PNG ~300 КБ.
На 100 моделей это могло быть 10–30 МБ. Сервер один раз скачивает всё, уменьшает
и склеивает в одну webp-картинку ~100–300 КБ — телефон делает 1 запрос и кэширует.

Как устроено:
- sprites_loop() — фон: после старта API по очереди собирает картинки всех коллекций,
  дальше раз в 6 часов дособирает новые (новые модели, новые коллекции) — так никто
  не застаёт «первое открытие»;
- sprite_info() — по списку моделей коллекции: готовая картинка есть → её описание
  (url, размер клетки, номер клетки каждой модели); нет → запускает сборку в фоне
  и отвечает ready=False (фронт пока показывает иконки по одной, как раньше);
- имя файла содержит отпечаток списка моделей: появилась новая модель — отпечаток
  другой, картинка пересоберётся сама; старый файл удаляется после сборки новой;
- файлы на диске сервера (SPRITES_DIR, в контейнере /data/sprites) — переживают
  пересборку контейнера; браузер кэширует их навсегда (имя меняется при изменении).

Картинка самой коллекции (build_covers) — для карточек Search, лежит в /data/sprites/covers.

Крупная картинка одной модели (model_image) — для карточки «под пальцем» в радаре:
96 px из общей картинки на большом экране телефона мутные. Берём оригинал с
cdn.changes.tg (PNG ~300 КБ), уменьшаем до LARGE px (~20 КБ), храним в /data/sprites/large.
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
from redis.asyncio import Redis

import giftnames
import net
from jobs import start_once
from rarity import KEY as RARITY_KEY, DONE_MARK, apply_changes
import logging
from logsetup import rarely

log = logging.getLogger("Sprites")

DIR = Path(os.getenv("SPRITES_DIR", "/data/sprites"))
TILE = 96            # px клетки: хватает и для лупы, и для карточки «под пальцем»
COLS = 11
QUALITY = 80         # webp: Myth Masks (134 модели) — 365 КБ
ALPHA_QUALITY = 60   # прозрачный фон без потерь весил бы на треть больше, разницы на глаз нет
CONCURRENCY = 6      # одновременных скачиваний картинок
RETRY_AFTER = 600    # сборка не удалась — не чаще раза в 10 минут
MAX_IMAGE = 5 * 1024 * 1024
LOOP_START_DELAY = 60      # фон начинает через минуту после старта API
LOOP_PAUSE = 3             # между коллекциями — сервер и источники не нагружаем
COVER_PAUSE = 0.5          # между картинками коллекций
LOOP_REFRESH = 6 * 3600    # потом раз в 6 часов: новые модели и коллекции
FILE_RE = re.compile(r"^[a-z0-9-]+-[0-9a-f]{12}\.webp$")
LARGE = 256          # px крупной картинки модели
_large_jobs: dict[str, asyncio.Task] = {}

GETGEMS_ICON = "https://ddejfvww7sqtk.cloudfront.net/images/attrs/{address}/{b64}.webp"
CHANGES_PNG = "https://cdn.changes.tg/gifts/models/{gift}/png/{model}.png"

COVER = 256          # px картинки коллекции: карточка Search 82 px, на экране телефона ×3
COVER_RE = re.compile(r"^[a-z0-9-]+-[0-9a-f]{12}\.webp$")
_covers: dict[str, str] | None = None       # коллекция → имя файла картинки (COVERS_INDEX)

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

    _start_build(collection, address, gift, models)
    return {"ready": False}


def _start_build(collection: str, address: str, gift: str, models: list[str]) -> asyncio.Task | None:
    """Сборка в фоне; одна на картинку, даже если просят сразу несколько."""
    key = _paths(collection, models)[0].name
    if key not in _building and time.time() - _failed_at.get(key, 0) < RETRY_AFTER:
        return None                     # недавно не вышло — не долбим источники
    return start_once(_building, key, lambda: _build(collection, address, gift, models))


async def _collection_models(redis: Redis, collection: str, gift: str | None) -> list[str]:
    """Все модели коллекции — из редкости (тот же список, что видит /models/sprite)."""
    known = await redis.hgetall(RARITY_KEY.format(collection))
    if DONE_MARK not in known and gift:
        known = await apply_changes(redis, collection, gift, known)
    return sorted({m for m in known if not m.startswith("__")})


async def prebuild_all(redis: Redis, collections: list[dict]) -> int:
    """Собрать недостающие картинки всех коллекций, по одной. Возвращает, сколько собрано."""
    built = 0
    session = net.session()
    try:
        by_norm = await giftnames.fetch_gift_names(session)
    except Exception as e:
        log.warning(f"changes.tg gifts: {e}")
        by_norm = {}
    for col in collections:
        name, address = col.get("name", ""), col.get("address", "")
        if not name or not address:
            continue
        try:
            gift = await giftnames.resolve(session, by_norm, name, address)
            models = await _collection_models(redis, name, gift)
            if not models or _paths(name, models)[1].is_file():
                continue
            task = _start_build(name, address, gift or "", models)
            if task is not None:
                await task
                built += 1
        except Exception as e:
            log.warning(f"{name}: {type(e).__name__}: {e}")
        await asyncio.sleep(LOOP_PAUSE)
    return built


async def sprites_loop(redis: Redis, get_collections) -> None:
    await asyncio.sleep(LOOP_START_DELAY)
    while True:
        try:
            cols = await get_collections()
            covers = await build_covers(cols)
            n = await prebuild_all(redis, cols)
            log.info(f"prebuilt {n}, covers {covers}, collections {len(cols)}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning(f"loop error: {type(e).__name__}: {e!r}")
        await asyncio.sleep(LOOP_REFRESH)


def _covers_index() -> dict[str, dict]:
    try:
        return json.loads((DIR / "covers" / "index.json").read_text())
    except (OSError, ValueError):
        return {}


def cover_url(collection: str) -> str | None:
    """Лёгкая картинка коллекции (webp ~10 КБ вместо PNG 60–100 КБ); ещё не собрана — None."""
    global _covers
    if _covers is None:
        _covers = {name: c["file"] for name, c in _covers_index().items()}
    name = _covers.get(collection)
    return f"/collections/image/{name}" if name else None


def cover_path(name: str) -> Path | None:
    p = DIR / "covers" / name
    return p if COVER_RE.match(name) and p.is_file() else None


async def build_covers(collections: list[dict]) -> int:
    """Собрать картинки коллекций, которых нет или у которых сменился источник, по одной с паузой.
    В имени файла — отпечаток картинки: телефон хранит её сколько угодно, новая придёт под новым именем.
    Прежний файл остаётся: список коллекций со старой ссылкой ещё может быть открыт у человека."""
    global _covers
    folder, index, built = DIR / "covers", _covers_index(), 0
    for col in collections:
        name, src = col.get("name"), col.get("image")
        old = index.get(name) or {}
        if not name or not src or (old.get("src") == src and (folder / old["file"]).is_file()):
            continue
        data = await _download(net.session(), src)
        try:
            out = await asyncio.to_thread(_shrink, data, COVER) if data else None
        except Exception as e:
            log.warning(f"{name}: cover: {type(e).__name__}: {e}")
            out = None
        if out:
            file = f"{_slug(name)}-{hashlib.sha1(out).hexdigest()[:12]}.webp"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / file).write_bytes(out)
            index[name] = {"src": src, "file": file}
            tmp = folder / "index.tmp"
            tmp.write_text(json.dumps(index, ensure_ascii=False))
            tmp.replace(folder / "index.json")
            _covers = {n: c["file"] for n, c in index.items()}
            built += 1
        await asyncio.sleep(COVER_PAUSE)
    return built


async def _download(session: aiohttp.ClientSession, url: str) -> bytes | None:
    try:
        async with session.get(url, headers=net.BROWSER_UA, timeout=aiohttp.ClientTimeout(total=20)) as resp:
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
    except Exception as e:
        rarely(log, "иконка модели", e)
        return None


async def _fetch_icons(address: str, gift: str, models: list[str]) -> list[bytes | None]:
    """Иконка каждой модели: GetGems (лёгкая webp), нет — cdn.changes.tg (большой PNG)."""
    sem = asyncio.Semaphore(CONCURRENCY)

    async def one(session, model: str) -> bytes | None:
        async with sem:
            b64 = base64.b64encode(model.encode()).decode()
            data = await _download(session, GETGEMS_ICON.format(address=address, b64=b64))
            if data is None and gift:
                # у changes.tg в имени прямой апостроф: «Durov's Cap», а не «Durov’s Cap»
                data = await _download(session, CHANGES_PNG.format(
                    gift=quote(gift), model=quote(model.replace("’", "'"))))
            return data

    session = net.session()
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


async def model_image(collection: str, address: str, gift: str, model: str) -> Path | None:
    """Крупная картинка модели: готовая — сразу, нет — скачать один раз (параллельные
    запросы одной и той же ждут одну загрузку). None — источник не отдал картинку."""
    path = DIR / "large" / _slug(collection) / f"{hashlib.sha1(f'{LARGE}|{model}'.encode()).hexdigest()[:16]}.webp"
    if path.is_file():
        return path
    key = str(path)
    return await asyncio.shield(start_once(_large_jobs, key, lambda: _build_large(path, address, gift, model)))


async def _build_large(path: Path, address: str, gift: str, model: str) -> Path | None:
    session = net.session()
    # оригинал changes.tg крупный; иконка GetGems (128 px) — запасной вариант
    data = None
    if gift:
        data = await _download(session, CHANGES_PNG.format(gift=quote(gift), model=quote(model.replace("’", "'"))))
    if data is None:
        b64 = base64.b64encode(model.encode()).decode()
        data = await _download(session, GETGEMS_ICON.format(address=address, b64=b64))
    if data is None:
        return None
    try:
        out = await asyncio.to_thread(_shrink, data)
    except Exception as e:
        log.warning(f"{model}: large image: {type(e).__name__}: {e}")
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(out)
    tmp.replace(path)
    return path


def _shrink(data: bytes, size: int = LARGE) -> bytes:
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGBA")
        im.thumbnail((size, size), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, "WEBP", quality=85, alpha_quality=80, method=6)
        return out.getvalue()
