"""Лента событий GetGems в теневом режиме (events.py, 13.12.2026)."""
import asyncio
import time
from collections import deque
from decimal import Decimal

import events
from models import Marketplace


class HashRedis:
    """Подмена Redis со строками, hash и pipeline — ровно то, что зовёт events.py."""
    def __init__(self):
        self.d = {}

    async def get(self, k):
        return self.d.get(k)

    async def set(self, k, v):
        self.d[k] = str(v)

    async def hset(self, k, mapping):
        self.d.setdefault(k, {}).update({a: str(b) for a, b in mapping.items()})

    async def hgetall(self, k):
        return dict(self.d.get(k) or {})

    async def hdel(self, k, *fields):
        for f in fields:
            (self.d.get(k) or {}).pop(f, None)

    async def hincrby(self, k, f, n):
        h = self.d.setdefault(k, {})
        h[f] = str(int(h.get(f, 0)) + n)

    async def expire(self, k, ttl):
        pass

    async def delete(self, k):
        self.d.pop(k, None)

    async def exists(self, k):
        return int(bool(self.d.get(k)))

    async def sadd(self, k, *vals):
        self.d.setdefault(k, set()).update(vals)

    def pipeline(self):
        r, ops = self, []

        class P:
            def __getattr__(self, name):
                return lambda *a, **kw: ops.append((name, a, kw)) or self

            async def execute(self):
                return [await getattr(r, n)(*a, **kw) for n, a, kw in ops]
        return P()


NAMES = {"EQcol": "Myth Masks"}


def ev(kind, addr, ts, price=None, currency="TON", col="EQcol", h=None):
    td = {"type": kind}
    if price is not None:
        td.update(price=str(price), currency=currency)
    return {"address": addr, "collectionAddress": col, "timestamp": ts, "typeData": td,
            "hash": h or f"{kind}:{addr}:{ts}"}


def stats(r):
    return {k: int(v) for k, v in r.d.get(events.STATS_KEY, {}).items()}


def test_shadow_counts_what_the_feed_saw_first(make_listing):
    r = HashRedis()
    t0 = time.time()
    a = make_listing(nft_address="a", price_ton=Decimal("10"))
    b = make_listing(nft_address="b", price_ton=Decimal("12"))
    gone = make_listing(nft_address="g", price_ton=Decimal("11"))
    mrkt = make_listing(nft_address="m", price_ton=Decimal("9"), marketplace=Marketplace.MRKT)
    asyncio.run(events.on_store(r, "Myth Masks", [a, b, gone, mrkt], t0 - 100))   # база
    assert stats(r) == {"loads": 1}

    ms = int((t0 - 60) * 1000)
    asyncio.run(events.remember(r, ev("putUpForSale", "n", ms, 8), NAMES))       # новый лот
    asyncio.run(events.remember(r, ev("putUpForSale", "a", ms, 9), NAMES))       # подешевел
    asyncio.run(events.remember(r, ev("sold", "g", ms), NAMES))                   # продан
    asyncio.run(events.remember(r, ev("putUpForSale", "x", ms, 7), NAMES))       # в копию не попал
    new = make_listing(nft_address="n", price_ton=Decimal("8"))
    a2 = make_listing(nft_address="a", price_ton=Decimal("9"))
    quiet = make_listing(nft_address="q", price_ton=Decimal("15"))               # лента не видела
    asyncio.run(events.on_store(r, "Myth Masks", [a2, b, new, quiet, mrkt], t0))

    s = stats(r)
    assert s["changes"] == 3 and s["changes_seen"] == 2          # n и a — из ленты, q — нет
    assert s["removals"] == 1 and s["removals_seen"] == 1        # g
    assert s["puts_checked"] == 3 and s["puts_confirmed"] == 2   # x не подтвердился
    assert s["lead_sum"] >= 2 * 59                               # знали на ~минуту раньше
    assert r.d[events.PUT_KEY.format("Myth Masks")] == {}        # сверенное убрано
    assert set(r.d[events.GG_KEY.format("Myth Masks")]) == {"a", "b", "n", "q"}   # MRKT не в базе


def test_events_after_load_start_wait_for_next_load(make_listing):
    r = HashRedis()
    t0 = time.time()
    asyncio.run(events.on_store(r, "Myth Masks", [make_listing(nft_address="a")], t0 - 100))
    asyncio.run(events.remember(r, ev("putUpForSale", "n", int((t0 + 5) * 1000), 8), NAMES))
    asyncio.run(events.on_store(r, "Myth Masks", [make_listing(nft_address="a")], t0))
    assert "puts_checked" not in stats(r)                        # ещё не сверяли
    assert "n" in r.d[events.PUT_KEY.format("Myth Masks")]       # ждёт следующую загрузку


def test_usdt_and_unknown_collections_are_skipped():
    r = HashRedis()
    r.d[events.GG_KEY.format("Myth Masks")] = {"a": "1"}          # база сверки есть
    assert asyncio.run(events.remember(r, ev("putUpForSale", "u", 1, 5, currency="USDT"), NAMES))
    assert events.PUT_KEY.format("Myth Masks") not in r.d or not r.d[events.PUT_KEY.format("Myth Masks")]
    assert not asyncio.run(events.remember(r, ev("putUpForSale", "z", 1, 5, col="EQother"), NAMES))


def test_poll_pages_dedupes_and_moves_the_mark(monkeypatch):
    r = HashRedis()
    r.d[events.LAST_KEY] = "500"                                  # прошлый опрос дошёл до 500 мс
    r.d[events.GG_KEY.format("Myth Masks")] = {"a0": "1"}
    pages = [([ev("putUpForSale", f"a{i}", 1000 + i, 5) for i in range(100)], "c1"),
             ([ev("putUpForSale", "a99", 1099, 5), ev("sold", "b", 2000),
               ev("burn", "z", 2500, col="EQother")], None)]
    asked = []

    async def page(params):
        asked.append(dict(params).get("after"))
        return pages[len(asked) - 1]
    monkeypatch.setattr(events, "_page", page)
    n = asyncio.run(events.poll_once(r, NAMES, deque(maxlen=50)))
    assert asked == [None, "c1"]
    assert pages and r.d[events.LAST_KEY] == "2500"                                  # вторая страница по курсору
    assert n == 101                                               # повтор a99 не считан
    assert stats(r)["ev_unknown_collection"] == 1


def test_no_baseline_no_memory():
    """Коллекцию целиком не загружали — событие только считаем, не копим."""
    r = HashRedis()
    assert asyncio.run(events.remember(r, ev("putUpForSale", "n", 1, 8), NAMES))
    assert events.PUT_KEY.format("Myth Masks") not in r.d
    assert stats(r)["ev_no_baseline"] == 1


# ── шаг 3: лента поверх копии в слежке (watcher._apply_events) ─────────────────

def test_pending_reads_unchecked_events():
    r = HashRedis()
    r.d["ev:put:Myth Masks"] = {"A": "12.5|1000"}
    r.d["ev:gone:Myth Masks"] = {"B": "sold|2000", "C": "broken"}
    puts, gones = asyncio.run(events.pending(r, "Myth Masks"))
    assert puts == {"A": (Decimal("12.5"), 1000)}
    assert gones == {"B": ("sold", 2000)}


def _overlay(monkeypatch, make_listing, copy, puts=None, gones=None, details=None):
    import watcher

    async def pending(redis, name):
        return puts or {}, gones or {}

    asked = []

    async def lot_details(addr, name, col_addr):
        asked.append(addr)
        return (details or {}).get(addr)

    monkeypatch.setattr(events, "pending", pending)
    import watch_lots
    monkeypatch.setattr(watch_lots, "_lot_details", lot_details)
    by_addr = {lot.nft_address: lot for lot in copy}
    asyncio.run(watcher._apply_events("Myth Masks", "COL", by_addr))
    return by_addr, asked


def _l(make_listing, addr, price, market=Marketplace.GETGEMS, num=None):
    return make_listing(uid=f"x:{addr}", nft_address=addr, name=f"Myth Mask #{num or addr}",
                        price_ton=Decimal(price), marketplace=market, model="Pink Crush")


def test_overlay_removes_sold_and_cancelled(monkeypatch, make_listing):
    copy = [_l(make_listing, "1", 10), _l(make_listing, "2", 11),
            _l(make_listing, "3", 12, Marketplace.MRKT), _l(make_listing, "4", 13, Marketplace.MRKT)]
    got, _ = _overlay(monkeypatch, make_listing, copy,
                      gones={"1": ("sold", 1), "2": ("cancelSale", 1), "3": ("cancelSale", 1), "4": ("burn", 1)})
    assert set(got) == {"3"}          # снятие с GetGems не трогает лот MRKT; продажа и сжигание — трогают


def test_overlay_new_price_and_new_lot(monkeypatch, make_listing):
    copy = [_l(make_listing, "1", 10)]
    fresh = _l(make_listing, "9", 1, Marketplace.MRKT)          # /nft: модель есть, цена и маркет — из ленты
    got, asked = _overlay(monkeypatch, make_listing, copy,
                          puts={"1": (Decimal("8"), 5000), "9": (Decimal("7"), 6000), "8": (Decimal("5"), 6000)},
                          details={"9": fresh})
    assert got["1"].price_ton == Decimal("8") and got["1"].price_nano == 8 * 10**9
    new = got["9"]
    assert new.price_ton == Decimal("7") and new.marketplace is Marketplace.GETGEMS
    assert new.listing_url.endswith("/9") and new.model == "Pink Crush" and new.fetched_at == 6
    assert "8" not in got             # подробностей не дали (лимит) — подождёт следующего прохода
    assert asked == ["9", "8"]        # лоты из копии не дозапрашиваем


def test_overlay_one_card_per_gift(monkeypatch, make_listing):
    copy = [_l(make_listing, "F1", 5, Marketplace.FRAGMENT, num=77), _l(make_listing, "F2", 20, Marketplace.FRAGMENT, num=78)]
    details = {"G1": _l(make_listing, "G1", 1, num=77), "G2": _l(make_listing, "G2", 1, num=78)}
    got, _ = _overlay(monkeypatch, make_listing, copy,
                      puts={"G1": (Decimal("9"), 1), "G2": (Decimal("9"), 1)}, details=details)
    assert set(got) == {"F1", "G2"}   # #77 дешевле на Fragment — остаётся он; #78 на GetGems дешевле — карточка GetGems



def test_event_wakes_its_collection(make_listing):
    """Шаг 5 (14.12): событие ленты будит слежку своей коллекции (watch:wake)."""
    r = HashRedis()
    asyncio.run(r.hset(events.GG_KEY.format("Myth Masks"), {"x": "1"}))     # база сверки есть
    asyncio.run(events.remember(r, ev("putUpForSale", "a", 1000, price=5), NAMES))
    assert r.d[events.WAKE_KEY] == {"Myth Masks"}
