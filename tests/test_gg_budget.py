"""Общий учёт запросов к GetGems (net.gg_slot): фон не съедает лимит людей (11.12.2026)."""
import asyncio
from collections import deque

import pytest

import net


@pytest.fixture(autouse=True)
def fresh_budget(monkeypatch):
    monkeypatch.setattr(net, "_gg_sent", deque())
    monkeypatch.setattr(net, "_gg_bg_pause_until", 0.0)
    monkeypatch.setattr(net, "GG_BG_CAP", 3)
    monkeypatch.setattr(net, "GG_WATCH_CAP", 4)
    monkeypatch.setattr(net, "GG_USER_CAP", 5)


async def _bg_slot():
    net.gg_background.set(True)          # как в warm_loop / floor_loop
    await net.gg_slot()


def test_background_stops_at_its_cap_but_people_go_on():
    async def main():
        for _ in range(3):
            await asyncio.create_task(_bg_slot())
        assert net.gg_used() == 3
        blocked = asyncio.create_task(_bg_slot())       # 4-й фоновый — ждёт
        await asyncio.sleep(0.1)
        assert not blocked.done()
        await asyncio.wait_for(net.gg_slot(), 1)        # человек — проходит сразу
        await asyncio.wait_for(net.gg_slot(), 1)
        assert net.gg_used() == 5
        blocked.cancel()
    asyncio.run(main())


def test_people_wait_only_at_the_full_limit():
    async def main():
        for _ in range(5):
            await net.gg_slot()
        late = asyncio.create_task(net.gg_slot())
        await asyncio.sleep(0.1)
        assert not late.done()
        late.cancel()
    asyncio.run(main())


def test_429_pauses_background_not_people():
    async def main():
        net.gg_429()
        blocked = asyncio.create_task(_bg_slot())
        await asyncio.sleep(0.1)
        assert not blocked.done()                       # фон замер
        await asyncio.wait_for(net.gg_slot(), 1)        # человек — нет
        blocked.cancel()
    asyncio.run(main())


def test_old_requests_leave_the_window(monkeypatch):
    async def main():
        for _ in range(3):
            await asyncio.create_task(_bg_slot())
        monkeypatch.setattr(net, "GG_WINDOW", 0.05)     # окно прошло
        await asyncio.sleep(0.06)
        await asyncio.wait_for(asyncio.create_task(_bg_slot()), 1)
        assert net.gg_used() == 1
    asyncio.run(main())


async def _watch_slot():
    net.gg_watch.set(True)               # как в watch_loop
    await net.gg_slot()


def test_watch_stops_before_people_and_background_before_watch():
    """13.12.2026: фон до 3, слежка до 4, люди до 5 — людям всегда остаётся место."""
    async def main():
        for _ in range(3):
            await asyncio.create_task(_bg_slot())
        bg_blocked = asyncio.create_task(_bg_slot())
        await asyncio.wait_for(asyncio.create_task(_watch_slot()), 1)   # слежка идёт сверх фона
        watch_blocked = asyncio.create_task(_watch_slot())
        await asyncio.sleep(0.1)
        assert not bg_blocked.done() and not watch_blocked.done()
        await asyncio.wait_for(net.gg_slot(), 1)                       # человек — проходит
        assert net.gg_used() == 5
        bg_blocked.cancel()
        watch_blocked.cancel()
    asyncio.run(main())


def test_background_inside_watch_counts_as_background():
    """Полная загрузка из слежки помечена фоном — она уступает и слежке, и людям."""
    async def main():
        net.gg_watch.set(True)
        net.gg_background.set(True)
        for _ in range(3):
            await net.gg_slot()
        late = asyncio.create_task(net.gg_slot())
        await asyncio.sleep(0.1)
        assert not late.done()
        late.cancel()
    asyncio.run(main())


def test_watch_does_not_stand_still_when_the_limit_is_full():
    """23.12.2026: лимит занят — слежке GGBusy сразу, фон по-прежнему ждёт."""
    async def main():
        net.gg_watch.set(True)
        net.gg_patience.set(2.0)
        for _ in range(4):
            await net.gg_slot()
        with pytest.raises(net.GGBusy):
            await asyncio.wait_for(net.gg_slot(), 1)
        bg = asyncio.create_task(_bg_slot())
        await asyncio.sleep(0.1)
        assert not bg.done()
        bg.cancel()
    asyncio.run(main())
