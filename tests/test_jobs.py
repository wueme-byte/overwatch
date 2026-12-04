import asyncio
import logging

from jobs import start_once


def test_same_key_runs_once():
    """Пока работа идёт, второй вызов получает ту же задачу; после — запись убрана."""
    calls = []

    async def work():
        calls.append(1)
        await asyncio.sleep(0.01)
        return 42

    async def main():
        jobs = {}
        a = start_once(jobs, "k", work)
        b = start_once(jobs, "k", work)
        assert a is b
        assert await a == 42
        await asyncio.sleep(0)                 # колбэк завершения
        assert jobs == {}
    asyncio.run(main())
    assert calls == [1]


def test_done_removes_only_itself():
    """Старая задача, завершаясь, не удаляет запись о новой по тому же ключу."""
    async def main():
        jobs = {}
        old = start_once(jobs, "k", lambda: asyncio.sleep(0))
        await old                              # завершилась, но колбэк ещё не отработал
        new = start_once(jobs, "k", lambda: asyncio.sleep(0.05))
        assert new is not old
        await asyncio.sleep(0)                 # отрабатывает колбэк старой
        assert jobs.get("k") is new
        await new
    asyncio.run(main())


def test_background_failure_is_logged(caplog):
    async def boom():
        raise RuntimeError("нет сети")

    async def main():
        t = start_once({}, "k", boom, log=logging.getLogger("T"), what="Загрузка X")
        await asyncio.gather(t, return_exceptions=True)
        await asyncio.sleep(0)
    with caplog.at_level(logging.WARNING):
        asyncio.run(main())
    assert "Загрузка X упала: нет сети" in caplog.text
