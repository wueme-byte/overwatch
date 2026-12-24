"""Поток /nfts/updates в теневом режиме (updates.py): состояние лота, запись, сверка с полной загрузкой."""
import asyncio
import json
import time
from types import SimpleNamespace

import pytest

import ptfeed
import updates as up
from fetchers import getgems as api
from models import Marketplace
from tests.test_events import HashRedis

NAME, COL = "Myth Masks", "EQcol"
NAMES = {COL: NAME}
MRKT, PORTALS = "https://t.me/mrkt/app?startapp=1", "https://t.me/portals/market?startapp=1"


class Redis(HashRedis):
    async def set(self, k, v, ex=None):
        self.d[k] = str(v)

    async def hget(self, k, f):
        return (self.d.get(k) or {}).get(f)

    async def lpush(self, k, *v):
        self.d.setdefault(k, [])[:0] = v

    async def ltrim(self, k, a, b):
        self.d[k] = self.d[k][a:b + 1]

    async def scan_iter(self, mask):
        for k in [k for k in self.d if k.startswith(mask.rstrip("*"))]:
            yield k


def item(addr, price=None, link=None, **kw):
    s = None if price is None else {"type": "ExternalSale" if link else "FixPriceSale", "fullPrice": str(price),
                                    "currency": "TON", "link": link}
    return {"address": addr, "collectionAddress": COL, "name": f"Myth Mask #{addr}", "sale": s, **kw}


def lots(**prices):
    return [SimpleNamespace(nft_address=a, price_nano=p, currency="TON", marketplace=Marketplace.MRKT)
            for a, p in prices.items()]


def stat(r):
    return {k: int(v) for k, v in r.d.get(up.STATS, {}).items() if ":" in k}


@pytest.fixture
def r():
    """Коллекция, у которой уже есть снимок: a, b, c, d по 10 на MRKT; поток прочитан."""
    r = Redis()

    async def go():
        t = time.time() - 1000
        await up.on_store(r, NAME, lots(z=1), t)                 # первая загрузка только включает запись
        assert up.BASE.format(NAME) not in r.d
        await r.set(up.CAUGHT, int((time.time() + 60) * 1000))
        await up.on_store(r, NAME, lots(a=10, b=10, c=10, d=10), t)
    asyncio.run(go())
    return r


def test_state_matches_full_load_rules():
    assert up.state_of(item("x", 5, MRKT)) == up.state_of_lot(lots(x=5)[0])
    assert up.state_of(item("x", 5)) == f"{Marketplace.GETGEMS.value}|TON|5"
    assert up.state_of(item("x")) == up.GONE
    assert up.state_of({"sale": {"type": "Auction", "minBid": "5"}}) == up.GONE


def test_everything_the_stream_told_is_seen(r):
    async def go():
        ago = time.time() - 500
        for i in (item("a", 12, MRKT), item("b"), item("n", 7, MRKT)):
            assert await up.record(r, i, NAMES, ago)
        await up.on_store(r, NAME, lots(a=12, c=10, d=10, n=7), time.time())
    asyncio.run(go())
    assert stat(r) == {"MRKT:price:seen": 1, "MRKT:gone:seen": 1, "MRKT:new:seen": 1}


def test_wrong_false_late_and_missed(r):
    async def go():
        ago = time.time() - 500
        await up.record(r, item("a", 11, MRKT), NAMES, ago)      # поток: 11, на деле 12
        await up.record(r, item("d"), NAMES, ago)                # поток: снят, на деле стоит
        await up.on_store(r, NAME, lots(a=12, d=10), time.time())     # b и c пропали молча
        assert stat(r) == {"MRKT:price:wrong": 1, "MRKT:false": 1}
        await up.record(r, item("b"), NAMES, time.time())        # про b поток сказал позже
        k = up.MISS.format(NAME)
        r.d[k]["c"] = json.dumps({**json.loads(r.d[k]["c"]), "at": time.time() - up.LATE_S - 1})
        await up.on_store(r, NAME, lots(a=12, d=10), time.time())
    asyncio.run(go())
    s = stat(r)
    assert s["MRKT:gone:late"] == 1 and s["MRKT:gone:missed"] == 1
    assert json.loads(r.d[up.MISSED][0])["nft"] == "c" and not r.d.get(up.MISS.format(NAME))


def test_changes_during_the_load_are_not_judged(r):
    async def go():
        await up.record(r, item("a", 12, MRKT), NAMES, time.time())
        await up.on_store(r, NAME, lots(a=10, b=10, c=10, d=10), time.time())
        assert stat(r) == {} and "a" in r.d[up.CHG.format(NAME)]       # останется для следующей сверки
    asyncio.run(go())


def test_stream_behind_means_no_verdict(r):
    async def go():
        await r.set(up.CAUGHT, 1)
        await up.on_store(r, NAME, lots(a=99), time.time())
    asyncio.run(go())
    assert stat(r) == {} and set(r.d[up.BASE.format(NAME)]) == {"a", "b", "c", "d"}


def test_portals_lag_uses_their_own_feed(r):
    now = time.time()
    r.d[ptfeed.FEED_KEY.format(NAME)] = {"Myth Mask #p": json.dumps({"k": "put", "ts": now - 20, "price": "8"})}
    asyncio.run(up.record(r, item("p", 8 * 10**9, PORTALS), NAMES, now))
    asyncio.run(up.record(r, item("p", 9 * 10**9, PORTALS), NAMES, now))      # другая цена — другое событие
    assert stat(r) == {"lag:<30": 1}


def test_poll_resumes_and_forgets_after_a_broken_cursor(r, monkeypatch):
    asked, answers = [], [([item("a", 12, MRKT)] * up.PAGE, "c2"), ([item("b")], "c3"), api.ApiError(400, "BAD_CURSOR")]

    async def fake(**p):
        asked.append(p.get("after"))
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(api, "updates", fake)
    r.d[up.CURSOR] = "c1"
    assert asyncio.run(up.poll_once(r, NAMES)) == up.PAGE + 1
    assert asked == ["c1", "c2"] and r.d[up.CURSOR] == "c3"
    with pytest.raises(api.ApiError):
        asyncio.run(up.poll_once(r, NAMES))
    assert up.CURSOR not in r.d and up.BASE.format(NAME) not in r.d


def test_other_nfts_are_ignored(r):
    assert not asyncio.run(up.record(r, item("x", 5, collectionAddress="EQother"), NAMES, time.time()))
    assert asyncio.run(up.report(r)).startswith("запросов")
