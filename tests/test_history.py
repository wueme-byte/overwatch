"""История флора (history.py) и флор по маркетам (floor.py)."""
import asyncio
from decimal import Decimal

import history
import floor


def test_save_and_read(tmp_path):
    db = str(tmp_path / "h.db")
    n = history.save({"Myth Masks": {"GetGems": Decimal("51.8"), "MRKT": Decimal("49.62"),
                                     "Telegram": Decimal("50.123456")}},
                     now=7200 + 100, path=db)
    assert n == 3
    rows = history.series("Myth Masks", 0, path=db)
    assert {r["market"]: r["price"] for r in rows} == {"GetGems": 51.8, "MRKT": 49.62, "Telegram": 50.123}
    assert all(r["hour"] == 7200 for r in rows)


def test_same_hour_is_replaced_next_hour_is_added(tmp_path):
    db = str(tmp_path / "h.db")
    history.save({"X": {"Portals": Decimal("10")}}, now=3600 + 10, path=db)
    history.save({"X": {"Portals": Decimal("9")}}, now=3600 + 1800, path=db)   # тот же час
    history.save({"X": {"Portals": Decimal("8")}}, now=7200 + 5, path=db)      # следующий
    assert [(r["hour"], r["price"]) for r in history.series("X", 0, path=db)] == [(3600, 9.0), (7200, 8.0)]


def test_unknown_market_and_empty_are_skipped(tmp_path):
    db = str(tmp_path / "h.db")
    assert history.save({"X": {"other": Decimal("5"), "GetGems": Decimal("0")}, "Y": {}}, now=0, path=db) == 0


def test_market_of():
    assert floor._market_of({"type": "FixPriceSale"}) == "GetGems"
    assert floor._market_of({"type": "ExternalSale", "link": "https://t.me/mrkt/app?startapp=x"}) == "MRKT"
    assert floor._market_of({"type": "ExternalSale", "link": "https://t.me/portals/market?startapp=x"}) == "Portals"
    assert floor._market_of({"type": "ExternalSale", "link": "https://evil.example/mrkt"}) == "other"


def _sale(t, ton, link=""):
    return {"sale": {"type": t, "fullPrice": str(int(ton * 10**9)), "currency": "TON", "link": link}}


def test_floors_pages_until_mrkt_found(monkeypatch):
    """MRKT нет на 1-й странице → листаем; найден дешевле Portals → он и есть общий флор."""
    pages = [
        {"items": [_sale("ExternalSale", 5.75, "https://t.me/portals/x"), _sale("FixPriceSale", 5.9)], "cursor": "c1"},
        {"items": [_sale("ExternalSale", 6.0, "https://t.me/portals/x")], "cursor": "c2"},
        {"items": [_sale("ExternalSale", 5.6712, "https://t.me/mrkt/x")], "cursor": "c3"},
        {"items": [_sale("ExternalSale", 1.0, "https://t.me/mrkt/x")], "cursor": None},  # сюда уже не дойдём
    ]
    calls = []

    async def fake_page(session, address, cursor):
        calls.append(cursor)
        return pages[len(calls) - 1]
    monkeypatch.setattr(floor, "_on_sale_page", fake_page)
    monkeypatch.setattr(floor, "PAGE_PAUSE", 0)
    out = asyncio.run(floor._floors_of(None, "EQ"))
    assert calls == [None, "c1", "c2"]
    assert {k: float(v) for k, v in out.items()} == {"Portals": 5.75, "GetGems": 5.9, "MRKT": 5.6712}
    assert min(out.values()) == Decimal("5.6712")


def test_floors_stop_at_max_pages(monkeypatch):
    calls = []

    async def fake_page(session, address, cursor):
        calls.append(cursor)
        return {"items": [_sale("FixPriceSale", 7)], "cursor": "next"}
    monkeypatch.setattr(floor, "_on_sale_page", fake_page)
    monkeypatch.setattr(floor, "PAGE_PAUSE", 0)
    assert asyncio.run(floor._floors_of(None, "EQ")) == {"GetGems": Decimal(7)}
    assert len(calls) == floor.MAX_PAGES


def test_floor_skips_burned_ghost_lots():
    """10.12: сгоревший Myth Mask #52312 ещё висел на Portals за 11.95 — флор его не берёт."""
    ghost = {**_sale("ExternalSale", 11.95, "https://t.me/portals/x"), "address": "EQburned"}
    real = {**_sale("ExternalSale", 11.99, "https://t.me/portals/y"), "address": "EQalive"}
    out = {}
    floor._add_prices(out, [ghost, real], frozenset({"EQburned"}))
    assert out == {"Portals": Decimal("11.99")}
    out = {}
    floor._add_prices(out, [ghost, real])
    assert out == {"Portals": Decimal("11.95")}
