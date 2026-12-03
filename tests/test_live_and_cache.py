import asyncio
import json
from decimal import Decimal

from live import tme_slug, is_hidden
from orchestrator import NFTOrchestrator


def test_tme_slug():
    assert tme_slug("Hoarse Horse #9321") == "HoarseHorse-9321"
    assert tme_slug("Durov's Cap #5") == "DurovsCap-5"


def test_is_hidden(make_listing):
    l = make_listing(nft_address="A", price_ton=Decimal("7"))
    assert is_hidden(l, {"b:A"})                       # сгорел — всегда
    assert is_hidden(l, {"s:A:7"})                     # продан по этой цене
    assert not is_hidden(l, {"s:A:8"})                 # снова выставлен по другой цене
    assert not is_hidden(l, set())


def test_memory_cache_reparses_only_on_new_version(make_listing, fake_redis):
    """В1: список разбирается из Redis один раз на версию данных."""
    o = NFTOrchestrator(fake_redis)
    slug = "Myth Masks"
    payload = json.dumps([vars(make_listing(nft_address=str(i))) for i in range(3)], default=str)
    fake_redis.data.update({o._cache_key(slug): payload, o._ver_key(slug): "v1"})

    first = asyncio.run(o.fetch_listings(slug))
    second = asyncio.run(o.fetch_listings(slug))
    assert len(first) == 3 and second is first          # второй раз — из памяти

    fake_redis.data[o._cache_key(slug)] = json.dumps([vars(make_listing(nft_address="x"))], default=str)
    fake_redis.data[o._ver_key(slug)] = "v2"            # пришли свежие данные
    third = asyncio.run(o.fetch_listings(slug))
    assert [l.nft_address for l in third] == ["x"]


def test_tme_stub_page_is_not_alive(monkeypatch):
    """200 без таблицы подарка — заглушка t.me (тормозит), а не «жив»; 302 на telegram.org — сгорел."""
    import asyncio
    import live

    class Resp:
        def __init__(self, status, body=b"", location=""):
            self.status, self.headers = status, {"Location": location}
            self.content = type("C", (), {"read": staticmethod(lambda n=-1: _aret(body))})()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

    async def _aret(v):
        return v

    class Session:
        def __init__(self, resp):
            self.resp = resp

        def get(self, *a, **k):
            return self.resp

    async def run(resp):
        live._tme_pause_until = 0.0
        live._tme_last = 0.0
        return await live._tme_burned(Session(resp), "Myth Mask #1")

    real = b"<table><tr><th>Model</th><td>Zorro <mark>1%</mark></td></tr></table>"
    stub = b"<html><title>Telegram: Collectible Gift</title></html>"
    assert asyncio.run(run(Resp(200, real))) is False
    assert asyncio.run(run(Resp(200, stub))) is None
    assert live._tme_pause_until > 0                      # заглушка — пауза для t.me
    assert asyncio.run(run(Resp(302, location="https://telegram.org/"))) is True
