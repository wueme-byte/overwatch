from collections.abc import Callable
from decimal import Decimal

from models import NFTListing

Check = Callable[[NFTListing], bool]


def apply_filters(
    listings: list[NFTListing],
    model: str | list[str] | None,
    *,
    min_ton: float | None = None,
    max_ton: float | None = None,
    backdrop: str | list[str] | None = None,
    exact_model: bool = False,
    ton_usd: Decimal | None = None,
) -> list[NFTListing]:
    """Лоты, подходящие под все заданные условия (пустое условие не фильтрует).

    model, backdrop — одна строка (темы) или список (мультивыбор): подходит лот, совпавший
    с ЛЮБЫМ из значений. Модель — точное имя (exact_model: приложение выбирает из точного
    списка) или подстрока (темы пишутся вручную: «Ladybug» ищет и «Ladybugs»). Цена от/до — в TON;
    лоты в USDT переводятся по курсу ton_usd, без курса в диапазон не попадают.
    Каждое условие — отдельная проверка ниже (аудит, шаг 13: была одна функция на 28 веток).
    """
    checks = [c for c in (
        _model_check(model, exact_model),
        _price_check(min_ton, max_ton, ton_usd),
        _backdrop_check(backdrop),
    ) if c is not None]
    if not checks:
        return listings
    return [lot for lot in listings if all(c(lot) for c in checks)]


def _as_set(value: str | list[str] | None) -> set[str]:
    """Одно значение или список → множество непустых."""
    return {value} if isinstance(value, str) else {v for v in (value or []) if v}


def _model_check(model: str | list[str] | None, exact: bool) -> Check | None:
    wanted = {m.lower() for m in _as_set(model)}
    if not wanted:
        return None
    if exact:
        return lambda lot: bool(lot.model) and lot.model.lower() in wanted
    return lambda lot: bool(lot.model) and any(m in lot.model.lower() for m in wanted)


def _price_check(min_ton: float | None, max_ton: float | None, ton_usd: Decimal | None) -> Check | None:
    if min_ton is None and max_ton is None:
        return None
    lo = Decimal(str(min_ton)) if min_ton is not None else None
    hi = Decimal(str(max_ton)) if max_ton is not None else None

    def check(lot: NFTListing) -> bool:
        ton = lot.price.in_ton(ton_usd)
        return ton is not None and (lo is None or ton >= lo) and (hi is None or ton <= hi)
    return check


def _backdrop_check(backdrop: str | list[str] | None) -> Check | None:
    wanted = _as_set(backdrop)
    if not wanted:
        return None
    return lambda lot: lot.attributes.get("Backdrop") in wanted


def filter_options(listings: list[NFTListing]) -> tuple[list[dict], list[str]]:
    """Что можно выбрать в фильтрах коллекции.

    Модели (радар на фронте): [{"name", "image", "count" — лотов в продаже, "floor" — самый
    дешёвый в TON}], по алфавиту. Фоны: список названий по алфавиту.
    (04.12.2026: вынесено из api.get_listings — там это смешивалось с выдачей страницы.)
    """
    images: dict[str, str | None] = {}
    count: dict[str, int] = {}
    floor: dict[str, float] = {}
    backdrops: set[str] = set()
    for lot in listings:
        if lot.model:
            images.setdefault(lot.model, lot.image_url)
            count[lot.model] = count.get(lot.model, 0) + 1
            if lot.ton is not None:                  # флор — только по ценам в TON
                price = float(lot.ton)
                if 0 < price < floor.get(lot.model, float("inf")):
                    floor[lot.model] = price
        b = lot.attributes.get("Backdrop")
        if b:
            backdrops.add(b)
    models = [{"name": m, "image": images[m], "count": count[m], "floor": floor.get(m)} for m in sorted(images)]
    return models, sorted(backdrops)


def _floors_by(listings: list[NFTListing], key) -> dict[str, float]:
    """Самый дешёвый лот по значению key(лот). Только цены в TON (lot.ton)."""
    out: dict[str, float] = {}
    for lot in listings:
        k = key(lot)
        if not k or lot.ton is None:
            continue
        price = float(lot.ton)
        if 0 < price < out.get(k, float("inf")):
            out[k] = price
    return out


def norm_name(s: str | None) -> str:
    return (s or "").strip().lower()


def cheapest_peers(listings: list[NFTListing], keep: int = 3) -> dict[str, list[tuple[str, str]]]:
    """Самые дешёвые лоты каждой модели («m|Zorro») и каждого фона («b|Black»): [(подарок, цена TON)].
    Несколько, а не один: Autobuy сравнивает лот с другими такими же, а не с ним самим (strike/fair.py)."""
    out: dict[str, list[tuple[str, str]]] = {}
    for lot in sorted((x for x in listings if x.ton), key=lambda x: x.ton):
        for key in (f"m|{lot.model}" if lot.model else "", f"b|{b}" if (b := lot.attributes.get("Backdrop")) else ""):
            if key and len(best := out.setdefault(key, [])) < keep:
                best.append((lot.name, str(lot.ton)))
    return out


def backdrop_floors(listings: list[NFTListing]) -> dict[str, float]:
    """Флор по каждому фону: {"Black": 37.0, ...}. Нужно штабу (hq.py): редкий фон стоит
    дороже флора коллекции (09.12.2026)."""
    return _floors_by(listings, lambda lot: lot.attributes.get("Backdrop"))


def model_floors(listings: list[NFTListing]) -> dict[str, float]:
    """Флор по каждой модели на любом фоне: {"Spider Sense": 8.9, ...}. Штаб показывает его
    рядом с ценой подарка на его фоне — видно, насколько, например, Black дороже обычного."""
    return _floors_by(listings, lambda lot: lot.model)
