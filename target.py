"""TARGET — один конкретный подарок и каждое его движение (14.12.2026).

Здесь только решение «что изменилось», без сети и базы — поэтому легко проверяется тестами.
Ходит в сеть и пишет в чат target_watch.py.

Цель — это сам подарок (имя «Hoarse Horse #2546»), а не лот на одном маркете: так видно,
когда подарок переезжает с MRKT на Portals или в маркет Telegram. Что знаем о нём —
Seen (хранится между проверками). Каждая проверка: где он сейчас (locate) → step(прошлое,
сейчас) → события. Решения владельца 14.12: о подорожании пишем; о продаже пишем и ждём,
не выставят ли снова; сгоревший — цель снимается.

События:
  drop   — подешевел            rise  — подорожал
  move   — другой маркет (и, может, другая цена)
  sold   — продан (знаем по ленте / проверкам)     gone — снят с продажи (или продан, но не знаем)
  back   — снова в продаже                         burned — сожжён
"""
from dataclasses import asdict, dataclass
from decimal import Decimal

from models import NFTListing

MISSES_TO_GONE = 2      # подарка нет в продаже столько проверок подряд — тогда «снят» (копия могла не успеть)
EVENTS = ("drop", "rise", "move", "gone", "back")   # что можно включить в шторке (sold — часть gone)


@dataclass(frozen=True)
class Seen:
    on: bool                         # в продаже
    price: Decimal | None = None     # последняя цена в продаже, TON
    market: str | None = None
    addr: str | None = None          # адрес лота (для проверки и для ленты событий)
    misses: int = 0                  # сколько проверок подряд его нет
    cur: str = "TON"                 # валюта цены (у части лотов — USDT; разные валюты не сравниваем)

    def dump(self) -> dict:
        d = asdict(self)
        d["price"] = str(self.price) if self.price is not None else None
        return d

    @staticmethod
    def load(d: dict | None) -> "Seen | None":
        if not d:
            return None
        return Seen(on=bool(d.get("on")), price=Decimal(d["price"]) if d.get("price") else None,
                    market=d.get("market"), addr=d.get("addr"), misses=int(d.get("misses") or 0),
                    cur=d.get("cur") or "TON")


@dataclass(frozen=True)
class Event:
    kind: str
    was: Decimal | None = None       # цена до
    now: Decimal | None = None       # цена после (sold — цена продажи, если знаем)
    market_was: str | None = None
    market_now: str | None = None
    cur: str = "TON"                 # валюта цены now (и was — их сравниваем только в одной валюте)


def locate(lots: list[NFTListing], name: str) -> NFTListing | None:
    """Где подарок продаётся сейчас; на нескольких маркетах сразу — самый дешёвый лот (в TON — первыми)."""
    mine = [lot for lot in lots if lot.name == name]
    return min(mine, key=lambda lot: (lot.ton is None, lot.price_ton)) if mine else None


def step(prev: Seen | None, lot: NFTListing | None, gone: tuple[str, Decimal | None] | None = None) -> tuple[Seen, list[Event]]:
    """Новое состояние и события. gone — почему подарка нет, если это известно:
    («sold», цена) / («burned», None) / («off», None); без gone пропажа подтверждается MISSES_TO_GONE проверками.
    Первая проверка (prev None) — только запоминаем: о том, что уже есть, не пишем."""
    if lot is not None:
        now = Seen(True, lot.price_ton, lot.marketplace.value, lot.nft_address, cur=lot.currency)
        if prev is None:
            return now, []
        if not prev.on:
            kind = "back"
        elif prev.market != now.market or prev.cur != now.cur:
            kind = "move"
        elif lot.price_ton != prev.price:
            kind = "drop" if lot.price_ton < prev.price else "rise"
        else:
            return now, []
        return now, [Event(kind, prev.price, lot.price_ton, prev.market, now.market, lot.currency)]
    # в продаже его нет
    if prev is None:
        return Seen(False), []
    if not prev.on:
        return prev, []
    kind, price = gone or (None, None)
    off = Seen(False, prev.price, prev.market, prev.addr, cur=prev.cur)
    if kind == "burned":
        return off, [Event("burned", prev.price, None, prev.market, cur=prev.cur)]
    if kind is None and prev.misses + 1 < MISSES_TO_GONE:
        return Seen(True, prev.price, prev.market, prev.addr, prev.misses + 1, prev.cur), []
    sold = kind == "sold"
    return off, [Event("sold" if sold else "gone", prev.price, price if sold else None, prev.market, cur=prev.cur)]


def wanted(ev: Event, params: dict) -> bool:
    """Включено ли такое событие в шторке. «Сожжён» — всегда (цель снимается).
    under — «подешевел» только ниже этой цены."""
    on = set(params.get("events") or EVENTS)
    if ev.kind == "burned":
        return True
    if ev.kind == "sold":
        return "gone" in on
    if ev.kind not in on:
        return False
    under = params.get("under")
    return not (ev.kind == "drop" and under and ev.now is not None and ev.now > Decimal(str(under)))
