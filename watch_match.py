"""Что подходит под слежку (12.12.2026, чек-лист уведомлений, шаги 7–9).

LotIndex — лоты одной коллекции, разложенные один раз за проход: по цене, по модели, по фону.
Раньше каждая слежка перебирала все лоты коллекции (у Myth Masks ~19 тыс.) — теперь берёт
только свою модель или фон (шаг 8). Считается в потоке (asyncio.to_thread), не держит сайт.

Инструменты (watches.tool):
  sniper — сохранённый поиск: модели, фоны, маркеты, условие цены (mode / price);
  model  — Under model (до 12.12 Model floor): лот дешевле флора СВОЕЙ модели на params.under % (флор — без
           самого лота), только у моделей, где в продаже не меньше params.min_lots;
  black  — Black hunter: лот на выбранном чёрном фоне (backdrops) не дороже флора коллекции
           на params.over %. Флор коллекции — третий по цене лот (один подставной или
           сгоревший «призрак» его не сбивает, см. разбор уведомлений).
  rares  — Rares: модель из двух самых редких категорий коллекции по проценту (params.auto = 2,
           12.12; у старых слежек — params.rarities или порог params.rarity_max / crafted)
           не дороже флора коллекции на params.over %. Редкость — Redis nft:rarity:<коллекция>.
  numbers — Numbers: особый номер (params.patterns) не дороже params.max_price.
  dip    — Floor drop (до 12.12 Floor break): не про лоты, а про флор коллекции — считает watcher (_dip).
  arb    — Arbitrage: лот дешевле, чем за него дадут на ЛЮБОМ другом маркете за вычетом
           комиссии, хотя бы на params.gap % (и не дешевле params.min_price). Купить — на
           маркетах слежки (LotIndex.arb_exit, SELL_NET).

context() — «почему пришло» для сообщения (шаг 7): на сколько дешевле флора модели или
коллекции и сколько таких в продаже.
"""
import re
from collections import defaultdict
from decimal import Decimal

from filters import apply_filters
from models import NFTListing

TOP_N = 300           # у слежки смотрим столько самых дешёвых подходящих лотов

# Arbitrage: сколько продавец получает с видимой цены лота (наши цены — для покупателя).
# Комиссии сверены 12.12.2026: MRKT 2% прибавляет к цене покупателя (продавец получает P / 1.02),
# Portals и GetGems удерживают 2% (×0.98; справка GetGems: 2% на подарки, роялти у коллекций
# подарков нет), маркет Telegram — 10% (скрин пользователя; Дуров 26.11 объявлял 2% для
# торговли в блокчейне — увидим 2% в приложении, поменять здесь). Fragment — не место продажи:
# подарки там в основном лежат на кошельках, флор слишком тонкий; покупать там можно.
SELL_NET = {"GetGems": Decimal("0.98"), "MRKT": 1 / Decimal("1.02"),
            "Portals": Decimal("0.98"), "Telegram": Decimal("0.90")}
ARB_MODEL_LOTS = 3    # флор модели на маркете продажи — только если её там хотя бы столько,
                      # иначе флор всей коллекции там (он ниже — оценка осторожнее)


class LotIndex:
    """Лоты коллекции в TON, по цене; плюс по модели и по фону."""

    def __init__(self, lots: list[NFTListing], rarity: dict[str, str] | None = None):
        self.rarity = rarity or {}       # модель → «3%» или «Rare» (крафтовая); для Rares
        self._rarest: dict[int, set[str]] = {}   # rarest(): посчитанное, по числу категорий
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
        # для Arbitrage: лоты по маркету и по (маркет, модель), дешёвые первыми
        self.by_market: dict[str, list[NFTListing]] = defaultdict(list)
        self.by_market_model: dict[tuple[str, str], list[NFTListing]] = defaultdict(list)
        for lot in self.lots:
            self.by_market[lot.marketplace.value].append(lot)
            if lot.model:
                self.by_market_model[(lot.marketplace.value, lot.model)].append(lot)

    def model_floor(self, lot: NFTListing) -> Decimal | None:
        """Флор модели лота без самого лота (иначе лот всегда «равен флору»)."""
        for other in self.by_model.get(lot.model or "", []):
            if other.nft_address != lot.nft_address:
                return other.price_ton
        return None

    def rarest(self, tiers: int = 2) -> set[str]:
        """Редкости (строки «0.1%») самых редких `tiers` категорий коллекции по точному проценту
        Telegram — для Rares (12.12, решение пользователя: две самые редкие категории, сами).
        Крафтовые («Legendary»…) — не проценты, не в счёт."""
        if tiers not in self._rarest:
            pcts = {s: _pct_value(s) for s in {str(r).strip() for r in self.rarity.values()}}
            pcts = {s: v for s, v in pcts.items() if v is not None}
            top = sorted(set(pcts.values()))[:tiers]
            self._rarest[tiers] = {s for s, v in pcts.items() if v in top}
        return self._rarest[tiers]

    def model_count(self, model: str | None) -> int:
        return len(self.by_model.get(model or "", []))

    def arb_exit(self, lot: NFTListing) -> tuple[str, Decimal, Decimal] | None:
        """Сколько за этот лот чистыми дадут на других маркетах — по самому НЕвыгодному из них:
        (маркет, флор там, получим чистыми). Берём худший, а не лучший: там, где модели мало,
        «флор» — просто завышенная цена, по которой никто не покупает (на живых данных лучший
        маркет давал сотни «находок» на коллекцию, вплоть до +346 %). Лот, который дешевле
        везде, — настоящая разница цен, а не чей-то запрос.
        Флор — модели лота (если её там ≥ ARB_MODEL_LOTS), иначе третий по цене лот коллекции."""
        worst = None
        for market, keep in SELL_NET.items():
            if market == lot.marketplace.value:
                continue
            same = self.by_market_model.get((market, lot.model or ""), [])
            if len(same) >= ARB_MODEL_LOTS:
                ref = same[0].price_ton
            else:
                col = self.by_market.get(market, [])
                if len(col) < 3:
                    continue                       # маркета у коллекции почти нет — не в счёт
                ref = col[2].price_ton
            net = ref * keep
            if worst is None or net < worst[2]:
                worst = (market, ref, net)
        return worst


def _pct_value(s: str) -> float | None:
    """«0.5%» → 0.5; не процент (крафтовый уровень, мусор) — None."""
    if not s.endswith("%"):
        return None
    try:
        return float(s.rstrip("%").replace(",", "."))
    except ValueError:
        return None


def _pct(v: str | int | float | None, default: str) -> Decimal:
    """'8%' / 8 / '8' → Decimal('0.08')."""
    s = str(v if v is not None else default).strip().rstrip("%").replace(",", ".")
    try:
        return Decimal(s) / 100
    except Exception:
        return Decimal(default.rstrip("%")) / 100


_NUM = re.compile(r"#(\d+)")


def number_of(lot: NFTListing) -> int | None:
    m = _NUM.search(lot.name or "")
    return int(m.group(1)) if m else None


def special_number(n: int, patterns: list[str]) -> bool:
    """Особый номер: #1–#100, повторы (777, 1111), круглые тысячи (1000, 5000), зеркальные (1221, 12321)."""
    s = str(n)
    return (("#1–#100" in patterns and n <= 100)
            or ("777-style" in patterns and len(s) >= 3 and len(set(s)) == 1)
            or ("Round 1000s" in patterns and n >= 1000 and n % 1000 == 0)
            or ("Mirror 1221" in patterns and len(s) >= 4 and s == s[::-1] and len(set(s)) > 1))


def rarity_pct(idx: LotIndex, model: str | None) -> tuple[float | None, bool]:
    """(редкость модели в %, крафтовая ли)."""
    r = idx.rarity.get(model or "")
    if not r:
        return None, False
    if not r.rstrip().endswith("%"):
        return None, True                    # «Rare» и т. п. — крафтовая
    try:
        return float(r.rstrip("%").replace(",", ".")), False
    except ValueError:
        return None, False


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
    if tool == "rares":
        if p.get("auto"):
            # 12.12: две самые редкие категории коллекции — сервер находит их сам
            rare = idx.rarity.get(lot.model or "") in idx.rarest(int(p["auto"]))
        elif p.get("rarities") is not None:
            # 12.12: человек сам выбрал на круге коллекции, какие редкости считать редкими
            rare = idx.rarity.get(lot.model or "") in set(p["rarities"])
        else:                                   # слежки до 12.12: порог «≤ X %» или «крафтовые»
            pct, crafted = rarity_pct(idx, lot.model)
            rare = crafted if p.get("crafted") else (pct is not None and pct <= float(p.get("rarity_max") or 1))
        return rare and idx.floor is not None and lot.price_ton <= idx.floor * (1 + _pct(p.get("over"), "30%"))
    if tool == "numbers":
        n = number_of(lot)
        return (n is not None and special_number(n, p.get("patterns") or [])
                and lot.price_ton <= Decimal(str(p.get("max_price") or 0)))
    if tool == "arb":
        if lot.price_ton < Decimal(str(p.get("min_price") or 0)):
            return False
        ex = idx.arb_exit(lot)
        return ex is not None and ex[2] >= lot.price_ton * (1 + _pct(p.get("gap"), "8%"))
    if tool == "dip":
        return False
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
    if w.get("tool") == "arb":
        ex = idx.arb_exit(lot)
        if ex:
            market, floor, net = ex
            out["arb"] = (market, floor, (net - lot.price_ton) / lot.price_ton * 100)
        return out
    if w.get("tool") in ("black", "rares"):
        if idx.floor:
            out["vs_floor"] = ((lot.price_ton - idx.floor) / idx.floor * 100, idx.floor)
        if w.get("tool") == "rares":
            out["rarity"] = idx.rarity.get(lot.model or "")
        return out
    floor = idx.model_floor(lot)
    if floor:
        out["vs_model"] = ((lot.price_ton - floor) / floor * 100, floor)
    if lot.model:
        out["on_sale"] = idx.model_count(lot.model)
    return out
