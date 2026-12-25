"""Какой шанс показать. Числа — table.json, их считает снайпер (gift-sniper: `python -m snipe table`):
математика живёт там. Номеров человеку не советуем: он набирает свой (решение владельца 25.12.2026)."""
import json
from bisect import bisect_left
from pathlib import Path

_T = json.loads(Path(__file__).with_name("table.json").read_text())
HEAT: dict[int, str] = {n: h for h, ns in _T["heat"].items() for n in ns}
RATES: list[float] = _T["rates"]
CHANCES: dict[str, list[list[float]]] = _T["chances"]
MAX_SHOTS = 8


def chances(number: int, rate: float) -> list[float]:
    """Шанс попасть с 1…MAX_SHOTS подарками. Скорость — ближайшая не меньшая из таблицы (осторожно)."""
    row = CHANCES[HEAT.get(number, "0.1")]
    return row[min(bisect_left(RATES, rate), len(RATES) - 1)]
