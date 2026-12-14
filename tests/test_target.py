"""TARGET: что изменилось у одного подарка (target.py), 14.12.2026."""
from decimal import Decimal as D

import pytest

from models import Marketplace
from target import MISSES_TO_GONE, Event, Seen, locate, step, wanted

NAME = "Hoarse Horse #2546"


@pytest.fixture
def lot(make_listing):
    def _lot(price, market=Marketplace.MRKT, addr="a1", name=NAME):
        return make_listing(name=name, price_ton=D(price), marketplace=market, nft_address=addr)
    return _lot


def kinds(evs):
    return [e.kind for e in evs]


def test_first_check_only_remembers(lot):
    s, evs = step(None, lot("142.19"))
    assert evs == [] and s == Seen(True, D("142.19"), "MRKT", "a1")
    s, evs = step(None, None)
    assert evs == [] and s.on is False


def test_price_moves_and_market_moves(lot):
    s, _ = step(None, lot("142"))
    s, evs = step(s, lot("135"))
    assert kinds(evs) == ["drop"] and evs[0].was == D("142") and evs[0].now == D("135")
    s, evs = step(s, lot("150"))
    assert kinds(evs) == ["rise"]
    s, evs = step(s, lot("150"))
    assert evs == []
    s, evs = step(s, lot("148", Marketplace.PORTALS, "a1"))
    assert kinds(evs) == ["move"] and (evs[0].market_was, evs[0].market_now) == ("MRKT", "Portals")


def test_gone_needs_confirmation_unless_known(lot):
    s, _ = step(None, lot("142"))
    for _ in range(MISSES_TO_GONE - 1):
        s, evs = step(s, None)
        assert evs == [] and s.on                     # копия могла не успеть — ещё не «снят»
    s, evs = step(s, None)
    assert kinds(evs) == ["gone"] and not s.on
    s, evs = step(s, None)
    assert evs == []                                  # о пропаже — один раз
    s, evs = step(s, lot("160"))
    assert kinds(evs) == ["back"] and evs[0].was == D("142") and evs[0].now == D("160")


def test_sold_and_burned_are_immediate(lot):
    s, _ = step(None, lot("142"))
    _, evs = step(s, None, ("sold", D("141")))
    assert evs == [Event("sold", D("142"), D("141"), "MRKT")]
    _, evs = step(s, None, ("burned", None))
    assert kinds(evs) == ["burned"]


def test_locate_takes_cheapest_of_the_same_gift(lot):
    lots = [lot("150", addr="x"), lot("140", Marketplace.PORTALS, "y"), lot("1", name="Hoarse Horse #1")]
    assert locate(lots, NAME).nft_address == "y" and locate(lots, "Nope #1") is None


def test_state_survives_storage(lot):
    s, _ = step(None, lot("142.19"))
    assert Seen.load(s.dump()) == s and Seen.load(None) is None


def test_wanted_follows_the_sheet():
    drop = Event("drop", D("142"), D("120"))
    assert wanted(drop, {}) and wanted(drop, {"events": ["drop"]})
    assert not wanted(drop, {"events": ["rise"]})
    assert wanted(drop, {"under": 125}) and not wanted(Event("drop", D("142"), D("130")), {"under": 125})
    assert wanted(Event("sold"), {"events": ["gone"]}) and not wanted(Event("sold"), {"events": ["drop"]})
    assert wanted(Event("burned"), {"events": []})
