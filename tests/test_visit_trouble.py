"""«Не сохранилось в облако» от приложения: только строка в журнал, в статистику посещений не попадает."""
import asyncio
import logging
from types import SimpleNamespace

import pytest

from routes import visits

REQ = SimpleNamespace(headers={}, client=None)


@pytest.mark.parametrize("what,logged", [("cloud_full", 1), ("cloud_failed", 1), ("что угодно", 0), (None, 0)])
def test_trouble_goes_to_log_only(what, logged, monkeypatch, caplog):
    async def record(*a):
        raise AssertionError("в статистику не пишем")
    monkeypatch.setattr(visits, "record_visit", record)
    with caplog.at_level(logging.WARNING, logger="api"):
        assert asyncio.run(visits.visit(visits.Visit(event="trouble", collection=what), REQ)) == {"ok": True}
    assert len(caplog.records) == logged
