"""Выдача лотов коллекции (/listings) и живой опрос карточек на экране (/listings/live)."""
import asyncio
import hashlib
import json
import logging
import time
from collections import OrderedDict
from contextlib import suppress
from decimal import Decimal
from functools import partial

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

import badgifts
import catalog
import justnow
import markets
import ptfeed
import tgfeed
from common import listing_dict, orchestrator, redis
from fetchers import portals
from fetchers.telegram import telegram_market
from filters import apply_filters, filter_options
from live import hidden_set, is_hidden, live_prices, live_status, new_lots, remember_shown, trusted_items
from orchestrator import deserialize_listing, usd_sort_key
from rarity import KEY as RARITY_KEY

log = logging.getLogger("api")
router = APIRouter()

TG_FILTER_TTL = 120     # ответ Telegram по фильтру держим 2 минуты: бережём аккаунт
TG_FILTER_RETRY = 60    # с — Telegram ответил ошибкой: тот же фильтр не спрашиваем (аккаунт и очередь к нему одни)


TG_SEEN_TTL = 15 * 60


async def telegram_filtered(collection: str, col_addr: str, models: list[str], backdrops: list[str]):
    key_src = json.dumps([sorted(models), sorted(backdrops)], ensure_ascii=False)
    key = f"nft:tgf:{collection}:{hashlib.sha1(key_src.encode()).hexdigest()[:16]}"
    with suppress(Exception):
        cached = await redis.get(key)
        if cached is not None:
            return badgifts.clean([deserialize_listing(i) for i in json.loads(cached)])
    try:
        res = await asyncio.wait_for(telegram_market.get_filtered(col_addr, collection, models, backdrops), timeout=15)
    except Exception as e:
        log.warning(f"Telegram по фильтру ({collection}): {type(e).__name__}: {e!r}")
        if not isinstance(e, TimeoutError):          # не дождались очереди — это не ответ, спросим снова
            with suppress(Exception):
                await redis.setex(key, TG_FILTER_RETRY, "[]")
        return []
    with suppress(Exception):
        await redis.setex(key, TG_FILTER_TTL, json.dumps([vars(lot) for lot in res], default=str))
    return badgifts.clean(res)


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


@router.get("/listings")
async def get_listings(
    collection: str = Query(..., description="Имя или адрес коллекции"),
    # можно несколько: ?model=A&model=B — лоты любой из выбранных моделей
    model: list[str] | None = Query(None),
    backdrop: list[str] | None = Query(None),
    min_ton: float | None = Query(None),
    max_ton: float | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
    # добор снизу (24.12.2026): только лоты после этой карточки, без списков моделей и фонов
    after: str | None = Query(None, max_length=100),
):
    collection, listings = await catalog.listings_of(collection)

    # сгоревшие и только что проданные/снятые (см. live.py) не показываем
    hidden = await hidden_set(redis)
    listings, all_models, all_backdrops = _visible(collection, listings, hidden)
    pick = dict(min_ton=min_ton, max_ton=max_ton, backdrop=backdrop, exact_model=True,
                ton_usd=orchestrator.ton_price)
    filtered = apply_filters(listings, model, **pick)

    # Маркет Telegram: в общей выдаче только самые дешёвые лоты коллекции, а редкие
    # модели/фоны дороже и туда не попадают. При фильтре спрашиваем Telegram именно их.
    if (model or backdrop) and telegram_market.enabled:
        col_addr = listings[0].collection_address if listings else ""
        extra = await telegram_filtered(collection, col_addr, model or [], backdrop or [])
        extra = [lot for lot in extra if not (hidden and is_hidden(lot, hidden))]
        filtered = _merge_telegram(filtered, apply_filters(extra, model, **pick))

    start = (page - 1) * page_size
    if after:
        at = next((i for i, lot in enumerate(filtered) if lot.nft_address == after), None)
        if at is None:       # этой карточки у нас уже нет — приложение спросит обычным способом
            return {"total": len(filtered), "items": [], "rest": None}
        start = at + 1
    page_items = filtered[start:start + page_size]
    await _remember_tg_shown(collection, page_items)
    await remember_shown(redis, page_items)
    if after:
        return {"total": len(filtered), "items": [listing_dict(lot) for lot in page_items],
                "rest": len(filtered) - start}

    return {
        "total": len(filtered),
        "best": _best(filtered),
        "page": page,
        "page_size": page_size,
        "items": [listing_dict(lot) for lot in page_items],
        "models": all_models,
        "backdrops": all_backdrops,
    }


def _best(lots: list) -> dict[str, str]:
    """Самая низкая цена в TON на каждом маркете среди подходящих лотов — форма Bot Buy сравнивает маркеты."""
    best: dict[str, Decimal] = {}
    for lot in lots:
        name = lot.marketplace.value
        if lot.ton and (name not in best or lot.ton < best[name]):
            best[name] = lot.ton
    return {k: str(v) for k, v in sorted(best.items(), key=lambda x: x[1])}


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
        elif merged[i].marketplace in markets.MIRRORED:
            merged[i] = lot
    merged.sort(key=lambda lot: usd_sort_key(lot, orchestrator.ton_price))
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


def _telegram_cards(items: list[dict], just: dict) -> list[dict]:
    """Карточки маркета Telegram на экране, с самой свежей известной ценой."""
    out = []
    for it in items:
        if it["address"].startswith("tg:"):
            e = just.get(it["address"])
            out.append({**it, "price_ton": str(e.lot.price_ton)} if e and e.lot else it)
    return out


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
    # этап 3 (15.12.2026): фильтры экрана и время прошлого ответа — для новых лотов
    models: list[str] = Field(default_factory=list, max_length=100)
    backdrops: list[str] = Field(default_factory=list, max_length=100)
    since: float = 0


async def _portals_events(collection: str) -> dict | None:
    """Лента Portals коллекции (ptfeed.py) — события новее последней копии (с запасом)."""
    if not portals.enabled():
        return None
    try:
        ver = await redis.get(orchestrator.ver_key(collection))
    except Exception:
        ver = None
    return await ptfeed.pending(redis, collection, float(ver) - ptfeed.MARGIN if ver else 0)


@router.post("/listings/live")
async def listings_live(body: LiveCheck):
    """Что случилось с карточками на экране:
    {"status": {адрес: "burned"|"sold"|"gone"}, "prices": {адрес: новая цена},
     "new": [лот + "lag" (с, None — неизвестно) — новые лоты для экрана], "now": время сервера (since следующего опроса)}."""
    body.collection, listings = await catalog.listings_of(body.collection)
    now = time.time()          # до чтения лент: что придёт, пока отвечаем, отдадим в следующий раз
    just = justnow.of(body.collection)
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
    if telegram_market.enabled and listings:
        tgfeed.watching(body.collection, listings, _telegram_cards(trusted, just))
    pt = await _portals_events(body.collection)
    status = await live_status(redis, listings, trusted, also_present=tg_seen, crafted=crafted,
                               check_now=set(body.check_now), pt_events=pt, just=just)
    prices = await live_prices(redis, listings, on_screen, skip=set(status), pt_events=pt, just=just)
    shown_names = {i["name"] for i in trusted} | {i["name"] for i in on_screen}
    pick = partial(apply_filters, model=body.models or None, backdrop=body.backdrops or None, exact_model=True)
    hidden = await hidden_set(redis)
    fresh = [(lot, lag) for lot, lag in new_lots(listings, pt, body.since, shown_names, pick, just)
             if not (hidden and is_hidden(lot, hidden))]
    if fresh:
        await remember_shown(redis, [lot for lot, _ in fresh])   # живой опрос будет им доверять
        await _remember_tg_shown(body.collection, [lot for lot, _ in fresh])
    return {"status": status, "prices": prices, "now": now,
            "new": [{**listing_dict(lot), "lag": None if lag is None else round(lag, 1)} for lot, lag in fresh]}
