"""Слежки «Следить» (watches.py): создать, список, включить/выключить, удалить.

Кто ты — только по initData с верной подписью Telegram (как /hq). Без неё — 401.
Все запросы — POST: initData передаётся в теле, а не в адресе (адреса пишутся в логи nginx).

12.12: кроме сохранённого поиска (tool=sniper) — Model floor (model) и Black hunter (black)
со своими настройками в params; язык сообщений — из Telegram (language_code);
/watches/hits — последние срабатывания для Equipment (/clear — очистить список); /watches/tool — включить/выключить
все слежки одного инструмента разом (кнопка Turn off в карточке инструмента).
"""
import logging
import asyncio
import contextlib
import json
import re
import time
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

import catalog
import target
import watch_lots   # 13.12: не весь модуль слежки — только то, откуда она берёт лоты
import watches
from common import redis
from config.settings import settings
from alerts_text import lang_of
from stats import record as record_visit
from tgauth import signed_by_telegram, verify_init_data
from logsetup import rarely

log = logging.getLogger("api")
router = APIRouter()

CHEAPEST_WAIT = 8     # с — дольше слежку «дешевле, чем сейчас» не создаём, просим повторить
# 14.12 (шаг 3 чек-листа): новая слежка на новой коллекции запускает её полную загрузку — создавать
# и удалять слежки по кругу значило бы съедать фоновый лимит GetGems. Создать или перенести на
# другую коллекцию — не больше SETUPS_PER_HOUR раз в час на человека (обычному человеку хватает с запасом)
SETUPS_PER_HOUR = 20


class Auth(BaseModel):
    # Telegram.WebApp.initData: по подписи узнаём, чьи это слежки
    init_data: str | None = Field(None, max_length=4096)


class NewWatch(Auth):
    collection: str = Field(..., max_length=100)
    models: list[str] = Field(default_factory=list, max_length=50)
    backdrops: list[str] = Field(default_factory=list, max_length=50)
    markets: list[str] = Field(default_factory=lambda: list(watches.MARKETS), max_length=5)
    mode: str = Field("tool", pattern="^(cheaper|price|any|tool)$")
    price: float | None = Field(None, gt=0, lt=1_000_000)   # только для mode=price
    tool: str = Field("sniper", pattern="^(sniper|model|black|rares|numbers|dip|arb|target)$")
    params: dict = Field(default_factory=dict)              # настройки инструмента, см. _tool_params


class WatchState(Auth):
    active: bool


class ToolState(Auth):
    tool: str = Field(..., pattern="^(sniper|model|black|rares|numbers|dip|arb|target)$")
    active: bool


_signs: set[tuple[int, bool]] = set()


def _user(body: Auth) -> dict:
    if body.init_data:
        user = verify_init_data(body.init_data, settings.BOT_TOKEN)
        if not user:
            raise HTTPException(status_code=401, detail="Open from Telegram")
        good = signed_by_telegram(body.init_data, settings.BOT_TOKEN)      # пока только смотрим: у всех ли есть подпись
        if (user["id"], good) not in _signs:
            _signs.add((user["id"], good))
            log.info("подпись Telegram: %s (людей: %d)", "есть" if good else "НЕТ", len(_signs))
        return user
    if settings.HQ_DEV_USER:          # локальная разработка без Telegram (на сервере не задан)
        return {"id": settings.HQ_DEV_USER}
    raise HTTPException(status_code=401, detail="Open from Telegram")


def _user_id(body: Auth) -> int:
    return _user(body)["id"]


async def _setup_slot(user_id: int) -> None:
    """Ещё одна новая слежка (или перенос на другую коллекцию) в этот час; больше — 429."""
    key = f"wsetup:{user_id}:{int(time.time() // 3600)}"
    try:
        n = await redis.incr(key)
        if n == 1:
            await redis.expire(key, 3600)
    except Exception as e:
        rarely(log, "счётчик новых слежек", e)
        return                          # Redis недоступен — не мешаем человеку
    if n > SETUPS_PER_HOUR:
        raise HTTPException(status_code=429, detail="Too many new watches this hour — try again later")


def _percent(v, options: tuple[int, ...], default: int) -> int:
    """'8%' / 8 → 8, только из разрешённых значений (их предлагает шторка настроек)."""
    try:
        n = int(str(v).strip().rstrip("%"))
    except (TypeError, ValueError):
        return default
    return n if n in options else default


def _tool_params(tool: str, params: dict) -> dict:
    if tool == "model":
        # 13.12: «Only models with 3+ / Any» убрано из настройки — всегда от MODEL_MIN_LOTS
        # (у модели из 1–2 лотов «флор» — случайная цена, «Any» давал шум)
        # 13.12: 5 % — шум (самый дешёвый лот модели и так чуть ниже следующего), варианты 10 / 20 / 30
        return {"under": _percent(params.get("under"), (10, 20, 30), 10)}
    if tool == "black":
        # 13.12: дешевле ДРУГИХ чёрных лотов коллекции (раньше — «близко к флору коллекции»:
        # чёрный фон стоит в 1.7–4 раза дороже флора, и инструмент не срабатывал никогда)
        return {"under": _percent(params.get("under"), (10, 15, 25), 15)}
    if tool == "rares" and "rarity" not in params:
        # 12.12: две самые редкие категории коллекции — их находит сервер (watch_match.LotIndex.rarest)
        # 13.12: +10 % почти не срабатывал — варианты 20 / 40 / 60
        return {"auto": 2, "over": _percent(params.get("over"), (20, 40, 60), 40)}
    if tool == "rares":                         # старое приложение: порог «≤ 1%» / «Crafted»
        r = str(params.get("rarity", "≤ 1%"))
        crafted = r.lower().startswith("craft")
        try:
            rmax = float(r.replace("≤", "").replace("%", "").replace(",", ".").strip())
        except ValueError:
            rmax = 1.0
        return {"rarity_max": None if crafted else min(max(rmax, 0.1), 5.0), "crafted": crafted,
                "over": _percent(params.get("over"), (10, 30, 50), 30)}
    if tool == "numbers":
        allowed = ("#1–#100", "777-style", "Round 1000s", "Mirror 1221", "Double 301301")
        patterns = [p for p in (params.get("patterns") or []) if p in allowed] or ["#1–#100", "777-style"]
        try:
            max_price = float(str(params.get("maxPrice", params.get("max_price", ""))).replace(",", "."))
        except ValueError:
            max_price = 0
        if not 0 < max_price < 1_000_000:
            raise HTTPException(status_code=422, detail="Set your max price")
        return {"patterns": patterns, "max_price": round(max_price, 4)}
    if tool == "arb":
        prices = {"any": 0, "5 ton": 5, "20 ton": 20}
        raw = str(params.get("minPrice", params.get("min_price", "Any"))).strip().lower()
        return {"gap": _percent(params.get("gap"), (5, 8, 12), 8), "min_price": prices.get(raw, 0)}
    if tool == "target":
        # 14.12: один подарок — имя «Hoarse Horse #2546» (по нему цель видна на любом маркете), адрес лота,
        # что ловить (target.EVENTS) и «подешевел — только ниже» (under)
        name = str(params.get("name") or "").strip()[:100]
        if "#" not in name:
            raise HTTPException(status_code=422, detail="Pick a lot to target")
        events = [e for e in (params.get("events") or []) if e in target.EVENTS] or list(target.EVENTS)
        try:
            under = float(str(params.get("under") or 0).replace(",", "."))
        except ValueError:
            under = 0
        return {"name": name, "addr": str(params.get("addr") or "")[:100], "events": events,
                "under": round(under, 4) if 0 < under < 1_000_000 else None}
    if tool == "dip":
        windows = {"15 min": 900, "1 hour": 3600, "24 hours": 86400}
        return {"drop": _percent(params.get("drop"), (5, 10, 20), 10),
                "window": windows.get(str(params.get("window")), 3600)}
    return {}


def _clean(values: list[str]) -> list[str]:
    out = []
    for v in values:
        v = (v or "").strip()[:100]
        if v and v not in out:
            out.append(v)
    return out


@router.post("/watches/list")
async def list_watches(body: Auth):
    user_id = _user_id(body)
    return {"items": await asyncio.to_thread(watches.of_user, user_id),
            "max": watches.limit_for(user_id)}


def _tool_setup(body: NewWatch, models: list[str], backdrops: list[str]) -> tuple:
    """Инструмент (не Sniper): его фильтры, маркеты и настройки — одинаково при создании и правке.
    → (модели, фоны, маркеты, params)."""
    params = _tool_params(body.tool, body.params)
    if body.tool == "target":
        models, backdrops = models[:1], backdrops[:1]   # модель и фон цели — по ним маркет Telegram отдаёт её лоты
    elif body.tool == "black":
        backdrops = [b for b in backdrops if b in ("Black", "Onyx Black")] or ["Black", "Onyx Black"]
        models = []
    elif body.tool == "model":
        backdrops = []                          # 13.12: модели — как в Search; пусто — все модели
    else:
        models, backdrops = [], []
    markets = [m for m in watches.MARKETS if m in body.markets] or list(watches.MARKETS)
    return models, backdrops, markets, params


@router.post("/watches")
async def create_watch(body: NewWatch):
    user = _user(body)
    user_id, lang = user["id"], lang_of(user.get("language_code"))
    name = await catalog.canon_collection(body.collection)
    await _setup_slot(user_id)
    models, backdrops = _clean(body.models), _clean(body.backdrops)
    if body.tool != "sniper":
        models, backdrops, markets, params = _tool_setup(body, models, backdrops)
        if body.tool == "target":
            mine = await asyncio.to_thread(watches.of_user, user_id)
            same = next((w for w in mine if w.get("tool") == "target" and (w.get("params") or {}).get("name") == params["name"]), None)
            if same:
                return same                     # эта цель уже стоит
        try:
            w = await asyncio.to_thread(watches.add, user_id, name, models, backdrops, markets, "tool", None,
                                        tool=body.tool, params=params, lang=lang)
        except watches.LimitReached:
            raise HTTPException(status_code=409, detail=f"Up to {watches.limit_for(user_id)} watches") from None
        await _made(user, body.tool)
        return w
    if body.mode == "tool":
        raise HTTPException(status_code=422, detail="Pick what to ping you about")
    markets = [m for m in watches.MARKETS if m in body.markets]
    if not markets:
        raise HTTPException(status_code=422, detail="Pick at least one market")
    price = None
    if body.mode == "price":
        if body.price is None:
            raise HTTPException(status_code=422, detail="Set your price")
        price = round(body.price, 4)
    elif body.mode == "cheaper":
        # «дешевле, чем сейчас»: порог — самый дешёвый лот, который человек видел на экране
        # (приложение присылает его в price). Нет — ищем сами, но не дольше CHEAPEST_WAIT:
        # 12.12 поиск грузил коллекцию целиком (Resistance Dogs — больше минуты), приложение
        # переставало ждать через 30 с, человек нажимал снова — и получал две слежки
        if body.price is not None:
            price = round(body.price, 4)
        else:
            try:
                cheapest = await asyncio.wait_for(watch_lots.cheapest_now(name, models, backdrops, markets), CHEAPEST_WAIT)
            except TimeoutError:
                raise HTTPException(status_code=503, detail="This collection is still loading — try again in a minute") from None
            price = float(cheapest) if isinstance(cheapest, Decimal) else None
    try:
        w = await asyncio.to_thread(watches.add, user_id, name, models, backdrops, markets, body.mode, price,
                                    lang=lang)
    except watches.LimitReached:
        raise HTTPException(status_code=409, detail=f"Up to {watches.limit_for(user_id)} watches") from None
    await _made(user, "sniper")
    return w


async def _made(user: dict, tool: str) -> None:
    """В статистику (15.12.2026): человек поставил слежку этим инструментом. Сбой статистики слежке не мешает."""
    with contextlib.suppress(Exception):
        await record_visit("watch", tool, user, None, None)


class QuietPrefs(Auth):
    on: bool
    start: int = Field(23, ge=0, le=23)       # час начала тишины, по времени человека
    end: int = Field(8, ge=0, le=23)          # час конца
    tz: int = Field(0, ge=-720, le=840)       # минут к UTC (приложение: -new Date().getTimezoneOffset())


@router.post("/prefs")
async def get_prefs(body: Auth):
    """Настройки человека: тихие часы (quiet.py, шаг 10)."""
    return await asyncio.to_thread(watches.prefs_of, _user_id(body))


@router.post("/prefs/quiet")
async def set_quiet(body: QuietPrefs):
    return await asyncio.to_thread(watches.set_prefs, _user_id(body), body.on, body.start, body.end, body.tz)


@router.get("/lot/{ref}")
async def lot_by_ref(ref: str):
    """Лот из сообщения бота (кнопка «Открыть в Overwatch», startapp=l<ref>): где его показать.
    Только то, что и так видно в сообщении: подарок, коллекция, модель, фон, цена, адрес лота."""
    if not re.fullmatch(r"[0-9a-f]{12}", ref):
        raise HTTPException(status_code=404, detail="Not found")
    raw = await asyncio.to_thread(watches.meta_get, f"lot:{ref}")
    if not raw:
        raise HTTPException(status_code=404, detail="Not found")
    d = json.loads(raw)
    return {k: d.get(k) for k in ("addr", "name", "collection", "model", "backdrop", "price")}


@router.post("/watches/hits")
async def hits(body: Auth):
    """Последние срабатывания человека — список «Recent hits» в Equipment (шаг 10)."""
    return {"items": await asyncio.to_thread(watches.hits_of, _user_id(body))}


class ClearHits(Auth):
    until: float = Field(gt=0, allow_inf_nan=False)       # время верхней строки: что пришло позже, человек ещё не видел


@router.post("/watches/hits/clear")
async def clear_hits(body: ClearHits):
    """CLEAR в «Recent hits»: список пустеет на всех устройствах человека."""
    await asyncio.to_thread(watches.clear_hits, _user_id(body), body.until)
    return {"ok": True}


@router.post("/watches/tool")
async def tool_state(body: ToolState):
    """Включить / выключить все слежки одного инструмента (Turn off в карточке инструмента)."""
    n = await asyncio.to_thread(watches.set_tool_active, _user_id(body), body.tool, body.active)
    return {"ok": True, "changed": n}


@router.post("/watches/unblock")
async def unblock(body: Auth):
    """Человек снова разрешил сообщения в приложении — его слежки оживают (12.12)."""
    await asyncio.to_thread(watches.unblock_user, _user_id(body))
    return {"ok": True}


@router.post("/watches/{watch_id}/state")
async def set_state(watch_id: int, body: WatchState):
    if not await asyncio.to_thread(watches.set_active, watch_id, _user_id(body), body.active):
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}


@router.post("/watches/{watch_id}/update")
async def update_watch(watch_id: int, body: NewWatch):
    """Новые настройки той же слежки инструмента (EDIT в карточке инструмента, 14.12.2026).
    Инструмент поменять нельзя; Sniper правится в Search, TARGET — заново из Search."""
    user_id = _user_id(body)
    w = await asyncio.to_thread(watches.get, watch_id)
    if not w or w["user_id"] != user_id:
        raise HTTPException(status_code=404, detail="Not found")
    if (w.get("tool") or "sniper") in ("sniper", "target") or body.tool != w["tool"]:
        raise HTTPException(status_code=422, detail="This watch is set up in Search")
    name = await catalog.canon_collection(body.collection)
    if name != w["collection"]:
        await _setup_slot(user_id)      # другая коллекция — та же загрузка, что у новой слежки
    models, backdrops, markets, params = _tool_setup(body, _clean(body.models), _clean(body.backdrops))
    return await asyncio.to_thread(watches.update, watch_id, user_id, collection=name, models=models,
                                   backdrops=backdrops, markets=markets, params=params)


@router.post("/watches/{watch_id}/delete")
async def delete_watch(watch_id: int, body: Auth):
    if not await asyncio.to_thread(watches.delete, watch_id, _user_id(body)):
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}
