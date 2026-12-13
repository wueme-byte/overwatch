"""Расписание обновлений копий для слежки (refresh.py, шаг 5, 13.12.2026)."""
import asyncio
import math

import refresh
import watch_lots
import watcher


def test_cost_matches_the_loader():
    assert refresh.cost(36) == 1 and refresh.cost(289) == 3           # до 300 — просто страницы
    assert refresh.cost(12477) == 125 + 15                            # дальше — ещё 15 дорожек по цене


def test_square_root_law_and_budget():
    costs = {"Myth Masks": 140.0, "Plush Pepes": 3.0, "Snoop Cigars": 52.0}
    weights = {n: 1.0 for n in costs}
    t = refresh.intervals(costs, weights, budget=0.7)
    assert t["Myth Masks"] > t["Snoop Cigars"] > t["Plush Pepes"]    # больше — реже
    # но не пропорционально размеру: в 47 раз больше → реже лишь в √47 ≈ 6.8 раза (если не упёрлись в края)
    raw = {n: math.sqrt(c) * sum(math.sqrt(x) for x in costs.values()) / 0.7 for n, c in costs.items()}
    assert abs(raw["Myth Masks"] / raw["Plush Pepes"] - math.sqrt(140 / 3)) < 1e-9
    spent = sum(costs[n] / raw[n] for n in costs)                    # без краёв тратим ровно бюджет
    assert abs(spent - 0.7) < 1e-9
    assert all(refresh.MIN_EVERY <= v <= refresh.MAX_EVERY for v in t.values())


def test_deep_tools_get_fresher_copies():
    costs = {"A": 60.0, "B": 60.0}
    t = refresh.intervals(costs, {"A": refresh.weight(["rares", "model"]), "B": refresh.weight(["sniper"])})
    assert t["A"] < t["B"]


def test_watcher_asks_refresh_only_when_older_than_its_interval(monkeypatch):
    monkeypatch.setattr(watch_lots, "_sizes", {"Old": 500, "Young": 500})
    monkeypatch.setattr(watch_lots, "_refreshing", {})
    ages = {"Old": 10_000.0, "Young": 5.0}

    async def age(name):
        return ages[name]
    asked = []

    async def fake_refresh(name, every):
        asked.append(name)
    monkeypatch.setattr(watcher.orchestrator, "copy_age", age)
    monkeypatch.setattr(watch_lots, "_refresh", fake_refresh)

    async def main():
        await watcher._refresh_due({"Old": [{"tool": "rares"}], "Young": [{"tool": "rares"}]})
        await asyncio.sleep(0)
    asyncio.run(main())
    assert asked == ["Old"]
