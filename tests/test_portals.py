"""Portals напрямую, Partner API (fetchers/portals.py, sources.PortalsSource; 15.12.2026)."""
from kept import Kept
import asyncio
from decimal import Decimal

import pytest

import orchestrator as orch
import sources
import watcher
from fetchers import portals
from models import Marketplace
from watch_match import LotIndex
from tests.test_sources import _setup
from tests.test_watches import W, lot

# так Portals отдаёт лот (/nfts/search и nft в ленте событий), сокращено
ITEM = {
    "id": "01a274a2-85d1-759c-a11d-59561d93c2f5", "tg_id": "HoarseHorse-9710",
    "name": "Hoarse Horse", "external_collection_number": 9710, "price": "142", "status": "listed",
    "photo_url": "https://nft.fragment.com/gift/hoarsehorse-9710.large.jpg",
    "attributes": [{"type": "model", "value": "Detective", "rarity_per_mille": 3.3},
                   {"type": "symbol", "value": "Turtle", "rarity_per_mille": 0.4},
                   {"type": "backdrop", "value": "Electric Indigo", "rarity_per_mille": 1.2}],
}


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("PORTALS_API_KEY", "portals_test")


def test_lot_from_portals():
    x = portals.to_listing(ITEM, "Hoarse Horses", "EQcol")
    assert (x.name, x.price_ton, x.marketplace, x.model) == ("Hoarse Horse #9710", Decimal("142"), Marketplace.PORTALS, "Detective")
    assert x.attributes == {"Model": "Detective", "Symbol": "Turtle", "Backdrop": "Electric Indigo"}   # как у GetGems
    # ссылка — та же, что GetGems давал зеркалу (кнопка «Открыть лот» не меняется)
    assert x.listing_url == "https://t.me/portals/market?startapp=gift_01a274a2-85d1-759c-a11d-59561d93c2f5"
    # подарок без адреса в блокчейне — свой ключ; с адресом — адрес
    assert x.nft_address == "pt:HoarseHorse-9710" and x.uid == "portals:pt:HoarseHorse-9710"
    assert portals.to_listing({**ITEM, "ton_address": "EQnft"}, "Hoarse Horses", "EQcol").nft_address == "EQnft"
    # не в продаже, без цены, без номера — не лот
    for bad in ({"status": "unlisted"}, {"price": None}, {"price": "0"}, {"external_collection_number": None}):
        assert portals.to_listing({**ITEM, **bad}, "Hoarse Horses", "EQcol") is None


def test_slug():
    assert portals.slug_of("Hoarse Horse #9710") == "HoarseHorse-9710"
    assert portals.slug_of("Durov's Cap #12") == "DurovsCap-12"


def test_collection_names_match(monkeypatch):
    """У Portals коллекции в единственном числе («Hoarse Horse»), у нас — как у GetGems."""
    async def get(path, params=None):
        assert path == "/collections/preview"
        return {"collections": [{"id": "h1", "name": "Hoarse Horse", "short_name": "hoarsehorse"},
                                {"id": "d1", "name": "Durov's Cap", "short_name": "durovscap"},
                                {"id": "j1", "name": "Jelly Bunny", "short_name": "jellybunny"},
                                {"id": "b1", "name": "Jack-in-the-Box", "short_name": "jackinthebox"}]}
    monkeypatch.setattr(portals, "_get", get)
    monkeypatch.setattr(portals, "_collections", Kept(3600))
    assert asyncio.run(portals.collection_id("Hoarse Horses")) == "h1"
    assert asyncio.run(portals.collection_id("Durov's Caps")) == "d1"
    assert asyncio.run(portals.collection_id("Jelly Bunnies")) == "j1"
    assert asyncio.run(portals.collection_id("Jacks-in-the-Box")) == "b1"
    assert asyncio.run(portals.collection_id("Nope")) is None


def test_listings_pages_until_short_page(monkeypatch):
    calls = []

    async def get(path, params=None):
        if path == "/collections/preview":
            return {"collections": [{"id": "h1", "name": "Hoarse Horse"}]}
        calls.append(params["offset"])
        n = 50 if params["offset"] == 0 else 3
        return {"results": [{**ITEM, "external_collection_number": params["offset"] + i + 1} for i in range(n)]}
    monkeypatch.setattr(portals, "_get", get)
    monkeypatch.setattr(portals, "_collections", Kept(3600))
    lots = asyncio.run(portals.listings("Hoarse Horses", "EQcol", 300))
    assert calls == [0, 50] and len(lots) == 53 and lots.complete
    # предел — не дальше limit
    calls.clear()
    lots = asyncio.run(portals.listings("Hoarse Horses", "EQcol", 50))
    assert calls == [0] and len(lots) == 50 and not lots.complete


def _pt(make_listing, name, price, addr=None):
    a = addr or f"pt:{name}"
    return make_listing(uid=f"portals:{a}", nft_address=a, name=name, price_ton=Decimal(price),
                        marketplace=Marketplace.PORTALS, image_url=None,
                        listing_url="https://t.me/portals/market?startapp=gift_x")


def test_replace_mirror_all(make_listing):
    """Portals отдал все свои лоты — зеркальные (проданные, снятые) уходят; адрес берётся из зеркала."""
    gg = [make_listing(uid="getgems:g", nft_address="g", name="Myth Mask #1", price_ton=Decimal("10")),
          _pt(make_listing, "Myth Mask #2", "11", addr="EQmirror2"),
          _pt(make_listing, "Myth Mask #3", "12", addr="EQsold")]               # на Portals уже нет
    gg[1] = gg[1].__class__(**{**vars(gg[1]), "image_url": "https://gg/img.png"})
    own = [_pt(make_listing, "Myth Mask #2", "10.5"), _pt(make_listing, "Myth Mask #4", "13")]
    out = {x.name: x for x in sources.replace_mirror(gg, portals.Lots(own), Marketplace.PORTALS)}
    assert set(out) == {"Myth Mask #1", "Myth Mask #2", "Myth Mask #4"}
    assert out["Myth Mask #2"].price_ton == Decimal("10.5")                 # цена — с Portals
    assert out["Myth Mask #2"].nft_address == "EQmirror2" and out["Myth Mask #2"].uid == "portals:EQmirror2"
    assert out["Myth Mask #2"].image_url == "https://gg/img.png"
    assert out["Myth Mask #4"].nft_address == "pt:Myth Mask #4"


def test_replace_mirror_partial(make_listing):
    """Portals отдал только самые дешёвые (предел) — зеркальные дороже его последнего остаются."""
    gg = [_pt(make_listing, "Myth Mask #7", "9", addr="EQstale"),            # дешевле границы, на Portals нет
          _pt(make_listing, "Myth Mask #8", "20", addr="EQdear"),            # дороже границы — оставить
          _pt(make_listing, "Myth Mask #2", "20", addr="EQtwo")]             # есть у Portals — не дублировать
    own = portals.Lots([_pt(make_listing, "Myth Mask #1", "10"), _pt(make_listing, "Myth Mask #2", "15")])
    own.complete = False
    names = [x.name for x in sources.replace_mirror(gg, own, Marketplace.PORTALS)]
    assert sorted(names) == ["Myth Mask #1", "Myth Mask #2", "Myth Mask #8"]


def _with_portals(monkeypatch, make_listing, fetch):
    async def gg_fetch(self, ctx):
        return [make_listing(uid="g:a1", nft_address="a1", name="Myth Mask #1", price_ton=Decimal("10")),
                _pt(make_listing, "Myth Mask #2", "11", addr="EQold")]
    _setup(monkeypatch, make_listing)
    monkeypatch.setattr(sources.GetGemsSource, "fetch", gg_fetch)
    monkeypatch.setattr(portals, "listings", fetch)


def test_load_uses_portals_instead_of_mirror(monkeypatch, make_listing, fake_redis, key):
    async def fetch(name, addr, limit):
        assert name == "Myth Masks" and limit == 100              # человек ждёт — две страницы
        return portals.Lots([_pt(make_listing, "Myth Mask #3", "9")])
    _with_portals(monkeypatch, make_listing, fetch)
    out = asyncio.run(orch.NFTOrchestrator(fake_redis)._do_fetch("Myth Masks"))
    assert [(x.name, x.marketplace.value) for x in out] == [("Myth Mask #3", "Portals"), ("Myth Mask #1", "GetGems")]


def test_portals_down_keeps_the_mirror(monkeypatch, make_listing, fake_redis, key):
    async def fetch(name, addr, limit):
        raise portals.PortalsError(403, "PARTNER_FREE_PLAN_CONDITIONS")
    _with_portals(monkeypatch, make_listing, fetch)
    out = asyncio.run(orch.NFTOrchestrator(fake_redis)._do_fetch("Myth Masks"))
    assert [(x.name, x.nft_address) for x in out] == [("Myth Mask #1", "a1"), ("Myth Mask #2", "EQold")]


def test_no_key_keeps_the_mirror(monkeypatch, make_listing, fake_redis):
    async def fetch(name, addr, limit):
        raise AssertionError("без ключа к Portals не ходим")
    _with_portals(monkeypatch, make_listing, fetch)
    out = asyncio.run(orch.NFTOrchestrator(fake_redis)._do_fetch("Myth Masks"))
    assert [x.name for x in out] == ["Myth Mask #1", "Myth Mask #2"]


def test_verify_portals_lot_on_portals(monkeypatch, make_listing, key):
    """С ключом лот Portals перед уведомлением проверяется на самом Portals, по названию."""
    assert sources.checker_for(Marketplace.PORTALS).name == "Portals"
    assert sources.checker_for(Marketplace.MRKT) is sources.PRIMARY
    asked = []

    async def price_now(name):
        asked.append(name)
        return None                                       # уже продан
    monkeypatch.setattr(portals, "price_now", price_now)
    a = lot(make_listing, "pt:x", "8", market=Marketplace.PORTALS)
    ok, failed, later = asyncio.run(watcher._verify(W(), [a], LotIndex([a]), {}))
    assert asked == [a.name] and not ok and failed == [a] and not later


def test_verify_falls_back_to_getgems(monkeypatch, make_listing, key):
    """Portals не ответил: лот с адресом в блокчейне проверим через GetGems; без адреса — позже."""
    async def price_now(name):
        raise portals.PortalsError(503, "MARKET_FEED_UNAVAILABLE")

    async def gg_check(self, item):
        return "8"
    monkeypatch.setattr(portals, "price_now", price_now)
    monkeypatch.setattr(sources.GetGemsSource, "check", gg_check)
    a = lot(make_listing, "EQreal", "8", market=Marketplace.PORTALS)
    b = lot(make_listing, "pt:Myth-2", "8", market=Marketplace.PORTALS)
    ok, failed, later = asyncio.run(watcher._verify(W(), [a, b], LotIndex([a, b]), {}))
    assert ok == [a] and not failed and later == [b]


def test_one_request_per_gap_in_memory(monkeypatch):
    """Без Redis очередь в памяти: запросы к Portals не чаще PT_GAP_MS."""
    import time
    monkeypatch.setattr(portals.net, "_shared", None)
    monkeypatch.setattr(portals.tuning, "PT_GAP_MS", 100)
    monkeypatch.setattr(portals, "_next_local", 0.0)

    async def three():
        t0 = time.monotonic()
        for _ in range(3):
            await portals.pt_slot()
        return time.monotonic() - t0
    assert asyncio.run(three()) >= 0.19


def test_background_load_takes_more(monkeypatch, make_listing, fake_redis, key):
    """Фон (подогрев, обновление копий) дособирает до PT_MAX_LISTINGS."""
    import net
    seen = []

    async def fetch(name, addr, limit):
        seen.append(limit)
        return portals.Lots()
    _with_portals(monkeypatch, make_listing, fetch)

    async def bg():
        net.gg_background.set(True)
        return await orch.NFTOrchestrator(fake_redis)._do_fetch_now("Myth Masks")
    asyncio.run(bg())
    assert seen == [300]


class _SlotRedis:
    """Очередь к Portals в Redis: set NX PX, pttl, exists."""
    def __init__(self):
        self.keys, self.log = {}, []

    async def set(self, k, v, nx=False, px=None):
        if nx and k in self.keys:
            return None
        self.keys[k] = v
        return True

    async def pttl(self, k):
        self.keys.pop(k, None)              # «прошло время» — следующий раз свободно
        return 1

    async def exists(self, k):
        self.log.append(k)
        return int(k in self.keys)


def test_people_go_before_background(monkeypatch):
    """Пока человек ждёт очереди (pt:busy), фон к Portals не идёт."""
    import net
    r = _SlotRedis()
    monkeypatch.setattr(net, "_shared", r)
    monkeypatch.setattr(portals.tuning, "PT_GAP_MS", 1)
    asyncio.run(portals.pt_slot())                        # человек: отметил, что ждёт, и прошёл
    assert portals.BUSY_KEY in r.keys and portals.SLOT_KEY in r.keys

    async def bg():
        net.gg_background.set(True)
        task = asyncio.ensure_future(portals.pt_slot())
        await asyncio.sleep(0.02)
        assert not task.done()                            # pt:busy есть — фон ждёт
        r.keys.pop(portals.BUSY_KEY)
        r.keys.pop(portals.SLOT_KEY)
        await asyncio.wait_for(task, 1)
    asyncio.run(bg())


def test_denied_key_is_remembered(monkeypatch, fake_redis):
    """401/403 — в pt:denied (сторож напишет владельцу); снова 200 — запись стирается."""
    import net

    class Resp:
        def __init__(self, status, body):
            self.status, self.body, self.headers = status, body, {}

        async def json(self, content_type=None):
            return self.body

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    answers = [Resp(403, {"code": "PARTNER_FREE_PLAN_CONDITIONS", "message": "x"}), Resp(200, {"ok": 1})]

    class S:
        def get(self, *a, **k):
            return answers.pop(0)

    async def hsetnx(k, f, v):
        fake_redis.data.setdefault(k, {}).setdefault(f, v)
    fake_redis.hsetnx = hsetnx
    monkeypatch.setattr(net, "session", lambda: S())
    monkeypatch.setattr(net, "_shared", fake_redis)
    monkeypatch.setattr(portals, "_denied", False)

    async def slot():
        return None
    monkeypatch.setattr(portals, "pt_slot", slot)
    try:
        asyncio.run(portals._get("/x"))
        raise AssertionError("403 — ошибка")
    except portals.PortalsError as e:
        assert e.code == "PARTNER_FREE_PLAN_CONDITIONS"
    assert fake_redis.data[portals.DENIED_KEY]["code"] == "PARTNER_FREE_PLAN_CONDITIONS"
    assert asyncio.run(portals._get("/x")) == {"ok": 1}
    assert portals.DENIED_KEY not in fake_redis.data
