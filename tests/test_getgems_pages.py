"""Страница GetGems с повтором: одна неудача не выбрасывает всю загрузку (23.12.2026)."""
import asyncio

import aiohttp
import pytest
from yarl import URL

import net
from fetchers import getgems


class Resp:
    def __init__(self, status):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def raise_for_status(self):
        if self.status >= 400:
            info = aiohttp.RequestInfo(URL("https://x"), "GET", {}, URL("https://x"))
            raise aiohttp.ClientResponseError(info, (), status=self.status)

    async def json(self):
        return {"response": {"items": [{"address": "a"}], "cursor": None}}


class Session:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0

    def get(self, *a, **kw):
        self.calls += 1
        x = self.answers.pop(0)
        if isinstance(x, Exception):
            raise x
        return Resp(x)


def page(session, patience=None):
    async def main():
        net.gg_patience.set(patience)
        return await getgems.GetGemsClient(session).first_page("EQcol")
    return asyncio.run(main())


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    async def slot():
        return None
    monkeypatch.setattr(net, "gg_slot", slot)
    monkeypatch.setattr(net, "gg_429", lambda: None)
    monkeypatch.setattr(getgems, "WAIT_429", (0, 0))
    monkeypatch.setattr(getgems, "WAIT_FAIL", (0, 0))


def test_failures_are_retried():
    s = Session(502, TimeoutError(), 429, 429, 200)
    assert page(s) == [{"address": "a"}] and s.calls == 5


@pytest.mark.parametrize("answers, calls", [([502] * 5, 3), ([429] * 5, 3), ([402] * 5, 1)])
def test_gives_up(answers, calls):
    s = Session(*answers)
    with pytest.raises(aiohttp.ClientResponseError):
        page(s)
    assert s.calls == calls


def test_watch_does_not_retry():
    s = Session(502, 200)
    with pytest.raises(aiohttp.ClientResponseError):
        page(s, patience=2.0)
    assert s.calls == 1
