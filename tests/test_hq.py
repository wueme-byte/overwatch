"""Штаб (hq.py): разбор ответа Bot API, оценка по флору, изменение за неделю."""
import asyncio

import pytest
import json

import history
import hq
from filters import backdrop_floors, model_floors


def unique(base, number, model="Chocolate", center=0x363738, backdrop="Black"):
    slug = base.replace(" ", "").replace("’", "") + f"-{number}"
    return {"type": "unique", "gift": {
        "base_name": base, "name": slug, "number": number,
        "model": {"name": model, "rarity_per_mille": 15},
        "backdrop": {"name": backdrop, "colors": {"center_color": center, "edge_color": 0x0E0F0F}}}}


REGULAR = {"type": "regular", "gift": {"id": "1", "star_count": 50}}


def test_gifts_priced_by_collection_floor_and_sorted():
    floors = {"Homemade Cakes": 3.1, "Plush Pepes": 1200.0, "Durov’s Caps": 600.0}
    data = hq.build([unique("Homemade Cake", 24532), unique("Plush Pepe", 1821),
                     unique("Durov’s Cap", 777), REGULAR, REGULAR], floors)
    assert [s["slug"] for s in data["gifts"]] == ["PlushPepe-1821", "DurovsCap-777", "HomemadeCake-24532"]
    assert data["gifts"][0]["collection"] == "Plush Pepes"
    assert data["total_ton"] == 1803.1
    assert data["regular"] == 2


def test_gift_fields():
    s = hq.build([unique("Homemade Cake", 24532)], {"Homemade Cakes": 3.1})["gifts"][0]
    assert s["image"] == "https://nft.fragment.com/gift/homemadecake-24532.medium.jpg"
    assert (s["center"], s["edge"]) == ("#363738", "#0e0f0f")
    assert (s["model"], s["number"]) == ("Chocolate", 24532)
    assert s["model_rarity"] == 15


def test_unknown_collection_has_no_price():
    data = hq.build([unique("Brand New Gift", 5)], {"Plush Pepes": 1200.0})
    assert data["gifts"][0]["floor_ton"] is None
    assert data["total_ton"] == 0


def test_black_backdrop_priced_by_its_own_floor(make_listing):
    from decimal import Decimal
    data = hq.build([unique("Plush Pepe", 1), unique("Homemade Cake", 2)],
                    {"Plush Pepes": 100.0, "Homemade Cakes": 4.0})
    lots = [make_listing(price_ton=Decimal("100"), attributes={"Backdrop": "Onyx"}),
            make_listing(price_ton=Decimal("190"), attributes={"Backdrop": "Black"}),
            make_listing(price_ton=Decimal("160"), attributes={"Backdrop": "Black"})]
    # у Pepe есть лоты на Black — 160; у Cake на Black ничего нет — остаётся флор коллекции
    hq.price_gifts(data, {"Plush Pepes": backdrop_floors(lots), "Homemade Cakes": {}}, {})
    pepe, cake = data["gifts"]
    assert (pepe["floor_ton"], pepe["price_by"]) == (160.0, "black")
    assert (cake["floor_ton"], cake["price_by"]) == (4.0, "collection")
    assert data["total_ton"] == 164.0


def test_backdrop_floors_ton_only(make_listing):
    from decimal import Decimal
    lots = [make_listing(price_ton=Decimal("5"), currency="USDT", attributes={"Backdrop": "Black"}),
            make_listing(price_ton=Decimal("40"), attributes={"Backdrop": "Black"}),
            make_listing(price_ton=Decimal("3"), attributes={})]
    assert backdrop_floors(lots) == {"Black": 40.0}


class FakeOrchestrator:
    def __init__(self, floors, ton_price=None):
        self.floors, self.prefetched, self.ton_price = floors, [], ton_price
        self.ton_known = ton_price is not None

    async def ton_rate(self):
        return self.ton_price

    async def backdrop_floors(self, names):
        return {n: self.floors[n] for n in names if n in self.floors}

    async def model_floors(self, names):
        return {"Plush Pepes": {"Chocolate": 120.0}}

    def prefetch(self, name):
        self.prefetched.append(name)


def test_hq_reads_ready_floors_and_prefetches_new(fake_redis, monkeypatch):
    async def gifts(user_id):
        return [unique("Plush Pepe", 1), unique("Homemade Cake", 2)]
    async def floor(redis):
        return {"Plush Pepes": 100.0, "Homemade Cakes": 4.0}
    async def zadd(k, mapping):
        fake_redis.data.setdefault(k, {}).update(mapping)
    monkeypatch.setattr(hq, "fetch_gifts", gifts)
    monkeypatch.setattr(hq, "get_floor", floor)
    monkeypatch.setattr(hq.history, "first_floor_since", lambda *a: {})
    monkeypatch.setattr(hq.history, "floor_series", lambda *a: {})
    fake_redis.zadd = zadd
    orch = FakeOrchestrator({"Plush Pepes": {"Black": 160.0}})
    data = asyncio.run(hq.get_hq(fake_redis, 7, orch))
    assert data["total_ton"] == 164.0                       # Pepe — по Black (160 > модель 120), Cake — по флору
    pepe = next(g for g in data["gifts"] if g["collection"] == "Plush Pepes")
    assert pepe["model_floor"] == 120.0                     # та же модель на любом фоне
    assert orch.prefetched == ["Homemade Cakes"]            # новую коллекцию поставили на загрузку
    assert set(fake_redis.data[hq.SEEN_KEY]) == {"Plush Pepes\t7", "Homemade Cakes\t7"}   # кто и что открывал
    assert data["ton_usd"] is None                         # курса ещё нет — долларов не показываем


def test_ton_usd_when_rate_known(fake_redis, monkeypatch):
    from decimal import Decimal
    async def gifts(user_id):
        return []
    async def floor(redis):
        return {}
    monkeypatch.setattr(hq, "fetch_gifts", gifts)
    monkeypatch.setattr(hq, "get_floor", floor)
    assert asyncio.run(hq.get_hq(fake_redis, 8, FakeOrchestrator({}, Decimal("5.2"))))["ton_usd"] == 5.2


def test_change_over_available_history():
    now = 1_000_000_000
    gifts = hq.build([unique("Plush Pepe", 1), unique("Homemade Cake", 2), unique("Brand New Gift", 3)],
                     {"Plush Pepes": 110.0, "Homemade Cakes": 4.0})["gifts"]
    # история Pepe — 3 дня, Cake — 2; новой коллекции в истории нет — она не считается
    then = {"Plush Pepes": (now - 3 * 86400, 100.0), "Homemade Cakes": (now - 2 * 86400, 4.0)}
    assert hq.change(gifts, then, now) == {"pct": 9.6, "days": 3}


def test_change_needs_a_day_of_history():
    now = 1_000_000_000
    gifts = hq.build([unique("Plush Pepe", 1)], {"Plush Pepes": 110.0})["gifts"]
    assert hq.change(gifts, {"Plush Pepes": (now - 3600, 100.0)}, now) is None
    assert hq.change(gifts, {}, now) is None


def test_first_floor_since_takes_earliest_hour_min_market(tmp_path):
    from decimal import Decimal
    db = str(tmp_path / "h.db")
    history.save({"Plush Pepes": {"GetGems": Decimal("12"), "MRKT": Decimal("10")}}, now=7200, path=db)
    history.save({"Plush Pepes": {"GetGems": Decimal("15")}}, now=3 * 3600, path=db)
    history.save({"Plush Pepes": {"GetGems": Decimal("9")}}, now=0, path=db)   # раньше since — не берём
    assert history.first_floor_since(["Plush Pepes", "Nope"], 3600, path=db) == {"Plush Pepes": (7200, 10.0)}


def test_floor_series_min_market_thinned_by_step(tmp_path):
    from decimal import Decimal
    db = str(tmp_path / "h.db")
    history.save({"Plush Pepes": {"GetGems": Decimal("12"), "MRKT": Decimal("10")}}, now=0, path=db)
    history.save({"Plush Pepes": {"GetGems": Decimal("11")}}, now=3600, path=db)       # то же окно 2 ч
    history.save({"Plush Pepes": {"GetGems": Decimal("13")}}, now=2 * 3600, path=db)   # следующее окно
    assert history.floor_series(["Plush Pepes"], 0, step=2 * 3600, path=db) == \
        {"Plush Pepes": [[3600, 11.0], [7200, 13.0]]}


def test_cached_answer_skips_telegram(fake_redis, monkeypatch):
    fake_redis.data["hq:7"] = json.dumps({"gifts": [], "regular": 3, "total_ton": 0, "change": None, "series": {}})

    async def boom(user_id):
        raise AssertionError("Telegram не должен вызываться")
    monkeypatch.setattr(hq, "fetch_gifts", boom)
    assert asyncio.run(hq.get_hq(fake_redis, 7))["regular"] == 3


def test_only_beta_users_allowed(monkeypatch):
    monkeypatch.setattr(hq.settings, "HQ_USERS", frozenset({42}))
    monkeypatch.setattr(hq.settings, "HQ_OPEN", False)
    assert hq.allowed(42) and not hq.allowed(43)


def test_open_to_everyone(monkeypatch):
    monkeypatch.setattr(hq.settings, "HQ_USERS", frozenset({42}))
    monkeypatch.setattr(hq.settings, "HQ_OPEN", True)
    assert hq.allowed(42) and hq.allowed(43)


def test_ton_price_kept_on_failure_and_cached(monkeypatch):
    """CoinGecko отказал — остаётся прошлый курс (не 3$); свежий курс повторно не спрашиваем."""
    from decimal import Decimal
    import orchestrator as orch
    answers, calls = [Decimal("0.79"), None], []

    async def fake(session):
        calls.append(1)
        return answers[len(calls) - 1]
    monkeypatch.setattr(orch, "_fetch_ton_price", fake)
    o = orch.NFTOrchestrator.__new__(orch.NFTOrchestrator)
    o.ton_price, o._ton_at = orch.TON_PRICE_FALLBACK, None
    assert not o.ton_known
    assert asyncio.run(o._current_ton_price(None)) == Decimal("0.79") and o.ton_known
    assert asyncio.run(o._current_ton_price(None)) == Decimal("0.79") and len(calls) == 1   # из памяти
    o._ton_at -= orch.TON_PRICE_TTL + 1                                                    # устарел
    assert asyncio.run(o._current_ton_price(None)) == Decimal("0.79") and len(calls) == 2   # отказ — прошлый


def test_model_floors_any_backdrop(make_listing):
    from decimal import Decimal
    lots = [make_listing(price_ton=Decimal("99"), model="Spider Sense", attributes={"Backdrop": "Black"}),
            make_listing(price_ton=Decimal("9"), model="Spider Sense", attributes={"Backdrop": "Onyx"}),
            make_listing(price_ton=Decimal("2"), model="Spider Sense", currency="USDT", attributes={})]
    assert model_floors(lots) == {"Spider Sense": 9.0}


def test_other_backdrops_use_regular_floor(make_listing):
    """Только Black особенный: флор фона Onyx не в счёт; модели в продаже нет — обычный флор коллекции."""
    from decimal import Decimal
    data = hq.build([unique("Plush Pepe", 1, backdrop="Onyx Black")], {"Plush Pepes": 100.0})
    lots = [make_listing(price_ton=Decimal("300"), attributes={"Backdrop": "Onyx Black"})]
    hq.price_gifts(data, {"Plush Pepes": backdrop_floors(lots)}, {})
    g = data["gifts"][0]
    assert (g["floor_ton"], g["price_by"]) == (100.0, "floor")


def test_trends_compact_and_skip_short(tmp_path, monkeypatch):
    from decimal import Decimal
    db = str(tmp_path / "h.db")
    now = 1_000_000 * 3600
    monkeypatch.setattr(history.time, "time", lambda: now)
    history.save({"Plush Pepes": {"GetGems": Decimal("10")}, "Bow Ties": {"GetGems": Decimal("8")}}, now=now - 12 * 3600, path=db)
    history.save({"Plush Pepes": {"GetGems": Decimal("11"), "MRKT": Decimal("10.5")}}, now=now - 3600, path=db)
    assert history.trends(["Plush Pepes", "Bow Ties"], path=db) == {"Plush Pepes": [10.0, 10.5]}   # у Bow Ties одна точка



def test_not_started_user_gets_409(monkeypatch):
    """15.12: человек не нажимал Start в боте — Telegram: «user not found». Не 500 («Connection lost»),
    а 409 start_bot: приложение покажет кнопку «открыть бота и нажать Start»."""
    import asyncio
    from fastapi import HTTPException
    import hq
    from routes import portfolio as route

    async def gifts(redis, user_id, orchestrator=None):
        raise hq.NotStarted(user_id)
    monkeypatch.setattr(hq, "get_hq", gifts)
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    try:
        asyncio.run(route.get_hq(route.HqRequest(init_data=None)))
        raise AssertionError("должен быть 409")
    except HTTPException as e:
        assert e.status_code == 409 and e.detail == "start_bot"



def test_gifts_valued_by_their_model(make_listing):
    """15.12: оценка по модели — редкая модель дороже флора коллекции; Black — не ниже чёрного флора."""
    data = hq.build([unique("Plush Pepe", 1), unique("Plush Pepe", 2), unique("Homemade Cake", 3, backdrop="Onyx")],
                    {"Plush Pepes": 100.0, "Homemade Cakes": 4.0})
    a, b, cake = data["gifts"]
    a["model"], a["backdrop"] = "Rare One", "Onyx"
    b["model"], b["backdrop"] = "Rare One", "Black"
    cake["model"] = "Nobody Sells"
    hq.price_gifts(data, {"Plush Pepes": {"Black": 160.0}},
                   {"Plush Pepes": {"Rare One": 300.0}, "Homemade Cakes": {"Other": 9.0}})
    by = {(g["number"]): (g["floor_ton"], g["price_by"]) for g in data["gifts"]}
    assert by[1] == (300.0, "model")              # обычный фон — по модели, не по флору коллекции 100
    assert by[2] == (300.0, "model")              # Black: модель 300 > чёрный флор 160
    assert by[3] == (4.0, "floor")                # модели нет в продаже — флор коллекции
    assert data["total_ton"] == 604.0


def test_portfolio_survives_one_lost_connection(monkeypatch):
    calls, broken = [], [1]

    class Answer:
        async def __aenter__(self):
            calls.append(1)
            if len(calls) <= broken[0]:
                raise hq.aiohttp.ClientConnectionError("нет связи")
            return self
        async def __aexit__(self, *a): ...
        async def json(self, content_type=None): return {"ok": True}

    async def nap(s): ...
    monkeypatch.setattr(hq.net, "session", lambda: type("S", (), {"post": lambda *a, **k: Answer()})())
    monkeypatch.setattr(hq.asyncio, "sleep", nap)
    assert asyncio.run(hq._ask("u", {})) == {"ok": True} and len(calls) == 2
    calls.clear()
    broken[0] = 9                                      # связи нет совсем — честная ошибка, без бесконечных попыток
    with pytest.raises(hq.aiohttp.ClientConnectionError):
        asyncio.run(hq._ask("u", {}))
    assert len(calls) == 2
