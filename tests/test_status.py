"""Экран состояния (status.py, routes/status.py): только владельцу; сбор — из Redis (13.12.2026)."""
import asyncio
import time

import pytest
from fastapi import HTTPException

import net
import status
from routes import access, status as route
from tests.test_access import TOKEN, signed
from tests.test_events import HashRedis


@pytest.fixture
def owner(monkeypatch):
    monkeypatch.setattr(route.settings, "BOT_TOKEN", TOKEN)
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 0)
    monkeypatch.setattr(route.settings, "ADMIN_CHAT_ID", 7)
    monkeypatch.setattr(route.settings, "MAINTENANCE", False)


def test_only_owner_is_admin(owner):
    assert route.is_admin(signed(7))
    assert not route.is_admin(signed(99))
    assert not route.is_admin(None)
    assert not route.is_admin(signed(7).replace("first_name", "first_nam"))   # подпись не сходится


def test_access_tells_the_app_who_is_owner(owner):
    def ask(d):
        return asyncio.run(access.access(access.AccessRequest(init_data=d)))
    assert ask(signed(7))["admin"] is True
    assert ask(signed(99))["admin"] is False


def test_status_refuses_others(owner):
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.get_status(route.StatusRequest(init_data=signed(99))))
    assert e.value.status_code == 403


class StatusRedis(HashRedis):
    def __init__(self):
        super().__init__()
        self.z = {}

    async def zrangebyscore(self, k, lo, hi):
        return [m for m, t in self.z.get(k, {}).items() if t >= lo]

    async def zcount(self, k, lo, hi):
        return sum(1 for t in self.z.get(k, {}).values() if t >= lo)


class Orch:
    def _ver_key(self, slug):
        return f"ver:{slug}"

    def loading(self):
        return {"Myth Masks": 72.4}


def test_collect_counts_classes_and_warns(monkeypatch):
    now = time.time()
    r = StatusRedis()
    r.z[net.GG_KEY] = {**{f"b:{i}": now for i in range(200)}, **{f"w:{i}": now for i in range(30)},
                       "u:1": now, "u:2": now, "old": now, "b:gone": now - 400}
    r.z[net.GG_429_KEY] = {"x": now - 10}
    r.d["ver:Myth Masks"] = str(now - 720)            # копия 12 минут
    r.d["ver:Snoop Cigars"] = str(now - 60)
    r.d[status.BEAT_KEY] = {"at": str(now - 3), "rss": "154", "col:Myth Masks": str(now - 8),
                            "col:Snoop Cigars": str(now - 5)}
    monkeypatch.setattr(status.watches, "running", lambda t: [
        {"id": 7, "tool": "sniper", "collection": "Myth Masks"},
        {"id": 8, "tool": "model", "collection": "Snoop Cigars"}])
    s = asyncio.run(status.collect(r, Orch()))
    b = s["budget"]
    assert (b["bg"], b["watch"], b["user"], b["used"]) == (201, 30, 2, 233)   # «old» без класса — фон
    assert b["people_free"] == net.GG_USER_CAP - 233 and b["e429_hour"] == 1
    assert s["watches"][0]["copy_age"] >= 719 and s["watches"][1]["checked_age"] <= 6
    assert s["loading"] == [{"collection": "Myth Masks", "secs": 72}]
    assert s["system"]["watcher_mb"] == 154
    assert any("Myth Masks: копия 12 мин" in w for w in s["warnings"])
    assert any("429" in w for w in s["warnings"])
    assert not any("Snoop Cigars" in w for w in s["warnings"])
