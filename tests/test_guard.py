"""Сервер отвечает только нашему приложению; предел холодных загрузок на адрес (13.12.2026, п.7)."""
import asyncio

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import catalog


class SetRedis:
    def __init__(self):
        self.sets = {}

    def pipeline(self):
        return _Pipe(self)

    async def srem(self, key, value):
        self.sets.get(key, set()).discard(value)


class _Pipe:
    def __init__(self, r):
        self.r, self.ops = r, []

    def sadd(self, key, value):
        self.ops.append(("sadd", key, value))

    def expire(self, key, ttl, nx=False):
        self.ops.append(("expire", key, ttl))

    def scard(self, key):
        self.ops.append(("scard", key))

    async def execute(self):
        out = []
        for op in self.ops:
            if op[0] == "sadd":
                self.r.sets.setdefault(op[1], set()).add(op[2])
                out.append(1)
            elif op[0] == "expire":
                out.append(True)
            else:
                out.append(len(self.r.sets.get(op[1], set())))
        return out


@pytest.fixture
def cold(monkeypatch):
    r = SetRedis()
    copies = {"Warm One"}

    async def has_copy(name):
        return name in copies
    monkeypatch.setattr(catalog, "redis", r)
    monkeypatch.setattr(catalog.orchestrator, "has_copy", has_copy)
    token = catalog.client_ip.set("1.2.3.4")
    yield r
    catalog.client_ip.reset(token)


def test_cold_loads_are_capped_per_address(cold):
    for i in range(catalog.COLD_PER_IP):
        asyncio.run(catalog._cold_guard(f"Cold {i}"))
    asyncio.run(catalog._cold_guard("Cold 0"))             # та же коллекция снова — не в счёт
    asyncio.run(catalog._cold_guard("Warm One"))           # уже загруженная — без предела
    with pytest.raises(HTTPException) as e:
        asyncio.run(catalog._cold_guard("Cold 99"))
    assert e.value.status_code == 429
    assert "Cold 99" not in cold.sets["cold:1.2.3.4"]       # отказ место не занимает


def test_other_address_has_its_own_limit(cold):
    for i in range(catalog.COLD_PER_IP):
        asyncio.run(catalog._cold_guard(f"Cold {i}"))
    catalog.client_ip.set("5.6.7.8")
    asyncio.run(catalog._cold_guard("Cold 99"))            # другой человек — свои 10


def test_cors_only_for_our_app(monkeypatch):
    import api

    class Ok:
        async def ping(self):
            return True
    monkeypatch.setattr(api, "redis", Ok())
    client = TestClient(api.app)
    ours = client.get("/health", headers={"Origin": "https://overwatchgifts.help"})
    assert ours.headers.get("access-control-allow-origin") == "https://overwatchgifts.help"
    dev = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert dev.headers.get("access-control-allow-origin") == "http://localhost:5173"
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers
