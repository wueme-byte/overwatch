"""GetGems не пускает по ключу (402, 22.12.2026): отказ виден сторожу, прошлые лоты остаются."""
from kept import Kept
import asyncio
import time
from decimal import Decimal

import pytest
from aiohttp import web

import net
import orchestrator as orch
import sources
from fetchers import getgems
from models import Marketplace
from tests.test_sources import _setup


real_session = net.session      # conftest подменяет её пустышкой; здесь ходим только на 127.0.0.1


class R:
    def __init__(self): self.h = {}
    async def hsetnx(self, k, f, v): self.h.setdefault(f, v)
    async def hset(self, k, f, v): self.h[f] = v
    async def expire(self, k, ttl): pass
    async def delete(self, k): self.h = {}


def test_denied_is_noted_and_cleared(monkeypatch):
    r = R()
    monkeypatch.setattr(net, "_shared", r)
    monkeypatch.setattr(net, "_gg_ok", None)
    r.h = {"code": "402", "since": "1"}                  # осталось от прошлого процесса
    asyncio.run(net.gg_answer(200))
    assert r.h == {}
    asyncio.run(net.gg_answer(402))
    since = r.h["since"]
    asyncio.run(net.gg_answer(500))                      # не про ключ
    asyncio.run(net.gg_answer(402))
    assert r.h == {"since": since, "code": "402"}
    asyncio.run(net.gg_answer(200))
    assert r.h == {}


def test_shared_session_reports_only_getgems(monkeypatch):
    """Настоящая сессия: код ответа доходит до gg_answer, но только с адреса GetGems."""
    seen = []

    async def note(status):
        seen.append(status)
    monkeypatch.setattr(net, "gg_answer", note)

    async def run():
        async def pay(_):
            return web.Response(status=402)

        async def cached(_):
            return web.Response(headers={"cf-cache-status": "HIT"})

        async def revoked(_):
            return web.json_response({"errors": [{"message": "Invalid authorization. You are using"}]}, status=400)

        async def bad_param(_):
            return web.json_response({"errors": [{"message": "limit"}]}, status=400)
        app = web.Application()
        for path, handler in (("/", pay), ("/cached", cached), ("/revoked", revoked), ("/param", bad_param)):
            app.router.add_get(path, handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        monkeypatch.setattr(net, "GG_HOST", "127.0.0.1")
        for host in ("localhost", "127.0.0.1"):
            async with real_session().get(f"http://{host}:{port}/") as resp:
                assert resp.status == 402
        for path in ("cached", "revoked", "param"):
            async with real_session().get(f"http://127.0.0.1:{port}/{path}") as resp:
                if path != "cached":
                    assert (await resp.json())["errors"]      # тело ответа можно читать и после нас
        await net.close()
        await runner.cleanup()
    asyncio.run(run())
    assert seen == [402, 401, 400]


def test_failed_getgems_keeps_its_last_lots(monkeypatch, make_listing, fake_redis):
    _setup(monkeypatch, make_listing)
    o = orch.NFTOrchestrator(fake_redis)
    asyncio.run(o._do_fetch("Myth Masks"))

    async def denied(self, ctx):
        raise RuntimeError("402")

    async def tg(self, ctx):
        return [make_listing(uid="t:2", nft_address="tg:2", name="Myth Mask #2", price_ton=Decimal("9"),
                             marketplace=Marketplace.TELEGRAM)]
    monkeypatch.setattr(sources.GetGemsSource, "fetch", denied)
    monkeypatch.setattr(sources.TelegramSource, "fetch", tg)
    monkeypatch.setattr(sources.telegram_market, "enabled", True, raising=False)
    for _ in range(2):                                   # и при повторных загрузках тоже
        assert [x.name for x in asyncio.run(o._do_fetch("Myth Masks"))] == ["Myth Mask #2", "Myth Mask #1"]
    now = time.time()
    monkeypatch.setattr(orch.time, "time", lambda: now + 25 * 3600)     # сутки прошли — старое убираем
    assert [x.name for x in asyncio.run(o._do_fetch("Myth Masks"))] == ["Myth Mask #2"]


def test_collection_list_survives_denial(monkeypatch):
    async def broken(self):
        raise RuntimeError("402")
        yield
    monkeypatch.setattr(getgems.GetGemsClient, "_iter_collections", broken)
    monkeypatch.setattr(getgems, "_collections_cache", Kept(3600, [{"name": "Myth Masks"}]))
    assert asyncio.run(getgems.GetGemsClient(None)._all_collections()) == [{"name": "Myth Masks"}]
    monkeypatch.setattr(getgems, "_collections_cache", Kept(3600))
    with pytest.raises(RuntimeError):
        asyncio.run(getgems.GetGemsClient(None)._all_collections())
