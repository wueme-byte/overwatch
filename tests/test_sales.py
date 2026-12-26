"""История продаж (sales.py), её источники и средняя цена продаж (usual.py), 25.12.2026."""
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal as D

import pytest

import sales
import usual
import sales_gg
import sales_past
from fetchers import portals
from models import Sale

COL, NOW = "Loot Bags", 1_798_000_000


def sale(n, price, ago=3600, model="Aero", bg="Black", market="Portals", now=NOW):
    return Sale(COL, n, D(str(price)), market, now - ago, model, bg, "Cash")


def test_same_sale_is_kept_once_and_filters_work():
    a, b, c = sale(1, "199.95"), sale(2, 210, 60, bg="Mint"), sale(3, 5, 10, model="Other")
    assert sales.add([a, b, c]) == 3
    assert sales.add([a]) == 0                                    # лента и прошлое принесли одно и то же
    assert [s.number for s in sales.last(COL, "Aero")] == [2, 1]  # новые первыми
    assert sales.last(COL, "Aero", "Black") == [a]
    assert [s.number for s in sales.last(COL, backdrop="Black")] == [3, 1]
    assert sales.last("Other gifts", "Aero") == []


def test_cleanup_removes_only_old():
    now = time.time()
    sales.add([sale(1, 10, 91 * sales.DAY, now=now), sale(2, 10, 89 * sales.DAY, now=now)])
    assert sales.cleanup() == 1 and [s.number for s in sales.last(COL)] == [2]


def pt_event(**kw):
    return {"type": "purchase", "amount": "199.95", "created_at": "2026-12-25T08:02:22.38235Z",
            "nft": {"external_collection_number": 9536, "attributes": [
                {"type": "model", "value": "Aero"}, {"type": "backdrop", "value": "Caramel"},
                {"type": "symbol", "value": "Cash"}]}, **kw}


def test_portals_event_to_sale():
    s = portals.sale_of(pt_event(), COL)
    assert (s.number, s.price, s.market, s.model, s.backdrop, s.symbol) == (
        9536, D("199.95"), "Portals", "Aero", "Caramel", "Cash")
    assert portals.sale_of(pt_event(type="listing"), COL) is None
    assert portals.sale_of(pt_event(created_at=None), COL) is None      # без времени продажа бесполезна


def gg_event(**td):
    return {"address": "EQ1", "name": "Loot Bag #77", "timestamp": NOW * 1000,
            "typeData": {"type": "sold", "price": "14", "currency": "TON", **td}}


GG_ITEM = {"address": "EQ1", "attributes": [{"traitType": "Model", "value": "Aero"}, {"traitType": "Backdrop", "value": "Mint"}]}


@pytest.mark.parametrize("item_first", [True, False])
def test_getgems_sale_gets_its_model_in_any_order(item_first, monkeypatch):
    monkeypatch.setattr(sales_gg, "_traits", type(sales_gg._traits)())
    monkeypatch.setattr(sales_gg, "_waiting", type(sales_gg._waiting)())
    steps = [lambda: sales_gg.on_item(GG_ITEM), lambda: sales_gg.on_sold(gg_event(), COL)]
    for step in steps if item_first else reversed(steps):
        asyncio.run(step())
    s, = sales.last(COL, "Aero", "Mint")
    assert (s.number, s.price, s.market) == (77, D(14), "GetGems")


def test_getgems_usdt_skipped_and_auction_is_fragment():
    asyncio.run(sales_gg.on_sold(gg_event(currency="USDT"), COL))
    assert sales.last(COL) == []
    asyncio.run(sales_gg.on_sold(gg_event(saleDescription={"type": "telemintAuction"}), COL))
    assert sales.last(COL)[0].market == "Fragment"


@pytest.fixture
def past(monkeypatch):
    """Прошлое с маркетов: markets[начало ключа] — ответ маркета или ошибка; возвращает, кого спрашивали."""
    asked, now = [], time.time()
    markets = {"": [sale(1, 10, now=now)], "fragment:": [sale(2, 20, market="Fragment", bg=None, now=now)]}

    def source(prefix):
        async def ask(*what):
            asked.append((prefix, *what))
            if isinstance(markets[prefix], Exception):
                raise markets[prefix]
            return markets[prefix]
        return lambda: True, ask
    monkeypatch.setattr(sales_past, "SOURCES", {p: source(p) for p in markets})
    return asked, markets


def test_past_of_every_market_is_asked_once(past):
    async def twice():
        await sales_past.ensure(COL, "Aero")
        await sales_past.ensure(COL, "Aero")
    asyncio.run(twice())
    assert past[0] == [("", COL, "Aero", None), ("fragment:", COL, "Aero", None)]
    assert {s.market for s in sales.last(COL, "Aero")} == {"Portals", "Fragment"}


def test_past_failure_is_retried_and_does_not_hide_the_other_market(past):
    asked, markets = past
    markets["fragment:"] = TimeoutError()
    asyncio.run(sales_past.ensure(COL, "Aero"))
    assert [s.market for s in sales.last(COL, "Aero")] == ["Portals"]
    asyncio.run(sales_past.ensure(COL, "Aero"))
    assert [p for p, *_ in asked] == ["", "fragment:", "fragment:"]


def test_screen_knows_what_is_still_loading(past, monkeypatch):
    """25.12: Portals не успел за 5 секунд — экран писал «продаж нет», а их было 40."""
    markets = past[1]
    quick = sales_past.SOURCES["fragment:"]

    async def run():
        gate = asyncio.Event()

        async def slow(*what):
            await gate.wait()
            return markets[""]
        monkeypatch.setattr(sales_past, "SOURCES", {"": (lambda: True, slow), "fragment:": quick})
        first = await sales_past.ensure(COL, "Aero", wait=0.05)
        seen = [s.market for s in sales.last(COL, "Aero")]
        gate.set()
        return first, seen, await sales_past.ensure(COL, "Aero", wait=1, retry=False)
    first, seen, second = asyncio.run(run())
    assert first == (True, False) and seen == ["Fragment"]
    assert second == (False, False) and len(sales.last(COL, "Aero")) == 2


def test_waiting_screen_does_not_hammer_a_failed_market(past):
    asked, markets = past
    markets[""] = TimeoutError()
    assert asyncio.run(sales_past.ensure(COL, "Aero")) == (False, True)
    for _ in range(3):
        assert asyncio.run(sales_past.ensure(COL, "Aero", retry=False)) == (False, True)
    assert [p for p, *_ in asked].count("") == 1                  # переспросы экрана маркет не трогают
    asyncio.run(sales_past.ensure(COL, "Aero"))                   # кнопка «Ещё раз» — трогает
    assert [p for p, *_ in asked].count("") == 2


def test_no_room_in_queue_is_not_no_sales(past, monkeypatch):
    monkeypatch.setattr(sales_past, "MAX_JOBS", 0)
    assert asyncio.run(sales_past.ensure(COL, "Aero")) == (True, False)


def test_past_older_than_we_keep_is_not_saved(past):
    past[1]["fragment:"] = [sale(3, 12, 400 * sales.DAY, market="Fragment", now=time.time())]
    asyncio.run(sales_past.ensure(COL, "Aero"))
    assert [s.number for s in sales.last(COL, "Aero")] == [1]


def test_many_writers_lose_nothing():
    """Лента, прошлое Portals и прошлое Fragment пишут одновременно, и имена у всех новые."""
    sales.last(COL)                                  # файл базы уже есть, как на сервере
    with ThreadPoolExecutor(8) as pool:
        added = list(pool.map(lambda n: sales.add([sale(n, 10, model=f"Model {n % 3}")]), range(1, 41)))
    assert sum(added) == 40 == len(sales.last(COL))


def test_fragment_is_asked_one_at_a_time(monkeypatch):
    running, most, asked = 0, 0, []

    class Client:
        def __init__(self, cookies):
            pass

        async def sold(self, collection, model, backdrop):
            nonlocal running, most
            running += 1
            most = max(most, running)
            await asyncio.sleep(0.01)
            running -= 1
            asked.append(model)
            return []
    monkeypatch.setattr(sales_past, "FragmentClient", Client)
    monkeypatch.setattr(sales_past, "_fragment_lock", asyncio.Lock())
    monkeypatch.setattr(sales_past, "SOURCES", {"fragment:": (lambda: True, sales_past._fragment)})

    sales.last(COL)                                  # файл базы уже есть, как на сервере

    async def many():
        await asyncio.gather(*(sales_past.ensure(COL, m) for m in "ABCD"))
    asyncio.run(many())
    assert most == 1 and sorted(asked) == list("ABCD")          # по одному, но никого не забыли


def test_missing_traits_are_filled_by_the_same_sale():
    """Fragment по модели не говорит фон; ту же продажу принёс GetGems или поиск по фону — дописываем."""
    full = sale(1, 10, market="Fragment")
    part = Sale(COL, 1, D(10), "Fragment", full.ts, "Aero")
    assert sales.add([part]) == 1 and sales.add([full]) == 1 and sales.add([part, full]) == 0
    assert sales.last(COL) == [full]


# ── средняя цена продаж ──

def test_average_is_the_middle_of_different_gifts():
    sold = [sale(i, p) for i, p in enumerate([100, 110, 120, 130, 900], 1)]
    assert usual.usual(sold, [], NOW).price == 120                # завышенная 900 цену не поднимает
    ring = [sale(7, 900, 60 * i) for i in range(1, 10)]           # один подарок гоняют туда-сюда
    u = usual.usual(ring, [], NOW)
    assert u.price is None and u.week == 1                        # продажа по сути одна — цену не называем
    assert usual.usual([sale(i, 5, 40 * sales.DAY) for i in range(1, 6)], [], NOW) == usual.Usual(None)


def test_old_sales_follow_the_market():
    """Рынок коллекции вырос с 10 до 15 — продажи десятидневной давности весят в полтора раза больше."""
    points = [(int(NOW - 11 * sales.DAY + i), D(10)) for i in range(20)] + [(int(NOW - 3600 + i), D(15)) for i in range(20)]
    sold = [sale(i, 100, 10 * sales.DAY) for i in range(1, 4)]
    assert usual.usual(sold, points, NOW).price == 150
    crash = [(ts, p if p == 10 else D(1)) for ts, p in points]
    assert usual.usual(sold, crash, NOW).price == 50              # поправка — не больше чем вдвое


def test_only_clearly_bad_is_bad():
    u = usual.Usual(D(100), 3)
    assert not usual.bad(D(80), u) and not usual.bad(D(119), u) and usual.bad(D(125), u)
    assert not usual.bad(D(500), usual.Usual(None)) and not usual.bad(D(500), None)      # не знаем — не плохой


def test_black_is_compared_with_black():
    black, plain = replace(sale(1, 400), backdrop="Black"), replace(sale(2, 100), backdrop="Persimmon")
    assert usual.alike([black, plain], "Black") == [black] and usual.alike([black, plain], "Mint Green") == [plain]
    assert usual.alike([black, plain], None) == [plain]


def test_assess_reads_history(make_listing):
    now = time.time()
    sales.add([sale(i, 100, now=now) for i in range(1, 6)])
    lots = [make_listing(nft_address=a, model=m, price_ton=D(p), attributes={"Backdrop": sale(1, 1).backdrop}) for a, m, p in
            (("a", "Aero", 80), ("c", "Rare one", 5))]
    out = asyncio.run(usual.assess(COL, lots))
    assert out["a"].price == 100 and out["a"].week == 5 and out["c"].price is None


def test_message_shows_average_and_recent_sales(make_listing):
    from alert_compose import _buttons, _caption, _card_spec
    lot = make_listing(model="Pink Crush", name="Myth Mask #1")
    w = {"id": 1, "collection": "Myth Masks", "tool": "model", "lang": "ru", "mode": "tool", "price": None,
         "models": [], "backdrops": [], "markets": [], "params": {}}
    sold = [(D("14.2"), time.time() - 3 * 3600), (D("13.9"), time.time() - 86400)]
    worth = {lot.nft_address: usual.Usual(D("14.06"), 3)}
    text = _caption(w, [lot], sold=sold, worth=worth)
    assert "📊 Средняя цена продаж 14.1 GRAM · за неделю: 3" in text and "перепродать" not in text
    assert "🧾 продажи Pink Crush: 14.2 · 13.9 GRAM · последняя 3 ч назад" in text
    assert _card_spec(w, [lot], None, worth).card.more == "средняя цена продаж 14.1 GRAM · за неделю: 3"
    few = {lot.nft_address: usual.Usual(None, 1)}                  # продаж мало — молчим об этом (владелец, 26.12)
    assert "📊" not in _caption(w, [lot], worth=few) and _card_spec(w, [lot], None, few).card.more == ""
    assert "📊" not in _caption(w, [lot]) and _card_spec(w, [lot], None).card.more == ""
    assert _card_spec({**w, "lang": "fa"}, [lot], None, worth).card.more == ""             # этих букв нет в шрифте карточки
    assert "startapp=h" in _buttons(w, lot)["inline_keyboard"][-1][0]["url"]


def test_sales_route(monkeypatch):
    import catalog
    from fastapi import HTTPException
    from routes import sales as route

    async def canon(name):
        return COL

    async def known(*a):
        return False
    monkeypatch.setattr(catalog, "canon_collection", canon)
    monkeypatch.setattr(route, "_known", known)
    sales.add([sale(1, 10, now=time.time())])
    items = asyncio.run(route.sales_history("loot bags", "Aero", None, 30))["items"]
    assert items[0]["n"] == 1 and items[0]["p"] == 10 and items[0]["bg"] == "Black"
    with pytest.raises(HTTPException):
        asyncio.run(route.sales_history("loot bags", None, None, 30))
