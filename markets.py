"""Маркеты в одном месте (24.12.2026): что умеет каждый. Остальной код спрашивает не «это Portals?»,
а «есть ли у маркета своя лента?», «приходит ли он через GetGems?».

Новый API маркета (например, MRKT):
  1. чтение — источник в sources.py;
  2. лента событий — модуль, как ptfeed.py (в событии пишет свой маркет, поле m), и feed здесь;
  3. покупка — модуль в strike/markets/.
Порядок MARKETS — как показываем людям. На сайте такой же список: frontend/src/lib/markets.js.
"""
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from config import tuning
from fetchers import portals
from models import Marketplace


@dataclass(frozen=True)
class Market:
    market: Marketplace
    code: int                              # номер в истории цен (history.py) — НЕ МЕНЯТЬ, он в базе
    mirrored: bool = False                 # лоты приходят и в выдаче GetGems
    sell_net: Decimal | None = None        # сколько получает продавец с видимой цены; None — там не продаём
    feed: Callable[[], bool] | None = None   # своя лента событий: включена ли сейчас; None — ленты нет
    prefix: str = ""                       # начало адреса лота, пока настоящего адреса в блокчейне не знаем


MARKETS = (
    Market(Marketplace.GETGEMS, 1, mirrored=True, sell_net=tuning.FEE_GETGEMS),
    Market(Marketplace.MRKT, 2, mirrored=True, sell_net=tuning.FEE_MRKT),
    Market(Marketplace.PORTALS, 3, mirrored=True, sell_net=tuning.FEE_PORTALS,
           feed=lambda: portals.enabled(), prefix="pt:"),
    Market(Marketplace.FRAGMENT, 5),
    Market(Marketplace.TELEGRAM, 4, sell_net=tuning.FEE_TELEGRAM, prefix="tg:"),
)
BY_MARKET = {m.market: m for m in MARKETS}
NAMES = tuple(m.market.value for m in MARKETS)
MIRRORED = tuple(m.market for m in MARKETS if m.mirrored)       # приходят через GetGems
MIRRORED_NAMES = tuple(m.value for m in MIRRORED)


def has_feed(market: Marketplace | str) -> bool:
    """У маркета есть своя лента (даже если сейчас выключена)."""
    return BY_MARKET[Marketplace(market)].feed is not None


def fed() -> set[Marketplace]:
    """Маркеты, чья лента сейчас работает: их лоты свежее, чем в выдаче GetGems."""
    return {m.market for m in MARKETS if m.feed and m.feed()}


def event_market(event: dict) -> Marketplace:
    """Чьё событие из ленты (поле m; у событий до 24.12.2026 его нет — это Portals)."""
    return Marketplace(event.get("m") or Marketplace.PORTALS)


def is_from(market: Marketplace, address: str, lot=None) -> bool:
    """Лот этого маркета? lot — если он есть у нас; нет — судим по адресу."""
    return address.startswith(BY_MARKET[market].prefix or "\0") or (lot is not None and lot.marketplace is market)
