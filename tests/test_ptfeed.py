"""Лента событий Portals (ptfeed.py, 15.12.2026): слежка и экран Search узнают о лоте за секунды."""
import asyncio
import json
import time
from decimal import Decimal

import pytest

import live
import ptfeed
import sales
import sources
import watch_lots
import watcher
from events import WAKE_KEY
from fetchers import portals
from models import Marketplace
from watch_match import LotIndex
from tests.test_portals import ITEM, _pt
from tests.test_watches import W, lot

COLS = {"260ec4de": ("Hoarse Horses", "EQcol")}
NFT = {**ITEM, "collection_id": "260ec4de"}
NFT.pop("tg_id")                      # в ленте его нет


class R:
    """Redis для ленты: hash, set, zset, pipeline."""
    def __init__(self):
        self.h, self.s, self.kv, self.z = {}, {}, {}, {}

    async def hset(self, k, mapping):
        self.h.setdefault(k, {}).update(mapping)

    async def hsetnx(self, k, f, v):
        d = self.h.setdefault(k, {})
        if f in d:
            return 0
        d[f] = v
        return 1

    async def hget(self, k, f): return self.h.get(k, {}).get(f)

    async def hdel(self, k, *fs):
        for f in fs:
            self.h.get(k, {}).pop(f, None)
    async def hgetall(self, k): return dict(self.h.get(k, {}))
    async def hincrby(self, k, f, n): self.h.setdefault(k, {})[f] = int(self.h.get(k, {}).get(f, 0)) + n
    async def expire(self, k, t): return 1
    async def sadd(self, k, v): self.s.setdefault(k, set()).add(v)
    async def get(self, k): return self.kv.get(k)
    async def set(self, k, v, ex=None): self.kv[k] = v
    async def delete(self, k): self.kv.pop(k, None)

    async def zadd(self, k, m): self.z.setdefault(k, {}).update(m)
    async def zremrangebyrank(self, k, a, b): return 0

    def pipeline(self):
        r, ops = self, []

        class P:
            def __getattr__(self, name):
                return lambda *a, **kw: ops.append((name, a, kw)) or self

            async def execute(self):
                return [await getattr(r, n)(*a, **kw) for n, a, kw in ops]
        return P()


def ev(kind, amount="142", at="2026-12-15T12:47:41.096637Z", **nft):
    return {"type": kind, "amount": amount, "created_at": at, "nft": {**NFT, **nft}}


def test_put_event_makes_a_lot_and_wakes_the_watch():
    r = R()
    assert asyncio.run(ptfeed.handle(r, ev("listing", "140"), COLS)) == "put"
    e = json.loads(r.h["ptev:Hoarse Horses"]["Hoarse Horse #9710"])
    assert e["k"] == "put" and e["price"] == "140"
    assert e["lot"]["price_ton"] == "140" and e["lot"]["marketplace"] == "Portals"
    assert e["lot"]["nft_address"] == "pt:HoarseHorse-9710" and e["lot"]["attributes"]["Model"] == "Detective"
    assert "Hoarse Horses" in r.s[WAKE_KEY]                     # слежка проверит сразу
    # адрес запомнен: следующий раз (и загрузка коллекции) — тот же
    assert r.h["pt:addr:Hoarse Horses"] == {"Hoarse Horse #9710": "pt:HoarseHorse-9710"}


def test_event_keeps_the_address_we_already_use():
    """Лот уже в копии под адресом зеркала GetGems — событие берёт его же (иначе второе сообщение)."""
    r = R()
    r.h["pt:addr:Hoarse Horses"] = {"Hoarse Horse #9710": "EQmirror"}
    asyncio.run(ptfeed.handle(r, ev("price_update", "139"), COLS))
    lot_d = json.loads(r.h["ptev:Hoarse Horses"]["Hoarse Horse #9710"])["lot"]
    assert lot_d["nft_address"] == "EQmirror" and lot_d["uid"] == "portals:EQmirror"


def test_sold_and_gone(monkeypatch):
    r = R()
    got = []

    async def record(redis, name, model, price, ts=None):
        got.append((name, model, price))
    monkeypatch.setattr(sales, "record", record)
    assert asyncio.run(ptfeed.handle(r, ev("purchase", "150"), COLS)) == "sold"
    assert got == [("Hoarse Horse #9710", "Detective", Decimal("150"))]    # цена сделки — в «последние продажи»
    assert asyncio.run(ptfeed.handle(r, ev("delist", None), COLS)) == "gone"
    assert json.loads(r.h["ptev:Hoarse Horses"]["Hoarse Horse #9710"])["k"] == "gone"   # последнее событие


def test_events_not_about_us_are_skipped():
    r = R()
    assert asyncio.run(ptfeed.handle(r, ev("offer"), COLS)) is None
    assert asyncio.run(ptfeed.handle(r, ev("listing", collection_id="other"), COLS)) is None
    assert not r.h.get("ptev:Hoarse Horses")


def test_pending_since_and_cleanup():
    r = R()
    now = time.time()
    r.h["ptev:X"] = {"A #1": json.dumps({"k": "gone", "ts": now - 100}), "A #2": json.dumps({"k": "gone", "ts": now - 10}),
                     "A #3": json.dumps({"k": "gone", "ts": now - 2 * ptfeed.EV_TTL})}
    assert set(asyncio.run(ptfeed.pending(r, "X", now - 50))) == {"A #2"}
    assert set(r.h["ptev:X"]) == {"A #1", "A #2"}             # старше часа — убрано


def test_poll_follows_the_cursor(monkeypatch):
    r = R()
    calls = []

    async def feed(after):
        calls.append(after)
        if len(calls) == 1:
            return [ev("listing", at=f"2026-12-15T12:00:{i % 60:02d}Z", external_collection_number=i + 1, id=f"n{i}")
                    for i in range(100)], "c1"
        return [ev("listing", at="2026-12-15T12:01:00Z", external_collection_number=500, id="n500")], "c2"
    monkeypatch.setattr(portals, "feed", feed)
    n = asyncio.run(ptfeed.poll_once(r, COLS, __import__("collections").deque(maxlen=500)))
    assert n == 101 and calls[1] == "c1" and r.kv[ptfeed.CURSOR_KEY] == "c2"   # полная страница — сразу следующая
    # после перезапуска — с запомненного места, если ему не больше 14 мин; старше — с «сейчас»
    fresh = ptfeed._iso(time.time() - 30)
    r.kv[ptfeed.CURSOR_KEY] = fresh
    calls.clear()
    asyncio.run(ptfeed.poll_once(r, COLS, __import__("collections").deque(maxlen=500)))
    assert calls[0] == fresh
    r.kv[ptfeed.CURSOR_KEY] = ptfeed._iso(time.time() - 20 * 60)
    calls.clear()
    asyncio.run(ptfeed.poll_once(r, COLS, __import__("collections").deque(maxlen=500)))
    assert time.time() - ptfeed._ts(calls[0]) < 60


# --- слежка: лента поверх копии -----------------------------------------------------------

@pytest.fixture
def feed_lots(monkeypatch):
    def setup(evs: dict, ver=None):
        async def pending(redis, name, since=0):
            return evs

        class Rd:
            async def get(self, k):
                return ver
        monkeypatch.setattr(ptfeed, "pending", pending)
        monkeypatch.setattr(watch_lots, "redis", Rd())
    return setup


def _put(make_listing, gift, price, addr=None, ts=None):
    x = _pt(make_listing, gift, price, addr=addr)
    x = x.__class__(**{**vars(x), "attributes": {"pt_feed": ts or time.time()}})
    d = json.loads(json.dumps(vars(x), default=str))
    return {"k": "put", "ts": time.time(), "price": price, "lot": d}


def test_watch_sees_new_lot_and_new_price(make_listing, feed_lots):
    have = _pt(make_listing, "Myth Mask #1", "10", addr="EQm1")
    by_addr = {"EQm1": have}
    feed_lots({"Myth Mask #1": _put(make_listing, "Myth Mask #1", "9", addr="pt:other"),   # подешевел
               "Myth Mask #2": _put(make_listing, "Myth Mask #2", "8", addr="pt:MythMask-2")})   # новый
    asyncio.run(watch_lots._apply_portals("Myth Masks", by_addr))
    assert set(by_addr) == {"EQm1", "pt:MythMask-2"}            # адрес прежний — повторного сообщения не будет
    assert by_addr["EQm1"].price_ton == Decimal("9") and by_addr["pt:MythMask-2"].price_ton == Decimal("8")


def test_watch_drops_sold_portals_lot_only(make_listing, feed_lots):
    pt = _pt(make_listing, "Myth Mask #1", "10", addr="EQm1")
    gg = make_listing(uid="getgems:g2", nft_address="g2", name="Myth Mask #2", price_ton=Decimal("9"))
    by_addr = {"EQm1": pt, "g2": gg}
    feed_lots({"Myth Mask #1": {"k": "sold", "ts": time.time()}, "Myth Mask #2": {"k": "gone", "ts": time.time()}})
    asyncio.run(watch_lots._apply_portals("Myth Masks", by_addr))
    assert set(by_addr) == {"g2"}            # снят с Portals — карточку GetGems того же подарка не трогаем


def test_watch_keeps_cheaper_card_elsewhere(make_listing, feed_lots):
    gg = make_listing(uid="getgems:g1", nft_address="g1", name="Myth Mask #1", price_ton=Decimal("7"))
    by_addr = {"g1": gg}
    feed_lots({"Myth Mask #1": _put(make_listing, "Myth Mask #1", "9")})
    asyncio.run(watch_lots._apply_portals("Myth Masks", by_addr))
    assert set(by_addr) == {"g1"}            # одна карточка на подарок — самая дешёвая


def test_fresh_feed_lot_is_not_rechecked(monkeypatch, make_listing):
    """Лот из ленты моложе PT_TRUST — сразу в сообщение, без лишнего запроса к Portals."""
    monkeypatch.setenv("PORTALS_API_KEY", "k")

    async def price_now(name):
        raise AssertionError("свежий лот из ленты не перепроверяем")
    monkeypatch.setattr(portals, "price_now", price_now)
    a = lot(make_listing, "pt:x", "8", market=Marketplace.PORTALS)
    a = a.__class__(**{**vars(a), "attributes": {**a.attributes, "pt_feed": time.time() - 3}})
    ok, failed, later = asyncio.run(watcher._verify(W(), [a], LotIndex([a]), {}))
    assert ok == [a] and not failed and not later


# --- экран Search ---------------------------------------------------------------------------

def _snap(present, pt, check_now=()):
    return live._Snapshot(present=present, history={}, hidden=set(), gone_now=set(), also_present=set(),
                          crafted=set(), check_now=set(check_now), pt=pt)


def test_screen_sold_and_gone_from_the_feed(make_listing):
    a = _pt(make_listing, "Myth Mask #1", "10", addr="EQm1")
    item = {"address": "EQm1", "name": "Myth Mask #1", "price_ton": "10"}
    present = {"EQm1": a}
    assert live._classify(item, _snap(present, {"Myth Mask #1": {"k": "sold"}})) == (live.SOLD, None)
    assert live._classify(item, _snap(present, {"Myth Mask #1": {"k": "gone"}})) == (live.GONE, None)
    # в продаже по ленте — t.me не спрашиваем (лёжа на Portals, подарок не сгорит)
    assert live._classify(item, _snap(present, {"Myth Mask #1": {"k": "put"}})) == (None, None)
    # глазик — всё равно спросим
    assert live._classify(item, _snap(present, {"Myth Mask #1": {"k": "put"}}, ["EQm1"])) == (None, live.EYE)
    # карточка GetGems того же подарка — событие Portals не про неё
    g = make_listing(uid="getgems:g1", nft_address="g1", name="Myth Mask #1")
    assert live._classify({**item, "address": "g1"}, _snap({"g1": g}, {"Myth Mask #1": {"k": "sold"}})) == (None, live.ROUTINE)


def test_screen_price_from_the_feed(make_listing, fake_redis):
    a = _pt(make_listing, "Myth Mask #1", "10", addr="EQm1")
    items = [{"address": "EQm1", "name": "Myth Mask #1", "price_ton": "10"}]
    out = asyncio.run(live.live_prices(fake_redis, [a], items, set(),
                                       pt_events={"Myth Mask #1": {"k": "put", "price": "9.5"}}))
    assert out == {"EQm1": "9.5"}


def test_feed_sale_is_not_recorded_twice(monkeypatch, make_listing, fake_redis):
    """Продажу Portals записала лента — живой опрос её второй раз не пишет."""
    got = []

    async def record(redis, name, model, price, ts=None):
        got.append(name)
    monkeypatch.setattr(sales, "record", record)

    async def zadd(k, m): return 1
    async def zrem(k, a, b): return 0
    fake_redis.zadd, fake_redis.zremrangebyscore = zadd, zrem

    async def hist(redis, col):
        return {}
    monkeypatch.setattr(live, "_history", hist)

    async def hidden(redis):
        return set()
    monkeypatch.setattr(live, "hidden_set", hidden)
    a = _pt(make_listing, "Myth Mask #1", "10", addr="EQm1")
    items = [{"address": "EQm1", "name": "Myth Mask #1", "price_ton": "10"}]
    st = asyncio.run(live.live_status(fake_redis, [a], items, pt_events={"Myth Mask #1": {"k": "sold"}}))
    assert st == {"EQm1": live.SOLD} and got == []


# --- загрузка коллекции: адрес лота не меняется --------------------------------------------

def test_load_keeps_known_address(make_listing):
    """Лот был «pt:…» (из ленты), потом его увидело зеркало GetGems — адрес остаётся прежним."""
    gg = [_pt(make_listing, "Myth Mask #1", "10", addr="EQmirror")]
    own = portals.Lots([_pt(make_listing, "Myth Mask #1", "10", addr="pt:MythMask-1")])
    out = sources.replace_mirror(gg, own, Marketplace.PORTALS, {"Myth Mask #1": "pt:MythMask-1"})
    assert [(x.nft_address, x.uid) for x in out] == [("pt:MythMask-1", "portals:pt:MythMask-1")]


# --- этап 3: новые лоты на экран Search ------------------------------------------------------

def _listing_ev(make_listing, gift, price, ev="listing", ago=3, model="Pink Crush", bg="Black"):
    x = _pt(make_listing, gift, price)
    x = x.__class__(**{**vars(x), "model": model, "attributes": {"Model": model, "Backdrop": bg}})
    now = time.time()
    return {"k": "put", "ev": ev, "ts": now - ago, "got": now - ago + 4, "price": price,
            "lot": json.loads(json.dumps(vars(x), default=str))}


def _pick(models=None, backdrops=None):
    from functools import partial
    from filters import apply_filters
    return partial(apply_filters, model=models, backdrop=backdrops, exact_model=True)


def test_new_lots_for_the_screen(make_listing):
    evs = {"Myth Mask #1": _listing_ev(make_listing, "Myth Mask #1", "9"),
           "Myth Mask #2": _listing_ev(make_listing, "Myth Mask #2", "8", ev="price_update"),   # смена цены — не новый
           "Myth Mask #3": _listing_ev(make_listing, "Myth Mask #3", "7", ago=120),             # давно — не новый
           "Myth Mask #4": _listing_ev(make_listing, "Myth Mask #4", "6"),                      # уже на экране
           "Myth Mask #5": _listing_ev(make_listing, "Myth Mask #5", "5", model="Other")}       # не под фильтр
    out = live.new_lots([], evs, 0, {"Myth Mask #4"}, _pick(["Pink Crush"]))
    assert [(lot.name, round(lag)) for lot, lag in out] == [("Myth Mask #1", 4)]


def test_new_lot_cheaper_elsewhere_is_skipped(make_listing):
    gg = make_listing(uid="getgems:g", nft_address="g", name="Myth Mask #1", price_ton=Decimal("8"))
    evs = {"Myth Mask #1": _listing_ev(make_listing, "Myth Mask #1", "9")}
    assert live.new_lots([gg], evs, 0, set(), _pick()) == []


def test_new_lots_only_after_since(make_listing):
    evs = {"Myth Mask #1": _listing_ev(make_listing, "Myth Mask #1", "9", ago=10)}
    assert live.new_lots([], evs, time.time() - 5, set(), _pick()) == []          # уже отдавали в прошлый раз
    assert len(live.new_lots([], evs, time.time() - 20, set(), _pick())) == 1


def test_feed_remembers_what_happened_and_when_we_saw_it():
    r = R()
    asyncio.run(ptfeed.handle(r, ev("listing", "140", at=ptfeed._iso(time.time() - 3)), COLS))
    e = json.loads(r.h["ptev:Hoarse Horses"]["Hoarse Horse #9710"])
    assert e["ev"] == "listing" and 2 < e["got"] - e["ts"] < 5


def test_event_survives_redis_failure_and_bad_event_is_skipped(monkeypatch):
    """Сбой Redis: событие прочтём снова; неразбираемое событие ленту не останавливает."""
    from collections import deque
    from redis.exceptions import ConnectionError as RedisDown
    evs = [{"nft": {"id": i}, "type": "listing", "created_at": "t"} for i in ("bad", "a", "b")]
    done, down = [], [True]

    async def feed(after):
        return evs, "next"

    async def handle(redis, ev, cols):
        i = ev["nft"]["id"]
        if i == "bad":
            raise ValueError("мусор")
        if i == "b" and down[0]:
            raise RedisDown()
        done.append(i)
        return "put"
    monkeypatch.setattr(ptfeed.portals, "feed", feed)
    monkeypatch.setattr(ptfeed, "handle", handle)
    r, seen = R(), deque()
    with pytest.raises(RedisDown):
        asyncio.run(ptfeed.poll_once(r, COLS, seen))
    assert ptfeed.CURSOR_KEY not in r.kv
    down[0] = False
    assert asyncio.run(ptfeed.poll_once(r, COLS, seen)) == 1
    assert done == ["a", "b"]
