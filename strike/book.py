"""Книга Strike — все включённые Strike в памяти кассира, разложенные по коллекциям (21.12.2026).

match(offer) — чьи Strike подходят под лот, в порядке очереди (кто поставил раньше — тот первый).
Сравнение — за микросекунды: словарь коллекция → список, внутри — проверка модели, фона, цены.
Деньги здесь не проверяются: резерв с баланса делает кассир (ledger.reserve_buy) — атомарно.
"""
from collections import defaultdict
from dataclasses import dataclass, field

from strike.offer import Offer


def norm(s: str | None) -> str:
    return (s or "").strip().lower()


@dataclass
class Strike:
    id: int
    uid: int
    collection: str
    max_price: int                       # нано-GRAM: дороже лот не берём
    qty: int = 1                         # сколько купить всего
    bought: int = 0
    models: list[str] = field(default_factory=list)       # пусто — любая модель
    backdrops: list[str] = field(default_factory=list)    # пусто — любой фон
    markets: list[str] = field(default_factory=lambda: ["portals"])
    active: bool = True
    created: float = 0.0
    expires: float | None = None          # срок работы (unix); None — пока не выключат
    under_pct: float | None = None        # «на N% ниже флора коллекции» (вместе с max_price — оба условия)
    skip_chain: bool = False              # подарки в блокчейне не брать: только те, что придут в Telegram (26.12.2026)

    @property
    def left(self) -> int:
        return max(0, self.qty - self.bought)

    def cap(self, floor: int | None) -> int | None:
        """Дороже этого не берём (нано): max_price, а с правилом «ниже флора» — ещё и флор×(1−N%).
        Флора нет (не загружен) — правило «ниже флора» не стреляет: лучше пропустить, чем переплатить."""
        if self.under_pct:
            if not floor:
                return None
            return min(self.max_price, int(floor * (100 - self.under_pct) / 100))
        return self.max_price

    def pays(self, o: Offer, floor: int | None = None) -> bool:
        """Подходит по площадке, сроку и цене (модель и фон ещё могут быть неизвестны)."""
        if not self.active or self.left <= 0 or o.market not in self.markets or (o.onchain and self.skip_chain):
            return False
        if self.expires and o.seen_at > self.expires:
            return False
        cap = self.cap(floor)
        return cap is not None and o.price_nano <= cap

    def fits(self, o: Offer, floor: int | None = None) -> bool:
        if not self.pays(o, floor):
            return False
        if self.models and norm(o.model) not in {norm(m) for m in self.models}:
            return False
        return not (self.backdrops and norm(o.backdrop) not in {norm(b) for b in self.backdrops})


class Book:
    def __init__(self):
        self.by_col: dict[str, list[Strike]] = defaultdict(list)

    def load(self, strikes: list[Strike]) -> None:
        self.by_col = defaultdict(list)
        for s in strikes:
            self.put(s)

    def put(self, s: Strike) -> None:
        col = self.by_col[norm(s.collection)]
        col[:] = [x for x in col if x.id != s.id]
        if s.active and s.left > 0:
            col.append(s)
            col.sort(key=lambda x: (x.created, x.id))

    def drop(self, strike_id: int) -> None:
        for col in self.by_col.values():
            col[:] = [x for x in col if x.id != strike_id]

    def match(self, o: Offer, floors: dict[str, int] | None = None) -> list[Strike]:
        floor = (floors or {}).get(norm(o.collection))
        return [s for s in self.by_col.get(norm(o.collection), ()) if s.fits(o, floor)]

    def all(self) -> list[Strike]:
        return [s for col in self.by_col.values() for s in col]
