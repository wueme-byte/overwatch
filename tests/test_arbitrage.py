"""Arbitrage (12.12.2026): лот дешевле, чем за него чистыми дадут на другом маркете."""
from decimal import Decimal

from models import Marketplace
from routes.watches import _tool_params
from watch_match import SELL_NET, LotIndex, context, fits, matching

W = {"tool": "arb", "collection": "Toy Bears", "models": [], "backdrops": [], "mode": "tool", "price": None,
     "markets": ["GetGems", "MRKT", "Portals", "Fragment", "Telegram"], "params": {"gap": 8, "min_price": 0}}


def lot(make_listing, addr, price, market, model="Wizard"):
    return make_listing(nft_address=addr, uid=f"x:{addr}", name=f"Toy Bear #{addr}", model=model,
                        price_ton=Decimal(price), price_nano=int(Decimal(price) * 10**9),
                        marketplace=Marketplace(market), attributes={"Model": model})


def test_fees():
    assert SELL_NET["Portals"] == Decimal("0.98") and SELL_NET["GetGems"] == Decimal("0.98")
    assert round(100 * SELL_NET["MRKT"], 2) == Decimal("98.04")      # MRKT берёт 2% с покупателя сверху
    assert SELL_NET["Telegram"] == Decimal("0.90")
    assert "Fragment" not in SELL_NET                                  # там не продаём


def test_cheap_on_one_market_vs_model_floor_on_another(make_listing):
    cheap = lot(make_listing, "a", "9.00", "MRKT")
    p1, p2, p3 = (lot(make_listing, x, p, "Portals") for x, p in (("b", "10.50"), ("c", "11"), ("d", "12")))
    idx = LotIndex([cheap, p1, p2, p3])
    # продадим на Portals за 10.50 × 0.98 = 10.29 → +14.3 % к 9.00
    assert fits(W, cheap, idx)
    market, floor, pct = context(W, cheap, idx)["arb"]
    assert market == "Portals" and floor == Decimal("10.50") and round(pct, 1) == Decimal("14.3")
    assert not fits(W, p1, idx)          # сам флор Portals — не находка


def test_fee_eats_the_gap(make_listing):
    a = lot(make_listing, "a", "9.70", "GetGems")
    idx = LotIndex([a, *(lot(make_listing, x, p, "Telegram") for x, p in (("b", "10.50"), ("c", "10.6"), ("d", "11")))])
    # без комиссии +8.2 %, а Telegram берёт 10 %: 10.50 × 0.9 = 9.45 < 9.70
    assert not fits(W, a, idx)


def test_single_model_lot_uses_collection_floor(make_listing):
    a = lot(make_listing, "a", "9", "GetGems", model="Rare")
    others = [lot(make_listing, x, p, "Portals", model="Common") for x, p in (("b", "9.2"), ("c", "9.3"), ("d", "9.4"))]
    lone = lot(make_listing, "e", "50", "Portals", model="Rare")     # одна такая на Portals — не флор
    idx = LotIndex([a, lone, *others])
    assert not fits(W, a, idx)           # сравнили с флором коллекции 9.4, а не с одиноким 50


def test_fragment_is_buy_only_and_min_price(make_listing):
    frag = lot(make_listing, "a", "4", "Fragment")
    p = [lot(make_listing, x, "6", "Portals") for x in "bcd"]
    idx = LotIndex([frag, *p])
    assert fits(W, frag, idx)                                         # купить на Fragment — можно
    assert not fits({**W, "params": {"gap": 8, "min_price": 5}}, frag, idx)
    only_frag = LotIndex([lot(make_listing, "x", "4", "GetGems"), *[lot(make_listing, y, "9", "Fragment") for y in "yzw"]])
    assert not fits(W, only_frag.lots[0], only_frag)                  # выставить на Fragment — нет


def test_buy_markets_filter(make_listing):
    cheap = lot(make_listing, "a", "9", "MRKT")
    idx = LotIndex([cheap, *[lot(make_listing, x, "11", "Portals") for x in "bcd"]])
    assert matching(W, idx)[0] == [cheap]
    assert matching({**W, "markets": ["GetGems"]}, idx)[0] == []


def test_params_from_app():
    assert _tool_params("arb", {"gap": "12%", "minPrice": "20 TON"}) == {"gap": 12, "min_price": 20}
    assert _tool_params("arb", {"gap": "99%", "minPrice": "Any"}) == {"gap": 8, "min_price": 0}


def test_worst_market_decides(make_listing):
    """Дорого на одном маркете — ещё не арбитраж: на другом та же модель почти по той же цене."""
    cheap = lot(make_listing, "a", "9", "MRKT")
    pricey = [lot(make_listing, x, "20", "GetGems") for x in "bcd"]      # «флор» 20 — просто запросы
    close = [lot(make_listing, x, "9.3", "Portals") for x in "efg"]       # реально продают за 9.3
    idx = LotIndex([cheap, *pricey, *close])
    assert not fits(W, cheap, idx)                     # 9.3 × 0.98 = 9.11 — всего +1.3 %
    assert context(W, cheap, idx)["arb"][0] == "Portals"


def test_thin_market_ignored(make_listing):
    cheap = lot(make_listing, "a", "9", "MRKT")
    idx = LotIndex([cheap, *[lot(make_listing, x, "12", "Portals") for x in "bcd"],
                    *[lot(make_listing, x, "9.1", "GetGems") for x in "ef"]])   # 2 лота — маркета «нет»
    assert fits(W, cheap, idx)
