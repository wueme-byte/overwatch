"""rarely: сбой, который переживаем молча, виден в логе — но не тысячей одинаковых строк."""
import logging

import logsetup


def test_rarely_tells_once_per_period(monkeypatch, caplog):
    monkeypatch.setattr(logsetup, "_told", {})
    now = [1000.0]
    monkeypatch.setattr(logsetup.time, "monotonic", lambda: now[0])
    log = logging.getLogger("t")
    with caplog.at_level(logging.WARNING):
        for _ in range(5):
            logsetup.rarely(log, "продажи", ValueError("нет связи"))
        logsetup.rarely(log, "другое", ValueError("x"))
        assert len(caplog.records) == 2 and "продажи: ValueError: нет связи" in caplog.text
        now[0] += logsetup.RARELY_EVERY + 1
        logsetup.rarely(log, "продажи", ValueError("опять"))
    assert len(caplog.records) == 3
