import hashlib
import json
import asyncio
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import from_url
from orchestrator import NFTOrchestrator, _usd_sort_key, _deserialize_listing
from models import Marketplace
from filters import apply_filters
from fetchers.getgems import split_twins, fetch_gift_collections
from fetchers.telegram import telegram_market
from rarity import model_rarity, load_seed, KEY as RARITY_KEY
from supply import load_supply_seed, supply_loop, get_all as get_supply
from floor import floor_loop, get_all as get_floor
from live import live_status, live_prices, hidden_set, is_hidden
from stats import record as record_visit, verify_init_data
from warm import warm_loop, NEW_COLLECTIONS
import sprites
from config.settings import settings
import logging
from logsetup import setup_logging
setup_logging()
log = logging.getLogger("api")

COLLECTIONS_CACHE_KEY = "nft:collections"
COLLECTIONS_CACHE_TTL = 86400  # 24 часа

THEMES: dict = json.loads(Path("themes.json").read_text())


redis = from_url(settings.REDIS_URL, decode_responses=True)
orchestrator = NFTOrchestrator(redis)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # заранее собранная редкость моделей (rarity_seed.json) — сразу в Redis
    try:
        await load_seed(redis)
    except Exception as e:
        log.warning(f"seed not loaded: {e}")
    # supply подарков: файл supply_seed.json → Redis, дальше фон обновляет раз в сутки
    try:
        await load_supply_seed(redis)
    except Exception as e:
        log.warning(f"seed not loaded: {e}")
    # маркет внутри Telegram — до флора, чтобы первый же подсчёт его учёл.
    # Нет сессии — просто выключен (fetchers/telegram.py)
    await telegram_market.start()
    supply_task = asyncio.create_task(supply_loop(redis, _collections_list))
    # флор по коллекциям для карточек на Search — фон, раз в 15 минут
    floor_task = asyncio.create_task(floor_loop(redis, _collections_list))
    # коллекции из NEW держим загруженными, чтобы открывались сразу
    warm_task = asyncio.create_task(warm_loop(orchestrator))
    # картинки моделей всех коллекций — заранее, по одной (sprites.py)
    sprites_task = asyncio.create_task(sprites.sprites_loop(redis, _collections_list))
    yield
    await telegram_market.stop()
    supply_task.cancel()
    floor_task.cancel()
    warm_task.cancel()
    sprites_task.cancel()
    await redis.aclose()


app = FastAPI(title="Overwatch API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _listing_dict(l) -> dict:
    return {
        "name": l.name,
        "nft_address": l.nft_address,
        "model": l.model,
        "collection_name": l.collection_name,
        "price_ton": str(l.price_ton),
        "price_usd": str(l.price_usd) if l.price_usd else None,
        "currency": l.currency,
        "marketplace": l.marketplace.value,
        "listing_url": l.listing_url,
        "image_url": l.image_url,
        "attributes": l.attributes,
    }


def _internal_error(e: Exception) -> HTTPException:
    """В5: подробности сбоя — только в лог сервера; клиенту общая фраза.
    Текст исключения может содержать адреса, ключи запросов и устройство сервера."""
    log.error(f"internal error: {type(e).__name__}: {e!r}")
    return HTTPException(status_code=500, detail="Internal error")


TG_FILTER_TTL = 120     # ответ Telegram по фильтру держим 2 минуты: бережём аккаунт
TG_SEEN_TTL = 15 * 60


async def _telegram_filtered(collection: str, col_addr: str, models: list[str], backdrops: list[str]):
    key_src = json.dumps([sorted(models), sorted(backdrops)], ensure_ascii=False)
    key = f"nft:tgf:{collection}:{hashlib.sha1(key_src.encode()).hexdigest()[:16]}"
    try:
        cached = await redis.get(key)
        if cached is not None:
            return [_deserialize_listing(i) for i in json.loads(cached)]
    except Exception:
        pass
    try:
        res = await asyncio.wait_for(telegram_market.get_filtered(col_addr, collection, models, backdrops), timeout=15)
    except Exception as e:
        log.warning(f"Telegram по фильтру ({collection}): {type(e).__name__}: {e!r}")
        return []
    try:
        await redis.setex(key, TG_FILTER_TTL, json.dumps([vars(l) for l in res], default=str))
    except Exception:
        pass
    return res


async def _canon_collection(name: str) -> str:
    """К3: принимаем только коллекции из нашего списка /collections (по имени или адресу,
    без учёта регистра) и возвращаем каноническое имя. Иначе любой мог бы перебором
    названий гонять запросы к GetGems и платному прокси Fragment и засорять Redis."""
    key = (name or "").strip().lower()
    cols = await _collections_list()
    if not cols:
        return name  # список не загрузился (GetGems лёг) — не блокируем всё приложение
    for c in cols:
        if c["name"].lower() == key or (c.get("address") or "").lower() == key:
            return c["name"]
    raise HTTPException(status_code=404, detail="Unknown collection")


@app.get("/health")
async def health():
    """В6: для проверки здоровья контейнера (docker healthcheck). Отвечает, только если
    API живой и видит Redis; ничего тяжёлого не делает."""
    await redis.ping()
    return {"ok": True}


@app.get("/listings")
async def get_listings(
    collection: str = Query(..., description="Имя или адрес коллекции"),
    # можно несколько: ?model=A&model=B — лоты любой из выбранных моделей
    model: list[str] | None = Query(None),
    backdrop: list[str] | None = Query(None),
    min_ton: float | None = Query(None),
    max_ton: float | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
):
    collection = await _canon_collection(collection)
    try:
        listings = await orchestrator.fetch_listings(collection)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise _internal_error(e)

    # сгоревшие и только что проданные/снятые (см. live.py) не показываем
    hidden = await hidden_set(redis)
    if hidden:
        listings = [l for l in listings if not is_hidden(l, hidden)]

    # по каждой модели: картинка, сколько лотов в продаже и самый дешёвый (радар моделей на фронте)
    model_images: dict[str, str | None] = {}
    model_count: dict[str, int] = {}
    model_floor: dict[str, float] = {}
    all_backdrops: list[str] = []
    seen_backdrops: set[str] = set()
    for l in listings:
        if l.model:
            if l.model not in model_images:
                model_images[l.model] = l.image_url
            model_count[l.model] = model_count.get(l.model, 0) + 1
            if l.currency == "TON" and l.price_ton is not None:   # у лотов в USDT price_ton — сумма в USDT
                price = float(l.price_ton)
                if price > 0 and price < model_floor.get(l.model, float("inf")):
                    model_floor[l.model] = price
        b = l.attributes.get("Backdrop")
        if b and b not in seen_backdrops:
            seen_backdrops.add(b)
            all_backdrops.append(b)
    all_models = [{"name": m, "image": model_images[m], "count": model_count[m], "floor": model_floor.get(m)}
                  for m in sorted(model_images)]
    all_backdrops.sort()

    filtered = apply_filters(listings, model, min_ton, max_ton, attrs={}, backdrop=backdrop, exact_model=True)

    # Маркет Telegram: в общей выдаче только самые дешёвые лоты коллекции, а редкие
    # модели/фоны дороже и туда не попадают. При фильтре спрашиваем Telegram именно их.
    if (model or backdrop) and telegram_market.enabled:
        col_addr = listings[0].collection_address if listings else ""
        extra = await _telegram_filtered(collection, col_addr, model or [], backdrop or [])
        extra = [l for l in extra if not (hidden and is_hidden(l, hidden))]
        extra = apply_filters(extra, model, min_ton, max_ton, attrs={}, backdrop=backdrop, exact_model=True)
        if extra:
            merged = list(filtered)
            pos = {l.name: i for i, l in enumerate(merged)}
            for l in extra:
                i = pos.get(l.name)
                if i is None:
                    pos[l.name] = len(merged)
                    merged.append(l)
                elif merged[i].marketplace not in (Marketplace.FRAGMENT, Marketplace.TELEGRAM):
                    merged[i] = l   # тот же подарок, который GetGems видит как свой
            merged.sort(key=lambda l: _usd_sort_key(l, orchestrator.ton_price))
            filtered = merged

    total = len(filtered)
    start = (page - 1) * page_size
    page_items = filtered[start:start + page_size]

    # показанные лоты Telegram запоминаем: живой опрос не должен считать «проданным»
    # лот, которого нет среди самых дешёвых (его просто не было в общей выдаче)
    tg_shown = [l.nft_address for l in page_items if (l.nft_address or "").startswith("tg:")]
    if tg_shown:
        try:
            pipe = redis.pipeline()
            pipe.sadd(f"nft:tgseen:{collection}", *tg_shown)
            pipe.expire(f"nft:tgseen:{collection}", TG_SEEN_TTL)
            await pipe.execute()
        except Exception as e:
            log.warning(f"tgseen: {type(e).__name__}: {e!r}")

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_listing_dict(l) for l in page_items],
        "models": all_models,
        "backdrops": all_backdrops,
    }


class LiveItem(BaseModel):
    address: str
    name: str
    price_ton: str
    model: str | None = Field(None, max_length=100)   # крафтовые не сгорают (live.py)


class LiveCheck(BaseModel):
    collection: str
    items: list[LiveItem] = Field(default_factory=list, max_length=60)
    # глазик: эти карточки проверить в t.me прямо сейчас (не больше 3 за раз)
    check_now: list[str] = Field(default_factory=list, max_length=3)


@app.post("/listings/live")
async def listings_live(body: LiveCheck):
    """Что случилось с карточками на экране:
    {"status": {адрес: "burned"|"sold"|"gone"}, "prices": {адрес: новая цена}}."""
    body.collection = await _canon_collection(body.collection)
    try:
        listings = await orchestrator.fetch_listings(body.collection)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise _internal_error(e)
    try:
        tg_seen = set(await redis.smembers(f"nft:tgseen:{body.collection}"))
    except Exception:
        tg_seen = set()
    try:
        rarity = await redis.hgetall(RARITY_KEY.format(body.collection))
        crafted = {m for m, v in rarity.items() if not m.startswith("__") and not v.endswith("%")}
    except Exception:
        crafted = set()
    items = [i.model_dump() for i in body.items]
    status = await live_status(redis, listings, items,
                               also_present=tg_seen, crafted=crafted, check_now=set(body.check_now))
    prices = await live_prices(redis, listings, items, skip=set(status))
    return {"status": status, "prices": prices}


class Visit(BaseModel):
    event: str = Field(..., pattern="^(open|collection)$")
    collection: str | None = Field(None, max_length=100)
    # Telegram.WebApp.initData — строка, подписанная Telegram ключом нашего бота
    init_data: str | None = Field(None, max_length=4096)


@app.post("/visit")
async def visit(body: Visit, request: Request):
    """Счётчик посетителей (см. stats.py). Ошибки глотаем — статистика не должна ломать приложение.
    К4: кто зашёл, берём только из initData с верной подписью Telegram; без неё — гость по IP."""
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else None)
    user = verify_init_data(body.init_data, settings.BOT_TOKEN) if body.init_data else None
    collection = None
    if body.event == "collection" and body.collection:
        try:
            collection = await _canon_collection(body.collection)
        except HTTPException:
            return {"ok": True}  # незнакомую коллекцию в статистику не пишем
    try:
        await record_visit(redis, body.event, collection, user, ip, request.headers.get("user-agent"))
    except Exception as e:
        log.warning(f"visit: {type(e).__name__}: {e!r}")
    return {"ok": True}


@app.get("/rarity")
async def get_rarity(collection: str = Query(...)):
    """Редкость моделей коллекции: {"Hue Jester": "3%", ...}.
    Отдельно от /listings: первый раз собирается несколько секунд, дальше из Redis."""
    collection = await _canon_collection(collection)
    try:
        listings = await orchestrator.fetch_listings(collection)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise _internal_error(e)
    if not listings:
        return {}
    return await model_rarity(redis, listings[0].collection_name, listings)


@app.get("/models/sprite")
async def get_model_sprite(collection: str = Query(...)):
    """Одна картинка со всеми моделями коллекции (sprites.py): {"ready": True, "url",
    "tile", "cols", "models": {модель: клетка}, ...}. Первый раз — {"ready": False},
    картинка собирается в фоне; фронт пока показывает иконки по одной."""
    collection = await _canon_collection(collection)
    try:
        listings = await orchestrator.fetch_listings(collection)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise _internal_error(e)
    if not listings:
        return {"ready": False}
    name = listings[0].collection_name
    rarity = await model_rarity(redis, name, listings)
    models = set(rarity) | {l.model for l in listings if l.model}
    address = next((c["address"] for c in await _collections_list() if c["name"] == name),
                   listings[0].collection_address)
    gift = listings[0].name.split(" #")[0].strip()
    return await sprites.sprite_info(name, address, gift, list(models))


@app.get("/models/image")
async def get_model_image(collection: str = Query(...), model: str = Query(..., max_length=100)):
    """Крупная картинка одной модели (256 px) — карточка «под пальцем» в радаре.
    Только модели этой коллекции: чужие имена не превращаются в запросы к источникам."""
    collection = await _canon_collection(collection)
    try:
        listings = await orchestrator.fetch_listings(collection)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise _internal_error(e)
    if not listings:
        raise HTTPException(status_code=404, detail="Not found")
    name = listings[0].collection_name
    rarity = await model_rarity(redis, name, listings)
    if model not in rarity and model not in {l.model for l in listings}:
        raise HTTPException(status_code=404, detail="Unknown model")
    address = next((c["address"] for c in await _collections_list() if c["name"] == name),
                   listings[0].collection_address)
    gift = listings[0].name.split(" #")[0].strip()
    path = await sprites.model_image(name, address, gift, model)
    if path is None:
        raise HTTPException(status_code=404, detail="No image")
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "public, max-age=604800"})


@app.get("/models/sprite/{file_name}")
async def get_model_sprite_file(file_name: str):
    path = sprites.file_path(file_name)
    if path is None:
        raise HTTPException(status_code=404, detail="Not found")
    # имя файла меняется вместе с содержимым — браузер может хранить его сколько угодно
    return FileResponse(path, media_type="image/webp",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/collections")
async def get_collections():
    collections = await _collections_list()
    # supply и флор подмешиваем при каждом ответе (не в кэш) — свежие числа видны сразу
    supply = await get_supply(redis)
    floor = await get_floor(redis)
    new_rank = {n: i for i, n in enumerate(NEW_COLLECTIONS)}
    return [{**c, "supply": supply.get(c["name"]), "floor": floor.get(c["name"]),
             # В7: категория NEW задаётся только на сервере (warm.NEW_COLLECTIONS)
             "is_new": c["name"] in new_rank, "new_rank": new_rank.get(c["name"])}
            for c in collections]


async def _collections_list():
    cached = await redis.get(COLLECTIONS_CACHE_KEY)
    if cached:
        return json.loads(cached)

    # загрузка с GetGems — в fetchers/getgems.py (В8: весь код GetGems в одном месте)
    try:
        raw_cols = await fetch_gift_collections(settings.GETGEMS_API_KEY)
    except Exception as e:
        log.warning(f"список коллекций GetGems не загрузился: {type(e).__name__}: {e!r}")
        return []  # НЕ кэшируем: раньше пустой список запоминался на сутки

    # двойники (коллекции-копии на релеере GetGems) не показываем:
    # их лоты подмешиваются в основную коллекцию в orchestrator
    mains, _ = split_twins(raw_cols)
    collections = []
    for col in mains:
        sizes = col.get("imageSizes") or {}
        collections.append({
            "name": col.get("name", ""),
            "address": col.get("address", ""),
            "image": sizes.get("352") or sizes.get("96") or col.get("image") or None,
        })
    if not collections:
        return []

    await redis.setex(COLLECTIONS_CACHE_KEY, COLLECTIONS_CACHE_TTL, json.dumps(collections))
    return collections


@app.get("/themes")
async def get_themes():
    return [
        {"id": key, "name": theme["name"], "count": len(theme["items"])}
        for key, theme in THEMES.items()
    ]


@app.get("/themes/{theme_id}/listings")
async def get_theme_listings(
    theme_id: str,
    min_ton: float | None = Query(None),
    max_ton: float | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
):
    theme = THEMES.get(theme_id)
    if not theme:
        raise HTTPException(status_code=404, detail=f"Theme '{theme_id}' not found")

    async def fetch_item(item: dict):
        try:
            listings = await orchestrator.fetch_listings(item["collection"])
            return apply_filters(listings, item["model"], None, None, attrs={})
        except Exception as e:
            log.warning(f"Error fetching {item['collection']}: {e}")
            return []

    results = await asyncio.gather(*[fetch_item(item) for item in theme["items"]])

    all_listings = [l for batch in results for l in batch]

    # сортируем по price_ton
    all_listings.sort(key=lambda l: l.price_ton)

    if min_ton is not None:
        all_listings = [l for l in all_listings if float(l.price_ton) >= min_ton]
    if max_ton is not None:
        all_listings = [l for l in all_listings if float(l.price_ton) <= max_ton]

    total = len(all_listings)
    start = (page - 1) * page_size
    page_items = all_listings[start:start + page_size]

    return {
        "theme": theme["name"],
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_listing_dict(l) for l in page_items],
    }
