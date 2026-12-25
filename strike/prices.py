"""Цены для защиты Autobuy от переплаты (strike/fair.py): собирает api, читает кассир.

По коллекциям с включённым Autobuy — флор, самые дешёвые лоты и ОБЫЧНАЯ ЦЕНА ПРОДАЖ каждой модели и фона.
Всё одним конвертом с подписью (seal): Redis общий для всех процессов, и подменить в нём цену или подсунуть лот
не должен уметь никто, кроме api и кассира.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import time

import sales
from config.settings import settings
from filters import norm_name

log = logging.getLogger("strike.prices")

WANTED_KEY = "strike:cols"       # коллекции с включённым Autobuy (JSON) — пишет кассир
PEERS_KEY = "nft:peers:{}"       # самые дешёвые лоты моделей и фонов — пишет загрузка коллекции (orchestrator)
FAIR_KEY = "strike:fair:{}"      # готовый конверт для кассира
EVERY = 5                        # с — новую заявку кассир ждёт не дольше
REFRESH = 120                    # с — столько живут собранные цены до пересборки
TTL = 600                        # с — старше кассир не возьмёт: лучше пропустить, чем переплатить
SOLD_DAYS = 30


def _sign(raw: str) -> str:
    return hmac.new(settings.VAULT_SECRET.encode(), b"strike:" + raw.encode(), hashlib.sha256).hexdigest()


def seal(raw: str) -> str:
    return f"{_sign(raw)}.{raw}"


def unseal(text: str | bytes | None) -> str:
    """Содержимое конверта; ValueError — подпись не наша."""
    text = text.decode() if isinstance(text, bytes) else text or ""
    sign, _, raw = text.partition(".")
    if not settings.VAULT_SECRET or not hmac.compare_digest(sign.encode(), _sign(raw).encode()):
        raise ValueError("чужая подпись")
    return raw


async def collect(redis, collection: str) -> dict:
    floor = await redis.hget("nft:floor", collection)
    peers = await redis.hgetall(PEERS_KEY.format(collection)) or {}
    sold = await asyncio.to_thread(sales.typical, collection, time.time() - SOLD_DAYS * sales.DAY)
    return {"at": time.time(), "col": norm_name(collection), "floor": floor, "sold": sold,
            "peers": {k: json.loads(v) for k, v in peers.items()}}


async def prices_loop(redis) -> None:
    done: dict[str, float] = {}
    while True:
        try:
            for name in json.loads(await redis.get(WANTED_KEY) or "[]"):
                if time.time() - done.get(name, 0) > REFRESH:
                    await redis.set(FAIR_KEY.format(name), seal(json.dumps(await collect(redis, name), ensure_ascii=False)), ex=TTL)
                    done[name] = time.time()
        except Exception as e:
            log.warning("цены для Autobuy: %s: %s", type(e).__name__, e)
        await asyncio.sleep(EVERY)
