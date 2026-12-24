"""Лот ↔ JSON и сжатая копия коллекции в Redis (24.12.2026: вынесено из orchestrator.py —
копиями пользуется ещё и mirror.py)."""
import base64
import json
import zlib
from decimal import Decimal

from models import Marketplace, NFTListing

COPY_MARK = "z1:"      # сжатая копия: «z1:» + base64(zlib(JSON)); клиент Redis работает с текстом


def deserialize_listing(item: dict) -> NFTListing:
    """Восстанавливает NFTListing из JSON-кэша, приводя поля к нужным типам."""
    item = dict(item)
    item["price_ton"] = Decimal(item["price_ton"])
    if item.get("price_usd") is not None:
        item["price_usd"] = Decimal(item["price_usd"])
    item["marketplace"] = Marketplace(item["marketplace"])
    return NFTListing(**item)


def dump(value) -> str:
    """JSON; лоты внутри — словарями (vars), Decimal — строкой."""
    return json.dumps(value, default=str)


def pack_copy(payload: str) -> str:
    return COPY_MARK + base64.b64encode(zlib.compress(payload.encode(), 6)).decode()


def copy_text(raw: str | None) -> str | None:
    """JSON копии: сжатой (pack_copy) или старого вида (JSON как есть); метка «1» и пусто — None."""
    if not raw or raw == "1":
        return None
    if raw.startswith(COPY_MARK):
        return zlib.decompress(base64.b64decode(raw[len(COPY_MARK):])).decode()
    return raw
