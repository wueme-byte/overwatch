"""Технические работы: /access открыт всем без MAINTENANCE, при нём — только своим и по подписи."""
import asyncio
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from routes import access as route

TOKEN = "123:test"


def signed(user_id: int) -> str:
    pairs = {"auth_date": str(int(time.time())), "user": json.dumps({"id": user_id, "first_name": "A"})}
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)


@pytest.fixture
def s(monkeypatch):
    monkeypatch.setattr(route.settings, "BOT_TOKEN", TOKEN)
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 0)
    monkeypatch.setattr(route.settings, "MAINTENANCE_USERS", frozenset({7}))
    return route.settings


def ask(init_data=None):
    return asyncio.run(route.access(route.AccessRequest(init_data=init_data)))


def test_open_to_all_without_maintenance(s, monkeypatch):
    monkeypatch.setattr(s, "MAINTENANCE", False)
    assert ask()["open"] and ask(signed(99))["open"]


def test_maintenance_only_owner(s, monkeypatch):
    monkeypatch.setattr(s, "MAINTENANCE", True)
    assert ask(signed(7))["open"]
    assert not ask(signed(99))["open"]
    assert not ask()["open"]
    forged = signed(7).replace("first_name", "first_nam")      # подпись не сходится
    assert not ask(forged)["open"]
