"""Когда обновлять полную копию коллекции для слежки — расписание по формуле (шаг 5, 13.12.2026).

Раньше копия каждой коллекции «старела» через 5 минут (CACHE_TTL), и слежка тут же просила
перекачать её целиком — что маленькую Plush Pepes (3 запроса), что Myth Masks (~140). Лимит
GetGems один, и большие коллекции съедали его у всех.

Теперь у каждой коллекции свой интервал T. Задача — при бюджете B (запросов в секунду на
обновления копий) сделать суммарное «устаревание» минимальным: min Σ wᵢ·Tᵢ/2 при Σ cᵢ/Tᵢ = B.
Решение (метод Лагранжа) — закон квадратного корня:

    Tᵢ = √(cᵢ / wᵢ) · Σⱼ √(cⱼ·wⱼ) / B

  cᵢ — цена перекачки (запросов): ≈ лотов/100 + 15 дорожек (до 300 лотов — просто страницы);
  wᵢ — вес: сколько слежек на коллекции; «глубокие» инструменты (им нужна вся копия — лот
       может стоять где угодно по цене) весят DEEP_WEIGHT, лёгкие (Sniper, Floor drop — им
       хватает дешёвого края, его даёт первая страница раз в 10–30 с) — LIGHT_WEIGHT.

Большие коллекции обновляются реже, но не пропорционально размеру, а по корню из него;
коллекции, где стоят глубокие инструменты и много людей, — чаще. Расчёт и вывод — в Doc
«Overwatch — скорость и лимиты», раздел «Интервал сверки: формула».
"""
import math

from config import tuning   # «ручки» — в одном месте (п.10)

BUDGET = tuning.REFRESH_BUDGET / 300   # запросов в секунду на обновления копий для слежек (из ~85 фона за 5 мин)
MIN_EVERY = tuning.REFRESH_MIN_EVERY   # с — чаще не обновляем даже крошечные коллекции
MAX_EVERY = tuning.REFRESH_MAX_EVERY   # с — реже не бывает даже у огромных
DEEP_TOOLS = {"model", "rares", "arb", "numbers", "black", "target"}
DEEP_WEIGHT = 1.0
LIGHT_WEIGHT = 0.3


def cost(lots: int) -> float:
    """Сколько запросов к GetGems стоит перекачать коллекцию (как грузит fetchers/getgems.py)."""
    pages = math.ceil(max(lots, 1) / 100)
    return float(pages if lots <= 300 else pages + 15)


def weight(tools: list[str]) -> float:
    return sum(DEEP_WEIGHT if t in DEEP_TOOLS else LIGHT_WEIGHT for t in tools) or LIGHT_WEIGHT


def intervals(costs: dict[str, float], weights: dict[str, float], budget: float = BUDGET) -> dict[str, float]:
    """Интервал обновления (с) для каждой коллекции — по закону квадратного корня, в [MIN, MAX]."""
    if not costs:
        return {}
    total = sum(math.sqrt(costs[n] * weights.get(n, LIGHT_WEIGHT)) for n in costs)
    out = {}
    for n, c in costs.items():
        t = math.sqrt(c / weights.get(n, LIGHT_WEIGHT)) * total / budget
        out[n] = min(MAX_EVERY, max(MIN_EVERY, t))
    return out
