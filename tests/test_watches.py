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


def test_fresh_first_check_and_dedupe(make_listing):
    a, b = lot(make_listing, "a", "11.6"), lot(make_listing, "b", "12")
    assert watcher.fresh(W(mode="any"), [a, b], None) == []                     # any: сперва запоминаем
    assert watcher.fresh(W(mode="price", price=12.0), [a, b], None) == [a, b]   # уже ниже порога — сразу
    known = {watcher.key_of(a), watcher.key_of(b)}
    assert watcher.fresh(W(), [a, b], known) == []                               # тот же лот, та же цена
    cheaper = lot(make_listing, "a", "11.5")
    assert watcher.fresh(W(), [cheaper, b], known) == [cheaper]                  # подешевел — снова


def test_check_once_sends_new_and_blocks(db, make_listing, monkeypatch):
    w = watches.add(7, "Myth Masks", ["Pink Crush"], [], list(watches.MARKETS), "price", 12.0)
    state = {"lots": [lot(make_listing, "a", "11.6")], "known": {}, "sent": [], "ok": True}

    async def fake_lots(name, n):
        return state["lots"]

    async def fake_tg(w, col):
        return []

    async def fake_known(i):
        return state["known"].get(i)

    async def fake_remember(i, lots):
        state["known"].setdefault(i, set()).update(watcher.key_of(x) for x in lots)

    async def fake_send(w, batch):
        state["sent"].append([x.nft_address for x in batch])
        return state["ok"]

    monkeypatch.setattr(watcher, "_lots", fake_lots)
    monkeypatch.setattr(watcher, "_telegram", fake_tg)
    monkeypatch.setattr(watcher, "_known", fake_known)
    monkeypatch.setattr(watcher, "_remember", fake_remember)
    monkeypatch.setattr(watcher, "_send", fake_send)
    monkeypatch.setattr(watcher, "MAX_SINGLE", 3)

    assert asyncio.run(watcher.check_once()) == 1 and state["sent"] == [["a"]]
    assert asyncio.run(watcher.check_once()) == 0                    # повторно — молчим
    state["lots"] = [lot(make_listing, x, "11") for x in "bcdef"]
    assert asyncio.run(watcher.check_once()) == 1                    # много сразу — одна сводка
    assert state["sent"][-1] == list("bcdef")
    assert watches.get(w["id"])["hits"] == 6
    state["lots"], state["ok"] = [lot(make_listing, "g", "10")], False
    asyncio.run(watcher.check_once())                                # бот не может написать
    assert watches.running() == []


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
