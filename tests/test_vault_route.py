"""Vault в API: только свои (VAULT_USERS), запрос уходит кассиру вместе с подписью — номер человека кассир берёт из неё сам."""
import asyncio
import aiohttp
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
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


def test_open_to_everyone(calls, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 8)
    monkeypatch.setattr(route.settings, "VAULT_OPEN", True)
    asyncio.run(route.vault_me(route.Auth()))
    assert calls == [("/account", {"init_data": None})]


def test_no_telegram_no_vault(calls, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 0)
    with pytest.raises(HTTPException) as e:
        asyncio.run(route.vault_me(route.Auth()))
    assert e.value.status_code == 401


def test_owner_goes_to_cashier(calls, monkeypatch):
    monkeypatch.setattr(route.settings, "HQ_DEV_USER", 7)
    asyncio.run(route.vault_me(route.Auth()))
    asyncio.run(route.vault_withdraw(route.WithdrawBody(amount=10**9, to="UQx")))
    assert calls == [("/account", {"init_data": None}),
                     ("/withdraw", {"init_data": None, "amount": 10**9, "to": "UQx", "rid": ""})]


def test_offline_without_secret(monkeypatch):
    monkeypatch.setattr(route.settings, "VAULT_SECRET", "")
    with pytest.raises(HTTPException) as e:
        asyncio.run(route._cashier("/account", {"uid": 1}))
    assert e.value.status_code == 503


@pytest.mark.parametrize("answer", ["silent", "not json"])
def test_broken_cashier_is_offline_not_500(monkeypatch, answer):
    """24.12: кассир молчит или ответил не тем — «Vault is offline», а не ошибка 500."""
    async def handler(_req):
        if answer == "silent":
            await asyncio.sleep(5)
        return web.Response(text="{oops", content_type="application/json")

    async def run():
        app = web.Application()
        app.router.add_post("/account", handler)
        async with TestServer(app) as srv:
            monkeypatch.setattr(route.settings, "VAULT_SECRET", "s")
            monkeypatch.setattr(route.settings, "VAULT_URL", str(srv.make_url("")).rstrip("/"))
            real = aiohttp.ClientTimeout
            monkeypatch.setattr(route.aiohttp, "ClientTimeout", lambda total: real(total=0.2))
            await route._cashier("/account", {})
    with pytest.raises(HTTPException) as e:
        asyncio.run(run())
    assert e.value.status_code == 503 and e.value.detail == "Vault is offline"
