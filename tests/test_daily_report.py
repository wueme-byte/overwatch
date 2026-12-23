"""Ежедневная сводка посетителей владельцу (bot/daily_report.py + stats.day_summary)."""
import asyncio
import json
from datetime import datetime

import pytest

import stats
from bot import daily_report

DAY = "2026-12-07"
OWNER = 111


def ts(day, hh):
    return int(datetime.strptime(f"{day} {hh}", "%Y-%m-%d %H:%M").replace(tzinfo=stats.KYIV).timestamp())


def ev(vid, event, col="", hh="10:00"):
    return {"t": ts(DAY, hh), "id": vid, "event": event, "collection": col}


@pytest.fixture
def db(tmp_path, monkeypatch):
    """Статистика в SQLite (stats.py) с одним днём посещений."""
    path = str(tmp_path / "stats.db")
    monkeypatch.setattr(stats, "DB_PATH", path)
    con = stats._connect(path)
    with con:
        con.executemany("INSERT INTO day_visitors (day, vid) VALUES (?, ?)",
                        [(DAY, v) for v in (f"tg:{OWNER}", "tg:2", "tg:3", "web:1.2.3.4")]
                        + [("2026-12-05", "tg:2"), ("2026-12-05", "tg:9")])
        events = [ev(f"tg:{OWNER}", "open"), ev("tg:2", "open"), ev("tg:2", "collection", "Myth Masks"),
                  ev("tg:2", "collection", "Myth Masks"), ev("tg:2", "open"), ev("tg:3", "open"),
                  ev("web:1.2.3.4", "open")]
        con.executemany("INSERT INTO visits (t, day, vid, event, collection) VALUES (?, ?, ?, ?, ?)",
                        [(e["t"], DAY, e["id"], e["event"], e["collection"]) for e in events])
        con.executemany("INSERT INTO users (vid, name, username, first_seen, last_seen) VALUES (?, ?, ?, ?, ?)",
                        [("tg:2", "Taras <b>", "taras", ts("2026-11-29", "10:00"), ts(DAY, "10:00")),
                         ("tg:3", "Anna", None, ts(DAY, "09:00"), ts(DAY, "10:00"))])
    con.close()
    return path


def test_summary_excludes_owner_and_marks_new(db):
    s = asyncio.run(stats.day_summary(DAY, {f"tg:{OWNER}"}))
    assert [v["id"] for v in s["visitors"]] == ["tg:2", "tg:3"]   # активный сверху, владельца нет
    assert s["visitors"][0]["opens"] == 2 and s["visitors"][0]["cols"] == {"Myth Masks": 2}
    assert [v["new"] for v in s["visitors"]] == [False, True]
    assert s["web"] == 1


def test_week_unique_counts_people_once(db):
    assert asyncio.run(stats.unique_tg_visitors(DAY, 7, {f"tg:{OWNER}"})) == 3


def test_message_text_and_escaping(db):
    text = asyncio.run(daily_report.build(DAY, OWNER))
    assert "Overwatch · 07.12" in text
    assert "Людей из Telegram: <b>2</b> (новых 1) · за 7 дней: 3" in text
    assert "@taras (Taras &lt;b&gt;) — заходов 2" in text and "Myth Masks×2" in text
    assert "Anna 🆕" in text and "только главная/поиск" in text
    assert "Из браузера: 1" in text
    assert "111" not in text


def test_empty_day():
    text = daily_report.format_summary(DAY, {"visitors": [], "web": 0}, 0)
    assert "Никто, кроме тебя, не заходил." in text and "браузера" not in text


def test_seconds_until_next_run():
    now = datetime(2026, 12, 8, 8, 30, tzinfo=stats.KYIV)
    assert daily_report.seconds_until(9, now) == 30 * 60
    assert daily_report.seconds_until(9, now.replace(hour=9, minute=0)) == 24 * 3600



def test_record_keeps_known_name_and_counts_day(tmp_path):
    """Запись посещения: имя из Telegram не затирается заходом без имени, first_seen не меняется."""
    path = str(tmp_path / "s.db")
    t1, t2 = ts(DAY, "10:00"), ts(DAY, "11:00")
    stats.record_sync("open", None, {"id": 5, "first_name": "Ann", "username": "ann"}, None, "UA", t1, path)
    stats.record_sync("collection", "Myth Masks", {"id": 5}, None, None, t2, path)
    s = stats.day_summary_sync(DAY, path=path)
    v = s["visitors"][0]
    assert (v["name"], v["username"], v["opens"], v["cols"], v["new"]) == ("Ann", "ann", 1, {"Myth Masks": 1}, True)
    con = stats._connect(path)
    assert con.execute("SELECT first_seen, last_seen FROM users").fetchone() == (t1, t2)


def test_events_per_day_are_capped(tmp_path, monkeypatch):
    path = str(tmp_path / "s.db")
    monkeypatch.setattr(stats, "MAX_EVENTS_PER_DAY", 3)
    for i in range(5):
        stats.record_sync("open", None, None, f"1.1.1.{i}", None, ts(DAY, "10:00"), path)
    con = stats._connect(path)
    assert con.execute("SELECT COUNT(*) FROM visits").fetchone()[0] == 3
    assert con.execute("SELECT COUNT(*) FROM day_visitors").fetchone()[0] == 5   # посетителей считаем всех


def test_cleanup_drops_old_days_and_people(tmp_path):
    path = str(tmp_path / "s.db")
    old, new = ts("2025-01-01", "10:00"), ts(DAY, "10:00")
    stats.record_sync("open", None, {"id": 1}, None, None, old, path)
    stats.record_sync("open", None, {"id": 2}, None, None, new, path)
    assert stats.cleanup(now=new, path=path) == 1
    con = stats._connect(path)
    assert [v for (v,) in con.execute("SELECT vid FROM users")] == ["tg:2"]


class OldRedis:
    """Статистика в Redis в старом формате (до 10.12.2026)."""
    data = {
        f"stats:visitors:{DAY}": {"tg:2", "web:1.2.3.4"},
        f"stats:log:{DAY}": [json.dumps(ev("tg:2", "open")), json.dumps(ev("tg:2", "collection", "Myth Masks"))],
        "stats:user:tg:2": {"name": "Taras", "username": "taras", "first_seen": str(ts("2026-11-29", "10:00")),
                            "last_seen": str(ts(DAY, "10:00"))},
    }

    async def scan_iter(self, match, count=None):
        prefix = match.rstrip("*")
        for k in list(self.data):
            if k.startswith(prefix):
                yield k

    async def smembers(self, k):
        return set(self.data[k])

    async def lrange(self, k, a, b):
        return list(self.data[k])

    async def hgetall(self, k):
        return dict(self.data[k])


def test_migration_from_redis_runs_once(tmp_path):
    path = str(tmp_path / "s.db")
    # после выкладки человек уже зашёл: запись есть, но first_seen из Redis — раньше
    stats.record_sync("open", None, {"id": 2}, None, None, ts("2026-12-10", "10:00"), path)
    moved = asyncio.run(stats.migrate_from_redis(OldRedis(), path))
    assert moved == {"visitors": 2, "visits": 2, "users": 1}
    assert asyncio.run(stats.migrate_from_redis(OldRedis(), path)) is None          # второй раз — ничего
    s = stats.day_summary_sync(DAY, path=path)
    v = s["visitors"][0]
    assert (v["name"], v["opens"], v["cols"], v["new"], s["web"]) == ("Taras", 1, {"Myth Masks": 1}, False, 1)
    con = stats._connect(path)
    assert con.execute("SELECT first_seen, last_seen FROM users").fetchone() == (
        ts("2026-11-29", "10:00"), ts("2026-12-10", "10:00"))


def test_steps_show_where_people_got(db):
    """15.12: кроме коллекций — Portfolio, Equipment, какой инструмент смотрел, BUY/SELL, какую слежку поставил."""
    con = stats._connect(stats.DB_PATH)
    with con:
        con.executemany("INSERT INTO visits (t, day, vid, event, collection) VALUES (?, ?, ?, ?, ?)",
                        [(ts(DAY, "10:05"), DAY, "tg:3", e, c) for e, c in
                         [("page", "equipment"), ("tool", "sniper"), ("tool", "sniper"), ("watch", "sniper"),
                          ("page", "portfolio"), ("trade", "buy")]])
    anna = next(v for v in stats.day_summary_sync(DAY)["visitors"] if v["id"] == "tg:3")
    assert stats.steps_text(anna["did"]) == "Equipment, смотрел Search Alert×2, поставил Search Alert, Portfolio, BUY"
    assert "↳ Equipment, смотрел Search Alert×2" in daily_report._row(anna)
    taras = next(v for v in stats.day_summary_sync(DAY)["visitors"] if v["id"] == "tg:2")
    assert taras["did"] == {} and "↳" not in daily_report._row(taras)


def test_portals_line():
    """15.12: сколько ушло запросов к Portals — хватает ли бесплатного тарифа."""
    from bot.daily_report import portals_line
    assert portals_line({}) is None
    assert portals_line({"n": 43200}) == "Portals: 43200 запросов (50% бесплатного лимита)"
    assert "«слишком часто» — 3 раз" in portals_line({"n": 10, "e429": 3})


def test_report_retries_when_telegram_times_out(monkeypatch):
    from telegram.error import TimedOut

    async def fake_build(day, admin_id):
        return "text"
    monkeypatch.setattr(daily_report, "build", fake_build)

    class FlakyBot:
        calls = 0

        async def send_message(self, *a, **kw):
            FlakyBot.calls += 1
            if FlakyBot.calls < 3:
                raise TimedOut()

    ok = asyncio.run(daily_report.send_report(FlakyBot(), 1, "2026-12-17", delays=(0, 0, 0)))
    assert ok and FlakyBot.calls == 3


def test_report_gives_up_after_all_attempts(monkeypatch):
    from telegram.error import TimedOut

    async def fake_build(day, admin_id):
        return "text"
    monkeypatch.setattr(daily_report, "build", fake_build)

    class DeadBot:
        async def send_message(self, *a, **kw):
            raise TimedOut()

    assert not asyncio.run(daily_report.send_report(DeadBot(), 1, "2026-12-17", delays=(0, 0)))
