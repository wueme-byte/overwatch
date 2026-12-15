"""Источники лотов (sources.py, 13.12.2026): у каждого маркета своё место."""
import asyncio
from decimal import Decimal

import orchestrator as orch
import sources
import watcher
from models import Marketplace
from watch_match import LotIndex
from tests.test_watches import W, lot


def test_registry_keeps_todays_behaviour():
    assert [s.name for s in sources.SOURCES] == ["GetGems", "Fragment", "Telegram", "Portals"]
    assert sources.PRIMARY.name == "GetGems"
    # склейка одного подарка: Fragment главнее Telegram, остальные после — как было до слоя
    assert sources.priority_of(Marketplace.FRAGMENT) == 0
    assert sources.priority_of(Marketplace.TELEGRAM) == 1
    assert sources.priority_of(Marketplace.MRKT) == sources.priority_of(Marketplace.GETGEMS) == 9
    # перед уведомлением проверяются лоты GetGems, MRKT, Portals (без ключа Portals — все через /nft GetGems)
    assert sources.checked_markets() == {"GetGems", "MRKT", "Portals"} == watcher.VERIFIED
    assert sources.checker_for(Marketplace.MRKT) is sources.PRIMARY
    assert sources.checker_for(Marketplace.TELEGRAM) is None
    assert sources.checker_for(Marketplace.PORTALS) is sources.PRIMARY      # ключа нет — как раньше


def _setup(monkeypatch, make_listing, extra=None):
    async def search(self, q):
        return ("EQcol", "Myth Masks")

    async def gg_fetch(self, ctx):
        return [make_listing(uid="g:a1", nft_address="a1", name="Myth Mask #1", price_ton=Decimal("10"))]

    async def price(session):
        return Decimal("3")
    monkeypatch.setattr(orch.GetGemsClient, "search_collection", search)
    monkeypatch.setattr(sources.GetGemsSource, "fetch", gg_fetch)
    monkeypatch.setattr(orch, "_fetch_ton_price", price)
    monkeypatch.setattr(sources, "get_fragment_cookies", lambda: None)
    monkeypatch.setattr(sources.telegram_market, "enabled", False, raising=False)
    if extra:
        monkeypatch.setattr(sources, "SOURCES", [*sources.SOURCES, extra])


def test_new_market_plugs_in_with_one_line(monkeypatch, make_listing, fake_redis):
    """Официальный API маркета = новый источник в SOURCES; сборка, склейка и копия — те же."""
    class MrktApi(sources.ListingSource):
        name = "MRKT API"
        markets = (Marketplace.MRKT,)

        async def fetch(self, ctx):
            assert ctx.col_name == "Myth Masks" and ctx.col_addr == "EQcol"
            return [make_listing(uid="mrkt:b1", nft_address="b1", name="Myth Mask #2", price_ton=Decimal("9"),
                                 marketplace=Marketplace.MRKT)]
    _setup(monkeypatch, make_listing, MrktApi())
    out = asyncio.run(orch.NFTOrchestrator(fake_redis)._do_fetch("Myth Masks"))
    assert [(x.name, x.marketplace) for x in out] == [("Myth Mask #2", Marketplace.MRKT), ("Myth Mask #1", Marketplace.GETGEMS)]


def test_broken_source_does_not_break_the_load(monkeypatch, make_listing, fake_redis):
    class Broken(sources.ListingSource):
        name = "Broken"

        async def fetch(self, ctx):
            raise RuntimeError("market down")
    _setup(monkeypatch, make_listing, Broken())
    out = asyncio.run(orch.NFTOrchestrator(fake_redis)._do_fetch("Myth Masks"))
    assert [x.name for x in out] == ["Myth Mask #1"]          # остальные маркеты на месте


def test_source_timeout(monkeypatch):
    class Slow(sources.ListingSource):
        name = "Slow"
        timeout = 0.01

        async def fetch(self, ctx):
            await asyncio.sleep(1)
    try:
        asyncio.run(Slow().run(None))
        raise AssertionError("должен был выйти по времени")
    except TimeoutError:
        pass


def test_verify_goes_through_the_source(monkeypatch, make_listing):
    """Проверка лота перед уведомлением — у источника его маркета (watcher._verify)."""
    asked = []

    async def check(self, item):
        asked.append(item.nft_address)
        return "8"
    monkeypatch.setattr(sources.GetGemsSource, "check", check)
    a = lot(make_listing, "m1", "8", market=Marketplace.MRKT)
    ok, failed, later = asyncio.run(watcher._verify(W(), [a], LotIndex([a]), {}))
    assert asked == ["m1"] and [x.nft_address for x in ok] == ["m1"] and not failed and not later


def test_tuning_knobs_come_from_env(monkeypatch):
    """п.10: «ручку» можно поменять строкой в .env (OW_<имя>), мусор — значение по умолчанию."""
    from decimal import Decimal
    from config import tuning
    monkeypatch.setenv("OW_GG_BG_CAP", "260")
    monkeypatch.setenv("OW_FEE_TELEGRAM", "0,95")
    monkeypatch.setenv("OW_TICK", "abc")
    assert tuning._num("GG_BG_CAP", 250) == 260
    assert tuning._num("FEE_TELEGRAM", Decimal("0.90")) == Decimal("0.95")
    assert tuning._num("TICK", 5) == 5
    assert tuning._num("NOT_SET", 7) == 7
    import net
    import watch_match
    assert net.GG_BG_CAP == tuning.GG_BG_CAP and watch_match.SELL_NET["Telegram"] == tuning.FEE_TELEGRAM
