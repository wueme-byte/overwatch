"""Что случилось с лотами только что — для экрана Search (25.12.2026): выставлен, сменил цену, продан, снят.

Идея владельца: экран показывает ВСЁ и со ВСЕХ маркетов. У Portals своя лента (ptfeed.py), остальные пишут сюда:
  * GetGems и MRKT — поток изменений GetGems (updates.py), он и так читается, новых запросов нет;
  * маркет Telegram — tgfeed.py, пока коллекцию кто-то смотрит.
Читает живой опрос (routes/listings.py → live.py). Всё в памяти процесса api: и пишут, и читают в нём.

Помним KEEP с: дольше, чем живёт копия коллекции, — новый лот, которого в ней ещё нет, не должен
показаться «проданным».
"""
import time
from collections import OrderedDict
from dataclasses import dataclass, replace

from models import NFTListing

KEEP = 600                      # с
NEW, PRICE = "new", "price"     # в продаже: выставлен / сменил цену
SOLD, GONE = "sold", "gone"     # точно продан / точно снят
LEFT = "left"                   # больше не продаётся, а почему — неизвестно (поток GetGems этого не говорит)


@dataclass(frozen=True)
class Event:
    kind: str
    at: float                       # когда узнали мы, unix с
    lot: NFTListing | None = None   # лот сейчас (NEW, PRICE)
    sure: bool = True               # NEW: точно только что выставлен; False — просто раньше о нём не слышали


_events: dict[str, "OrderedDict[str, Event]"] = {}      # коллекция → адрес → последнее событие, старые первыми


def note(collection: str, addr: str, event: Event) -> None:
    col = _events.setdefault(collection, OrderedDict())
    before = col.pop(addr, None)
    if event.kind == PRICE and before and before.kind == NEW:
        event = replace(before, lot=event.lot)      # выставили и тут же поправили цену — всё ещё новый
    col[addr] = event
    while col and event.at - next(iter(col.values())).at > KEEP:
        col.popitem(last=False)


def of(collection: str) -> dict[str, Event]:
    edge = time.time() - KEEP
    return {a: e for a, e in _events.get(collection, {}).items() if e.at > edge}


def reset() -> None:
    _events.clear()
