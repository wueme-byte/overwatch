"""Лоты в USDT не смешиваются с TON (13.12.2026, п.6 списка улучшений после аудита).

У лота в USDT поле price_ton хранит сумму в USDT (так лежит кэш в Redis; переименовывать —
значит менять формат копий и ответов приложению). Ловушку закрывают проверки по пути: цену
читают через lot.price / lot.ton (models/money.py), а сюда собраны места, где USDT-лот
с маленьким числом (50 USDT) иначе выглядел бы самым дешёвым лотом за 50 TON."""
import asyncio
from decimal import Decimal

import watch_lots
from filters import backdrop_floors, model_floors
from models import Marketplace
from watch_match import LotIndex, floor_of, matching
from tests.test_watches import W


def _lots(make_listing):
    ton = [make_listing(uid=f"g:{i}", nft_address=str(i), name=f"Myth Mask #{i}", price_ton=Decimal(p),
                        model="Pink Crush", attributes={"Backdrop": "Black"}, marketplace=m)
           for i, p, m in ((1, "100", Marketplace.GETGEMS), (2, "110", Marketplace.MRKT), (3, "120", Marketplace.PORTALS),
                           (4, "130", Marketplace.GETGEMS))]
    usdt = make_listing(uid="g:u", nft_address="u", name="Myth Mask #9", price_ton=Decimal("50"), currency="USDT",
                        model="Pink Crush", attributes={"Backdrop": "Black"})
    return ton, usdt


def test_usdt_lot_is_not_a_cheap_ton_lot(make_listing):
    ton, usdt = _lots(make_listing)
    lots = [*ton, usdt]
    assert usdt.ton is None and usdt.price.usd(Decimal("3")) == Decimal("50")
    assert floor_of(lots) == Decimal("100")                       # флор — не «50»
    idx = LotIndex(lots)
    assert usdt not in idx.lots and idx.floor == Decimal("100")
    assert model_floors(lots)["Pink Crush"] == 100.0 and backdrop_floors(lots)["Black"] == 100.0


def test_tools_never_ping_about_usdt_as_ton(make_listing):
    ton, usdt = _lots(make_listing)
    idx = LotIndex([*ton, usdt])
    for w in (W(mode="price", price=60.0), W(tool="model", mode="tool", params={"under": 10}),
              W(tool="black", mode="tool", backdrops=["Black"], params={"under": 10}),
              W(tool="arb", mode="tool", params={"gap": 5, "min_price": 0})):
        assert usdt not in matching(w, idx)[0], w.get("tool")


def test_feed_overlay_keeps_a_cheaper_usdt_twin_apart(monkeypatch, make_listing):
    """Лента: новый лот GetGems того же подарка дешевле «50» в USDT — сравниваем только TON с TON."""
    _, usdt = _lots(make_listing)
    by_addr = {usdt.nft_address: usdt}

    async def pending(redis, name):
        return {"g": (Decimal("80"), 1)}, {}

    async def details(addr, name, col_addr):
        return make_listing(uid="g:g", nft_address="g", name="Myth Mask #9", price_ton=Decimal("1"), model="Pink Crush")
    import events
    monkeypatch.setattr(events, "pending", pending)
    monkeypatch.setattr(watch_lots, "_lot_details", details)
    asyncio.run(watch_lots._apply_events("Myth Masks", "COL", by_addr))
    assert by_addr["g"].price_ton == Decimal("80") and by_addr["g"].currency == "TON"
    assert "u" not in by_addr                    # одна карточка на подарок: TON-лот вместо USDT
