"""Подогрев (warm.py): штабы по весу, свежие копии не качаем (13.12.2026)."""
import asyncio

import warm
import contextlib


def test_rank_more_people_first_then_fresher():
    entries = [("Big Years\t1", 100.0), ("Bow Ties\t1", 300.0), ("Bow Ties\t2", 50.0),
               ("Vice Creams\t3", 200.0), ("Big Years\t2", 10.0), ("Easter Eggs\t1", 200.0)]
    # Bow Ties и Big Years — по 2 человека (Bow Ties свежее); дальше по одному, свежее раньше,
    # при равной свежести — по имени
    assert warm.rank_hq(entries) == ["Bow Ties", "Big Years", "Easter Eggs", "Vice Creams"]


class _Redis:
    def __init__(self, old=(), seen=None):
        self.old, self.seen = set(old), dict(seen or {})

    async def smembers(self, k):
        return set(self.old) if k == warm.HQ_OLD_KEY else set()

    async def delete(self, k):
        if k == warm.HQ_OLD_KEY:
            self.old.clear()

    async def zadd(self, k, mapping):
        self.seen.update(mapping)

    async def zremrangebyscore(self, k, lo, hi):
        self.seen = {m: t for m, t in self.seen.items() if t > hi}

    async def zrange(self, k, a, b, withscores=False):
        return list(self.seen.items())


def test_old_set_is_migrated_and_stale_entries_dropped():
    r = _Redis(old={"Loot Bags"}, seen={"Ice Creams\t5": 1.0})        # Ice Creams — давно
    names = asyncio.run(warm._hq_collections(r))
    assert names == ["Loot Bags"]
    assert not r.old                                                    # set убран
    assert list(r.seen) == ["Loot Bags\tlegacy"]


def test_new_collections_are_not_counted_as_hq():
    import time
    r = _Redis(seen={"Myth Masks\t1": time.time(), "Bow Ties\t1": time.time()})
    assert asyncio.run(warm._hq_collections(r)) == ["Bow Ties"]


def test_warm_skips_fresh_copies(monkeypatch):
    fetched = []

    class Orch:
        redis = _Redis()

        async def is_fresh(self, name):
            return name == "Myth Masks"

        async def fetch_listings(self, name, force_refresh=False):
            fetched.append(name)
            return []

    monkeypatch.setattr(warm, "WARM_COLLECTIONS", ["Myth Masks", "Hoarse Horses"])
    calls = []

    async def sleep(s):                  # первый sleep — «дать API подняться», второй — конец круга
        calls.append(s)
        if len(calls) > 1:
            raise asyncio.CancelledError
    monkeypatch.setattr(warm.asyncio, "sleep", sleep)

    async def run():
        with contextlib.suppress(asyncio.CancelledError):
            await warm.warm_loop(Orch())
    asyncio.run(run())
    assert fetched == ["Hoarse Horses"]                                 # Myth Masks свежая — пропущена
