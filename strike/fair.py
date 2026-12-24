"""Не переплатить (24.12.2026): Autobuy не берёт лот дороже MAX_OVER × самый дешёвый такой же.

Зачем: с чужим входом в Telegram можно включить Autobuy с большим пределом цены и продать «жертве» свой
дешёвый подарок задорого. Предел заявки от этого не спасает — его ставит тот же, кто вошёл.

С чем сравниваем (берём самое дорогое из трёх, чтобы не мешать честным редким лотам):
  * самый дешёвый другой лот той же модели;
  * самый дешёвый другой лот на том же фоне;
  * флор коллекции.
Сам предлагаемый подарок в сравнении не участвует: иначе «такой же» был бы он сам. Данные пишет загрузка
коллекции (orchestrator._store → PEERS_KEY), коллекции с включённым Autobuy api держит свежими (warm.py).
Данных нет — не покупаем: лучше пропустить, чем переплатить.
"""
import json

from config import tuning
from filters import norm_name
from models.money import NANO
from strike.offer import Offer

PEERS_KEY = "nft:peers:{}"       # hash: «m|модель» / «b|фон» → JSON [[подарок, цена TON], …] — самые дешёвые
WANTED_KEY = "strike:cols"       # коллекции с включённым Autobuy (JSON) — их держит свежими warm.py
MAX_OVER = tuning.AUTOBUY_MAX_OVER


class Fair:
    def __init__(self):
        self.peers: dict[str, dict[str, list]] = {}      # коллекция (строчными) → {«m|…»/«b|…»: лоты}

    def put(self, collection: str, raw: dict[str, str]) -> None:
        self.peers[norm_name(collection)] = {norm_name(k): json.loads(v) for k, v in raw.items()}

    def similar(self, o: Offer, floor: int | None) -> int | None:
        """Сколько стоит «такой же» (нано); None — сравнить не с чем."""
        lots = self.peers.get(norm_name(o.collection), {})
        prices = [floor] if floor else []
        for key in (f"m|{o.model}" if o.model else "", f"b|{o.backdrop}" if o.backdrop else ""):
            others = [int(float(p) * NANO) for name, p in lots.get(norm_name(key), ()) if name != o.gift]
            if others:
                prices.append(min(others))
        return max(prices, default=None)
