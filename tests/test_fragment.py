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
                        lambda html: ([ITEM, {**ITEM, "slug": "gift/plushpepe-1"}, {**ITEM, "slug": "gift/mythmask-8", "price": None}], None))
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
        return {"error": "Bad request"}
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


def _pages(monkeypatch, total, fail_from=None):
    """Выдача из total лотов по 60: первая страница в html, дальше body + foot, как у Fragment."""
    asked = []

    def html(start):
        lots = "".join(f'<a href="/gift/mythmask-{n}" class="tm-grid-item">{n}</a>' for n in range(start, min(start + 60, total)))
        return lots, f'<a data-next-offset="{start + 60}">' if start + 60 < total else ""

    async def api(session, h, headers, data):
        start = data.get("offset_id", 0)
        asked.append(start)
        if fail_from is not None and start >= fail_from:
            raise TimeoutError
        lots, more = html(start)
        return {"part": True, "body": lots, "foot": more} if start else {"html": lots + more}

    def parse(text):
        import re
        nxt = re.search(r'data-next-offset="(\d+)"', text)
        return ([{**ITEM, "slug": f"gift/mythmask-{n}"} for n in re.findall(r"/gift/mythmask-(\d+)", text)],
                int(nxt.group(1)) if nxt else None)
    monkeypatch.setattr(fragment, "fragment_request", api)
    monkeypatch.setattr(fragment, "parse_gift_items", parse)
    return asked


@pytest.mark.parametrize("total, lots, asked", [
    (40, 40, [0]), (89, 89, [0, 60]), (1000, 300, [0, 60, 120, 180, 240])])
def test_pages_until_the_end_or_the_cap(web, monkeypatch, total, lots, asked):
    got = _pages(monkeypatch, total)
    assert len({x.nft_address for x in _get()}) == lots and got == asked


def test_failed_later_page_keeps_the_cheapest(web, monkeypatch):
    _pages(monkeypatch, 1000, fail_from=120)
    assert len(_get()) == 120


@pytest.mark.parametrize("fails, ok", [(1, True), (2, False)])
def test_server_error_is_retried_with_the_same_hash(web, monkeypatch, fails, ok):
    """23.12: «Server error» — сбой Fragment: повтор один, за новым hash (17 КБ) не ходим."""
    good, asked = fragment.fragment_request, []

    async def flaky(*a):
        asked.append(a[1])
        return {"error": "Server error"} if len(asked) <= fails else await good(*a)
    monkeypatch.setattr(fragment, "fragment_request", flaky)
    monkeypatch.setattr(fragment, "RETRY_AFTER", 0)
    if ok:
        assert len(_get()) == 1
    else:
        with pytest.raises(fragment.FragmentAPIError):
            _get()
    assert asked == ["h1", "h1"] and web["page"] == 1 and fragment._hash == "h1"
