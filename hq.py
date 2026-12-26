"""Штаб (HQ) — досье агента: подарки пользователя из его профиля Telegram (экран /hq).

Источник — Bot API getUserGifts: наш бот по id пользователя видит подарки, которые
открыты в его профиле. Технический аккаунт (fetchers/telegram.py) не нужен и не тратится.

Что отдаём фронту:
* gifts — уникальные подарки: имя, номер, модель, фон с цветами, картинка с Fragment
  и оценка floor_ton. Дорогие — первыми. С 15.12.2026 (решение владельца) — по МОДЕЛИ: модель сильнее
  всего влияет на цену, и редкая модель по флору коллекции оценивалась в разы дешевле. Оценка (price_by):
    "model"      — самый дешёвый лот той же модели на любом фоне, все маркеты (orchestrator → nft:mdfloor);
    "black"      — подарок на Black: большее из флора модели и самого дешёвого лота коллекции на Black
                   (Black заметно дороже; nft:bdfloor), здесь — когда чёрный флор больше;
    "floor"      — модели сейчас нет в продаже (или коллекцию ещё не загружали): флор коллекции (floor.py);
    "collection" — то же у подарка на Black, когда нет ни модели, ни чёрных лотов — на экране «≈»;
    None         — флора нет — оценки нет.
  model_floor — флор той же модели на любом фоне (у Black на экране «REGULAR»: насколько Black дороже).
* regular — сколько обычных лимитных подарков (не улучшены, в сумму не входят).
* total_ton — сумма оценок.
* change — как изменилась сумма (по флору КОЛЛЕКЦИЙ — истории по фонам пока нет) по истории флора (history.py) за последние
  до 7 дней: {"pct", "days"}; истории меньше суток — None.
* ton_usd — курс TON в долларах (orchestrator, обновляется при загрузке коллекций); курса ещё
  нет (запасное значение после перезапуска) — None, и доллары на экране не показываем.
* series — линии флора коллекций за последние до 30 дней для графика у подарка:
  {коллекция: [[час, флор], ...]}, точка раз в SERIES_STEP.

Коллекции из штабов — в SEEN_KEY (zset «коллекция<TAB>id» → когда открывал, с 13.12.2026):
их держит тёплыми warm.py (обновляет раз в 20 минут; первыми — у кого больше людей за неделю),
так что цены по фонам всегда готовы. Впервые увиденную коллекцию сразу ставим на загрузку.

Ответ держим в Redis CACHE_TTL секунд: повторный вход не дёргает Telegram.
Кому открыт: settings.HQ_USERS — список id (по умолчанию владелец) или «*» — всем (с 09.12.2026).
"""
import asyncio
import json
import logging
import time

import aiohttp

import history
import net
from config.settings import settings
from floor import get_all as get_floor
from giftnames import norm

log = logging.getLogger("HQ")

CACHE_TTL = 5 * 60
SHORT_TTL = 30          # коллекцию видим впервые, она грузится — пересчитаем по фону скоро
BLACK = "Black"     # единственный «дорогой» фон; все остальные — обычные
SEEN_KEY = "hq:seen"   # коллекции из штабов (кто и когда открывал) — их подогревает warm.py
PAGE = 100          # больше Bot API за раз не отдаёт
MAX_PAGES = 10      # до 1000 подарков
WEEK = 7 * 86400
MIN_SPAN = 86400    # меньше суток истории — изменение не показываем
MONTH = 30 * 86400
SERIES_STEP = 3 * 3600   # 30 дней → не больше 240 точек на коллекцию
BOT_API = "https://api.telegram.org/bot{token}/getUserGifts"


def allowed(user_id: int) -> bool:
    """Кому открыт штаб: всем (HQ_USERS=*) или списку id (по умолчанию — владелец)."""
    return settings.HQ_OPEN or user_id in settings.HQ_USERS


def _hex(color: int | None) -> str | None:
    return f"#{color:06x}" if isinstance(color, int) else None


def _floor_index(floors: dict[str, float]) -> dict[str, tuple[str, float]]:
    """{имя подарка в единственном числе: (коллекция, флор)}: в профиле «Plush Pepe»,
    а коллекция зовётся «Plush Pepes» (бывает «…es» и вовсе без «s»)."""
    out = {}
    for collection, price in floors.items():
        n = norm(collection)
        for cand in (n, n[:-2] if n.endswith("es") else None, n[:-1] if n.endswith("s") else None):
            if cand:
                out.setdefault(cand, (collection, price))
    return out


def _gift(g: dict, index: dict[str, tuple[str, float]]) -> dict | None:
    gift = g.get("gift") or {}
    slug = gift.get("name")
    if not slug:
        return None
    model = gift.get("model") or {}
    backdrop = gift.get("backdrop") or {}
    colors = backdrop.get("colors") or {}
    collection, floor = index.get(norm(gift.get("base_name") or ""), (None, None))
    return {
        "slug": slug,                                   # HomemadeCake-24532 — так же в t.me/nft
        "title": gift.get("base_name"),
        "number": gift.get("number"),
        "model": model.get("name"),
        "model_rarity": model.get("rarity_per_mille"),        # промилле от Telegram: 15 = 1.5% подарков
        "backdrop_rarity": backdrop.get("rarity_per_mille"),
        "backdrop": backdrop.get("name"),
        "symbol": (gift.get("symbol") or {}).get("name"),    # для картинки подарка (giftart), 15.12
        "center": _hex(colors.get("center_color")),
        "edge": _hex(colors.get("edge_color")),
        "image": f"https://nft.fragment.com/gift/{slug.lower()}.medium.jpg",
        "collection": collection,
        "floor_ton": floor,
        "price_by": None if floor is None else ("collection" if backdrop.get("name") == BLACK else "floor"),
        "collection_floor": floor,      # для изменения за неделю: история есть только по коллекциям
        "model_floor": None,            # флор той же модели на любом фоне — для сравнения в центре
    }


def build(raw_gifts: list[dict], floors: dict[str, float]) -> dict:
    """Сырые подарки Bot API + флоры коллекций → ответ /hq (без change)."""
    index = _floor_index(floors)
    gifts = [s for g in raw_gifts if g.get("type") == "unique" and (s := _gift(g, index))]
    gifts.sort(key=lambda s: s["floor_ton"] or 0, reverse=True)
    regular = sum(1 for g in raw_gifts if g.get("type") == "regular")
    total = sum(s["floor_ton"] or 0 for s in gifts)
    return {"gifts": gifts, "regular": regular, "total_ton": round(total, 2), "change": None, "series": {},
            "ton_usd": None}


def price_gifts(data: dict, backdrops: dict[str, dict[str, float]], models: dict[str, dict[str, float]]) -> dict:
    """Оценка каждого подарка по его модели (15.12.2026), у Black — не ниже флора чёрных лотов.
    backdrops, models — {коллекция: {фон | модель: цена}}. Чего нет — остаётся флор коллекции. Пересчитать сумму."""
    for g in data["gifts"]:
        col = g["collection"] or ""
        mf = models.get(col, {}).get(g["model"] or "")
        g["model_floor"] = mf
        if g["backdrop"] == BLACK:
            bf = backdrops.get(col, {}).get(BLACK)
            if bf or mf:
                g["floor_ton"], g["price_by"] = (bf, "black") if (bf or 0) >= (mf or 0) else (mf, "model")
        elif mf:
            g["floor_ton"], g["price_by"] = mf, "model"
    data["gifts"].sort(key=lambda s: s["floor_ton"] or 0, reverse=True)
    data["total_ton"] = round(sum(s["floor_ton"] or 0 for s in data["gifts"]), 2)
    return data


def change(gifts: list[dict], then: dict[str, tuple[int, float]], now: float) -> dict | None:
    """Изменение суммы: те же подарки по флору КОЛЛЕКЦИЙ тогда и сейчас (не по фону —
    истории по фонам нет, иначе Black сегодня против флора тогда дал бы ложный рост).
    Считаем только коллекции, у которых есть и снимок в истории, и флор сейчас."""
    was = cur = 0.0
    first = now
    for g in gifts:
        snap = then.get(g["collection"])
        if snap and g["collection_floor"]:
            was += snap[1]
            cur += g["collection_floor"]
            first = min(first, snap[0])
    if was <= 0 or now - first < MIN_SPAN:
        return None
    return {"pct": round((cur - was) / was * 100, 1), "days": max(1, round((now - first) / 86400))}


class NotStarted(Exception):
    """Telegram не отдаёт боту подарки человека: тот ни разу не нажимал Start в чате с ботом
    (getUserGifts → «user not found»; 15.12.2026, @Tonyitsme видел «Connection lost»)."""


async def _ask(url: str, params: dict) -> dict:
    """Связь с Telegram моргнула — пробуем ещё раз: у человека вместо Portfolio была ошибка (26.12.2026)."""
    for last in (False, True):
        try:
            async with net.session().post(url, data=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                return await resp.json(content_type=None)
        except aiohttp.ClientConnectionError:
            if last:
                raise
            await asyncio.sleep(0.5)


async def fetch_gifts(user_id: int) -> list[dict]:
    """Все подарки из профиля, кроме безлимитных (те ничего не стоят)."""
    url = BOT_API.format(token=settings.BOT_TOKEN)
    out, offset = [], ""
    for _ in range(MAX_PAGES):
        params = {"user_id": user_id, "exclude_unlimited": "true", "limit": PAGE, "offset": offset}
        body = await _ask(url, params)
        if not body.get("ok"):
            if "user not found" in str(body.get("description") or "").lower():
                raise NotStarted(user_id)
            raise RuntimeError(f"getUserGifts: {body.get('description')}")
        result = body["result"]
        out += result.get("gifts") or []
        offset = result.get("next_offset")
        if not offset:
            break
    return out


async def get_hq(redis, user_id: int, orchestrator=None) -> dict:
    """orchestrator — для цен по фонам (backdrop_floors) и загрузки новых коллекций (prefetch)."""
    key = f"hq:{user_id}"
    cached = await redis.get(key)
    if cached:
        return json.loads(cached)
    data = build(await fetch_gifts(user_id), await get_floor(redis))
    names = sorted({g["collection"] for g in data["gifts"] if g["collection"]})
    ttl = CACHE_TTL
    if orchestrator:
        rate = await orchestrator.ton_rate()      # CoinGecko, не чаще раза в 5 минут
        if rate is None:
            ttl = SHORT_TTL      # курса нет — спросим скоро снова, чтобы появились доллары
        else:
            data["ton_usd"] = float(rate)
    if orchestrator and names:
        now_ts = time.time()
        await redis.zadd(SEEN_KEY, {f"{n}\t{user_id}": now_ts for n in names})
        floors = await orchestrator.backdrop_floors(names)
        models = await orchestrator.model_floors(names)
        price_gifts(data, floors, models)
        for name in set(names) - set(floors):      # ещё ни разу не загружалась
            orchestrator.prefetch(name)
            ttl = SHORT_TTL
    now = time.time()
    try:
        then = await asyncio.to_thread(history.first_floor_since, names, now - WEEK)
        data["change"] = change(data["gifts"], then, now)
        data["series"] = await asyncio.to_thread(history.floor_series, names, now - MONTH, SERIES_STEP)
    except Exception as e:      # нет истории — штаб всё равно открывается, просто без процента
        log.warning(f"history: {type(e).__name__}: {e!r}")
    await redis.setex(key, ttl, json.dumps(data))
    return data
