"""Счётчики разбора чужих страниц (parsehealth.py, 13.12.2026, п.13)."""
import asyncio

import parsehealth


class HashRedis:
    def __init__(self):
        self.h = {}

    def pipeline(self):
        r = self

        class P:
            def __init__(self):
                self.ops = []

            def hincrby(self, k, f, n):
                self.ops.append((k, f, n))

            def expire(self, k, ttl):
                pass

            async def execute(self):
                for k, f, n in self.ops:
                    r.h.setdefault(k, {})[f] = r.h.get(k, {}).get(f, 0) + n
        return P()

    async def hgetall(self, k):
        return {f: str(n) for f, n in self.h.get(k, {}).items()}


def test_counts_and_warns_only_on_real_trouble():
    r = HashRedis()

    async def run():
        for _ in range(20):
            await parsehealth.note("tme_page", True, r)
        for _ in range(3):
            await parsehealth.note("tme_page", False, r)      # 3 из 23 — заглушки t.me бывают, не тревога
        for _ in range(6):
            await parsehealth.note("Fragment", False, r)      # 6 из 7 — сломалось
        await parsehealth.note("Fragment", True, r)
        return await parsehealth.today(r)
    stats = asyncio.run(run())
    assert stats == {"tme_page": {"ok": 20, "bad": 3}, "Fragment": {"ok": 1, "bad": 6}}
    warns = parsehealth.warnings(stats)
    assert len(warns) == 1 and warns[0].startswith("Fragment: не разобрали 6 из 7")


def test_note_never_breaks_the_caller():
    class Broken:
        def pipeline(self):
            raise ConnectionError("redis down")
    asyncio.run(parsehealth.note("tme_image", True, Broken()))   # без исключения
