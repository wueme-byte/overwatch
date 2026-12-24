"""Счётчик переходов к покупке (clicks.py, routes/clicks.py), 14.12.2026."""
import asyncio

import pytest
from fastapi import HTTPException
from urllib.parse import parse_qs, urlsplit

import alert_compose
import clicks
import stats
from config import tuning
from routes import clicks as route
from tests.test_watches import W, lot


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(stats, "DB_PATH", str(tmp_path / "stats.db"))


def test_only_market_links_can_be_followed():
    assert clicks.safe_target("https://t.me/mrkt/app?startapp=abc")
    assert clicks.safe_target("https://getgems.io/nft/EQx")
    assert clicks.safe_target("https://fragment.com/gift/plushpepe-1")
    for bad in ("http://t.me/x", "https://evil.example/x", "javascript:alert(1)", "https://t.me@evil.example/",
                "https://getgems.io.evil.example/x", ""):
        assert not clicks.safe_target(bad), bad


def test_counts_by_market_and_source(db):
    clicks.record_sync("app", "MRKT", "Myth Masks", "tg:1")
    clicks.record_sync("bot", "MRKT", "Myth Masks", "tg:2")
    clicks.record_sync("bot", "Portals", "Lol Pops", "tg:1")
    clicks.record_sync("bot", "Weird", "Lol Pops", "")
    s = clicks.summary_sync()
    assert s["today"]["total"] == 4 and s["today"]["people"] == 2
    assert s["all"]["by_market"] == {"MRKT": 2, "Portals": 1, "other": 1}
    assert s["week"]["by_source"] == {"app": 1, "bot": 3}


def test_go_redirects_and_counts(db, monkeypatch):
    monkeypatch.setattr(route.watches, "get", lambda wid: {"user_id": 7})
    r = asyncio.run(route.go(u="https://t.me/mrkt/app?startapp=x", m="MRKT", c="Myth Masks", w=5))
    assert r.status_code == 302 and r.headers["location"] == "https://t.me/mrkt/app?startapp=x"
    assert clicks.summary_sync()["today"]["by_source"] == {"bot": 1}
    with pytest.raises(HTTPException):
        asyncio.run(route.go(u="https://evil.example", m="", c="", w=0))


def test_bot_button_goes_through_us_only_when_enabled(make_listing, monkeypatch):
    a = lot(make_listing, "a", "10")
    monkeypatch.setattr(alert_compose.settings, "ADMIN_CHAT_ID", 1, raising=False)
    monkeypatch.setattr(tuning, "CLICKS_ALL", 0)
    url = alert_compose._buttons({**W(user_id=7), "lang": "en"}, a)["inline_keyboard"][0][0]["url"]
    assert url == a.listing_url                                    # не владелец — прямая ссылка, как раньше
    owner = alert_compose._buttons({**W(user_id=1), "lang": "en"}, a)["inline_keyboard"][0][0]["url"]
    q = parse_qs(urlsplit(owner).query)
    assert owner.startswith(tuning.PUBLIC_API_URL + "/go?") and q["u"] == [a.listing_url] and q["m"] == ["Portals"]
    monkeypatch.setattr(tuning, "CLICKS_ALL", 1)
    assert alert_compose._buttons({**W(user_id=7), "lang": "en"}, a)["inline_keyboard"][0][0]["url"].startswith(tuning.PUBLIC_API_URL)


def test_opens_are_counted_per_tool(tmp_path):
    p = str(tmp_path / "s.db")
    clicks.record_sync("bot", "MRKT", "Myth Masks", "tg:7", "rares", now=1000, path=p)
    clicks.record_sync("app", "MRKT", "Myth Masks", now=1000, path=p)
    assert clicks.by_tool_sync(0, path=p) == {"rares": 1} and clicks.by_tool_sync(2000, path=p) == {}
