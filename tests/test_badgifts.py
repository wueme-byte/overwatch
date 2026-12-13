"""Сломанные подарки (badgifts.py): их лоты не видны нигде."""
import asyncio
from decimal import Decimal

import badgifts
import watch_lots
import watcher


def test_broken_gift_is_dropped(make_listing):
    dupe = make_listing(name="Myth Mask #2825", nft_address="d", price_ton=Decimal("10"))
    real = make_listing(name="Myth Mask #2826", nft_address="r", price_ton=Decimal("13"))
    assert badgifts.clean([dupe, real]) == [real]
    assert not badgifts.ok(dupe) and badgifts.ok(real)


def test_watcher_never_sees_broken_gift(monkeypatch, make_listing):
    dupe = make_listing(name="Myth Mask #2825", nft_address="d", price_ton=Decimal("10"))
    real = make_listing(name="Myth Mask #2826", nft_address="r", price_ton=Decimal("13"))

    async def copy(name):
        return [dupe, real]

    async def nothing_hidden(redis):
        return set()

    monkeypatch.setattr(watch_lots.orchestrator, "read_copy", copy)
    monkeypatch.setattr(watch_lots, "hidden_set", nothing_hidden)
    monkeypatch.setattr(watch_lots.settings, "EVENTS_LIVE", False)
    monkeypatch.setattr(watch_lots, "_first_page", lambda *a: asyncio.sleep(0, result=[]))
    assert [lot.name for lot in asyncio.run(watcher._lots("Myth Masks"))] == ["Myth Mask #2826"]
