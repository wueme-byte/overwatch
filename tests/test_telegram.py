"""Маркет Telegram: разбор лота и сопоставление названий (без сети)."""
from decimal import Decimal
from types import SimpleNamespace as NS

from fetchers.telegram import _to_listing
from giftnames import candidates, norm
from models import Marketplace
import sources


def _attr(kind, name):
    return type(kind, (), {"name": name})()


def _amount(kind, amount):
    return type(kind, (), {"amount": amount})()


def _gift(**kw):
    d = dict(slug="MythMask-43880", title="Myth Mask", num=43880, resale_ton_only=True,
             attributes=[_attr("StarGiftAttributeModel", "Red Eye"),
                         _attr("StarGiftAttributeBackdrop", "Navy Blue"),
                         _attr("StarGiftAttributePattern", "Skull")],
             resell_amount=[_amount("StarsAmount", 661), _amount("StarsTonAmount", 10_350_000_000)])
    d.update(kw)
    return NS(**d)


def test_listing_from_telegram_gift():
    lot = _to_listing(_gift(), "Myth Masks", "EQcol", 0.0)
    assert lot.marketplace == Marketplace.TELEGRAM
    assert lot.name == "Myth Mask #43880"
    assert lot.price_ton == Decimal("10.35")
    assert lot.nft_address == "tg:MythMask-43880"
    assert lot.listing_url == "https://t.me/nft/MythMask-43880"
    assert lot.model == "Red Eye"
    assert lot.attributes["Backdrop"] == "Navy Blue" and lot.attributes["Symbol"] == "Skull"
    assert lot.attributes["tg_stars"] == 661 and lot.attributes["tg_ton_only"] is True


def test_gift_without_ton_price_is_skipped():
    assert _to_listing(_gift(resell_amount=[_amount("StarsAmount", 661)]), "Myth Masks", "EQ", 0.0) is None


def test_collection_name_matches_singular_gift_title():
    cands = candidates("Myth Masks")
    assert norm("Myth Mask") in cands
    assert norm("Durov's Cap") in candidates("Durov's Caps")
    assert norm("Plush Pepe") in candidates("Plush Pepes")


def test_same_gift_from_getgems_and_telegram_is_one_card(make_listing, fake_redis, monkeypatch):
    """Лот маркета Telegram, который GetGems видит как свой, показывается один раз — как Telegram."""
    import asyncio
    from decimal import Decimal as D

    import orchestrator
    gg = make_listing(name="Myth Mask #43880", nft_address="EQonchain", price_ton=D("10.35"))
    tg = make_listing(name="Myth Mask #43880", nft_address="tg:MythMask-43880", price_ton=D("10.35"),
                      marketplace=Marketplace.TELEGRAM, uid="telegram:MythMask-43880")
    other = make_listing(name="Myth Mask #1", nft_address="EQother", price_ton=D("9"))
    o = orchestrator.NFTOrchestrator(fake_redis)

    async def gg_fetch(*a, **k): return [gg, other]
    async def tg_fetch(*a, **k): return [tg]
    async def price(*a, **k): return D("3")
    async def name(*a, **k): return "Myth Masks"
    monkeypatch.setattr(o, "_resolve_collection_name", name)
    monkeypatch.setattr(sources.GetGemsSource, "fetch", gg_fetch)
    monkeypatch.setattr(orchestrator, "_fetch_ton_price", price)
    monkeypatch.setattr(sources, "get_fragment_cookies", lambda: None)
    monkeypatch.setattr(sources.telegram_market, "enabled", True)
    monkeypatch.setattr(sources.telegram_market, "get_listings", tg_fetch)
    out = asyncio.run(o._do_fetch("EQ" + "x" * 46))
    names = [(lot.name, lot.marketplace) for lot in out]
    assert names == [("Myth Mask #1", Marketplace.GETGEMS), ("Myth Mask #43880", Marketplace.TELEGRAM)]


def test_filtered_telegram_lots_are_merged_by_price(make_listing, monkeypatch):
    """Фильтр по модели: дорогие лоты Telegram (не вошедшие в общую выдачу) встают на место по цене."""
    import asyncio
    from decimal import Decimal as D

    import catalog
    import common
    from routes import listings as lst
    gg_cheap = make_listing(name="Myth Mask #1", nft_address="EQ1", price_ton=D("100"), model="Red Eye")
    gg_dup = make_listing(name="Myth Mask #2", nft_address="EQ2", price_ton=D("300"), model="Red Eye")
    tg_mid = make_listing(name="Myth Mask #3", nft_address="tg:MythMask-3", price_ton=D("200"), model="Red Eye",
                          marketplace=Marketplace.TELEGRAM, uid="telegram:MythMask-3")
    tg_dup = make_listing(name="Myth Mask #2", nft_address="tg:MythMask-2", price_ton=D("300"), model="Red Eye",
                          marketplace=Marketplace.TELEGRAM, uid="telegram:MythMask-2")

    async def canon(n): return "Myth Masks"
    async def fetch(_): return [gg_cheap, gg_dup]
    async def no_hidden(_): return set()
    async def tgf(*a, **k): return [tg_mid, tg_dup]
    monkeypatch.setattr(catalog, "canon_collection", canon)
    monkeypatch.setattr(common.orchestrator, "fetch_listings", fetch)
    monkeypatch.setattr(lst, "hidden_set", no_hidden)
    monkeypatch.setattr(lst, "telegram_filtered", tgf)
    monkeypatch.setattr(lst.telegram_market, "enabled", True)

    class R:
        def pipeline(self):
            class P:
                def sadd(self, *a): return self
                def expire(self, *a): return self
                async def execute(self): return []
            return P()
    monkeypatch.setattr(lst, "redis", R())
    out = asyncio.run(lst.get_listings(collection="Myth Masks", model=["Red Eye"], backdrop=None,
                                       min_ton=None, max_ton=None, page=1, page_size=20, after=None))
    got = [(i["name"], i["marketplace"]) for i in out["items"]]
    assert got == [("Myth Mask #1", "GetGems"), ("Myth Mask #3", "Telegram"), ("Myth Mask #2", "Telegram")]
    assert out["total"] == 3


def test_shown_telegram_lot_is_not_marked_sold(monkeypatch):
    """Лот Telegram, показанный по фильтру, отсутствует в общей выдаче — это не «продан».
    С 25.12 — и когда память о показе (15 мин) кончилась: продан ли, говорит сам Telegram (tgfeed.py)."""
    import asyncio

    import live

    class R:
        async def zrangebyscore(self, *a): return []
        async def mget(self, keys): return ["1"] * len(keys)      # «жив» по t.me
        async def zadd(self, *a): pass
        async def zremrangebyscore(self, *a): pass
    item = {"address": "tg:MythMask-3", "name": "Myth Mask #3", "price_ton": "200"}
    forgotten = asyncio.run(live.live_status(R(), [], [item]))
    kept_with = asyncio.run(live.live_status(R(), [], [item], also_present={"tg:MythMask-3"}))
    assert forgotten == kept_with == {}


def test_floor_skips_permanently_hidden_lot(monkeypatch):
    """10.12: «некупимый» Myth Mask #2825 скрыт навсегда — флор Telegram берёт следующий лот."""
    import asyncio
    from types import SimpleNamespace

    from fetchers.telegram import telegram_market

    class StarsTonAmount:
        def __init__(self, ton):
            self.amount = int(ton * 10**9)

    gifts = [SimpleNamespace(slug="MythMask-2825", resell_amount=[StarsTonAmount(10)]),
             SimpleNamespace(slug="MythMask-77", resell_amount=[StarsTonAmount(12.5)])]

    async def gift_id(name):
        return 1

    async def invoke(q):
        return SimpleNamespace(gifts=gifts)
    monkeypatch.setattr(telegram_market, "enabled", True)
    monkeypatch.setattr(telegram_market, "_gift_id", gift_id)
    monkeypatch.setattr(telegram_market, "_invoke", invoke)
    assert asyncio.run(telegram_market.floor_ton("Myth Masks")) == Decimal("10")
    assert asyncio.run(telegram_market.floor_ton("Myth Masks", frozenset({"tg:MythMask-2825"}))) == Decimal("12.5")
