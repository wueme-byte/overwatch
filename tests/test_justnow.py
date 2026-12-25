"""Экран показывает всё и со всех маркетов (25.12.2026): justnow.py, поток GetGems → экран, tgfeed.py."""
import asyncio
import time
from decimal import Decimal as D

import pytest

import justnow
import live
import sales
import tgfeed
import updates as up
from justnow import GONE, LEFT, NEW, PRICE, SOLD, Event
from models import Marketplace
from tests.test_mirror import Rd, full, mirror
from tests.test_strike import sync
from tests.test_updates import MRKT, NAME, NAMES, PORTALS, item

TON = 10**9


@pytest.fixture
def r(monkeypatch):
    monkeypatch.setattr(mirror, "names", {NAME})
    monkeypatch.setattr(up.settings, "UPDATES_LIVE", True)
    monkeypatch.setattr(up.markets, "fed", lambda: {Marketplace.PORTALS})
    mirror.reset()
    yield Rd()
    mirror.reset()


async def stream(r, *items):
    for x in items:
        await up.to_mirror(r, x, NAMES, time.time())
    return {a: (e.kind, e.sure) for a, e in justnow.of(NAME).items()}


@sync
async def test_stream_to_screen(r):
    await full(r, item("a", 5 * TON))
    # первый раз слышим — может, и давно продаётся; сменил цену; сняли; выставили снова — точно новый
    assert await stream(r, item("m", 7 * TON, MRKT)) == {"m": (NEW, False)}
    assert await stream(r, item("m", 6 * TON, MRKT)) == {"m": (NEW, False)}      # тут же поправили — всё ещё новый
    assert justnow.of(NAME)["m"].lot.price_ton == 6
    assert await stream(r, item("m", 0)) == {"m": (LEFT, True)}
    assert await stream(r, item("m", 8 * TON, MRKT)) == {"m": (NEW, True)}
    # у Portals своя лента — поток о нём молчит
    assert "p" not in await stream(r, item("p", 3 * TON, PORTALS))


def lot(make_listing, addr="m", price="7", market=Marketplace.MRKT, name="Myth Mask #7", at=None, **kw):
    return make_listing(uid=addr, nft_address=addr, name=name, price_ton=D(price), marketplace=market,
                        fetched_at=at or time.time() - 100, **kw)


def pick(lots):
    return lots


def test_new_lot_known_before_is_not_new(make_listing):
    x, now = lot(make_listing), time.time()
    copy = [lot(make_listing)]
    assert live.new_lots([], None, 0, set(), pick, {"m": Event(NEW, now, x, sure=False)}) == [(x, None)]
    assert live.new_lots(copy, None, 0, set(), pick, {"m": Event(NEW, now, x, sure=False)}) == []
    assert live.new_lots(copy, None, 0, set(), pick, {"m": Event(NEW, now, x)}) == [(x, None)]       # сняли и выставили снова
    assert live.new_lots([], None, now, set(), pick, {"m": Event(NEW, now - 1, x)}) == []            # уже отдавали
    assert live.new_lots([], None, 0, set(), pick, {"m": Event(PRICE, now, x)}) == []


def status(just, *present, addr="m", history=None, hidden=()):
    snap = live._Snapshot(present={x.nft_address: x for x in present}, history=history or {}, hidden=set(hidden),
                          gone_now=set(), also_present=set(), crafted=set(), check_now=set(), just=just)
    return live._classify({"address": addr, "name": "Myth Mask #7", "price_ton": "7", "model": None}, snap)


def test_new_lot_not_in_copy_yet_is_not_sold(make_listing):
    assert status({}) == (None, live.MISSING)
    assert status({"m": Event(NEW, time.time(), lot(make_listing))}) == (None, live.ROUTINE)


def test_left_lot_of_mrkt_is_checked_at_once(make_listing):
    copy = lot(make_listing)
    assert status({"m": Event(LEFT, time.time())}, copy) == (None, live.MISSING)
    newer = lot(make_listing, at=time.time() + 1)                  # копия свежее события — верим ей
    assert status({"m": Event(LEFT, time.time())}, newer) == (None, live.ROUTINE)
    portals = lot(make_listing, market=Marketplace.PORTALS)
    assert status({"m": Event(LEFT, time.time())}, portals) == (None, live.ROUTINE)


def test_left_lot_of_getgems_waits_for_its_history(make_listing):
    gg, now = lot(make_listing, market=Marketplace.GETGEMS), time.time()
    assert status({"m": Event(LEFT, now)}, gg) == (None, live.ROUTINE)
    assert status({"m": Event(LEFT, now)}, gg, history={"m": "sold"}) == (SOLD, None)
    assert status({"m": Event(LEFT, now)}, gg, history={"m": "cancelSale"}) == (GONE, None)
    assert status({"m": Event(LEFT, now - 60)}, gg) == (None, live.MISSING)


def test_price_from_stream(make_listing, fake_redis, monkeypatch):
    async def no_page(*a):
        return None
    monkeypatch.setattr(live, "first_page", no_page)
    items = [{"address": "m", "price_ton": "7", "name": "Myth Mask #7"}]
    just = {"m": Event(PRICE, time.time(), lot(make_listing, price="6"))}
    assert asyncio.run(live.live_prices(fake_redis, [lot(make_listing)], items, set(), just=just)) == {"m": "6"}


# ── маркет Telegram ──

class Market:
    enabled = True

    def __init__(self):
        self.new, self.cheap, self.sold, self.asked = [], [], {}, []

    async def newest(self, addr, name, limit=50):
        return self.new

    async def get_listings(self, addr, name, limit):
        return self.cheap

    async def last_sale(self, slug):
        self.asked.append(slug)
        return self.sold.get(slug)


@pytest.fixture
def tg(monkeypatch, make_listing):
    m = Market()
    monkeypatch.setattr(tgfeed, "telegram_market", m)
    monkeypatch.setattr(tgfeed, "_looks", {})
    m.lot = lambda n, price: lot(make_listing, f"tg:MythMask-{n}", price, Marketplace.TELEGRAM, f"Myth Mask #{n}", model="Aero")

    m.copy = [m.lot(50, "8")]

    async def look(*cards):
        tgfeed.watching(NAME, m.copy, [live._lot_info(c) for c in cards])
        await tgfeed.look_once(NAME, tgfeed._looks[NAME])
        return {a.rpartition("-")[2]: e.kind for a, e in justnow.of(NAME).items()}
    m.look = look
    return m


@sync
async def test_telegram_new_and_price(tg):
    a, b, c = tg.lot(1, "5"), tg.lot(2, "6"), tg.lot(3, "7")
    tg.new = [a, b]
    assert await tg.look() == {}                                   # первый взгляд — не с чем сравнить
    tg.new = [c, a]                                                # выставили №3, а №2 купили
    assert await tg.look() == {"3": NEW}
    tg.new = [tg.lot(1, "4"), c, tg.lot(9, "1")]                   # №1 подешевел; №9 старый, поднялся снизу
    assert await tg.look() == {"3": NEW, "1": PRICE}


@sync
async def test_telegram_old_lots_touched_by_bots_are_not_new(tg):
    """25.12, вживую: бот переставил цены пачкой — на экран посыпались «новые» лоты за 1000–6000."""
    tg.copy = [tg.lot(1, "5"), tg.lot(2, "8")]
    tg.new = [tg.lot(3, "7")]
    await tg.look()
    tg.new = [tg.lot(5, "6000"), tg.lot(2, "8"), tg.lot(4, "6"), tg.lot(3, "7")]
    assert await tg.look() == {"2": PRICE, "4": NEW}


@sync
async def test_telegram_sold_or_taken_off(tg):
    a, b, dear = tg.lot(1, "5"), tg.lot(2, "6"), tg.lot(3, "900")
    tg.new = tg.cheap = [a, b]
    await tg.look(a, b)
    tg.cheap = [tg.lot(n, "50") for n in range(100, 100 + tgfeed.PAGE)]
    tg.sold = {"MythMask-1": time.time() - 5, "MythMask-2": time.time() - 9 * 86400}      # №2 продавали давно — значит, снят
    assert await tg.look(a, b, dear) == {"1": SOLD, "2": GONE}
    assert tg.asked == ["MythMask-1", "MythMask-2"]                # дорогой за краем страницы — не судим
    s, = sales.last(NAME)
    assert (s.number, s.price, s.market, s.model) == (1, 5, "Telegram", "Aero")
