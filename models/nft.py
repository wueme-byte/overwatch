from dataclasses import dataclass, field
from enum import Enum
from decimal import Decimal

from .money import Money


class Marketplace(str, Enum):
    GETGEMS = "GetGems"
    FRAGMENT = "Fragment"
    MRKT = "MRKT"           # приходят через GetGems как ExternalSale
    PORTALS = "Portals"     # приходят через GetGems как ExternalSale
    TELEGRAM = "Telegram"   # маркет перепродажи внутри Telegram (fetchers/telegram.py)


@dataclass(frozen=True)
class NFTListing:
    uid: str                        # f"{marketplace}:{nft_address}" — dedup key
    name: str
    collection_name: str
    collection_address: str
    nft_address: str
    price_nano: int                 # price in nanotons (raw)
    price_ton: Decimal              # СУММА В ВАЛЮТЕ currency (у USDT-лота — в USDT!). Как TON читать
                                    # только через .ton / .price (models/money.py; tests/test_usdt.py)
    price_usd: Decimal | None
    marketplace: Marketplace
    listing_url: str
    image_url: str | None
    fetched_at: float               # unix timestamp
    model: str | None = None    # вариация внутри коллекции (Pinkie Cap, Macintosh...)
    attributes: dict = field(default_factory=dict)  # все атрибуты из metadata
    currency: str = "TON"          # "TON" или "USDT"; у USDT price_ton — сумма в USDT!

    @property
    def price(self) -> Money:
        """Цена вместе с валютой — читать цену лучше так, а не через price_ton (models/money.py)."""
        return Money(self.price_ton, self.currency)

    @property
    def ton(self) -> Decimal | None:
        """Цена в TON; у лотов в USDT — None."""
        return self.price.ton

    @property
    def price_display(self) -> str:
        if self.currency == "USDT":
            return f"{self.price_ton:.2f} USDT"
        ton = f"{self.price_ton:.2f} TON"
        if self.price_usd:
            return f"{ton} (~${self.price_usd:.0f})"
        return ton
