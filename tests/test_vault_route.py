"""Vault в API: только свои (VAULT_USERS), запрос уходит кассиру с id из подписи, не из тела."""
import asyncio
import pytest
from fastapi import HTTPException
import routes.vault as route


@pytest.fixture
def calls(monkeypatch):
    sent = []

    async def fake(path, payload):
        sent.append((path, payload))
        return {"ok": True}
    monkeypatch.setattr(route, "_cashier", fake)
    monkeypatch.setattr(route.settings, "VAULT_USERS", frozenset({7}))
    return sent


def test_stranger_is_refused(calls, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 8)
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.vault_me(route.Auth()))
    assert e.value.status_code == 403 and calls == []


def test_no_telegram_no_vault(calls, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 0)
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.vault_me(route.Auth()))
    assert e.value.status_code == 401


def test_owner_goes_to_cashier(calls, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    asyncio.run(route.vault_me(route.Auth()))
    asyncio.run(route.vault_withdraw(route.WithdrawBody(amount=10**9, to="UQx")))
    assert calls == [("/account", {"uid": 7}), ("/withdraw", {"uid": 7, "amount": 10**9, "to": "UQx"})]


def test_offline_without_secret(monkeypatch):
    monkeypatch.setattr(route.settings, "VAULT_SECRET", "")
    with pytest.raises(HTTPException) as e:
        asyncio.run(route._cashier("/account", {"uid": 1}))
    assert e.value.status_code == 503
