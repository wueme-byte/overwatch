from decimal import Decimal
from models import NFTListing, Marketplace
import time


def make_listing(**kwargs) -> NFTListing:
    defaults = dict(
        uid="getgems:addr1",
        name="Spider #1",
        collection_name="Spider-Man",
        collection_address="EQ...",
        nft_address="addr1",
        price_nano=5_000_000_000,
        price_ton=Decimal("5.00"),
        price_usd=None,
        marketplace=Marketplace.GETGEMS,
        listing_url="https://getgems.io/nft/addr1",
        image_url=None,
        fetched_at=time.time(),
    )
    defaults.update(kwargs)
    return NFTListing(**defaults)


def test_price_display_without_usd():
    listing = make_listing(price_nano=5_000_000_000, price_ton=Decimal("5.00"))
    assert listing.price_display == "5.00 TON"


def test_price_display_with_usd():
    listing = make_listing(
        price_nano=5_000_000_000,
        price_ton=Decimal("5.00"),
        price_usd=Decimal("15.00"),
    )
    assert listing.price_display == "5.00 TON (~$15)"


def test_supply_slug():
    """t.me-адрес подарка для тиража: только буквы и цифры (supply берёт giftnames.tme_slug)."""
    from giftnames import tme_slug
    assert tme_slug("B-Day Candle") == "BDayCandle"
    assert tme_slug("Durov's Cap") == "DurovsCap"


def test_money_keeps_currency():
    """Шаг 11 аудита: у USDT-лота price_ton — доллары; через .price/.ton это не спутать."""
    from decimal import Decimal as D
    from models import Money
    usdt, ton = Money(D("50"), "USDT"), Money(D("10"), "TON")
    assert usdt.ton is None and ton.ton == D("10")
    assert usdt.usd(D("2")) == D("50") and ton.usd(D("2")) == D("20")
    assert usdt.in_ton(D("2")) == D("25") and usdt.in_ton(None) is None and ton.in_ton(None) == D("10")


def test_listing_price_accessors(make_listing):
    from decimal import Decimal as D
    lot = make_listing(price_ton=D("50"), currency="USDT")
    assert lot.ton is None and lot.price.currency == "USDT"
    assert make_listing(price_ton=D("7")).ton == D("7")
