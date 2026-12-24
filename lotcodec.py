"""Лот ↔ JSON и сжатая копия коллекции в Redis (24.12.2026: вынесено из orchestrator.py —
копиями пользуется ещё и mirror.py)."""
import base64
import json
import zlib
from collections import OrderedDict
from collections.abc import Callable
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


class ParseMemo:
    """Разбор hash из Redis с памятью: заново разбираем только изменившиеся строки. Слежка читает одни и те
    же события коллекции каждые пару секунд, а меняется в них несколько штук (25.12.2026).
    Результаты общие — менять их нельзя (для лота — dataclasses.replace)."""

    def __init__(self, parse: Callable[[str], object], groups: int = 16):
        self.parse, self.groups = parse, groups
        self._memo: OrderedDict[str, dict[str, tuple[str, object]]] = OrderedDict()

    def read(self, group: str, raw: dict[str, str]) -> dict[str, object]:
        old, new = self._memo.pop(group, {}), {}
        for field, text in raw.items():
            was = old.get(field)
            new[field] = was if was is not None and was[0] == text else (text, self.parse(text))
        self._memo[group] = new
        while len(self._memo) > self.groups:
            self._memo.popitem(last=False)
        return {field: value for field, (_, value) in new.items()}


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
