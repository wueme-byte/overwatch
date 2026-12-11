"""Слежки «Следить»: хранилище (watches.py), что подходит и что новое (watcher.py), API."""
import asyncio
from decimal import Decimal

import pytest
from fastapi import HTTPException

import catalog
import watcher
import watches
from models import Marketplace
from routes import watches as route


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = str(tmp_path / "watches.db")
    monkeypatch.setattr(watches, "DB_PATH", path)
    return path


def W(**kw):
    d = dict(id=1, user_id=7, collection="Myth Masks", models=[], backdrops=[],
             markets=list(watches.MARKETS), mode="any", price=None)
    d.update(kw)
    return d


def lot(make_listing, addr, price, model="Pink Crush", bg="Black", market=Marketplace.PORTALS, cur="TON"):
    return make_listing(uid=f"x:{addr}", nft_address=addr, name=f"Myth Mask #{addr}", price_ton=Decimal(price),
                        model=model, attributes={"Backdrop": bg}, marketplace=market, currency=cur)


# ── хранилище ───────────────────────────────────────────────────────────

def test_add_list_toggle_delete(db):
    w = watches.add(7, "Myth Masks", ["Pink Crush"], ["Black"], ["Portals"], "price", 11.0)
    assert w["models"] == ["Pink Crush"] and w["active"] and w["price"] == 11.0
    assert [x["id"] for x in watches.of_user(7)] == [w["id"]]
    assert watches.of_user(8) == []
    assert not watches.set_active(w["id"], 8, False)          # чужую не выключить
    assert watches.set_active(w["id"], 7, False)
    assert watches.running() == []
    assert watches.set_active(w["id"], 7, True)
    assert len(watches.running()) == 1
    assert not watches.delete(w["id"], 8)
    assert watches.delete(w["id"], 7) and watches.of_user(7) == []


def test_limit_per_user(db):
    for _ in range(watches.MAX_PER_USER):
        watches.add(7, "Myth Masks", [], [], ["GetGems"], "any", None)
    with pytest.raises(watches.LimitReached):
        watches.add(7, "Myth Masks", [], [], ["GetGems"], "any", None)
    watches.add(8, "Myth Masks", [], [], ["GetGems"], "any", None)   # у другого — свой счёт


def test_pause_and_block(db):
    w = watches.add(7, "Myth Masks", [], [], ["GetGems"], "any", None)
    watches.pause(w["id"], 7, until=2_000)
    assert watches.running(now=1_000) == []
    assert len(watches.running(now=3_000)) == 1
    watches.block_user(7)
    assert watches.running(now=3_000) == []
    watches.add(7, "Plush Pepes", [], [], ["GetGems"], "any", None)   # новая слежка — пробуем снова
    assert len(watches.running(now=3_000)) == 2


# ── что подходит ────────────────────────────────────────────────────────

def test_matching_filters_and_price(make_listing):
    lots = [lot(make_listing, "a", "11.6"), lot(make_listing, "b", "11.8"),
            lot(make_listing, "c", "10", model="Night Owl"), lot(make_listing, "d", "9", bg="Onyx"),
            lot(make_listing, "e", "9.5", market=Marketplace.MRKT), lot(make_listing, "f", "5", cur="USDT")]
    w = W(models=["Pink Crush"], backdrops=["Black"], markets=["Portals"])
    assert [x.nft_address for x in watcher.matching(w, lots)] == ["a", "b"]
    assert [x.nft_address for x in watcher.matching({**w, "mode": "cheaper", "price": 11.8}, lots)] == ["a"]
    assert [x.nft_address for x in watcher.matching({**w, "mode": "price", "price": 11.8}, lots)] == ["a", "b"]


def test_candidates_rules(make_listing):
    a = lot(make_listing, "a", "11.6")
    pw = W(mode="price", price=12.0)
    # первая проверка: any — молчит, цена — всё, что уже ниже (кроме уже отправленного)
    assert watcher.candidates(W(mode="any"), [a], {}, True, 0) == []
    assert watcher.candidates(pw, [a], {}, True, 0) == [a]
    sent = {"a": {"seen_price": 11.6, "sent_price": 11.6, "sent_at": 1000}}
    assert watcher.candidates(pw, [a], sent, True, 0) == []
    # новый лот — да; тот же по той же цене — нет
    assert watcher.candidates(pw, [a], {}, False, 2000) == [a]
    assert watcher.candidates(pw, [a], sent, False, 5000) == []
    # подешевел на 1 % — нет; на 3 %, но через 5 мин — нет; через 11 мин — да
    a1 = lot(make_listing, "a", "11.48")
    a3 = lot(make_listing, "a", "11.25")
    assert watcher.candidates(pw, [a1], sent, False, 5000) == []
    assert watcher.candidates(pw, [a3], sent, False, 1000 + 300) == []
    assert watcher.candidates(pw, [a3], sent, False, 1000 + 660) == [a3]
    # 0.05 TON — это 3 % у дешёвого лота, но меньше 0.1 TON — нет
    cheap = {"c": {"seen_price": 1.5, "sent_price": 1.5, "sent_at": 0}}
    assert watcher.candidates(pw, [lot(make_listing, "c", "1.45")], cheap, False, 9999) == []
    # видели, но не писали (проверка не прошла): та же цена — нет, другая — да
    seen = {"a": {"seen_price": 11.6, "sent_price": None, "sent_at": None}}
    assert watcher.candidates(pw, [a], seen, False, 9999) == []
    assert watcher.candidates(pw, [a3], seen, False, 9999) == [a3]
    # «любой новый»: подешевевший старый лот — не новость
    assert watcher.candidates(W(mode="any"), [a3], sent, False, 9999) == []


def test_lot_memory_and_message_log(db):
    w = watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", 12.0)
    watches.remember(w["id"], {"a": 11.6}, {"b": 11.0}, now=1000, first=True)
    mem = watches.lots_of(w["id"])
    assert mem["a"]["sent_price"] is None and mem["b"]["sent_price"] == 11.0
    assert watches.get(w["id"])["checked_at"] == 1000
    watches.log_message(7, w["id"], now=1000)
    watches.log_message(7, 999, now=1000)
    assert watches.messages_last_hour(7, w["id"], now=1500) == (1, 2)
    assert watches.messages_last_hour(7, w["id"], now=1000 + 3601) == (0, 0)
    watches.prune(now=1000 + 8 * 86400)
    assert watches.lots_of(w["id"]) == {}
    watches.block_user(7)
    watches.unblock_user(7)
    assert len(watches.running()) == 1


@pytest.fixture
def fake_watch_env(db, make_listing, monkeypatch):
    state = {"lots": [], "sent": [], "ok": True, "prices": {}}

    async def fake_lots(name, n):
        return state["lots"]

    async def fake_tg(w, col):
        return []

    async def fake_send(w, batch, first=False):
        state["sent"].append(([x.nft_address for x in batch], first))
        return state["ok"]

    async def fake_price(session, addr):
        return state["prices"].get(addr, "11.6")

    import firstpage
    monkeypatch.setattr(watcher, "_lots", fake_lots)
    monkeypatch.setattr(watcher, "_telegram", fake_tg)
    monkeypatch.setattr(watcher, "_send", fake_send)
    monkeypatch.setattr(firstpage, "_sale_price", fake_price)
    return state


def test_check_once_verifies_and_dedupes(fake_watch_env, make_listing):
    st = fake_watch_env
    w = watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "price", 12.0)
    st["lots"] = [lot(make_listing, "a", "11.6")]
    assert asyncio.run(watcher.check_once()) == 1 and st["sent"][-1] == (["a"], True)   # «уже в продаже»
    assert asyncio.run(watcher.check_once()) == 0                                        # повтор — молчим
    st["lots"] = [lot(make_listing, "a", "11.6"), lot(make_listing, "b", "11.0")]
    st["prices"]["b"] = None                                                             # b уже продан
    assert asyncio.run(watcher.check_once()) == 0
    st["lots"].append(lot(make_listing, "c", "11.0"))
    st["prices"]["c"] = "12.9"                                                           # c подорожал выше 12
    assert asyncio.run(watcher.check_once()) == 0
    st["lots"].append(lot(make_listing, "d", "11.0"))
    st["prices"]["d"] = "11.0"
    assert asyncio.run(watcher.check_once()) == 1 and st["sent"][-1] == (["d"], False)
    assert watches.get(w["id"])["hits"] == 2


def test_check_once_cap_and_summary(fake_watch_env, make_listing, monkeypatch):
    st = fake_watch_env
    monkeypatch.setattr(watcher, "MAX_PER_WATCH_HOUR", 2)
    watches.add(7, "Myth Masks", [], [], ["Telegram"], "any", None)
    st["lots"] = [lot(make_listing, "z", "9", market=Marketplace.TELEGRAM)]
    asyncio.run(watcher.check_once())                                                    # any: только запомнил
    assert st["sent"] == []
    st["lots"] += [lot(make_listing, x, "9", market=Marketplace.TELEGRAM) for x in "pq"]
    asyncio.run(watcher.check_once())
    assert st["sent"][-1] == (["p"], False) or len(st["sent"]) == 2                     # 2 одиночных
    st["lots"] += [lot(make_listing, x, "9", market=Marketplace.TELEGRAM) for x in "rs"]
    assert asyncio.run(watcher.check_once()) == 0                                        # потолок 2/час
    assert set(watches.lots_of(1)) == {"z", "p", "q"}                                    # r, s ждут


def test_blocked_user_paused(fake_watch_env, make_listing):
    st = fake_watch_env
    watches.add(7, "Myth Masks", [], [], ["Telegram"], "price", 12.0)
    st["lots"], st["ok"] = [lot(make_listing, "g", "10", market=Marketplace.TELEGRAM)], False
    asyncio.run(watcher.check_once())
    assert watches.running() == []


def test_migrate_memory_from_redis(db, monkeypatch):
    w = watches.add(7, "Myth Masks", [], [], ["GetGems"], "price", 12.0)

    class R:
        async def smembers(self, key):
            return {"·", "a|11.6", "b|12"} if key == f"watch:known:{w['id']}" else set()
    monkeypatch.setattr(watcher, "redis", R())
    assert asyncio.run(watcher.migrate_from_redis()) == 1
    mem = watches.lots_of(w["id"])
    assert mem["a"]["sent_price"] == 11.6 and mem["b"]["sent_price"] == 12.0
    assert watches.get(w["id"])["checked_at"] is not None


# ── API ─────────────────────────────────────────────────────────────────

@pytest.fixture
def api(db, monkeypatch):
    async def cols():
        return [{"name": "Myth Masks", "address": "EQmyth", "image": None}]
    async def cheapest(*a):
        return Decimal("11.80")
    monkeypatch.setattr(catalog, "collections_list", cols)
    monkeypatch.setattr(route.watcher, "cheapest_now", cheapest)
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 0)


def test_api_needs_telegram_signature(api):
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.list_watches(route.Auth(init_data="user=%7B%7D&hash=bad")))
    assert e.value.status_code == 401
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.list_watches(route.Auth()))
    assert e.value.status_code == 401


def test_api_create_modes(api, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    body = dict(collection="myth masks", models=["Pink Crush", "Pink Crush", " "], markets=["Portals", "Nope"])
    w = asyncio.run(route.create_watch(route.NewWatch(mode="cheaper", **body)))
    assert (w["collection"], w["models"], w["markets"], w["price"]) == ("Myth Masks", ["Pink Crush"], ["Portals"], 11.8)
    w = asyncio.run(route.create_watch(route.NewWatch(mode="price", price=10.5, **body)))
    assert w["price"] == 10.5
    with pytest.raises(HTTPException):
        asyncio.run(route.create_watch(route.NewWatch(mode="price", **body)))         # без цены
    with pytest.raises(HTTPException):
        asyncio.run(route.create_watch(route.NewWatch(mode="any", collection="Myth Masks", markets=["Nope"])))
    items = asyncio.run(route.list_watches(route.Auth()))["items"]
    assert len(items) == 2
    asyncio.run(route.set_state(items[0]["id"], route.WatchState(active=False)))
    assert not asyncio.run(route.list_watches(route.Auth()))["items"][0]["active"]
    asyncio.run(route.delete_watch(items[0]["id"], route.Auth()))
    assert len(asyncio.run(route.list_watches(route.Auth()))["items"]) == 1
