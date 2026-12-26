"""Сторож (watchdog.py), 14.12.2026."""
import asyncio

import watchdog


class R:
    def __init__(self, at=None, e429=()):
        self.h = {"at": str(at)} if at else {}
        self.e429, self.kv, self.s = [f"{t:.6f}" for t in e429], {}, set()
        self.used = 0                                  # запросов к GetGems за окно
        self.pt, self.gg = {}, {}                      # pt:denied, gg:denied

    async def hgetall(self, k): return dict({"pt:denied": self.pt, "gg:denied": self.gg}[k])

    async def hget(self, k, f): return self.h.get(f)
    async def zrangebyscore(self, k, a, b): return list(self.e429)
    async def zcount(self, k, a, b): return self.used
    async def smembers(self, k): return set(self.s)
    async def get(self, k): return self.kv.get(k)
    async def set(self, k, v, ex=None): self.kv[k] = v
    async def sadd(self, k, v): self.s.add(v)
    async def srem(self, k, v): self.s.discard(v)
    async def delete(self, k): self.kv.pop(k, None)


def test_problems():
    assert watchdog.problems(30, 0) == {}
    assert set(watchdog.problems(400, 0)) == {"silent"} and set(watchdog.problems(None, 0)) == {"silent"}
    assert set(watchdog.problems(10, 4)) == {"limited"} and watchdog.problems(10, 3) == {}


def test_silent_sniper():
    assert set(watchdog.problems(10, 0, sniper_age=700)) == {"sniper"} and watchdog.problems(10, 0, sniper_age=60) == {}
    assert "11 мин" in watchdog.TEXT["sniper"].format(mins=11) and set(watchdog.TEXT) == set(watchdog.OK_TEXT)


def test_429_counts_minutes_not_answers(monkeypatch):
    """14.12: 14 ответов в одну секунду — одна минута, не тревога; 4 разные минуты за час — тревога."""
    told = []

    async def tell(text):
        told.append(text)
        return True
    monkeypatch.setattr(watchdog, "_tell", tell)
    burst = [6000.5 + i / 100 for i in range(14)]
    assert asyncio.run(watchdog.check_once(R(at=6000, e429=burst), now=6010)) == []
    spread = [6000, 6200, 6500, 6900]
    assert asyncio.run(watchdog.check_once(R(at=7000, e429=spread), now=7010)) == ["limited"]
    assert "в 4 мин" in told[0]


def test_tells_once_then_recovery(monkeypatch):
    told = []

    async def tell(text):
        told.append(text)
        return True
    monkeypatch.setattr(watchdog, "_tell", tell)
    r = R(at=1000)
    assert asyncio.run(watchdog.check_once(r, now=1300)) == ["silent"]          # 5 мин тишины
    assert asyncio.run(watchdog.check_once(r, now=1360)) == []                  # тот же час — молчим
    r.h["at"] = "1395"
    assert asyncio.run(watchdog.check_once(r, now=1400)) == ["ok:silent"]       # снова работает
    assert "молчит уже 5 мин" in told[0] and "снова работает" in told[1]


def test_portals_key_denied(monkeypatch):
    """15.12: Portals не пускает по ключу дольше 5 мин — пишем владельцу; короткий отказ — нет."""
    told = []

    async def tell(text):
        told.append(text)
        return True
    monkeypatch.setattr(watchdog, "_tell", tell)
    r = R(at=1000)
    r.pt = {"code": "PARTNER_FREE_PLAN_CONDITIONS", "since": "900"}
    assert asyncio.run(watchdog.check_once(r, now=1010)) == []                  # 2 мин — подождём
    r.h["at"] = "1240"
    assert asyncio.run(watchdog.check_once(r, now=1250)) == ["portals"]
    assert "PARTNER_FREE_PLAN_CONDITIONS" in told[0] and "10 GRAM" in told[0]
    r.pt, r.h["at"] = {}, "1300"
    assert asyncio.run(watchdog.check_once(r, now=1310)) == ["ok:portals"]


def test_getgems_key_denied(monkeypatch):
    """22.12: кончилась оплата ключа GetGems — пишем через 2 мин, повтор раз в 6 ч, потом «снова принимает»."""
    told = []

    async def tell(text):
        told.append(text)
        return True
    monkeypatch.setattr(watchdog, "_tell", tell)
    r = R(at=1000)
    r.gg = {"code": "402", "since": "950"}

    def check(now):
        r.h["at"] = str(now)
        return asyncio.run(watchdog.check_once(r, now=now))
    assert check(1010) == []
    assert check(1100) == ["getgems"] and "оплата (402)" in told[0]
    assert check(1100 + 2 * 3600) == []
    assert check(1100 + 6 * 3600) == ["getgems"]
    r.gg = {}
    assert check(1200 + 6 * 3600) == ["ok:getgems"]


def test_full_limit_and_late_stream(monkeypatch):
    """27.12.2026: лимит GetGems был занят полчаса, поток отстал на 26 мин, а сторож молчал."""
    told = []

    async def tell(text):
        told.append(text)
        return True
    monkeypatch.setattr(watchdog, "_tell", tell)
    monkeypatch.setattr(watchdog.settings, "UPDATES_LIVE", True)
    r = R(at=10_000)
    r.used, r.kv[watchdog.mirror.CAUGHT] = 380, str(9_990_000)

    def check(now):
        r.h["at"] = str(now)
        return asyncio.run(watchdog.check_once(r, now=now))
    assert check(10_000) == [] and check(10_290) == []                          # всплеск короче окна — не тревога
    assert check(10_360) == ["crowded"] and "6 мин" in told[-1]
    assert check(10_700) == ["stream"] and "11 мин" in told[-1]
    r.used, r.kv[watchdog.mirror.CAUGHT] = 200, str(10_750_000)
    assert set(check(10_760)) == {"ok:crowded", "ok:stream"} and watchdog.FULL_KEY not in r.kv
