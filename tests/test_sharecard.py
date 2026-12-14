"""Поделиться портфелем (sharecard.py, routes/portfolio.share), 14.12.2026."""
import asyncio
import base64

import pytest

import sharecard
from routes import portfolio as route

DATA = {"total_ton": 300.0, "ton_usd": 2.0, "change": {"pct": 7.7, "days": 7}, "gifts": [
    {"collection": f"C{i}", "title": f"G{i}", "image": None, "floor_ton": 100.0 - i * 10} for i in range(10)
] + [{"collection": "C0", "title": "G0", "image": None, "floor_ton": 5.0}]}


@pytest.fixture(autouse=True)
def no_images(monkeypatch):
    async def none(url):
        return None
    monkeypatch.setattr(sharecard, "gift_image", none)


def test_slices_by_collection_and_other():
    p = asyncio.run(sharecard.from_hq(DATA, "me"))
    assert p.nft == 11 and p.usd == 600.0 and p.change_pct == 7.7
    assert [s.name for s in p.slices][:2] == ["C0", "C1"] and p.slices[0].count == 2 and p.slices[0].value == 105.0
    assert len(p.slices) == sharecard.MAX_SLICES and p.slices[-1].name == "other"


def test_render_is_a_square_jpeg():
    jpg = sharecard.render(asyncio.run(sharecard.from_hq(DATA, "me")))
    assert jpg[:2] == b"\xff\xd8" and len(jpg) > 20_000


class Redis:
    def __init__(self):
        self.kv = {}

    async def set(self, k, v, ex=None, nx=False):
        if nx and k in self.kv:
            return None
        self.kv[k] = v
        return True

    async def setex(self, k, ttl, v):
        self.kv[k] = v

    async def get(self, k):
        return self.kv.get(k)


def test_share_prepares_message_and_serves_image(monkeypatch):
    r = Redis()
    sent = {}

    async def get_hq(redis, uid, orch):
        return DATA

    class Resp:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def json(self, content_type=None): return {"ok": True, "result": {"id": "PREP1"}}

    class Session:
        def post(self, url, json):
            sent.update(json)
            return Resp()

    monkeypatch.setattr(route, "redis", r)
    monkeypatch.setattr(route.hq, "get_hq", get_hq)
    monkeypatch.setattr(route.net, "session", lambda: Session())
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 42, raising=False)
    ans = asyncio.run(route.share(route.HqRequest()))
    assert ans == {"id": "PREP1"} and sent["user_id"] == 42
    res = sent["result"]
    assert res["type"] == "photo" and "300 GRAM" in res["caption"] and "+7.70%" in res["caption"]
    token = res["id"]
    img = asyncio.run(route.share_image(token))
    assert img.media_type == "image/jpeg" and img.body == base64.b64decode(r.kv[f"share:{token}"])
    with pytest.raises(route.HTTPException):            # второй раз сразу — слишком часто
        asyncio.run(route.share(route.HqRequest()))


def test_share_uses_uploaded_photo_when_possible(monkeypatch):
    r = Redis()
    sent = {}

    async def get_hq(redis, uid, orch):
        return DATA

    async def upload(uid, jpg):
        return "FILE123"

    class Resp:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def json(self, content_type=None): return {"ok": True, "result": {"id": "PREP2"}}

    class Session:
        def post(self, url, json):
            sent.update(json)
            return Resp()

    monkeypatch.setattr(route, "redis", r)
    monkeypatch.setattr(route.hq, "get_hq", get_hq)
    monkeypatch.setattr(route, "_upload", upload)
    monkeypatch.setattr(route.net, "session", lambda: Session())
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 43, raising=False)
    assert asyncio.run(route.share(route.HqRequest())) == {"id": "PREP2"}
    res = sent["result"]
    assert res["photo_file_id"] == "FILE123" and "photo_url" not in res
    assert not any(k.startswith("share:") and "gap" not in k for k in r.kv)     # картинку по ссылке не храним
