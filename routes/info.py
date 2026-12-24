"""Каталог для экранов: список коллекций, недельные линии флора, редкость моделей,
картинки моделей (радар)."""
import asyncio
import json
import logging
from contextlib import suppress

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

import catalog
import history
import sprites
from common import redis
from floor import get_all as get_floor
from rarity import model_rarity
from supply import get_all as get_supply
from warm import NEW_COLLECTIONS

log = logging.getLogger("api")
router = APIRouter()

@router.get("/rarity")
async def get_rarity(collection: str = Query(...)):
    """Редкость моделей коллекции: {"Hue Jester": "3%", ...}.
    Отдельно от /listings: первый раз собирается несколько секунд, дальше из Redis."""
    collection, listings = await catalog.listings_of(collection)
    if not listings:
        return {}
    return await model_rarity(redis, listings[0].collection_name, listings)


@router.get("/models/sprite")
async def get_model_sprite(collection: str = Query(...)):
    """Одна картинка со всеми моделями коллекции (sprites.py): {"ready": True, "url",
    "tile", "cols", "models": {модель: клетка}, ...}. Первый раз — {"ready": False},
    картинка собирается в фоне; фронт пока показывает иконки по одной."""
    collection, listings = await catalog.listings_of(collection)
    if not listings:
        return {"ready": False}
    name = listings[0].collection_name
    rarity = await model_rarity(redis, name, listings)
    models = set(rarity) | {lot.model for lot in listings if lot.model}
    address = await catalog.collection_address(name, listings)
    gift = catalog.gift_name(listings)
    return await sprites.sprite_info(name, address, gift, list(models))


@router.get("/models/image")
async def get_model_image(collection: str = Query(...), model: str = Query(..., max_length=100)):
    """Крупная картинка одной модели (256 px) — карточка «под пальцем» в радаре.
    Только модели этой коллекции: чужие имена не превращаются в запросы к источникам."""
    collection, listings = await catalog.listings_of(collection)
    if not listings:
        raise HTTPException(status_code=404, detail="Not found")
    name = listings[0].collection_name
    rarity = await model_rarity(redis, name, listings)
    if model not in rarity and model not in {lot.model for lot in listings}:
        raise HTTPException(status_code=404, detail="Unknown model")
    address = await catalog.collection_address(name, listings)
    gift = catalog.gift_name(listings)
    path = await sprites.model_image(name, address, gift, model)
    if path is None:
        raise HTTPException(status_code=404, detail="No image")
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "public, max-age=604800"})


@router.get("/models/sprite/{file_name}")
async def get_model_sprite_file(file_name: str):
    path = sprites.file_path(file_name)
    if path is None:
        raise HTTPException(status_code=404, detail="Not found")
    # имя файла меняется вместе с содержимым — браузер может хранить его сколько угодно
    return FileResponse(path, media_type="image/webp",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


TRENDS_KEY = "nft:trends7"


TRENDS_TTL = 15 * 60      # история пишется раз в час — чаще пересчитывать незачем


@router.get("/collections/trends")
async def get_collection_trends():
    """Недельные линии флора всех коллекций для карточек на Search: {имя: [флор, ...]}
    (history.trends). Одним ответом и из кэша — страница не делает 125 запросов."""
    with suppress(Exception):
        cached = await redis.get(TRENDS_KEY)
        if cached:
            return json.loads(cached)
    names = [c["name"] for c in await catalog.collections_list()]
    try:
        data = await asyncio.to_thread(history.trends, names)
    except Exception as e:
        log.warning(f"trends: {type(e).__name__}: {e!r}")
        return {}
    with suppress(Exception):
        await redis.setex(TRENDS_KEY, TRENDS_TTL, json.dumps(data))
    return data


@router.get("/collections/image/{file_name}")
async def get_collection_image(file_name: str):
    """Лёгкая картинка коллекции (sprites.build_covers); имя меняется вместе с содержимым."""
    path = sprites.cover_path(file_name)
    if path is None:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="image/webp",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/collections")
async def get_collections():
    collections = await catalog.collections_list()
    # supply и флор подмешиваем при каждом ответе (не в кэш) — свежие числа видны сразу
    supply = await get_supply(redis)
    floor = await get_floor(redis)
    new_rank = {n: i for i, n in enumerate(NEW_COLLECTIONS)}
    return [{**c, "supply": supply.get(c["name"]), "floor": floor.get(c["name"]),
             # В7: категория NEW задаётся только на сервере (warm.NEW_COLLECTIONS)
             "thumb": sprites.cover_url(c["name"]),      # лёгкая картинка; None — брать image
             "is_new": c["name"] in new_rank, "new_rank": new_rank.get(c["name"])}
            for c in collections]
