"""Прошлые продажи GetGems (sales_gg_past.py): листаем назад, не мешаем людям, продолжаем с того же места."""
import json
import time

import pytest

import sales
import sales_gg_past as past
from tests.test_strike import sync

NAMES = {"EQcol": "Loot Bags"}


def event(n, ago_days, **sale):
    return {"address": f"EQ{n}", "name": f"Loot Bag #{n}", "collectionAddress": "EQcol",
            "timestamp": int((time.time() - ago_days * sales.DAY) * 1000),
            "typeData": {"type": "sold", "price": "14", "currency": "TON", **sale}}


class Redis:
    def __init__(self):
        self.d = {}

    async def get(self, k):
        return self.d.get(k)

    async def set(self, k, v):
        self.d[k] = v


@pytest.fixture
def gg(monkeypatch):
    pages = {None: ([event(1, 1), event(2, 2, saleDescription={"type": "telemintAuction"}), event(3, 2, currency="USDT"),
                     {**event(4, 2), "collectionAddress": "EQother"}], "c1"),
             "c1": ([event(5, 29), event(6, 31)], "c2")}
    asked = []

    async def call(method, path, params=None, json=None):
        if method == "GET":
            asked.append(params.get("after"))
            items, cursor = pages[params.get("after")]
            return {"items": items, "cursor": cursor}
        return {"items": [{"address": a, "attributes": [{"traitType": "Model", "value": "Aero"}]} for a in json["addressList"]]}
    monkeypatch.setattr(past.getgems, "_call", call)
    return asked


@sync
async def test_goes_back_to_the_limit_and_stops(gg):
    r = Redis()
    assert await past.step(r, NAMES) and await past.step(r, NAMES)
    assert not await past.step(r, NAMES)                       # дошли до 30 дней
    assert gg == [None, "c1"]
    assert [(s.number, s.market, s.model) for s in sales.last("Loot Bags")] == \
        [(1, "GetGems", "Aero"), (2, "Fragment", "Aero"), (5, "GetGems", "Aero")]
    assert json.loads(r.d[past.KEY])["n"] == 3


@sync
async def test_failed_page_is_asked_again(gg, monkeypatch):
    r, call = Redis(), past.getgems._call

    async def broken(method, path, **kw):
        if method == "POST":
            raise TimeoutError
        return await call(method, path, **kw)
    monkeypatch.setattr(past.getgems, "_call", broken)
    with pytest.raises(TimeoutError):
        await past.step(r, NAMES)
    assert r.d == {} and sales.last("Loot Bags") == []         # место не сдвинулось
