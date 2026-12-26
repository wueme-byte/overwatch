"""Number Sniper: приём подключений, полка подарков, доступ. Telegram подменён."""
import asyncio

import pytest
from fastapi import HTTPException

import routes.number_sniper as route
from number_sniper import bot, hunts, numbers, shelf, store

VIEW = shelf.VIEW


@pytest.fixture
def ns(monkeypatch, tmp_path):
    from tests.conftest import FakeRedis
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "ns.db"))
    monkeypatch.setattr(shelf, "redis", FakeRedis())
    monkeypatch.setattr(shelf, "_cache", {})
    monkeypatch.setattr(hunts, "counters", {})
    monkeypatch.setattr(hunts, "_beat", 0.0)
    monkeypatch.setattr(route.settings, "SNIPER_BOT_TOKEN", "t")
    monkeypatch.setattr(route.settings, "NUMBER_SNIPER_OPEN", False)
    monkeypatch.setattr(route.settings, "NUMBER_SNIPER_USERS", frozenset({7}))
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)

    async def names():
        return {"1": "Vice Cream"}
    monkeypatch.setattr(shelf.giftnames, "by_id", names)


def gift(gid, ready=False, total=500, **kw):
    g = {"type": "regular", "gift": {"id": gid, "star_count": 150, "sticker": {"thumbnail": {"file_id": f"f{gid}"}}}, **kw}
    if total:
        g["gift"]["total_count"] = total
    if ready:
        g["can_be_upgraded"] = True
    return g


def telegram(monkeypatch, pages, calls=None):
    async def call(method, wait=10, **p):
        if calls is not None:
            calls.append(method)
        if method == "getBusinessAccountStarBalance":
            return {"amount": 74}
        i = int(p["offset"] or 0)
        return {"gifts": pages[i], **({"next_offset": str(i + 1)} if i + 1 < len(pages) else {})}
    monkeypatch.setattr(bot, "call", call)


def connect(rights=(VIEW,), enabled=True, uid=7, cid="c1"):
    bot.remember({"business_connection": {"id": cid, "user": {"id": uid}, "is_enabled": enabled,
                                          "rights": {r: True for r in rights}}})


def me():
    return asyncio.run(route.me(route.Auth()))


def test_stranger_and_no_token_are_refused(ns, monkeypatch):
    for name, value in (("HQ_DEV_USER", 8), ("SNIPER_BOT_TOKEN", "")):
        with monkeypatch.context() as m:
            m.setattr(route.settings, name, value)
            with pytest.raises(HTTPException) as e:
                me()
            assert e.value.status_code == 403


def test_steps_of_connecting(ns, monkeypatch):
    telegram(monkeypatch, [[gift("1")]])
    assert me()["connected"] is False
    connect(rights=())
    assert me() == {"connected": True, "can_view": False, "gifts": [], "stars": 0, "hunt": None, "live": False, "fresh": [], "practice": [], "caught": [], "alerts": []}
    connect()
    assert me()["can_view"] and me()["stars"] == 74
    connect(enabled=False)
    assert me()["connected"] is False


def test_shelf_groups_and_puts_ready_first(ns, monkeypatch):
    calls = []
    telegram(monkeypatch, [[gift("2")] * 3 + [gift("9", total=0)], [gift("1", ready=True), gift("2"), gift("3", unique_gift_number=5)]], calls)
    connect()
    got = me()["gifts"]
    assert [(g["id"], g["count"], g["ready"], g["name"]) for g in got] == [("1", 1, True, "Vice Cream"), ("2", 4, False, None)]
    n = len(calls)
    me()
    assert len(calls) == n                       # повторный вход — из памяти


def test_people_see_only_their_own(ns, monkeypatch):
    seen = []

    async def call(method, wait=10, **p):
        seen.append(p["business_connection_id"])
        return {"amount": 1, "gifts": []}
    monkeypatch.setattr(bot, "call", call)
    connect(uid=8, cid="other")
    assert me()["connected"] is False and seen == []
    connect(uid=7, cid="mine")
    me()
    assert set(seen) == {"mine"}


def test_dead_connection_and_silent_telegram(ns, monkeypatch):
    connect()

    async def silent(method, wait=10, **p):
        raise bot.Offline("502")
    monkeypatch.setattr(bot, "call", silent)
    with pytest.raises(HTTPException) as e:
        me()
    assert e.value.status_code == 503 and store.get(7)["enabled"]

    async def dead(method, wait=10, **p):
        raise bot.BotError("Bad Request: BUSINESS_CONNECTION_INVALID")
    monkeypatch.setattr(bot, "call", dead)
    assert me()["connected"] is False and store.get(7)["enabled"] is False


def test_art_only_for_known_gifts(ns, monkeypatch):
    async def download(file_id):
        return b"webp:" + file_id.encode()
    monkeypatch.setattr(bot, "download", download)
    telegram(monkeypatch, [[gift("1")]])
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.art(1))
    assert e.value.status_code == 404
    connect()
    me()
    assert asyncio.run(route.art(1)).body == b"webp:f1"


def test_update_is_confirmed_only_after_saving(ns, monkeypatch):
    offsets, fail = [], [True]
    upd = {"update_id": 5, "business_connection": {"id": "c", "user": {"id": 7}, "is_enabled": True, "rights": {VIEW: True}}}

    async def call(method, wait=10, **p):
        offsets.append(p["offset"])
        if len(offsets) == 3:
            raise asyncio.CancelledError
        return [upd]

    def save(*a):
        if fail.pop() if fail else False:
            raise OSError
    monkeypatch.setattr(bot, "call", call)
    monkeypatch.setattr(bot, "RETRY", 0)
    monkeypatch.setattr(store, "save", save)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(bot.connections_loop())
    assert offsets == [0, 0, 6]


# ── номера и охота ──
def counter(gid="1", now=340, total=500000, rate=1.0):
    return {"id": gid, "title": "Vice Cream", "slug": "ViceCream", "now": now, "total": total, "price": 25, "rate": rate}


def report(i, status="active", now=0, nums=()):
    return {"id": i, "status": status, "now": now, "rate": 1.0, "numbers": list(nums)}


def begin(number=777, shots=5, gid="1"):
    return asyncio.run(route.start(route.StartBody(gift_id=gid, number=number, shots=shots)))


def refused(call):
    with pytest.raises(HTTPException) as e:
        call()
    return e.value.status_code, e.value.detail


def test_chances_grow_with_gifts_and_fall_with_speed_and_heat():
    slow, fast = numbers.chances(77777, 0.1), numbers.chances(77777, 30)
    assert slow == sorted(slow) and slow[4] > fast[4] and numbers.chances(77778, 1)[0] > numbers.chances(77777, 1)[0]
    assert numbers.chances(5, 10**6)


def test_hunt_from_start_to_message(ns, monkeypatch):
    sent = []

    async def _bot(method, payload):
        sent.append(payload)
    monkeypatch.setattr(route.alert_send, "_bot", _bot)
    assert refused(begin) == (409, "not_open")
    assert hunts.sync([], None)[0] == {"need_counters": True, "hunts": [], "watch": []}
    hunts.sync([], [counter()])
    assert refused(lambda: begin(number=340)) == (409, "gone")
    h = begin()
    assert refused(begin) == (409, "busy")
    orders, done = hunts.sync([report(h["id"], now=500)], None)
    assert orders["hunts"] == [{"id": h["id"], "slug": "ViceCream", "gift_id": "1", "number": 777, "shots": 5}] and done == []
    assert hunts.current(7)["now"] == 500 and hunts.counters["1"]["now"] == 500

    async def finish():
        monkeypatch.setattr(route.apilink, "allowed", lambda v: v == "ok")
        body = route.SyncBody(hunts=[report(h["id"], "hit", 776, (775, 776, 777))])
        with pytest.raises(HTTPException):
            await route.sync(body, "wrong")
        assert (await route.sync(body, "ok"))["hunts"] == []
        await route.sync(body, "ok")                 # повтор доклада — второго сообщения нет
        await asyncio.gather(*route._messages)
    asyncio.run(finish())
    assert len(sent) == 1 and "Cracked" in sent[0]["text"] and "Nothing was spent" in sent[0]["text"]
    assert hunts.current(7)["status"] == "hit"
    hunts.dismiss(7)
    assert hunts.current(7) is None
    assert hunts.caught(7) == []                     # репетиция в галерею не попадает


def test_open_to_everyone(ns, monkeypatch):
    monkeypatch.setattr(route, "_user_id", lambda body: 999)
    with pytest.raises(HTTPException):
        route._allowed(None)
    monkeypatch.setattr(route.settings, "NUMBER_SNIPER_OPEN", True)
    assert route._allowed(None) == 999


def test_places_are_shared(ns, monkeypatch):
    """Снайпер ведёт 5 охот: шестой получает честный отказ, а не вечное ожидание; час прошёл — старая уступает."""
    for uid in range(hunts.MAX_ACTIVE):
        hunts.start(uid, counter(), 777, 1)
    with pytest.raises(hunts.Busy):
        hunts.start(0, counter(), 777, 1)
    with pytest.raises(hunts.Full):
        hunts.start(50, counter(), 777, 1)
    later = hunts.time.time() + hunts.TURN + 1
    monkeypatch.setattr(hunts.time, "time", lambda: later)
    assert hunts.start(50, counter(), 777, 1)["status"] == "active"
    assert hunts.current(0)["status"] == "stopped" and hunts.current(1)["status"] == "active"


def test_stop_and_silent_sniper(ns, monkeypatch):
    hunts.sync([], [counter()])
    h = begin()
    hunts.stop(7)
    assert hunts.current(7) is None and hunts.sync([report(h["id"], "hit", 777, (777,))], None) == ({"need_counters": False, "hunts": [], "watch": []}, [])
    monkeypatch.setattr(hunts, "_beat", 1.0)
    assert refused(begin)[0] == 503


def test_every_end_has_words():
    for s in ("hit", "miss", "passed", "failed"):
        assert "Nothing was spent" in route.end_text({"status": s, "title": "X", "number": 7, "numbers": [8]})


def test_terminal_watches_only_while_the_screen_is_open(ns, monkeypatch):
    look = lambda gid="1": asyncio.run(route.watch(route.GiftBody(gift_id=gid)))      # noqa: E731
    monkeypatch.setattr(hunts, "watched", {})
    assert refused(look) == (409, "not_open")
    hunts.sync([], [counter(str(i), rate=0.5) for i in range(1, 6)])
    assert hunts.sync([], None)[0]["watch"] == []
    assert look() == {"now": 340, "rate": 0.5, "live": False}              # снайпер ещё не начал
    assert hunts.sync([], None)[0]["watch"] == [{"gift_id": "1", "slug": "ViceCream"}]
    hunts.sync([], None, [{"gift_id": "1", "now": 345, "rate": 2.0}, {"gift_id": "2", "now": 999, "rate": 1.0}])
    assert look() == {"now": 345, "rate": 2.0, "live": True} and hunts.counters["2"]["now"] == 340
    for i in "2345":
        look(i)
    assert len(hunts.sync([], None)[0]["watch"]) == hunts.MAX_WATCH        # аккаунт бережём
    for w in hunts.watched.values():
        w["asked"] -= hunts.WATCH_KEEP + 1                                 # экраны закрыли
    assert hunts.sync([], None)[0]["watch"] == [] and not hunts.watched


# ── настоящая охота ──
RIGHTS = (VIEW, shelf.UPGRADE, shelf.STARS)


def owned(i, price=25, **kw):
    g = gift("1", ready=True, owned_gift_id=i, **kw)
    g["gift"]["upgrade_star_count"] = price
    return g


def live(shots=2, price=25, number=777):
    return asyncio.run(route.start_live(route.LiveBody(gift_id="1", number=number, shots=shots, price=price)))


@pytest.fixture
def real(ns, monkeypatch):
    monkeypatch.setattr(route.settings, "NUMBER_SNIPER_LIVE", frozenset({7}))
    telegram(monkeypatch, [[owned("a"), owned("b", prepaid_upgrade_star_count=25), owned("c"), gift("1", owned_gift_id="x")]])
    connect(RIGHTS, cid="secret-conn")
    hunts.sync([], [counter()])


def test_real_hunt_only_for_the_list(real, monkeypatch):
    monkeypatch.setattr(route.settings, "NUMBER_SNIPER_LIVE", frozenset())
    assert refused(live)[0] == 403
    assert asyncio.run(route.plan(route.PlanBody(gift_id="1", number=777)))["live"] is None


def test_real_hunt_takes_only_what_was_confirmed(real):
    p = asyncio.run(route.plan(route.PlanBody(gift_id="1", number=777)))
    assert p["live"] == {"allowed": True, "stars": 74, "count": 3} and p["price"] == 25
    h = live()
    assert h["live"] is True and h["max_stars"] == 25 and "secret-conn" not in str(h)
    order = hunts.sync([], None)[0]["hunts"][0]
    assert order["live"]["gifts"] == ["b", "a"] and order["live"]["max_price"] == 25 and order["title"] == "Vice Cream"
    assert "secret-conn" not in str(hunts.current(7))


def test_practice_order_has_nothing_to_spend(real):
    begin()
    assert "live" not in hunts.sync([], None)[0]["hunts"][0]


def test_real_hunt_refusals(real, monkeypatch):
    assert refused(lambda: live(shots=4)) == (409, "few_gifts")
    assert refused(lambda: live(price=24)) == (409, "price")
    assert refused(lambda: live(number=300)) == (409, "gone")
    telegram(monkeypatch, [[owned("a", price=50), owned("b", price=50)]])
    assert refused(lambda: live(price=50)) == (409, "stars")
    connect((VIEW, shelf.UPGRADE))
    assert refused(live) == (409, "rights")


def test_one_hunter_per_number_and_real_hunts_keep_their_place(real, monkeypatch):
    hunts.start(50, counter(), 777, 1, {"max_stars": 1})
    assert refused(live) == (409, "taken") and live(number=778)["status"] == "active"
    hunts.stop(7)
    monkeypatch.setattr(hunts, "MAX_LIVE", 1)
    assert refused(lambda: live(number=779)) == (409, "full")
    for uid in range(hunts.MAX_ACTIVE):
        hunts.start(uid + 100, counter(), 777, 1)              # репетиции мест у настоящей не отнимают
    later = hunts.time.time() + hunts.TURN + 1
    monkeypatch.setattr(hunts.time, "time", lambda: later)
    hunts.start(200, counter(), 777, 1)
    assert hunts.current(50)["status"] == "active"


def test_stop_after_the_shot_still_shows_the_result(real):
    h = live()
    hunts.stop(7)
    assert hunts.sync([report(h["id"], now=700)], None)[1] == [] and hunts.current(7) is None
    done = hunts.sync([report(h["id"], "miss", 779, (778, 779)) | {"spent": 25}], None)[1]
    assert done[0]["spent"] == 25 and hunts.current(7)["status"] == "miss"


def test_real_catch_stays_in_the_gallery(real):
    h = live()
    hunts.sync([report(h["id"], "hit", 777, (777,)) | {"spent": 25}], None)
    hunts.dismiss(7)
    assert [(c["title"], c["number"]) for c in hunts.caught(7)] == [("Vice Cream", 777)] and hunts.caught(8) == []


def test_real_texts_are_honest():
    h = {"live": True, "title": "X", "number": 7, "numbers": [], "spent": 0, "why": ""}
    assert "Spent: 50 Stars" in route.end_text({**h, "status": "miss", "numbers": [8, 9], "spent": 50})
    assert "Nothing was spent" in route.end_text({**h, "status": "failed", "why": "refused"})
    assert "Nothing was spent" not in route.end_text({**h, "status": "failed", "why": "unsure"})
    assert "Nothing was spent" in route.end_text({**h, "status": "passed"})


def test_old_table_gets_new_columns(ns):
    from contextlib import closing
    old = hunts.SCHEMA.replace("seen    INTEGER NOT NULL DEFAULT 0, ", "seen    INTEGER NOT NULL DEFAULT 0 ")
    old = "\n".join(x for x in old.splitlines() if not x.strip().startswith(("live ", "spent ", "why ")))
    with closing(store.connect()) as con, con:
        con.executescript(old)
        con.execute("INSERT INTO hunts (user_id, gift_id, title, slug, number, shots, status, start, now, created, ended)"
                    " VALUES (7, '1', 'X', 'X', 7, 1, 'hit', 1, 7, 1, 2)")
    assert hunts.current(7)["live"] is False and hunts.caught(7) == []
