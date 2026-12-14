"""Последние продажи модели (sales.py), 14.12.2026."""
import asyncio
from decimal import Decimal as D

import sales


class Z:
    def __init__(self):
        self.z = {}

    def pipeline(self):
        r, ops = self, []

        class P:
            def zadd(self, k, m): ops.append(("add", k, m))
            def zremrangebyrank(self, k, a, b): ops.append(("trim", k, a, b))
            def expire(self, k, t): pass

            async def execute(self):
                for op in ops:
                    if op[0] == "add":
                        r.z.setdefault(op[1], {}).update(op[2])
                    else:
                        items = sorted(r.z.get(op[1], {}).items(), key=lambda x: x[1])
                        keep = items[-(-op[3] - 1):] if op[3] < 0 else items
                        r.z[op[1]] = dict(keep)
        return P()

    async def zrevrange(self, k, a, b):
        items = sorted(self.z.get(k, {}).items(), key=lambda x: -x[1])
        return [m for m, _ in items[a:b + 1]]


def test_record_and_recent():
    r = Z()
    assert asyncio.run(sales.recent(r, "Myth Mask #1", "Pink Crush")) == []
    asyncio.run(sales.record(r, "Myth Mask #1", "Pink Crush", D("14.2"), 100))
    assert asyncio.run(sales.recent(r, "Myth Mask #9", "Pink Crush")) == [(D("14.2"), 100.0)]   # и одна продажа — с её временем
    asyncio.run(sales.record(r, "Myth Mask #7", "Pink Crush", D("13.9"), 200))
    asyncio.run(sales.record(r, "Myth Mask #8", "Other", D("99"), 300))               # другая модель — не в счёт
    assert asyncio.run(sales.recent(r, "Myth Mask #2", "Pink Crush")) == [(D("13.9"), 200.0), (D("14.2"), 100.0)]
    for i in range(15):
        asyncio.run(sales.record(r, "Myth Mask #1", "Pink Crush", D("10"), 1000 + i))
    assert len(r.z[sales.key("Myth Mask", "Pink Crush")]) == sales.KEEP                # храним последние 10


def test_caption_shows_recent_sales(make_listing):
    from alert_compose import _caption
    lot = make_listing(model="Pink Crush", name="Myth Mask #1")
    w = {"collection": "Myth Masks", "tool": "model", "lang": "ru", "mode": "tool", "price": None,
         "models": [], "backdrops": [], "markets": [], "params": {}}
    import time
    text = _caption(w, [lot], None, False, None, [(D("14.2"), time.time() - 3 * 3600), (D("13.9"), time.time() - 86400)])
    assert "🧾 продажи Pink Crush: 14.2 · 13.9 GRAM · последняя 3 ч назад" in text
