"""ALERT: человек улучшает сам, мы зовём его вовремя и честно говорим, чем кончилось."""
import asyncio
import io
import time

import pytest
from fastapi import HTTPException

import routes.number_alerts as route
from number_sniper import alert_tell, alert_text, alerts, hunts, numbers, shelf
from tests.test_number_sniper import connect, ns  # noqa: F401 — фикстура

GOLD = next(n for n, h in numbers.HEAT.items() if float(h) >= 0.85 and 500 < n < 400_000)


def counter(now=1000, rate=0.0003):
    hunts.counters["1"] = {"id": "1", "title": "Vice Cream", "slug": "ViceCream", "now": now, "total": 500_000, "price": 25, "rate": rate}


@pytest.fixture
def said(ns, monkeypatch):  # noqa: F811
    out = []

    async def send(method, body):
        out.append(body)
        return {"ok": True}
    monkeypatch.setattr(alert_tell.alert_send, "_bot", send)
    monkeypatch.setattr(alert_tell, "LOOK", (0, 0))
    async def state(uid):
        return {"gifts": [{"id": "1", "ready": True}]}
    monkeypatch.setattr(shelf, "state", state)
    counter()
    hunts.sync([], None)
    return out


def start(number, lang="ru"):
    return asyncio.run(route.start(route.AlertBody(gift_id="1", number=number, lang=lang)))


def at(now):
    return alerts.sync([{"gift_id": "1", "now": now}])


def test_calls_come_once_and_in_order(said):
    a = start(1020)
    assert a["left"] == 19 and "#1020" in said[0]["text"] and "Слежу" in said[0]["text"]
    assert at(1005) == ([{"gift_id": "1", "slug": "ViceCream", "number": 1020}], [])
    heard = [[k for k, _ in at(n)[1]] for n in (1014, 1015, 1017, 1017, 1019, 1019, 1020, 1021)]
    assert heard == [["soon"], [], ["ready"], [], ["now"], [], ["passed"], []]


def test_number_is_held_only_by_those_who_have_the_gift(said, monkeypatch):
    """Атака аудита 26.12: пустые аккаунты заняли бы все номера и все места."""
    for gifts in ([], [{"id": "1", "ready": False}], [{"id": "2", "ready": True}]):
        async def state(uid, gifts=gifts):
            return {"gifts": gifts}
        monkeypatch.setattr(shelf, "state", state)
        with pytest.raises(HTTPException) as e:
            start(1020)
        assert e.value.detail == "no_gift"
    assert said == [] and alerts.mine(7) == []


def test_a_jump_says_only_the_latest(said):
    start(1020)
    assert [k for k, _ in at(1019)[1]] == ["now"]


def test_nearest_number_sets_the_pace_and_two_people_never_share(said, monkeypatch):
    start(1500), start(1200)
    assert at(1000)[0][0]["number"] == 1200
    assert start(1200)["id"] == start(1200)["id"]                    # второй раз — тот же сигнал
    monkeypatch.setattr(route.sniper.settings, "NUMBER_SNIPER_OPEN", True)
    monkeypatch.setattr(route.sniper.settings, "HQ_DEV_USER", 8)
    with pytest.raises(HTTPException) as e:
        start(1200)
    assert e.value.detail == "taken"
    assert asyncio.run(route.items(route.Auth()))["items"] == []     # чужих сигналов не видно


def test_limits_and_unreachable_chat(said, monkeypatch):
    for n in range(alerts.MAX_MINE):
        start(2000 + n)
    with pytest.raises(HTTPException) as e:
        start(3000)
    assert e.value.detail == "many"
    for a in alerts.mine(7):
        asyncio.run(route.close(route.CloseBody(id=a["id"])))
    assert alerts.mine(7) == []

    async def refuse(method, body):
        return {"ok": False, "error_code": 403}
    monkeypatch.setattr(alert_tell.alert_send, "_bot", refuse)
    with pytest.raises(HTTPException) as e:
        start(3000)
    assert e.value.detail == "no_chat" and alerts.mine(7) == []


@pytest.mark.parametrize(("got", "status", "word"), [([1020], "hit", "твой"), ([1021], "miss", "#1021"), ([], "passed", "Стоп")])
def test_the_end_is_what_really_happened(said, monkeypatch, got, status, word):
    async def upgraded(uid, title, after):
        assert (uid, title, after) == (7, "Vice Cream", 1000)
        return got
    monkeypatch.setattr(alert_tell.shelf, "upgraded", upgraded)
    start(1020)
    _, news = at(1020)
    asyncio.run(alert_tell._finish(news[0][1]))
    assert alerts.mine(7)[0]["status"] == status and word in said[-1]["text"] and len(said) == 2
    assert [c["number"] for c in route.sniper._caught(7)] == ([1020] if status == "hit" else [])


def test_late_tap_is_noticed_after_the_stop(said, monkeypatch):
    seen = iter([[], [1022]])

    async def upgraded(*_):
        return next(seen)
    monkeypatch.setattr(alert_tell.shelf, "upgraded", upgraded)
    start(1020)
    asyncio.run(alert_tell._finish(at(1021)[1][0][1]))
    assert "Стоп" in said[-2]["text"] and "#1022" in said[-1]["text"] and alerts.mine(7)[0]["got"] == 1022


def test_only_new_upgrades_of_this_gift_count(ns, monkeypatch):  # noqa: F811
    connect()

    async def call(method, wait=10, **p):
        assert p["exclude_limited_upgradable"] and "exclude_unique" not in p
        return {"gifts": [{"type": "unique", "gift": {"base_name": b, "number": n}} for b, n in
                          (("Vice Cream", 900), ("Vice Cream", 1020), ("Pet Snake", 1021))]}
    monkeypatch.setattr(shelf.bot, "call", call)
    assert asyncio.run(shelf.upgraded(7, "Vice Cream", 1000)) == [1020]
    assert asyncio.run(shelf.upgraded(9, "Vice Cream", 1000)) == []


def test_chance_is_modest():
    assert alerts.chance(1023, 0.0003) == "good" and alerts.chance(GOLD, 0.0003) == "low"
    assert alerts.chance(1023, 1 / 100) == "fair" and alerts.chance(1023, 5) == "low"


def test_every_language_has_every_message():
    a = {"number": 5, "title": "X", "now": 1, "got": 6}
    for lang in alert_text.LANGS:
        assert alert_text.T[lang].keys() == alert_text.T["en"].keys()
        for kind in alert_text.T[lang]:
            assert "{" not in alert_text.text(kind, a | {"lang": lang})


def test_calls_are_loud_even_in_quiet_hours(said):
    asyncio.run(alert_tell.say("now", {"user_id": 7, "number": 5, "title": "X", "now": 4, "lang": "en"}))
    assert said[-1]["disable_notification"] is False


def young(now=0, price=700_000, rate=0.0, ends=3600):
    """Creamy Bowl, 26.12.2026: улучшение открыто, цена падает с миллиона, номеров ещё нет."""
    hunts.sync([], [route.sniper.Counter(id="2", title="Creamy Bowl", slug="CreamyBowl", now=now, total=250_000, price=price,
                                         rate=rate, until=time.time() + ends, floor=25).model_dump()])


def call_for(number):
    return asyncio.run(route.start(route.AlertBody(gift_id="2", number=number, lang="ru")))


def test_new_gift_can_be_waited_for_before_its_first_number(said):
    young()
    assert [c["title"] for c in hunts.opening()] == ["Creamy Bowl"]
    p = asyncio.run(route.plan(route.sniper.PlanBody(gift_id="2", number=777)))
    assert (p["now"], p["left"], p["price"], p["floor"]) == (0, 776, 700_000, 25)
    assert call_for(777)["now"] == 0 and "700,000 ⭐ ↘ 25 ⭐" in said[-1]["text"]
    hunts.counters["2"]["until"] = time.time() - alerts.hunts.YOUNG_AFTER - 1
    assert hunts.opening() == []
    with pytest.raises(HTTPException) as e:
        call_for(778)                                                # уже не новая — только с подарком
    assert e.value.detail == "no_gift"


def test_people_without_the_gift_do_not_hold_numbers(said, monkeypatch):
    young()
    c = hunts.counters["2"]
    call_for(777)                                                    # у меня такого подарка нет
    assert alerts.add(8, c, 777, "en")["number"] == 777              # номер всё равно свободен для хозяина подарка
    assert alerts.add(9, c, 777, "en", guest=True)["number"] == 777
    with pytest.raises(hunts.Taken):
        alerts.add(10, c, 777, "en")
    monkeypatch.setattr(alerts, "MAX_ALL", 2)
    with pytest.raises(alerts.Many):
        alerts.add(11, c, 5000, "en", guest=True)
    assert alerts.add(12, c, 5000, "en")


def test_when_numbers_fly_the_call_comes_earlier(said, monkeypatch):
    """10 номеров в секунду: сообщение идёт секунды, «следующий — твой» звать уже поздно."""
    young(now=100)
    call_for(20_000)
    monkeypatch.setattr(alerts, "_delay", 1.0)

    def go(now):
        return [k for k, _ in alerts.sync([{"gift_id": "2", "now": now, "rate": 10.0}])[1]]
    assert [go(n) for n in (13_000, 14_000, 19_300, 19_400, 19_940, 19_950, 20_000)] == [[], ["soon"], [], ["ready"], [], ["now"], ["passed"]]


def test_old_table_gets_the_new_column(ns):  # noqa: F811
    con = alerts.store.connect()
    con.execute(alerts.SCHEMA.replace(alerts.SCHEMA[alerts.SCHEMA.index(",\n    guest"):], "\n)"))
    con.commit()
    con.close()
    counter()
    assert alerts.add(7, hunts.counters["1"], 1020, "en")["number"] == 1020


def test_picture_of_a_gift_nobody_has_yet(ns, monkeypatch):  # noqa: F811
    from PIL import Image
    big = io.BytesIO()
    Image.new("RGBA", (512, 512), "red").save(big, "PNG")

    async def get(url):
        assert url.endswith("/originals/2/Original.png")
        return big.getvalue()
    monkeypatch.setattr(shelf.giftart, "_get", get)
    assert asyncio.run(shelf.art(2)) is None                         # чужих id не качаем
    young()
    assert Image.open(io.BytesIO(asyncio.run(shelf.art(2)))).size == (256, 256)


def test_owner_preview_looks_like_having_the_gift_but_holds_nothing(said, monkeypatch):
    connect()
    young()

    async def state(uid):
        return {"connected": True, "can_view": True, "stars": 0, "gifts": []}
    monkeypatch.setattr(shelf, "state", state)
    ask = lambda: asyncio.run(route.sniper.me(route.Auth()))["gifts"]      # noqa: E731
    assert ask() == []                                               # остальные видят только правду
    monkeypatch.setattr(route.sniper.settings, "NUMBER_SNIPER_PREVIEW", frozenset({7}))
    assert [(g["name"], g["count"], g["ready"]) for g in ask()] == [("Creamy Bowl", 1, True)]
    call_for(777)
    assert alerts.add(8, hunts.counters["2"], 777, "en")["number"] == 777      # настоящему хозяину номер не занят


def test_slow_telegram_moves_the_call_earlier(monkeypatch):
    monkeypatch.setattr(alerts, "_delay", 1.0)
    assert alerts.stage_of(50, 10.0)[1] == "now" and alerts.stage_of(70, 10.0)[1] == "ready"
    for _ in range(10):
        alerts.sent(60)
    assert alerts.stage_of(70, 10.0)[1] == "now"                     # Telegram тормозит — зовём раньше
    assert alerts.stage_of(1, 0.0003)[1] == "ready"                  # медленная коллекция: только когда номер следующий
