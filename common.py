"""Общее для всех эндпоинтов API: одно подключение к Redis и один orchestrator на процесс,
вид лота в ответе и ответ 500 без подробностей.

Процесс API ОДИН (docker-compose.yml): лимиты GetGems/t.me и память коллекций живут в нём.
Создаются при импорте, а не в lifespan: фоновые циклы (warm, floor, sprites) и тесты
берут те же объекты отсюда (аудит, шаги 10 и 12, 09.12.2026)."""
import logging

from fastapi import HTTPException
from redis.asyncio import from_url

from config.settings import settings
from orchestrator import NFTOrchestrator

log = logging.getLogger("api")


redis = from_url(settings.REDIS_URL, decode_responses=True)


orchestrator = NFTOrchestrator(redis)


def listing_dict(lot) -> dict:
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


def internal_error(e: Exception) -> HTTPException:
    """В5: подробности сбоя — только в лог сервера; клиенту общая фраза.
    Текст исключения может содержать адреса, ключи запросов и устройство сервера."""
    log.error(f"internal error: {type(e).__name__}: {e!r}")
    return HTTPException(status_code=500, detail="Internal error")
