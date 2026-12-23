"""Какие номера предложить и какой шанс показать. Числа — table.json, их считает снайпер
(gift-sniper: `python -m snipe table`): математика живёт там, здесь только подбор."""
import json
from bisect import bisect_left
from pathlib import Path

_T = json.loads(Path(__file__).with_name("table.json").read_text())
SPECIAL: list[tuple[int, str, float]] = [tuple(r) for r in _T["numbers"]]
HEAT: dict[int, str] = {n: h for h, ns in _T["heat"].items() for n in ns}
RATES: list[float] = _T["rates"]
CHANCES: dict[str, list[list[float]]] = _T["chances"]
MAX_SHOTS = 8
PER_GROUP = 6
TOP_SHARE = 0.97         # до самого конца тиража выпуск не доходит — такие номера не предлагаем
AHEAD = 6                # ближайшая цель — не ближе стольких номеров: успеть прицелиться


def chances(number: int, rate: float) -> list[float]:
    """Шанс попасть с 1…MAX_SHOTS подарками. Скорость — ближайшая не меньшая из таблицы (осторожно)."""
    row = CHANCES[HEAT.get(number, "0.1")]
    return row[min(bisect_left(RATES, rate), len(RATES) - 1)]


def soonest(now: int, total: int) -> list[int]:
    """Ближайшие симпатичные: круглые десятки и сотни, две и три одинаковые цифры в конце."""
    out = set()
    for step, tail in ((10, 0), (100, 0), (100, 77), (1000, 0), (1000, 777)):
        n = (now + AHEAD) // step * step + tail
        out.add(n if n >= now + AHEAD else n + step)
    return sorted(n for n in out if n <= total)


def groups(now: int, total: int) -> list[dict]:
    """Номера по видам — только те, до которых выпуск ещё дойдёт; ценные важнее, порядок по возрастанию."""
    out = [{"id": "soon", "numbers": soonest(now, total)}]
    for g in ("same", "famous", "round", "row"):
        left = [(n, v) for n, kind, v in SPECIAL if kind == g and now + AHEAD <= n <= total * TOP_SHARE]
        left.sort(key=lambda r: (-r[1], r[0]))
        out.append({"id": g, "numbers": sorted(n for n, _ in left[:PER_GROUP])})
    return [g for g in out if g["numbers"]]
