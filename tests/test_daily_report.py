"""Ежедневная сводка посетителей владельцу (bot/daily_report.py + stats.day_summary)."""
import asyncio
import json
from datetime import datetime

import stats
from bot import daily_report

DAY = "2026-12-07"
OWNER = 111


def ts(day, hh):
    return int(datetime.strptime(f"{day} {hh}", "%Y-%m-%d %H:%M").replace(tzinfo=stats.KYIV).timestamp())


class StatsRedis:
    """Подмена Redis только с тем, что читает счётчик."""
    def __init__(self, sets, logs, users):
        self.sets, self.logs, self.users = sets, logs, users

    async def smembers(self, k):
        return set(self.sets.get(k, ()))

    async def lrange(self, k, a, b):
        return [json.dumps(e) for e in self.logs.get(k, [])]

    async def hgetall(self, k):
        return dict(self.users.get(k, {}))


def ev(vid, event, col="", hh="10:00"):
    return {"t": ts(DAY, hh), "id": vid, "event": event, "collection": col}


def make_redis():
    return StatsRedis(
        sets={f"stats:visitors:{DAY}": {f"tg:{OWNER}", "tg:2", "tg:3", "web:1.2.3.4"},
              "stats:visitors:2026-12-05": {"tg:2", "tg:9"}},
        logs={f"stats:log:{DAY}": [
            ev(f"tg:{OWNER}", "open"), ev("tg:2", "open"), ev("tg:2", "collection", "Myth Masks"),
            ev("tg:2", "collection", "Myth Masks"), ev("tg:2", "open"), ev("tg:3", "open"),
            ev("web:1.2.3.4", "open")]},
        users={"stats:user:tg:2": {"name": "Taras <b>", "username": "taras", "first_seen": ts("2026-11-29", "10:00")},
               "stats:user:tg:3": {"name": "Anna", "first_seen": ts(DAY, "09:00")}})


def test_summary_excludes_owner_and_marks_new():
    s = asyncio.run(stats.day_summary(make_redis(), DAY, {f"tg:{OWNER}"}))
    assert [v["id"] for v in s["visitors"]] == ["tg:2", "tg:3"]   # активный сверху, владельца нет
    assert s["visitors"][0]["opens"] == 2 and s["visitors"][0]["cols"] == {"Myth Masks": 2}
    assert [v["new"] for v in s["visitors"]] == [False, True]
    assert s["web"] == 1


def test_week_unique_counts_people_once():
    assert asyncio.run(stats.unique_tg_visitors(make_redis(), DAY, 7, {f"tg:{OWNER}"})) == 3


def test_message_text_and_escaping():
    text = asyncio.run(daily_report.build(make_redis(), DAY, OWNER))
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

