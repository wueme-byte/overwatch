"""Тихие часы и утренняя сводка (quiet.py), 14.12.2026."""
import asyncio
from datetime import datetime, UTC

import quiet
import watches

KYIV = 120   # минут к UTC


def at(h, m=0):
    """Момент, когда в Киеве h:m (14.12.2026)."""
    return datetime(2026, 12, 14, h, m, tzinfo=UTC).timestamp() - KYIV * 60


def test_quiet_window_wraps_midnight():
    p = {"quiet_on": 1, "quiet_from": 23, "quiet_to": 8, "tz_min": KYIV}
    assert quiet.in_quiet(p, at(23, 30)) and quiet.in_quiet(p, at(3)) and not quiet.in_quiet(p, at(8))
    assert not quiet.in_quiet(p, at(12)) and not quiet.in_quiet({**p, "quiet_on": 0}, at(3))
    day = {"quiet_on": 1, "quiet_from": 9, "quiet_to": 18, "tz_min": KYIV}
    assert quiet.in_quiet(day, at(10)) and not quiet.in_quiet(day, at(20))


def test_morning_summary_once(tmp_path, monkeypatch):
    monkeypatch.setattr(watches, "DB_PATH", str(tmp_path / "q.db"))
    w = watches.add(7, "Myth Masks", [], [], list(watches.MARKETS), "any", None, lang="ru")
    watches.set_prefs(7, True, 23, 8, KYIV)
    watches.log_hits(w["id"], 7, [("Myth Mask #1", 5.0, "MRKT", "https://t.me/x")], at(2))
    watches.log_hits(w["id"], 7, [("Myth Mask #2", 6.0, "Portals", "https://t.me/y")], at(20))   # после конца тишины — не в счёт
    sent = []

    async def send(chat, text):
        sent.append((chat, text))
        return True
    assert asyncio.run(quiet.morning(send, at(7, 30))) == 0          # ещё ночь
    assert asyncio.run(quiet.morning(send, at(8, 5))) == 1
    assert "За ночь нашли: 1" in sent[0][1] and "Myth Mask #1" in sent[0][1] and "#2" not in sent[0][1]
    assert asyncio.run(quiet.morning(send, at(8, 20))) == 0          # сегодня уже слали
