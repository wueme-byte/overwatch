from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Sale:
    """Настоящая продажа подарка (история продаж — sales.py)."""
    collection: str
    number: int
    price: Decimal
    market: str                       # Marketplace.value
    ts: float                         # unix, с
    model: str | None = None
    backdrop: str | None = None
    symbol: str | None = None
