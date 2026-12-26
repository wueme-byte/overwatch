"""Предложение — новый лот с любой площадки в одном виде (Strike, 21.12.2026).

Каждая лента (Portals — ptfeed.py; GetGems — getgems_feed.py; MRKT — updates.py; Telegram потом) превращает свой лот в Offer и публикует
его в Redis-канал CHANNEL сразу, как узнала. Кассир (vault/cashier.py) слушает канал и решает,
покупать ли. Дальше по цепочке площадка не важна: Strike сравнивает только эти поля.
"""
import json
import time
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from models.money import NANO

CHANNEL = "strike:offers"
STREAM_KEY = "strike:stream"   # кассир держит его, пока Autobuy ждёт лоты из потока GetGems (updates.py)


@dataclass(frozen=True)
class Offer:
    market: str              # 'portals' | 'getgems' | 'mrkt' | 'telegram' — какой модуль покупает (strike/markets)
    lot_id: str              # номер лота на площадке — по нему покупают
    price: str               # цена РОВНО как у площадки (строкой): Portals покупает только по точной цене
    gift: str                # «Hoarse Horse #8527»
    collection: str          # наше имя коллекции (как в Search и слежках)
    model: str | None = None
    backdrop: str | None = None
    symbol: str | None = None
    number: int | None = None
    onchain: bool = False    # подарок в блокчейне: отдать его можно только на TON-кошелёк
    listed_at: float = 0.0   # когда лот появился на площадке (по её часам)
    seen_at: float = field(default_factory=time.time)    # когда узнали мы

    @property
    def price_nano(self) -> int:
        return int(Decimal(self.price) * NANO)       # Decimal: точно, без ошибок float

    def dumps(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def loads(cls, raw: str | bytes) -> "Offer":
        d = json.loads(raw)
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__ if k in d})
