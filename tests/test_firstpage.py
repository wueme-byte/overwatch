import asyncio
from decimal import Decimal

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


def test_ton_price():
    from firstpage import _ton_price
    assert _ton_price({"sale": {"fullPrice": "7650000000", "currency": "TON"}}) == "7.65"
    assert _ton_price({"sale": {"fullPrice": "5000000", "currency": "USDT"}}) is None
    assert _ton_price({}) is None


def _fake_pages(monkeypatch, pages, sale):
    """Подменяет сеть firstpage: pages — {коллекция: (адреса, граница, цены)}, sale — {адрес: цена|None}."""
    import firstpage
    asked = []

    async def one_page(session, col):
        return pages[col]

    async def sale_price(session, addr):
        asked.append(addr)
        return sale[addr]

    async def no_twins(self, col):
        return []
    monkeypatch.setattr(firstpage, "_one_page", one_page)
    monkeypatch.setattr(firstpage, "_sale_price", sale_price)
    monkeypatch.setattr(firstpage.GetGemsClient, "twin_addresses", no_twins)
    monkeypatch.setattr(firstpage, "_recent_fetches", firstpage.deque())
    return asked


def test_fetch_raised_price_is_not_gone(monkeypatch):
    """Пропал со страницы, но ещё продаётся (подорожал) — это новая цена, а не продажа."""
    import firstpage
    r = _LiveRedis()
    r.kv["nft:fpseen:C"] = '{"a1": ["C", 8.0, 0], "a2": ["C", 8.0, 0]}'
    asked = _fake_pages(monkeypatch, {"C": (["a3"], 9.0, {"a3": "8.5"})}, {"a1": "12.5", "a2": None})
    monkeypatch.setattr(firstpage, "_now", lambda: 100.0)
    page = asyncio.run(firstpage._fetch(r, "C"))
    assert sorted(asked) == ["a1", "a2"]
    assert page["gone"] == ["a2"]
    assert page["prices"] == {"a1": "12.5", "a3": "8.5"}
    # решённое помним: в следующий раз не спрашиваем снова, а ответ тот же
    asked.clear()
    page = asyncio.run(firstpage._fetch(r, "C"))
    assert asked == [] and page["gone"] == ["a2"] and page["prices"]["a1"] == "12.5"


def test_fetch_recheck_respects_ceiling(monkeypatch):
    """Нет места в потолке запросов — пропавших не проверяем и ничего не решаем."""
    import firstpage
    r = _LiveRedis()
    r.kv["nft:fpseen:C"] = '{"a1": ["C", 8.0, 0]}'
    asked = _fake_pages(monkeypatch, {"C": ([], 9.0, {})}, {"a1": None})
    monkeypatch.setattr(firstpage, "_take_slot", lambda: False)
    monkeypatch.setattr(firstpage, "_now", lambda: 100.0)
    page = asyncio.run(firstpage._fetch(r, "C"))
    assert asked == [] and page["gone"] == []
    assert "a1" in r.kv["nft:fpseen:C"]                   # остался под наблюдением


def test_live_prices(monkeypatch, make_listing):
    """Новая цена: со страницы важнее полной выдачи; запомненная — пока выдача не свежее."""
    import time as _t
    lots = [make_listing(uid=f"m:a{i}", nft_address=f"a{i}", price_ton=Decimal("5"),
                         fetched_at=_t.time() - 100) for i in (1, 2, 3, 4)]
    lots.append(make_listing(uid="m:a5", nft_address="a5", price_ton=Decimal("6"), fetched_at=_t.time()))

    async def page(redis, col_addr):
        return {"gone": [], "prices": {"a1": "4.50", "a2": "5.0"}}
    monkeypatch.setattr(live, "first_page", page)
    r = _LiveRedis()
    r.kv["nft:reprice:a3"] = f"7|{_t.time() - 10}"         # запомнили 10 с назад, выдача старше
    r.kv["nft:reprice:a5"] = f"7|{_t.time() - 10}"         # а тут выдача свежее памяти
    items = [{"address": f"a{i}", "name": f"G #{i}", "price_ton": "5"} for i in (1, 2, 3, 4, 5, 6)]
    res = asyncio.run(live.live_prices(r, lots, items, skip={"a4"}))
    # a1 подешевел (страница), a2 тот же (5.0 == 5), a3 из памяти, a4 пропущен,
    # a5 — выдача свежее памяти, a6 — нет данных
    assert res == {"a1": "4.50", "a3": "7", "a5": "6"}
    assert r.kv["nft:reprice:a1"].startswith("4.50|")


def test_dropped_same_answer_with_index(make_listing):
    """perf-аудит 10.12: со словарём live.lot_index — тот же ответ, что и со списком."""
    import live
    lots = [make_listing(uid="m:a1", nft_address="a1", marketplace=Marketplace.MRKT),
            make_listing(uid="g:a2", nft_address="a2"),
            make_listing(uid="f:a3", nft_address="a3", marketplace=Marketplace.FRAGMENT)]
    page = {"gone": ["a1", "a2", "a3", "a9"]}
    screen = {"a1", "a2", "a3", "a9"}
    assert dropped(page, live.lot_index(lots), screen) == dropped(page, lots, screen) == {"a1", "a2", "a9"}
