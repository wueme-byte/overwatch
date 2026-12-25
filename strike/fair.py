"""Не переплатить (24.12.2026): Autobuy не берёт лот дороже MAX_OVER × обычная цена такого же.

Зачем: с чужим входом в Telegram можно включить Autobuy с большим пределом цены и продать «жертве» свой
дешёвый подарок задорого. Предел заявки от этого не спасает — его ставит тот же, кто вошёл.

С чем сравниваем (берём самое дорогое, чтобы не мешать честным редким лотам):
  * флор коллекции;
  * цена такой же модели и такого же фона — но только если её подтверждают ПРОДАЖИ: не меньше MIN_SOLD разных
    подарков за месяц. Берём меньшее из «обычно продают» и «самый дешёвый другой лот сейчас».
Одним выставленным ценам не верим (26.12.2026): два своих лота редкой модели по 1000 — и «такие же стоят 1000».
Сам предлагаемый подарок в сравнении не участвует. Цены собирает api и подписывает (strike/prices.py).
Данных нет или они старые — не покупаем: лучше пропустить, чем переплатить.
"""
import json
import time
from decimal import Decimal

from config import tuning
from filters import norm_name
from models.money import NANO
from strike.offer import Offer
from strike.prices import TTL

MAX_OVER = tuning.AUTOBUY_MAX_OVER
MIN_SOLD = 3


class Fair:
    def __init__(self):
        self.data: dict[str, dict] = {}      # коллекция (строчными) → {at, floor, sold, peers} (strike/prices.collect)

    def put(self, raw: str) -> None:
        d = json.loads(raw)
        self.data[d["col"]] = {"at": d["at"], "floor": int(Decimal(d["floor"]) * NANO) if d["floor"] else None,
                               **{k: {norm_name(n): v for n, v in d[k].items()} for k in ("sold", "peers")}}

    def similar(self, o: Offer) -> int | None:
        """Сколько стоит «такой же» (нано); None — сравнить не с чем."""
        d = self.data.get(norm_name(o.collection))
        if not d or time.time() - d["at"] > TTL:
            return None
        prices = [d["floor"]] if d["floor"] else []
        for key in (f"m|{o.model}" if o.model else "", f"b|{o.backdrop}" if o.backdrop else ""):
            count, usual = d["sold"].get(norm_name(key), (0, 0))
            if count >= MIN_SOLD:
                asks = [float(p) for name, p in d["peers"].get(norm_name(key), ()) if name != o.gift]
                prices.append(int(min([usual, *asks]) * NANO))
        return max(prices, default=None)
