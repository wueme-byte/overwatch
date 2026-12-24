"""К3 (белый список коллекций) и В7 (NEW отдаёт сервер)."""
import asyncio
import pytest
from fastapi import HTTPException

import catalog
import common
from routes import info
from routes import listings as lst

REAL_COLLECTIONS_LIST = catalog.collections_list   # до подмены в фикстуре

COLS = [{"name": "Myth Masks", "address": "EQmyth", "image": None},
        {"name": "Plush Pepes", "address": "EQpepe", "image": None}]


@pytest.fixture(autouse=True)
def fixed_collections(monkeypatch):
    async def fake_list():
        return COLS
    async def empty(_redis):
        return {}
    monkeypatch.setattr(catalog, "collections_list", fake_list)
    monkeypatch.setattr(info, "get_supply", empty)
    monkeypatch.setattr(info, "get_floor", empty)
    monkeypatch.setattr(info, "NEW_COLLECTIONS", ["Myth Masks"])


@pytest.mark.parametrize("given", ["Myth Masks", "myth masks", "  MYTH MASKS ", "EQmyth"])
def test_known_collection_is_canonicalized(given):
    assert asyncio.run(catalog.canon_collection(given)) == "Myth Masks"


@pytest.mark.parametrize("given", ["Totally Fake", "x'; DROP", ""])
def test_unknown_collection_rejected(given):
    with pytest.raises(HTTPException) as e:
        asyncio.run(catalog.canon_collection(given))
    assert e.value.status_code == 404


def test_collections_mark_new():
    got = {c["name"]: (c["is_new"], c["new_rank"]) for c in asyncio.run(info.get_collections())}
    assert got == {"Myth Masks": (True, 0), "Plush Pepes": (False, None)}


def test_internal_error_hides_details():
    e = common.internal_error(RuntimeError("redis://secret:6379"))
    assert e.status_code == 500 and e.detail == "Internal error"


def test_failed_getgems_does_not_cache_empty_list(monkeypatch):
    """В8: если GetGems упал, пустой список не запоминается на сутки."""
    stored = {}

    class R:
        async def get(self, k): return None
        async def setex(self, k, ttl, v): stored[k] = v

    async def boom(_key=""):
        raise RuntimeError("GetGems 502")
    monkeypatch.setattr(catalog, "redis", R())
    monkeypatch.setattr(catalog, "fetch_gift_collections", boom)
    assert asyncio.run(REAL_COLLECTIONS_LIST()) == []
    assert stored == {}


def test_listings_models_have_count_and_floor(monkeypatch, make_listing):
    """/listings: у каждой модели число лотов и самый дешёвый в TON (лоты в USDT не считаются)."""
    import asyncio
    from decimal import Decimal

    lots = [
        make_listing(uid="g:1", nft_address="a1", name="M #1", model="Alpha", price_ton=Decimal("7")),
        make_listing(uid="g:2", nft_address="a2", name="M #2", model="Alpha", price_ton=Decimal("5.5")),
        make_listing(uid="g:3", nft_address="a3", name="M #3", model="Alpha", price_ton=Decimal("1"), currency="USDT"),
        make_listing(uid="g:4", nft_address="a4", name="M #4", model="Beta", price_ton=Decimal("9")),
    ]

    async def fake_canon(name):
        return name

    async def fake_fetch(collection):
        return lots

    async def fake_hidden(redis):
        return set()
    monkeypatch.setattr(catalog, "canon_collection", fake_canon)
    monkeypatch.setattr(common.orchestrator, "fetch_listings", fake_fetch)
    monkeypatch.setattr(lst, "hidden_set", fake_hidden)
    monkeypatch.setattr(lst.telegram_market, "enabled", False, raising=False)
    res = asyncio.run(lst.get_listings(collection="Myth Masks", model=None, backdrop=None,
                                       min_ton=None, max_ton=None, page=1, page_size=20, after=None))
    models = {m["name"]: m for m in res["models"]}
    assert models["Alpha"]["count"] == 3 and models["Alpha"]["floor"] == 5.5
    assert models["Beta"]["count"] == 1 and models["Beta"]["floor"] == 9.0

    # добор снизу (24.12.2026): только лоты после карточки, без списков моделей; карточки нет — rest None
    def after(addr, size=2):
        return asyncio.run(lst.get_listings(collection="Myth Masks", model=None, backdrop=None, min_ton=None,
                                            max_ton=None, page=1, page_size=size, after=addr))
    res = after("a1")
    assert [x["nft_address"] for x in res["items"]] == ["a2", "a3"]
    assert res["rest"] == 3 and res["total"] == 4 and "models" not in res
    assert after("a4")["items"] == [] and after("a4")["rest"] == 0
    assert after("нет такой")["rest"] is None


def test_visible_lots_cached_per_data_and_hidden(make_listing):
    """Шаг 6 аудита: фильтры коллекции считаются раз на версию данных и набор скрытых."""
    lst._visible_cache.clear()
    lots = [make_listing(uid=f"g:{i}", nft_address=f"a{i}", model="Zorro") for i in range(3)]
    first = lst._visible("Myth Masks", lots, set())
    assert lst._visible("Myth Masks", lots, set()) is first               # из кэша
    hid = lst._visible("Myth Masks", lots, {"b:a0"})                      # скрыли лот — пересчёт
    assert [lot.nft_address for lot in hid[0]] == ["a1", "a2"] and hid[1][0]["count"] == 2
    fresh = list(lots)                                                     # новая версия данных
    assert lst._visible("Myth Masks", fresh, {"b:a0"}) is not hid


def test_unknown_collection_hides_internal_text(monkeypatch):
    """Шаг 5: ValueError с подробностями (по-русски) клиенту не уходит."""
    async def boom(name):
        raise ValueError("Коллекция «Myth Masks» не найдена: внутренние подробности")
    monkeypatch.setattr(common.orchestrator, "fetch_listings", boom)
    with pytest.raises(HTTPException) as e:
        asyncio.run(catalog.listings_of("Myth Masks"))
    assert e.value.status_code == 404 and e.value.detail == "Unknown collection"


def test_theme_names_map_to_catalog(monkeypatch):
    """Подборки берут только коллекции каталога: «bow tie», «durov's cap» → канонические имена;
    чужое имя не превращается в закачку с GetGems (09.12.2026: шквал 429)."""
    from routes import themes

    async def cols():
        return [{"name": "Bow Ties"}, {"name": "Durov’s Caps"}, {"name": "Precious Peaches"}]
    monkeypatch.setattr(catalog, "collections_list", cols)
    known = asyncio.run(themes._catalog_names())
    assert known["bow tie"] == "Bow Ties" and known["durov's cap"] == "Durov’s Caps"
    assert known["precious peach"] == "Precious Peaches" and "totally fake" not in known
