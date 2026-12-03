import asyncio

import live
from firstpage import _compare, dropped, SEEN_TTL
from models import Marketplace
from tests.test_live_and_cache import _LiveRedis


def test_compare_gone_only_when_edge_rose():
    """Пропал со страницы, а граница выросла — значит, снят с продажи."""
    seen = {"a1": ["C", 8.0, 0], "a2": ["C", 8.0, 0]}
    gone, _ = _compare(seen, {"C": ({"a2"}, 8.1)}, 10)
    assert gone == ["a1"]


def test_compare_pushed_out_is_not_gone():
    """Граница та же или ниже — лот могли вытеснить более дешёвые, ничего не решаем."""
    seen = {"a1": ["C", 8.0, 0]}
    assert _compare(seen, {"C": (set(), 8.0)}, 10)[0] == []
    assert _compare(seen, {"C": (set(), 7.5)}, 10)[0] == []


def test_compare_never_seen_is_not_gone():
    """Цене GetGems не верим (04.12: лоты MRKT стояли по старой цене) — только тому, что видели."""
    gone, seen = _compare({}, {"C": ({"a2"}, 8.1)}, 10)
    assert gone == [] and seen == {"a2": ["C", 8.1, 10]}


def test_compare_whole_collection_page():
    """Страница неполная (вся коллекция): кого нет — пропал; видели при полной — тоже."""
    assert _compare({"a1": ["C", 8.0, 0]}, {"C": (set(), None)}, 10)[0] == ["a1"]
    assert _compare({"a1": ["C", None, 0]}, {"C": (set(), None)}, 10)[0] == ["a1"]
    # была вся коллекция, стала полная страница — лот мог уехать на вторую
    assert _compare({"a1": ["C", None, 0]}, {"C": (set(), 9.0)}, 10)[0] == []


def test_compare_twin_and_missing_page():
    """Лот двойника сверяем с его страницей; страница не загрузилась — не решаем."""
    seen = {"a1": ["T", 5.0, 0], "a2": ["C", 8.0, 0]}
    gone, _ = _compare(seen, {"C": ({"a2"}, 9.0)}, 10)
    assert gone == []


def test_compare_forgets_old():
    seen = {"a1": ["C", 8.0, 0]}
    _, fresh = _compare(seen, {"C": ({"a1"}, 8.0)}, SEEN_TTL + 1)
    assert fresh["a1"][2] == SEEN_TTL + 1                 # снова видели — обновили
    _, fresh = _compare(seen, {"C": (set(), 7.0)}, SEEN_TTL + 1)
    assert "a1" not in fresh                               # давно не видели — забыли


def test_dropped_skips_other_markets_and_offscreen(make_listing):
    lots = [make_listing(uid="m:a1", nft_address="a1", marketplace=Marketplace.MRKT),
            make_listing(uid="g:a3", nft_address="a3"),
            make_listing(uid="f:a3", nft_address="a3", marketplace=Marketplace.FRAGMENT)]
    page = {"gone": ["a1", "a3", "a5"]}
    assert dropped(page, lots, {"a1", "a3"}) == {"a1"}
    assert dropped(None, lots, {"a1"}) == set()


def test_live_first_page_drop_goes_through_tme(monkeypatch, make_listing):
    """Пропал из первой страницы, но в полной выдаче висит: t.me решает — сгорел или продан."""
    asked = []

    async def fake_tme(session, name):
        asked.append(name)
        return name == "Myth Mask #2"          # #2 сгорел, #1 жив

    async def no_history(redis, col_addr):
        return {}

    async def page(redis, col_addr):
        return {"gone": ["a1", "a2"]}
    monkeypatch.setattr(live, "_tme_burned", fake_tme)
    monkeypatch.setattr(live, "_history", no_history)
    monkeypatch.setattr(live, "first_page", page)
    lots = [make_listing(uid=f"m:a{i}", nft_address=f"a{i}", name=f"Myth Mask #{i}",
                         marketplace=Marketplace.MRKT) for i in (1, 2, 3)]
    items = [{"address": f"a{i}", "name": f"Myth Mask #{i}", "price_ton": "5"} for i in (1, 2, 3)]
    r = _LiveRedis()
    res = asyncio.run(live.live_status(r, lots, items))
    assert res == {"a1": live.SOLD, "a2": live.BURNED}
    # проданный/сгоревший запомнен — /listings его больше не отдаст
    hidden = asyncio.run(live.hidden_set(r))
    assert "s:a1:5" in hidden and "b:a2" in hidden


def test_fetch_ceiling(monkeypatch):
    """Не больше MAX_FETCHES_PER_MIN сверок в минуту на все коллекции."""
    import firstpage
    monkeypatch.setattr(firstpage, "_recent_fetches", firstpage.deque())
    took = [firstpage._take_slot() for _ in range(firstpage.MAX_FETCHES_PER_MIN + 3)]
    assert took.count(True) == firstpage.MAX_FETCHES_PER_MIN and took[-1] is False
