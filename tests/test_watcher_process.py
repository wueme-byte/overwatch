"""Слежка в своём процессе (шаг 8, 12.12.2026): общий лимит GetGems, секрет внутренних
адресов, загрузка коллекции через API и чтение итога из Redis."""
import asyncio
import json
from collections import deque

import pytest
from fastapi import HTTPException

import apilink
import net
from orchestrator import NFTOrchestrator
from routes import internal


@pytest.fixture(autouse=True)
def fresh_budget(monkeypatch):
    monkeypatch.setattr(net, "_gg_sent", deque())
    monkeypatch.setattr(net, "_gg_bg_pause_until", 0.0)
    monkeypatch.setattr(net, "_shared", None)


# ── общий лимит GetGems ─────────────────────────────────────────────────

class ScriptRedis:
    """Отвечает на eval заранее заданными ответами, как Lua-скрипт в Redis."""
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    async def eval(self, script, numkeys, *args):
        self.calls.append(args)
        return self.answers.pop(0)


def test_shared_budget_asks_redis_and_waits_when_full(monkeypatch):
    r = ScriptRedis(["0.01", 0])           # сначала «подожди 0.01 с», потом «место есть»
    net.use_shared(r)
    asyncio.run(net.gg_slot())
    assert len(r.calls) == 2 and net.gg_used() == 1
    assert r.calls[0][:2] == (net.GG_KEY, net.GG_PAUSE_KEY)


def test_background_flag_goes_to_redis():
    r = ScriptRedis([0])
    net.use_shared(r)

    async def bg():
        net.gg_background.set(True)
        await net.gg_slot()
    asyncio.run(bg())
    assert r.calls[0][5] == net.GG_BG_CAP and r.calls[0][6] == "1"


def test_redis_down_falls_back_to_memory():
    class Down:
        async def eval(self, *a):
            raise ConnectionError("нет Redis")
    net.use_shared(Down())
    asyncio.run(asyncio.wait_for(net.gg_slot(), 1))     # не зависли, посчитали в памяти
    assert net.gg_used() == 1


# ── секрет внутренних адресов ───────────────────────────────────────────

def test_internal_token(monkeypatch):
    monkeypatch.setattr(apilink.settings, "BOT_TOKEN", "123:abc")
    assert apilink.allowed(apilink.token())
    assert not apilink.allowed("чужой") and not apilink.allowed(None)
    monkeypatch.setattr(apilink.settings, "BOT_TOKEN", "")
    assert not apilink.allowed("")                     # нет токена бота — адреса закрыты всем


def test_internal_routes_need_token(monkeypatch):
    monkeypatch.setattr(apilink.settings, "BOT_TOKEN", "123:abc")
    with pytest.raises(HTTPException) as e:
        asyncio.run(internal.load(internal.LoadRequest(collection="Myth Masks"), x_internal_token="нет"))
    assert e.value.status_code == 403
    with pytest.raises(HTTPException):
        asyncio.run(internal.telegram(internal.TelegramRequest(collection="Myth Masks"), x_internal_token=None))


def test_internal_load_waits_for_fresh_copy(monkeypatch):
    monkeypatch.setattr(apilink.settings, "BOT_TOKEN", "123:abc")
    loaded = []

    async def canon(name):
        return "Myth Masks"

    async def ensure(name, max_age=None):
        loaded.append((name, max_age))
    monkeypatch.setattr(internal.catalog, "canon_collection", canon)
    monkeypatch.setattr(internal.orchestrator, "ensure_fresh", ensure)
    assert asyncio.run(internal.load(internal.LoadRequest(collection="myth masks"),
                                     x_internal_token=apilink.token())) == {"ok": True}
    assert asyncio.run(internal.load(internal.LoadRequest(collection="myth masks", max_age=90),
                                     x_internal_token=apilink.token())) == {"ok": True}
    assert loaded == [("Myth Masks", None), ("Myth Masks", 90)]     # расписание слежки (refresh.py)


# ── загрузка в другом процессе ──────────────────────────────────────────

def test_fetch_elsewhere_reads_redis(fake_redis, make_listing):
    lot = make_listing()
    asked = []

    async def load(name):                 # «API» загрузил и положил в Redis
        asked.append(name)
        fake_redis.data["nft:listings:Myth Masks"] = json.dumps([vars(lot)], default=str)
        fake_redis.data["nft:listings:ver:Myth Masks"] = "v1"

    o = NFTOrchestrator(fake_redis)
    o.load_elsewhere = load
    got = asyncio.run(o.fetch_listings("Myth Masks"))
    assert asked == ["Myth Masks"] and [x.nft_address for x in got] == ["a1"]
    assert got[0].price_ton == lot.price_ton
    asyncio.run(o.fetch_listings("Myth Masks"))       # второй раз — из памяти, API не спрашиваем
    assert asked == ["Myth Masks"]


def test_fetch_elsewhere_nothing_in_redis(fake_redis):
    async def load(name):
        pass
    o = NFTOrchestrator(fake_redis)
    o.load_elsewhere = load
    with pytest.raises(ValueError):
        asyncio.run(o.fetch_listings("Myth Masks"))


def test_ensure_fresh_skips_when_cached(fake_redis):
    o = NFTOrchestrator(fake_redis)
    fake_redis.data["nft:listings:Myth Masks"] = "[]"

    async def boom(slug):
        raise AssertionError("не должно грузить")
    o._do_fetch = boom
    asyncio.run(o.ensure_fresh("Myth Masks"))
