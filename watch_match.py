"""Что подходит под слежку (12.12.2026, чек-лист уведомлений, шаги 7–9).

LotIndex — лоты одной коллекции, разложенные один раз за проход: по цене, по модели, по фону.
Раньше каждая слежка перебирала все лоты коллекции (у Myth Masks ~19 тыс.) — теперь берёт
только свою модель или фон (шаг 8). Считается в потоке (asyncio.to_thread), не держит сайт.

Инструменты (watches.tool):
  sniper — сохранённый поиск: модели, фоны, маркеты, условие цены (mode / price);
  model  — Under model (до 12.12 Model floor): лот дешевле флора СВОЕЙ модели на params.under % (флор — без
           самого лота), только у моделей, где в продаже не меньше MODEL_MIN_LOTS (13.12: без настройки);
           params.by = "backdrop" (27.12.2026, просьба пользователя) — то же, но среди лотов на ТОМ ЖЕ ФОНЕ,
           модель любая; backdrops — какие фоны, пусто — все;
  black  — Black hunter: лот на выбранном чёрном фоне (backdrops) дешевле остальных лотов на ТОМ ЖЕ
           фоне хотя бы на params.under % (13.12.2026; было «не дороже флора коллекции на over %» —
           чёрный фон стоит в 1.7–4 раза дороже флора, и инструмент не срабатывал никогда).
           Чёрных в продаже должно быть хотя бы BLACK_MIN_LOTS, иначе сравнивать не с чем.
  rares  — Rares: модель из двух самых редких категорий коллекции по проценту (params.auto = 2,
           12.12; у старых слежек — params.rarities или порог params.rarity_max / crafted),
           и только реже 3 % (RARE_MAX_PCT; 13.12: было 1 % — коллекции, где самая редкая категория 2 %, оставались без Rares); лот не дороже флора коллекции на params.over %
           И дешевле других лотов своей модели хотя бы на RARE_UNDER (13.12.2026: в Lol Pops,
           Snoop Cigars редкие модели стоят как флор — без этого условия инструмент слал сотни
           лотов без всякой выгоды). Редкость — Redis nft:rarity:<коллекция>.
  numbers — Numbers: особый номер (params.patterns) не дороже params.max_price. «#1–#100» — только
           в коллекциях, где номера больше 1000 (в маленьких почти все номера такие).
  Флор коллекции — самый дешёвый лот в TON (floor_of), как в Search.
  dip    — Floor drop (до 12.12 Floor break): не про лоты, а про флор коллекции — считает watcher (_dip).
  arb    — Arbitrage: лот дешевле, чем за него дадут на ЛЮБОМ другом маркете за вычетом
           комиссии, хотя бы на params.gap % (и не дешевле params.min_price). Купить — на
           маркетах слежки (LotIndex.arb_exit, SELL_NET). Один лот на модель и маркет, и только если
           там такая цена не обычная (LotIndex.arb_usual, 24.12.2026).

context() — «почему пришло» для сообщения (шаг 7): на сколько дешевле флора модели или
коллекции и сколько таких в продаже.
"""
import re
from collections import defaultdict
from decimal import Decimal
from functools import cached_property
from operator import attrgetter

from filters import apply_filters
import markets
from models import NFTListing
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env

BLACKS = ["Black", "Onyx Black"]   # Black hunter: фоны по умолчанию
TOP_N = 300           # у слежки смотрим столько самых дешёвых подходящих лотов

# Arbitrage: сколько продавец получает с видимой цены лота (наши цены — для покупателя).
# Комиссии сверены 12.12.2026: MRKT 2% прибавляет к цене покупателя (продавец получает P / 1.02),
# Portals и GetGems удерживают 2% (×0.98; справка GetGems: 2% на подарки, роялти у коллекций
# подарков нет), маркет Telegram — 10% (скрин пользователя; Дуров 26.11 объявлял 2% для
# торговли в блокчейне — увидим 2% в приложении, поменять здесь). Fragment — не место продажи:
# подарки там в основном лежат на кошельках, флор слишком тонкий; покупать там можно.
SELL_NET = {m.market.value: m.sell_net for m in markets.MARKETS if m.sell_net is not None}
RARE_MAX_PCT = tuning.RARE_MAX_PCT   # Rares: «редкая» модель — реже 3 % (решение владельца 13.12; было 1 %) (у Plush Pepes «две редчайшие категории» — 1 % и 2 %,
                      # 36 моделей из 50; у Intelligence Cups — 16.7 % и 33.3 %)
RARE_UNDER = tuning.RARE_UNDER   # Rares: дешевле других лотов своей модели хотя бы на 20 %
MODEL_MIN_LOTS = tuning.MODEL_MIN_LOTS   # Under model: столько лотов модели в продаже нужно, чтобы её флор что-то значил
BLACK_MIN_LOTS = tuning.BLACK_MIN_LOTS   # Black hunter: столько других чёрных лотов в продаже нужно для сравнения
SMALL_NUMBERS = tuning.SMALL_NUMBERS   # Numbers: «#1–#100» — только если в коллекции есть номера больше этого
ARB_MODEL_LOTS = 3    # флор модели на маркете продажи — только если её там хотя бы столько,
                      # иначе флор всей коллекции там (он ниже — оценка осторожнее)
ARB_USUAL = 2         # столько других лотов модели с той же разницей на маркете — она там обычная


def _group(lots: list[NFTListing], key) -> dict:
    """Лоты по ключу, порядок (дешёвые первыми) сохраняется; без ключа — пропускаем."""
    out = defaultdict(list)
    for lot in lots:
        if k := key(lot):
            out[k].append(lot)
    return out


def by_bg(w: dict) -> bool:
    """Слежка сравнивает цену внутри фона, а не модели: Black hunter и Under model «такой же фон»."""
    return w.get("tool") == "black" or (w.get("tool") == "model" and (w.get("params") or {}).get("by") == "backdrop")


class LotIndex:
    """Лоты коллекции в TON, по цене; плюс по модели, фону и маркету — раскладываются, когда понадобятся."""

    def __init__(self, lots: list[NFTListing], rarity: dict[str, str] | None = None):
        self.rarity = rarity or {}       # модель → «3%» или «Rare» (крафтовая); для Rares
        self._rarest: dict[int, set[str]] = {}   # rarest(): посчитанное, по числу категорий
        self.lots = sorted((lot for lot in lots if lot.currency == "TON"), key=attrgetter("price_ton"))
        self.floor = self.lots[0].price_ton if self.lots else None      # то же, что floor_of: первый — самый дешёвый

    @cached_property
    def by_model(self) -> dict[str, list[NFTListing]]:
        return _group(self.lots, lambda lot: lot.model)

    @cached_property
    def by_backdrop(self) -> dict[str, list[NFTListing]]:
        return _group(self.lots, lambda lot: lot.attributes.get("Backdrop"))

    # для Arbitrage: лоты по маркету и по (маркет, модель), дешёвые первыми
    @cached_property
    def by_market(self) -> dict[str, list[NFTListing]]:
        return _group(self.lots, lambda lot: lot.marketplace.value)

    @cached_property
    def by_market_model(self) -> dict[tuple[str, str], list[NFTListing]]:
        return _group(self.lots, lambda lot: (lot.marketplace.value, lot.model) if lot.model else None)

    def model_floor(self, lot: NFTListing) -> Decimal | None:
        """Флор модели лота без самого лота (иначе лот всегда «равен флору»)."""
        for other in self.by_model.get(lot.model or "", []):
            if other.nft_address != lot.nft_address:
                return other.price_ton
        return None

    def rarest(self, tiers: int = 2) -> set[str]:
        """Редкости (строки «0.1%») самых редких `tiers` категорий коллекции по точному проценту
        Telegram — для Rares (12.12, решение пользователя: две самые редкие категории, сами).
        Крафтовые («Legendary»…) — не проценты, не в счёт; категории реже RARE_MAX_PCT — тоже."""
        if tiers not in self._rarest:
            pcts = {s: _pct_value(s) for s in {str(r).strip() for r in self.rarity.values()}}
            pcts = {s: v for s, v in pcts.items() if v is not None and v < RARE_MAX_PCT}
            top = sorted(set(pcts.values()))[:tiers]
            self._rarest[tiers] = {s for s, v in pcts.items() if v in top}
        return self._rarest[tiers]

    def backdrop_floor(self, lot: NFTListing) -> Decimal | None:
        """Самый дешёвый ДРУГОЙ лот на том же фоне (все маркеты), если их хотя бы BLACK_MIN_LOTS.
        Свой фон, а не все чёрные вместе: Black и Onyx Black стоят по-разному."""
        same = self.by_backdrop.get(lot.attributes.get("Backdrop") or "", [])      # дешёвые первыми
        few = same if len(same) <= BLACK_MIN_LOTS + 1 else same[:BLACK_MIN_LOTS + 1]   # всей группы не надо: фонов много
        others = [o.price_ton for o in few if o.nft_address != lot.nft_address]
        return others[0] if len(others) >= BLACK_MIN_LOTS else None

    @property
    def big_numbers(self) -> bool:
        """Есть ли в продаже номера больше SMALL_NUMBERS (иначе коллекция маленькая)."""
        if not hasattr(self, "_big"):
            self._big = any((number_of(lot) or 0) > SMALL_NUMBERS for lot in self.lots)
        return self._big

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

    def arb_usual(self, lot: NFTListing, net: Decimal, gap: Decimal) -> bool:
        """Не находка: на своём маркете есть лот той же модели дешевле (напишем о нём) или такая разница
        там обычна — с ней висят ещё ARB_USUAL лотов (24.12.2026: у Fine Pens «Royal Ink» — 18 штук,
        и никто их не берёт). Лот заметно дешевле и этих — всё равно находка."""
        own = [o.price_ton for o in self.by_market_model.get((lot.marketplace.value, lot.model or ""), [])
               if o.nft_address != lot.nft_address]
        if not own or not lot.model:
            return False
        if own[0] < lot.price_ton:
            return True
        same = sum(net >= p * (1 + gap) for p in own[:ARB_USUAL])
        return same >= ARB_USUAL and lot.price_ton * (1 + gap) > own[0]


def floor_of(lots: list[NFTListing]) -> Decimal | None:
    """Флор коллекции — самый дешёвый лот в TON (13.12.2026, п.5 списка улучшений: один флор
    в приложении и в боте). Так его показывают Search (floor.py) и сами маркеты. До 13.12 здесь был
    третий по цене лот — защита от подставного или сгоревшего «призрака»; теперь сгоревшие и дюпы
    убираются до этого (live.hidden_set, badgifts), а Floor drop ждёт, чтобы падение продержалось
    (floor_drop.dip_event)."""
    prices = [lot.price_ton for lot in lots if lot.currency == "TON"]
    return min(prices) if prices else None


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


def special_number(n: int, patterns: list[str], small_collection: bool = False) -> bool:
    """Особый номер: #1–#100 (не в маленькой коллекции), повторы (777, 1111), круглые тысячи (1000,
    5000), зеркальные (1221, 70007), две одинаковые половинки (301301, 218218, 4545 — 13.12)."""
    s = str(n)
    half = len(s) // 2
    return (("#1–#100" in patterns and n <= 100 and not small_collection)
            or ("777-style" in patterns and len(s) >= 3 and len(set(s)) == 1)
            or ("Round 1000s" in patterns and n >= 1000 and n % 1000 == 0)
            or ("Mirror 1221" in patterns and len(s) >= 4 and s == s[::-1] and len(set(s)) > 1)
            or ("Double 301301" in patterns and len(s) >= 4 and len(s) % 2 == 0 and s[:half] == s[half:]
                and len(set(s)) > 1))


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
    if by_bg(w) and (tool == "black" or w["backdrops"]):
        bgs = w["backdrops"] or BLACKS
        out = [lot for b in bgs for lot in idx.by_backdrop.get(b, [])]
    elif w["models"]:
        out = [lot for m in w["models"] for lot in idx.by_model.get(m, [])]
    else:
        out = idx.lots
    if tool == "sniper" and w["backdrops"]:
        out = apply_filters(out, None, backdrop=w["backdrops"])
    markets = set(w["markets"])
    out = [lot for lot in out if lot.marketplace.value in markets]
    return sorted(out, key=lambda lot: lot.price_ton) if (w["models"] or by_bg(w)) else out


def fits(w: dict, lot: NFTListing, idx: LotIndex) -> bool:
    """Подходит ли лот под условие цены инструмента (фильтры уже пройдены)."""
    tool = w.get("tool", "sniper")
    p = w.get("params") or {}
    if by_bg(w):
        ref = idx.backdrop_floor(lot)
        return ref is not None and lot.price_ton <= ref * (1 - _pct(p.get("under"), "15%"))
    if tool == "model":
        if idx.model_count(lot.model) < MODEL_MIN_LOTS:
            return False
        floor = idx.model_floor(lot)
        return floor is not None and lot.price_ton <= floor * (1 - _pct(p.get("under"), "8%"))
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
        if not rare or idx.floor is None or lot.price_ton > idx.floor * (1 + _pct(p.get("over"), "30%")):
            return False
        other = idx.model_floor(lot)           # редкая по цене флора — выгода, только если сама модель дороже
        return other is not None and lot.price_ton <= other * (1 - RARE_UNDER)
    if tool == "numbers":
        n = number_of(lot)
        return (n is not None and special_number(n, p.get("patterns") or [], not idx.big_numbers)
                and lot.price_ton <= Decimal(str(p.get("max_price") or 0)))
    if tool == "arb":
        if lot.price_ton < Decimal(str(p.get("min_price") or 0)):
            return False
        ex = idx.arb_exit(lot)
        gap = _pct(p.get("gap"), "8%")
        return ex is not None and ex[2] >= lot.price_ton * (1 + gap) and not idx.arb_usual(lot, ex[2], gap)
    if tool == "dip":
        return False
    if tool == "target":
        return True                             # цель — её лот при любой цене (что изменилось — target.step)
    if w["price"] is None or w["mode"] == "any":
        return True
    limit = Decimal(str(w["price"]))
    # cheaper — строго дешевле того, что было; price — «не дороже моей цены»
    return lot.price_ton < limit if w["mode"] == "cheaper" else lot.price_ton <= limit


def _under_own_model(w: dict, idx: LotIndex) -> tuple[list[NFTListing], Decimal | None]:
    """matching() для Under model и Rares по всей коллекции — тот же ответ, но без перебора всех лотов.

    Оба инструмента требуют: цена ≤ флор ДРУГИХ лотов модели × (1 − скидка). Скидка не меньше нуля, значит
    лот не дороже любого другого лота своей модели. Поэтому хватает самых дешёвых лотов каждой модели
    (нескольких — если цена одинаковая): ~130 проверок вместо 12 000."""
    markets = set(w["markets"])
    cheapest = next((lot.price_ton for lot in idx.lots if lot.marketplace.value in markets), None)
    out = []
    for group in idx.by_model.values():
        for lot in group:
            if lot.price_ton != group[0].price_ton:
                break
            if lot.marketplace.value in markets and fits(w, lot, idx):
                out.append(lot)
    if len(out) > 1:                                  # порядок как в idx.lots, и при равной цене тоже
        place = {id(lot): i for i, lot in enumerate(idx.lots)}
        out.sort(key=lambda lot: place[id(lot)])
    return out[:TOP_N], cheapest


def matching(w: dict, idx: LotIndex, extra: list[NFTListing] | None = None) -> tuple[list[NFTListing], Decimal | None]:
    """(подходящие лоты, дешёвые первыми; самый дешёвый по фильтрам без условия цены —
    для недельного отчёта «самое дешёвое было…»).
    extra — лоты маркета Telegram по фильтру слежки (в общей выдаче — только дешёвые);
    условие цены для них считается по флорам всей коллекции (idx)."""
    if (not extra and not w["models"] and not by_bg(w)
            and (w.get("tool") == "rares" or (w.get("tool") == "model" and _pct((w.get("params") or {}).get("under"), "8%") >= 0))):
        return _under_own_model(w, idx)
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
    if by_bg(w):
        ref = idx.backdrop_floor(lot)
        if ref:
            out["vs_backdrop"] = ((lot.price_ton - ref) / ref * 100, ref)
        return out
    if w.get("tool") in ("rares", "numbers") and idx.floor:
        out["vs_floor"] = ((lot.price_ton - idx.floor) / idx.floor * 100, idx.floor)
    if w.get("tool") == "numbers":
        return out
    if w.get("tool") == "rares":
        out["rarity"] = idx.rarity.get(lot.model or "")
    floor = idx.model_floor(lot)
    if floor:
        out["vs_model"] = ((lot.price_ton - floor) / floor * 100, floor)
    if lot.model:
        out["on_sale"] = idx.model_count(lot.model)
    return out
