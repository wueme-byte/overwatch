"""Каталог коллекций: список с GetGems (кэш на сутки), белый список имён (К3)
и «лоты коллекции» для эндпоинтов — с ответами 404/500 вместо исключений."""
import json
import logging
from contextvars import ContextVar

from fastapi import HTTPException

from common import internal_error, orchestrator, redis
from config.settings import settings
from fetchers.getgems import fetch_gift_collections, split_twins
from orchestrator import COLLECTIONS_CACHE_KEY
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env

log = logging.getLogger("api")

# Холодная загрузка — коллекции, у которой ещё нет копии: самая дорогая по лимиту GetGems
# (Myth Masks ~140 запросов). 13.12.2026 (п.7 списка улучшений): один адрес запускает не больше
# COLD_PER_IP разных таких коллекций за COLD_WINDOW секунд. Человек столько не открывает, а скрипт,
# перебирающий коллекции, упрётся в предел. Уже загруженные коллекции не ограничены.
COLD_PER_IP = tuning.COLD_PER_IP
COLD_WINDOW = tuning.COLD_WINDOW
client_ip: ContextVar[str] = ContextVar("client_ip", default="")


async def _cold_guard(name: str) -> None:
    ip = client_ip.get()
    if not ip or await orchestrator.has_copy(name):
        return
    key = f"cold:{ip}"
    try:
        pipe = redis.pipeline()
        pipe.sadd(key, name)
        pipe.expire(key, COLD_WINDOW, nx=True)
        pipe.scard(key)
        _, _, n = await pipe.execute()
    except Exception as e:                 # Redis моргнул — не мешаем человеку
        log.warning(f"предел холодных загрузок: {e!r}")
        return
    if n > COLD_PER_IP:
        await redis.srem(key, name)
        log.info(f"холодные загрузки: {ip} упёрся в предел ({COLD_PER_IP} за {COLD_WINDOW} с)")
        raise HTTPException(status_code=429, detail="Too many new collections at once — try again in a minute")

COLLECTIONS_CACHE_TTL = 86400  # 24 часа


async def canon_collection(name: str) -> str:
    """К3: принимаем только коллекции из нашего списка /collections (по имени или адресу,
    без учёта регистра) и возвращаем каноническое имя. Иначе любой мог бы перебором
    названий гонять запросы к GetGems и платному прокси Fragment и засорять Redis."""
    key = (name or "").strip().lower()
    cols = await collections_list()
    if not cols:
        return name  # список не загрузился (GetGems лёг) — не блокируем всё приложение
    for c in cols:
        if c["name"].lower() == key or (c.get("address") or "").lower() == key:
            return c["name"]
    raise HTTPException(status_code=404, detail="Unknown collection")


async def listings_of(name: str) -> tuple[str, list]:
    """Каноническое имя коллекции + её лоты; сбои — сразу в HTTP-ответы.
    Одно место вместо пяти одинаковых try/except в эндпоинтах (аудит, шаг 5).
    Текст ValueError (по-русски, с подробностями) клиенту не отдаём — только в лог."""
    name = await canon_collection(name)
    await _cold_guard(name)
    try:
        return name, await orchestrator.fetch_listings(name)
    except ValueError as e:
        log.info(f"listings {name!r}: {e}")
        raise HTTPException(status_code=404, detail="Unknown collection") from None
    except Exception as e:
        raise internal_error(e) from e


def gift_name(listings: list) -> str:
    """Базовое имя подарка по лотам: «Myth Mask #84387» → «Myth Mask»."""
    return listings[0].name.split(" #")[0].strip()


async def collection_address(name: str, listings: list) -> str:
    """Адрес коллекции из каталога; нет в каталоге — по первому лоту."""
    return next((c["address"] for c in await collections_list() if c["name"] == name),
                listings[0].collection_address)


async def collections_list():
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
