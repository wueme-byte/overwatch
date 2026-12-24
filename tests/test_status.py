"""Экран состояния (status.py, routes/status.py): только владельцу; сбор — из Redis (13.12.2026)."""
import asyncio
import time

import pytest
from fastapi import HTTPException

import mirror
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

    async def zrangebyscore(self, k, lo, hi, withscores=False):
        rows = [(m, t) for m, t in self.z.get(k, {}).items() if t >= lo]
        return rows if withscores else [m for m, _ in rows]

    async def hmget(self, k, fields):
        return [(self.d.get(k) or {}).get(f) for f in fields]

    async def zcount(self, k, lo, hi):
        return sum(1 for t in self.z.get(k, {}).values() if t >= lo)


    async def hlen(self, k):
        return len(self.d.get(k) or {})


class Orch:
    def ver_key(self, slug):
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
    monkeypatch.setattr(status.watches, "overview", lambda t: {"running": 2})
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



def test_stream_replaces_copy_age_warning(monkeypatch):
    """24.12: на потоке возраст копии не беда; поток встал — беда одна на коллекцию, не на каждую слежку."""
    now, r = time.time(), StatusRedis()
    monkeypatch.setattr(status.settings, "UPDATES_LIVE", True)
    for c in ("A", "B"):
        r.d[f"ver:{c}"] = str(now - 1200)
    r.d[mirror.LOTS.format("A")], r.d[mirror.NEW.format("A")] = "x", {"": "1"}      # B ещё качаем целиком
    r.d[status.BEAT_KEY] = {"at": str(now), "col:A": str(now), "col:B": str(now)}
    monkeypatch.setattr(status.watches, "running", lambda t: [
        {"id": i, "tool": t_, "collection": c} for i, (t_, c) in enumerate([("rares", "A"), ("model", "A"), ("rares", "B")])])
    monkeypatch.setattr(status.watches, "overview", lambda t: {"running": 3})

    async def ask():
        await mirror.count_load(r, 130)
        await mirror.count_load(r, 0)
        return await status.collect(r, Orch())
    r.d[mirror.CAUGHT] = str(int(now * 1000))
    s = asyncio.run(ask())
    assert [w["live"] for w in s["watches"]] == [True, True, False]
    assert [w for w in s["warnings"] if "копия" in w] == ["B: копия 20 мин — уведомления опаздывают"]
    assert (s["mirror"]["saved"], s["mirror"]["loads"], s["mirror"]["full"], s["mirror"]["cols"]) == (130, 1, 1, ["A"])
    r.d[mirror.CAUGHT] = str(int((now - 200) * 1000))
    s = asyncio.run(ask())
    assert not any(w["live"] for w in s["watches"])
    assert sum("копия" in w for w in s["warnings"]) == 2 and any("поток" in w and "отстал" in w for w in s["warnings"])


def test_people_now_and_overwatches(monkeypatch, tmp_path):
    """15.12: на «Пульте» — кто сейчас в Overwatch (presence) и все инструменты людей разом."""
    import presence
    import watches
    now = time.time()
    r = StatusRedis()
    r.z[presence.KEY] = {"tg:1": now - 10, "tg:2": now - 40, "web:1.2.3.4": now - 5, "tg:3": now - 300}   # tg:3 ушёл
    r.d[presence.WHERE_KEY] = {"tg:1": "search · Hoarse Horses", "tg:2": "portfolio", "web:1.2.3.4": "home"}
    monkeypatch.setattr(status.stats, "users_sync", lambda vids: {"tg:1": {"name": "Ann", "username": "ann"}})
    monkeypatch.setattr(status.settings, "ADMIN_CHAT_ID", 1)
    p = asyncio.run(status._people(r, now))
    assert p["now"] == 3 and p["web"] == 1
    assert p["tg"][0] == {"name": "Ann", "username": "ann", "me": True, "where": "search · Hoarse Horses", "ago": 10}
    assert p["tg"][1]["where"] == "portfolio" and p["tg"][1]["name"] == ""
    # инструменты: работают / выключены / на паузе, по инструментам, у скольких все места заняты
    db = str(tmp_path / "w.db")
    for i in range(watches.MAX_PER_USER):
        watches.add(7, f"Col {i}", [], [], list(watches.MARKETS), "any", None, tool="sniper" if i else "arb", path=db)
    w = watches.add(8, "Myth Masks", [], [], list(watches.MARKETS), "any", None, tool="model", path=db)
    watches.set_active(w["id"], 8, False, path=db)
    o = watches.overview(now, path=db)
    assert (o["total"], o["running"], o["off"], o["people"], o["people_running"], o["full"]) == (6, 5, 1, 2, 1, 1)
    assert o["by_tool"] == {"arb": 1, "sniper": 4}


def test_where_is_cleaned():
    import presence
    assert presence.where_of("search", " Hoarse Horses ") == "search · Hoarse Horses"
    assert presence.where_of("portfolio", "x") == "portfolio" and presence.where_of("<script>", None) == "app"
