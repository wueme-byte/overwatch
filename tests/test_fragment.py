"""Fragment через платный прокси: один запрос на загрузку, hash помним, коллекцию — не чаще min_every (23.12.2026)."""
import asyncio

import pytest

import orchestrator as orch
import sources
from fetchers import fragment
from tests.test_sources import _setup

ITEM = {"slug": "gift/mythmask-7", "name": "Myth Mask #7", "status": "For sale", "price": "15.00"}


@pytest.fixture
def web(monkeypatch):
    """Подмена Fragment: какие hash принимает, что у него спросили."""
    calls = {"page": 0, "api": [], "good": "h1"}

    async def page(*a):
        calls["page"] += 1
        return calls["good"]

    async def api(session, h, headers, data):
        calls["api"].append((h, data["collection"]))
        return {"ok": True, "html": "x"} if h == calls["good"] else {"error": "Bad request"}
    monkeypatch.setattr(fragment, "_hash", None)
    monkeypatch.setattr(fragment, "get_fragment_hash", page)
    monkeypatch.setattr(fragment, "fragment_request", api)
    monkeypatch.setattr(fragment, "parse_gift_items",
                        lambda html: ([ITEM, {**ITEM, "slug": "gift/plushpepe-1"}, {**ITEM, "price": None}], 60))
    return calls


def _get():
    return asyncio.run(fragment.FragmentClient({}).get_listings("EQcol", "Myth Masks"))


def test_one_request_per_load_and_hash_is_reused(web):
    for _ in range(3):
        assert [(x.nft_address, x.price_nano) for x in _get()] == [("mythmask-7", 15_000_000_000)]
    assert web["page"] == 1 and web["api"] == [("h1", "mythmask")] * 3


def test_expired_hash_is_renewed_once(web):
    _get()
    web["good"] = "h2"
    assert len(_get()) == 1
    assert web["page"] == 2 and [h for h, _ in web["api"]] == ["h1", "h1", "h2"]


def test_error_with_fresh_hash_is_an_error(web, monkeypatch):
    async def down(*a):
        return {"error": "Access denied"}
    monkeypatch.setattr(fragment, "fragment_request", down)
    with pytest.raises(fragment.FragmentAPIError):
        _get()
    assert web["page"] == 1 and fragment._hash is None


def test_reload_loop_does_not_ask_fragment_again(web, monkeypatch, make_listing, fake_redis):
    """22.12: загрузки шли по кругу — Fragment спрашиваем один раз, лоты при этом на месте."""
    _setup(monkeypatch, make_listing)
    monkeypatch.setattr(sources, "get_fragment_cookies", lambda: {"stel_ssid": "x"})
    o = orch.NFTOrchestrator(fake_redis)
    for _ in range(3):
        assert {x.name for x in asyncio.run(o._do_fetch("Myth Masks"))} == {"Myth Mask #1", "Myth Mask #7"}
    assert len(web["api"]) == 1
    fake_redis.data.pop("nft:frag:at:Myth Masks")      # min_every прошло
    asyncio.run(o._do_fetch("Myth Masks"))
    assert len(web["api"]) == 2
