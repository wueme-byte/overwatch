"""Маркет Telegram вживую (25.12.2026): новые лоты, цены, продажи — пока коллекцию кто-то смотрит.

Ленты событий у Telegram нет, поэтому раз в TG_LIVE_EVERY с спрашиваем две страницы:
  * у кого последним трогали цену — новых лотов отдельно Telegram не показывает, а боты переставляют цены
    пачками, и старый лот выглядит как новый. Новым считаем только лот, который дешевле самого дорогого лота
    Telegram в копии коллекции (в ней все самые дешёвые), а в копии его нет. Дороже — не гадаем;
  * самые дешёвые — карточка с экрана должна быть среди них; её нет — продана или снята.
Что именно — говорит сам Telegram: дата последней продажи подарка (telegram_market.last_sale). Точная продажа
идёт и в историю продаж (sales.py): цена — та, что стояла на лоте, других на этом маркете не бывает.

Аккаунт один на всё приложение: коллекции по очереди, между ними TG_LIVE_GAP с, ошибка — пауза PAUSE с.
"""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from decimal import Decimal

import justnow
import sales
from config import tuning
from fetchers.telegram import telegram_market
from justnow import Event
from logsetup import rarely
from models import Marketplace, NFTListing, Sale

log = logging.getLogger("Telegram")

WATCHED = 12            # с — экран опрашивает раз в 3 с; дольше молчит — коллекцию закрыли
STALE = 90              # с — прошлый взгляд старше: что нового за это время, уже не судим
PAGE = 100
CHECKS = 3              # пропавших карточек проверяем за раз
SOLD_SLACK = 120        # с — запас: продажу могли показать чуть раньше, чем мы видели лот
PAUSE = 60


@dataclass
class _Look:
    """Коллекция, которую сейчас смотрят."""
    address: str
    asked: float = 0.0                                      # последний опрос экрана
    at: float = 0.0                                         # когда смотрели мы
    newest: dict[str, str] = field(default_factory=dict)    # адрес → цена в прошлый раз
    copy: list[NFTListing] = field(default_factory=list)    # лоты коллекции, как их знает экран
    cards: dict[str, dict] = field(default_factory=dict)    # карточки Telegram на экране (live._lot_info)
    seen: dict[str, float] = field(default_factory=dict)    # карточка → когда точно была в продаже


_looks: dict[str, _Look] = {}


def watching(collection: str, listings: list[NFTListing], cards: list[dict]) -> None:
    """Экран коллекции открыт, на нём эти лоты Telegram."""
    look = _looks.setdefault(collection, _Look(listings[0].collection_address))
    look.asked, look.copy = time.time(), listings
    look.cards = {c["address"]: c for c in cards}


def _touched(newest: list[NFTListing], before: dict[str, str]) -> list[NFTListing]:
    """Начало списка до первого знакомого лота: ниже — старые, поднявшиеся на место проданных."""
    out = []
    for lot in newest:
        if before.get(lot.nft_address) == str(lot.price_ton):
            break
        out.append(lot)
    return out


async def _missing(collection: str, look: _Look, card: dict, now: float) -> None:
    """Карточки нет среди лотов, где она должна быть: продана или снята?"""
    addr = card["address"]
    sold_at = await telegram_market.last_sale(addr.removeprefix("tg:"))
    if sold_at and sold_at >= look.seen.get(addr, now) - SOLD_SLACK:
        justnow.note(collection, addr, Event(justnow.SOLD, now))
        await sales.record(Sale(collection, int(card["name"].rpartition("#")[2]), Decimal(card["price_ton"]),
                                Marketplace.TELEGRAM.value, sold_at, card.get("model"), card.get("backdrop")))
    else:
        justnow.note(collection, addr, Event(justnow.GONE, now))


async def look_once(collection: str, look: _Look) -> None:
    now = time.time()
    newest = await telegram_market.newest(look.address, collection)
    known = look.newest if now - look.at < STALE else None
    changed = {}
    if known:
        copy = {x.nft_address: x.price_ton for x in look.copy if x.marketplace is Marketplace.TELEGRAM}
        edge = max(copy.values(), default=0)
        for lot in _touched(newest, known):
            addr = lot.nft_address
            changed[addr] = lot
            if addr in known or addr in look.cards or addr in copy:
                justnow.note(collection, addr, Event(justnow.PRICE, now, lot))
            elif lot.price_ton < edge:
                justnow.note(collection, addr, Event(justnow.NEW, now, lot))
    look.newest, look.at = {x.nft_address: str(x.price_ton) for x in newest}, now
    cards = {a: c for a, c in look.cards.items() if a not in changed}
    look.seen = {a: look.seen.get(a, now) for a in look.cards}
    if not cards:
        return
    cheap = {x.nft_address: x for x in await telegram_market.get_listings(look.address, collection, PAGE)}
    edge = max((x.price_ton for x in cheap.values()), default=None) if len(cheap) >= PAGE else None
    gone = []
    for addr, card in cards.items():
        if lot := cheap.get(addr):
            look.seen[addr] = now
            if lot.price_ton != Decimal(card["price_ton"]):
                justnow.note(collection, addr, Event(justnow.PRICE, now, lot))
        elif cheap and (edge is None or Decimal(card["price_ton"]) < edge):
            gone.append(card)
    for card in gone[:CHECKS]:
        await _missing(collection, look, card, now)


async def tgfeed_loop() -> None:
    while True:
        pause = 1.0
        now = time.time()
        for name in [n for n, x in _looks.items() if now - x.asked > STALE]:
            del _looks[name]
        due = [(x.at, n) for n, x in _looks.items() if now - x.asked < WATCHED and now - x.at >= tuning.TG_LIVE_EVERY]
        if due and telegram_market.enabled:
            name = min(due)[1]
            try:
                await look_once(name, _looks[name])
                pause = tuning.TG_LIVE_GAP
            except Exception as e:
                rarely(log, f"маркет Telegram вживую ({name})", e)
                pause = PAUSE
        await asyncio.sleep(pause)
