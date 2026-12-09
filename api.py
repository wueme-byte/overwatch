import hashlib
import json
import asyncio
from collections import OrderedDict
from pathlib import Path
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import from_url
from orchestrator import NFTOrchestrator, _usd_sort_key, _deserialize_listing, COLLECTIONS_CACHE_KEY
from models import Marketplace
from filters import apply_filters, filter_options
from fetchers.getgems import split_twins, fetch_gift_collections
from fetchers.telegram import telegram_market
from rarity import model_rarity, load_seed, KEY as RARITY_KEY
from supply import load_supply_seed, supply_loop, get_all as get_supply
from floor import floor_loop, get_all as get_floor
import net
from live import live_status, live_prices, hidden_set, is_hidden, remember_shown, trusted_items
from stats import record as record_visit, verify_init_data
import hq
import history
from warm import warm_loop, NEW_COLLECTIONS
import sprites
from config.settings import settings
import logging
from logsetup import setup_logging
setup_logging()
log = logging.getLogger("api")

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
    await net.close()          # общая HTTP-сессия (net.py)
    await redis.aclose()


app = FastAPI(title="Overwatch API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _listing_dict(lot) -> dict:
    return {
        "name": lot.name,
        "nft_address": lot.nft_address,
        "model": lot.model,
        "collection_name": lot.collection_name,
        "price_ton": str(lot.price_ton),
        "price_usd": str(lot.price_usd) if lot.price_usd else None,
        "currency": lot.currency,
        "marketplace": lot.marketplace.value,
        "listing_url": lot.listing_url,
        "image_url": lot.image_url,
        "attributes": lot.attributes,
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
    with suppress(Exception):
        cached = await redis.get(key)
        if cached is not None:
            return [_deserialize_listing(i) for i in json.loads(cached)]
    try:
        res = await asyncio.wait_for(telegram_market.get_filtered(col_addr, collection, models, backdrops), timeout=15)
    except Exception as e:
        log.warning(f"Telegram по фильтру ({collection}): {type(e).__name__}: {e!r}")
        return []
    with suppress(Exception):
        await redis.setex(key, TG_FILTER_TTL, json.dumps([vars(lot) for lot in res], default=str))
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


async def _listings_of(name: str) -> tuple[str, list]:
    """Каноническое имя коллекции + её лоты; сбои — сразу в HTTP-ответы.
    Одно место вместо пяти одинаковых try/except в эндпоинтах (аудит, шаг 5).
    Текст ValueError (по-русски, с подробностями) клиенту не отдаём — только в лог."""
    name = await _canon_collection(name)
    try:
        return name, await orchestrator.fetch_listings(name)
    except ValueError as e:
        log.info(f"listings {name!r}: {e}")
        raise HTTPException(status_code=404, detail="Unknown collection") from None
    except Exception as e:
        raise _internal_error(e) from e


def _gift_name(listings: list) -> str:
    """Базовое имя подарка по лотам: «Myth Mask #84387» → «Myth Mask»."""
    return listings[0].name.split(" #")[0].strip()


async def _collection_address(name: str, listings: list) -> str:
    """Адрес коллекции из каталога; нет в каталоге — по первому лоту."""
    return next((c["address"] for c in await _collections_list() if c["name"] == name),
                listings[0].collection_address)


@app.get("/health")
async def health():
    """В6: для проверки здоровья контейнера (docker healthcheck). Отвечает, только если
    API живой и видит Redis; ничего тяжёлого не делает."""
    await redis.ping()
    return {"ok": True}


# Видимые лоты и варианты фильтров коллекции — один раз на версию данных и набор
# скрытых, а не на каждый запрос: у Myth Masks (8–18 тыс. лотов) это ~45 мс CPU на проде,
# и пока они считаются, сервер не отвечает никому (аудит, шаг 6, 09.12.2026).
# Версию узнаём по самому списку: orchestrator отдаёт тот же объект, пока данные те же.
VISIBLE_MAX = 8
_visible_cache: "OrderedDict[str, tuple[list, frozenset, tuple]]" = OrderedDict()


def _visible(collection: str, listings: list, hidden: set[str]) -> tuple[list, list, list]:
    """(лоты без скрытых, модели, фоны) — см. filters.filter_options."""
    hidden_key = frozenset(hidden)
    hit = _visible_cache.get(collection)
    if hit and hit[0] is listings and hit[1] == hidden_key:
        _visible_cache.move_to_end(collection)
        return hit[2]
    visible = [lot for lot in listings if not is_hidden(lot, hidden)] if hidden else listings
    out = (visible, *filter_options(visible))
    _visible_cache[collection] = (listings, hidden_key, out)
    _visible_cache.move_to_end(collection)
    while len(_visible_cache) > VISIBLE_MAX:
        _visible_cache.popitem(last=False)
    return out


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
    collection, listings = await _listings_of(collection)

    # сгоревшие и только что проданные/снятые (см. live.py) не показываем
    hidden = await hidden_set(redis)
    listings, all_models, all_backdrops = _visible(collection, listings, hidden)
    pick = dict(min_ton=min_ton, max_ton=max_ton, backdrop=backdrop, exact_model=True)
    filtered = apply_filters(listings, model, **pick)

    # Маркет Telegram: в общей выдаче только самые дешёвые лоты коллекции, а редкие
    # модели/фоны дороже и туда не попадают. При фильтре спрашиваем Telegram именно их.
    if (model or backdrop) and telegram_market.enabled:
        col_addr = listings[0].collection_address if listings else ""
        extra = await _telegram_filtered(collection, col_addr, model or [], backdrop or [])
        extra = [lot for lot in extra if not (hidden and is_hidden(lot, hidden))]
        filtered = _merge_telegram(filtered, apply_filters(extra, model, **pick))

    start = (page - 1) * page_size
    page_items = filtered[start:start + page_size]
    await _remember_tg_shown(collection, page_items)
    await remember_shown(redis, page_items)

    return {
        "total": len(filtered),
        "page": page,
        "page_size": page_size,
        "items": [_listing_dict(lot) for lot in page_items],
        "models": all_models,
        "backdrops": all_backdrops,
    }


def _merge_telegram(filtered: list, extra: list) -> list:
    """Подмешать лоты маркета Telegram в отфильтрованную выдачу (по имени подарка):
    новый — добавить, тот же подарок, который GetGems видит как свой, — заменить."""
    if not extra:
        return filtered
    merged = list(filtered)
    pos = {lot.name: i for i, lot in enumerate(merged)}
    for lot in extra:
        i = pos.get(lot.name)
        if i is None:
            pos[lot.name] = len(merged)
            merged.append(lot)
        elif merged[i].marketplace not in (Marketplace.FRAGMENT, Marketplace.TELEGRAM):
            merged[i] = lot
    merged.sort(key=lambda lot: _usd_sort_key(lot, orchestrator.ton_price))
    return merged


async def _remember_tg_shown(collection: str, page_items: list) -> None:
    """Показанные лоты Telegram запоминаем: живой опрос не должен считать «проданным»
    лот, которого нет среди самых дешёвых (его просто не было в общей выдаче)."""
    tg_shown = [lot.nft_address for lot in page_items if (lot.nft_address or "").startswith("tg:")]
    if not tg_shown:
        return
    try:
        pipe = redis.pipeline()
        pipe.sadd(f"nft:tgseen:{collection}", *tg_shown)
        pipe.expire(f"nft:tgseen:{collection}", TG_SEEN_TTL)
        await pipe.execute()
    except Exception as e:
        log.warning(f"tgseen: {type(e).__name__}: {e!r}")


class LiveItem(BaseModel):
    # статусы считаем только по адресу: имя, цену и модель сервер берёт из своих данных
    # (live.trusted_items), иначе чужим именем можно было «сжечь» любой лот у всех.
    # Остальные поля — то, что видно на экране: по цене считаем «подешевел/подорожал».
    address: str = Field(..., max_length=100)
    name: str = Field("", max_length=200)
    price_ton: str = Field("", max_length=40)
    model: str | None = Field(None, max_length=100)


class LiveCheck(BaseModel):
    collection: str
    items: list[LiveItem] = Field(default_factory=list, max_length=60)
    # глазик: эти карточки проверить в t.me прямо сейчас (не больше 3 за раз)
    check_now: list[str] = Field(default_factory=list, max_length=3)


@app.post("/listings/live")
async def listings_live(body: LiveCheck):
    """Что случилось с карточками на экране:
    {"status": {адрес: "burned"|"sold"|"gone"}, "prices": {адрес: новая цена}}."""
    body.collection, listings = await _listings_of(body.collection)
    try:
        tg_seen = set(await redis.smembers(f"nft:tgseen:{body.collection}"))
    except Exception:
        tg_seen = set()
    try:
        rarity = await redis.hgetall(RARITY_KEY.format(body.collection))
        crafted = {m for m, v in rarity.items() if not m.startswith("__") and not v.endswith("%")}
    except Exception:
        crafted = set()
    on_screen = [i.model_dump() for i in body.items]
    trusted = await trusted_items(redis, listings, [i["address"] for i in on_screen])
    status = await live_status(redis, listings, trusted,
                               also_present=tg_seen, crafted=crafted, check_now=set(body.check_now))
    prices = await live_prices(redis, listings, on_screen, skip=set(status))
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


class HqRequest(BaseModel):
    # Telegram.WebApp.initData: по подписи узнаём, чей это штаб
    init_data: str | None = Field(None, max_length=4096)


@app.post("/hq")
async def get_hq(body: HqRequest):
    """Штаб — подарки из профиля пользователя (hq.py). Только по initData с верной подписью;
    пока бета — только для settings.HQ_USERS. Главная по ответу решает, показывать ли
    вход в штаб: 401/403 — плашки нет."""
    if body.init_data:
        user = verify_init_data(body.init_data, settings.BOT_TOKEN)
        if not user:
            raise HTTPException(status_code=401, detail="Open from Telegram")
        user_id = user["id"]
        if not hq.allowed(user_id):
            raise HTTPException(status_code=403, detail="Not available yet")
    elif settings.HQ_DEV_USER:       # локальная разработка без Telegram (на сервере не задан)
        user_id = settings.HQ_DEV_USER
    else:
        raise HTTPException(status_code=401, detail="Open from Telegram")
    try:
        return await hq.get_hq(redis, user_id, orchestrator)
    except Exception as e:
        raise _internal_error(e) from e


@app.get("/rarity")
async def get_rarity(collection: str = Query(...)):
    """Редкость моделей коллекции: {"Hue Jester": "3%", ...}.
    Отдельно от /listings: первый раз собирается несколько секунд, дальше из Redis."""
    collection, listings = await _listings_of(collection)
    if not listings:
        return {}
    return await model_rarity(redis, listings[0].collection_name, listings)


@app.get("/models/sprite")
async def get_model_sprite(collection: str = Query(...)):
    """Одна картинка со всеми моделями коллекции (sprites.py): {"ready": True, "url",
    "tile", "cols", "models": {модель: клетка}, ...}. Первый раз — {"ready": False},
    картинка собирается в фоне; фронт пока показывает иконки по одной."""
    collection, listings = await _listings_of(collection)
    if not listings:
        return {"ready": False}
    name = listings[0].collection_name
    rarity = await model_rarity(redis, name, listings)
    models = set(rarity) | {lot.model for lot in listings if lot.model}
    address = await _collection_address(name, listings)
    gift = _gift_name(listings)
    return await sprites.sprite_info(name, address, gift, list(models))


@app.get("/models/image")
async def get_model_image(collection: str = Query(...), model: str = Query(..., max_length=100)):
    """Крупная картинка одной модели (256 px) — карточка «под пальцем» в радаре.
    Только модели этой коллекции: чужие имена не превращаются в запросы к источникам."""
    collection, listings = await _listings_of(collection)
    if not listings:
        raise HTTPException(status_code=404, detail="Not found")
    name = listings[0].collection_name
    rarity = await model_rarity(redis, name, listings)
    if model not in rarity and model not in {lot.model for lot in listings}:
        raise HTTPException(status_code=404, detail="Unknown model")
    address = await _collection_address(name, listings)
    gift = _gift_name(listings)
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


TRENDS_KEY = "nft:trends7"
TRENDS_TTL = 15 * 60      # история пишется раз в час — чаще пересчитывать незачем


@app.get("/collections/trends")
async def get_collection_trends():
    """Недельные линии флора всех коллекций для карточек на Search: {имя: [флор, ...]}
    (history.trends). Одним ответом и из кэша — страница не делает 125 запросов."""
    with suppress(Exception):
        cached = await redis.get(TRENDS_KEY)
        if cached:
            return json.loads(cached)
    names = [c["name"] for c in await _collections_list()]
    try:
        data = await asyncio.to_thread(history.trends, names)
    except Exception as e:
        log.warning(f"trends: {type(e).__name__}: {e!r}")
        return {}
    with suppress(Exception):
        await redis.setex(TRENDS_KEY, TRENDS_TTL, json.dumps(data))
    return data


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
            return apply_filters(listings, item["model"])
        except Exception as e:
            log.warning(f"Error fetching {item['collection']}: {e}")
            return []

    results = await asyncio.gather(*[fetch_item(item) for item in theme["items"]])

    all_listings = [lot for batch in results for lot in batch]

    # сортируем по price_ton
    all_listings.sort(key=lambda lot: lot.price_ton)

    if min_ton is not None:
        all_listings = [lot for lot in all_listings if float(lot.price_ton) >= min_ton]
    if max_ton is not None:
        all_listings = [lot for lot in all_listings if float(lot.price_ton) <= max_ton]

    total = len(all_listings)
    start = (page - 1) * page_size
    page_items = all_listings[start:start + page_size]

    return {
        "theme": theme["name"],
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_listing_dict(lot) for lot in page_items],
    }
