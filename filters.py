from models import NFTListing


def apply_filters(
    listings: list[NFTListing],
    model: str | list[str] | None,
    *,
    min_ton: float | None = None,
    max_ton: float | None = None,
    backdrop: str | list[str] | None = None,
    exact_model: bool = False,
) -> list[NFTListing]:
    # model/backdrop: одна строка (бот, темы) или список (мультивыбор в приложении).
    # Для списка подходит лот, совпавший с ЛЮБЫМ из значений; правило совпадения то же.
    # exact_model: модель совпадает целиком (приложение выбирает из точного списка моделей).
    # Без него — по части названия (темы пишутся вручную: «Ladybug» ищет и «Ladybugs»);
    # в приложении так «Kitsune» тянула и крафтовую «Mystic Kitsune».
    # (04.12.2026 убран параметр attrs: его всегда передавали пустым, фильтр не работал.)
    result = listings

    models = [model] if isinstance(model, str) else [m for m in (model or []) if m]
    if models:
        models_lower = [m.lower() for m in models]
        if exact_model:
            wanted = set(models_lower)
            result = [l for l in result if l.model and l.model.lower() in wanted]
        else:
            result = [
                l for l in result
                if l.model and any(m in l.model.lower() for m in models_lower)
            ]

    if min_ton is not None:
        result = [l for l in result if float(l.price_ton) >= min_ton]

    if max_ton is not None:
        result = [l for l in result if float(l.price_ton) <= max_ton]

    backdrops = {backdrop} if isinstance(backdrop, str) else {b for b in (backdrop or []) if b}
    if backdrops:
        result = [l for l in result if l.attributes.get("Backdrop") in backdrops]

    return result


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
    for l in listings:
        if l.model:
            images.setdefault(l.model, l.image_url)
            count[l.model] = count.get(l.model, 0) + 1
            if l.currency == "TON" and l.price_ton is not None:   # у лотов в USDT price_ton — сумма в USDT
                price = float(l.price_ton)
                if 0 < price < floor.get(l.model, float("inf")):
                    floor[l.model] = price
        b = l.attributes.get("Backdrop")
        if b:
            backdrops.add(b)
    models = [{"name": m, "image": images[m], "count": count[m], "floor": floor.get(m)} for m in sorted(images)]
    return models, sorted(backdrops)


def _floors_by(listings: list[NFTListing], key) -> dict[str, float]:
    """Самый дешёвый лот по значению key(лот). Только цены в TON
    (у лотов в USDT price_ton — сумма в USDT)."""
    out: dict[str, float] = {}
    for l in listings:
        k = key(l)
        if not k or l.currency != "TON" or l.price_ton is None:
            continue
        price = float(l.price_ton)
        if 0 < price < out.get(k, float("inf")):
            out[k] = price
    return out


def backdrop_floors(listings: list[NFTListing]) -> dict[str, float]:
    """Флор по каждому фону: {"Black": 37.0, ...}. Нужно штабу (hq.py): редкий фон стоит
    дороже флора коллекции (09.12.2026)."""
    return _floors_by(listings, lambda l: l.attributes.get("Backdrop"))


def model_floors(listings: list[NFTListing]) -> dict[str, float]:
    """Флор по каждой модели на любом фоне: {"Spider Sense": 8.9, ...}. Штаб показывает его
    рядом с ценой подарка на его фоне — видно, насколько, например, Black дороже обычного."""
    return _floors_by(listings, lambda l: l.model)
