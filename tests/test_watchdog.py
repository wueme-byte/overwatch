"""Сторож (watchdog.py), 14.12.2026."""
import asyncio

import watchdog


class R:
    def __init__(self, at=None, e429=0):
        self.h = {"at": str(at)} if at else {}
        self.e429, self.kv, self.s = e429, {}, set()

    async def hget(self, k, f): return self.h.get(f)
    async def zcount(self, k, a, b): return self.e429
    async def smembers(self, k): return set(self.s)
    async def get(self, k): return self.kv.get(k)
    async def set(self, k, v, ex=None): self.kv[k] = v
    async def sadd(self, k, v): self.s.add(v)
    async def srem(self, k, v): self.s.discard(v)
    async def delete(self, k): self.kv.pop(k, None)


def test_problems():
    assert watchdog.problems(30, 0) == {}
    assert set(watchdog.problems(400, 0)) == {"silent"} and set(watchdog.problems(None, 0)) == {"silent"}
    assert set(watchdog.problems(10, 11)) == {"limited"}


def test_tells_once_then_recovery(monkeypatch):
    told = []

    async def tell(text):
        told.append(text)
        return True
    monkeypatch.setattr(watchdog, "_tell", tell)
    r = R(at=1000, e429=0)
    assert asyncio.run(watchdog.check_once(r, now=1300)) == ["silent"]          # 5 мин тишины
    assert asyncio.run(watchdog.check_once(r, now=1360)) == []                  # тот же час — молчим
    r.h["at"] = "1395"
    assert asyncio.run(watchdog.check_once(r, now=1400)) == ["ok:silent"]       # снова работает
    assert "молчит уже 5 мин" in told[0] and "снова работает" in told[1]
