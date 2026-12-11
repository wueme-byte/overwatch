"""Что подходит под слежку (12.12.2026, чек-лист уведомлений, шаги 7–9).

LotIndex — лоты одной коллекции, разложенные один раз за проход: по цене, по модели, по фону.
Раньше каждая слежка перебирала все лоты коллекции (у Myth Masks ~19 тыс.) — теперь берёт
только свою модель или фон (шаг 8). Считается в потоке (asyncio.to_thread), не держит сайт.

Инструменты (watches.tool):
  sniper — сохранённый поиск: модели, фоны, маркеты, условие цены (mode / price);
  model  — Model floor: лот дешевле флора СВОЕЙ модели на params.under % (флор — без
           самого лота), только у моделей, где в продаже не меньше params.min_lots;
  black  — Black hunter: лот на выбранном чёрном фоне (backdrops) не дороже флора коллекции
           на params.over %. Флор коллекции — третий по цене лот (один подставной или
           сгоревший «призрак» его не сбивает, см. разбор уведомлений).

context() — «почему пришло» для сообщения (шаг 7): на сколько дешевле флора модели или
коллекции и сколько таких в продаже.
"""
from collections import defaultdict
from decimal import Decimal

from filters import apply_filters
from models import NFTListing

TOP_N = 300           # у слежки смотрим столько самых дешёвых подходящих лотов


class LotIndex:
    """Лоты коллекции в TON, по цене; плюс по модели и по фону."""

    def __init__(self, lots: list[NFTListing]):
        self.lots = sorted((lot for lot in lots if lot.currency == "TON"), key=lambda lot: lot.price_ton)
        self.by_model: dict[str, list[NFTListing]] = defaultdict(list)
        self.by_backdrop: dict[str, list[NFTListing]] = defaultdict(list)
        for lot in self.lots:
            if lot.model:
                self.by_model[lot.model].append(lot)
            bg = lot.attributes.get("Backdrop")
            if bg:
                self.by_backdrop[bg].append(lot)
        prices = [lot.price_ton for lot in self.lots[:3]]
        self.floor = prices[-1] if prices else None        # третий по цене — устойчивый флор

    def model_floor(self, lot: NFTListing) -> Decimal | None:
        """Флор модели лота без самого лота (иначе лот всегда «равен флору»)."""
        for other in self.by_model.get(lot.model or "", []):
            if other.nft_address != lot.nft_address:
                return other.price_ton
        return None

    def model_count(self, model: str | None) -> int:
        return len(self.by_model.get(model or "", []))


def _pct(v: str | int | float | None, default: str) -> Decimal:
    """'8%' / 8 / '8' → Decimal('0.08')."""
    s = str(v if v is not None else default).strip().rstrip("%").replace(",", ".")
    try:
        return Decimal(s) / 100
    except Exception:
        return Decimal(default.rstrip("%")) / 100


def _base(w: dict, idx: LotIndex) -> list[NFTListing]:
    """Кандидаты по фильтрам слежки, без условия цены (дешёвые первыми)."""
    tool = w.get("tool", "sniper")
    if tool == "black":
        bgs = w["backdrops"] or ["Black", "Onyx Black"]
        out = [lot for b in bgs for lot in idx.by_backdrop.get(b, [])]
    elif w["models"]:
        out = [lot for m in w["models"] for lot in idx.by_model.get(m, [])]
    else:
        out = idx.lots
    if tool == "sniper" and w["backdrops"]:
        out = apply_filters(out, None, backdrop=w["backdrops"])
    markets = set(w["markets"])
    out = [lot for lot in out if lot.marketplace.value in markets]
    return sorted(out, key=lambda lot: lot.price_ton) if (w["models"] or tool == "black") else out


def fits(w: dict, lot: NFTListing, idx: LotIndex) -> bool:
    """Подходит ли лот под условие цены инструмента (фильтры уже пройдены)."""
    tool = w.get("tool", "sniper")
    p = w.get("params") or {}
    if tool == "model":
        if idx.model_count(lot.model) < int(p.get("min_lots", 3) or 0):
            return False
        floor = idx.model_floor(lot)
        return floor is not None and lot.price_ton <= floor * (1 - _pct(p.get("under"), "8%"))
    if tool == "black":
        return idx.floor is not None and lot.price_ton <= idx.floor * (1 + _pct(p.get("over"), "20%"))
    if w["price"] is None or w["mode"] == "any":
        return True
    limit = Decimal(str(w["price"]))
    # cheaper — строго дешевле того, что было; price — «не дороже моей цены»
    return lot.price_ton < limit if w["mode"] == "cheaper" else lot.price_ton <= limit


def matching(w: dict, idx: LotIndex, extra: list[NFTListing] | None = None) -> tuple[list[NFTListing], Decimal | None]:
    """(подходящие лоты, дешёвые первыми; самый дешёвый по фильтрам без условия цены —
    для недельного отчёта «самое дешёвое было…»).
    extra — лоты маркета Telegram по фильтру слежки (в общей выдаче — только дешёвые);
    условие цены для них считается по флорам всей коллекции (idx)."""
    base = _base(w, idx)
    if extra:
        have = {lot.nft_address for lot in base}
        base = sorted(base + [lot for lot in _base(w, LotIndex(extra)) if lot.nft_address not in have],
                      key=lambda lot: lot.price_ton)
    cheapest = base[0].price_ton if base else None
    return [lot for lot in base if fits(w, lot, idx)][:TOP_N], cheapest


def context(w: dict, lot: NFTListing, idx: LotIndex) -> dict:
    """Цифры для строки «почему пришло»: флор модели или коллекции и сколько в продаже."""
    out: dict = {}
    if w.get("tool") == "black":
        if idx.floor:
            out["vs_floor"] = ((lot.price_ton - idx.floor) / idx.floor * 100, idx.floor)
        return out
    floor = idx.model_floor(lot)
    if floor:
        out["vs_model"] = ((lot.price_ton - floor) / floor * 100, floor)
    if lot.model:
        out["on_sale"] = idx.model_count(lot.model)
    return out
