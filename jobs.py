"""Одна работа на ключ: если такая же уже идёт — все ждут её же, а не запускают вторую.

Так устроены загрузка коллекции (orchestrator), история GetGems (live), первая страница
(firstpage), сборка картинок (sprites) и сбор редкости (rarity). Раньше в каждом месте была
своя копия этих строк (04.12.2026). Заодно по окончании из списка убирается именно
эта задача, а не ключ: если по ключу уже успела стартовать новая, её запись не теряется.
"""
import asyncio
import logging


def start_once(jobs: dict, key, make, log: logging.Logger | None = None, what: str = "") -> asyncio.Task:
    """Задача по ключу: уже идёт — та же, иначе новая make(). log — записать, если упала
    (для фоновых задач, которые никто не ждёт: иначе ошибка пропала бы молча)."""
    task = jobs.get(key)
    if task is not None and not task.done():
        return task
    task = asyncio.ensure_future(make())
    jobs[key] = task

    def done(t: asyncio.Task) -> None:
        if jobs.get(key) is t:
            jobs.pop(key)
        if log and not t.cancelled() and t.exception():
            log.warning(f"{what or key} упала: {t.exception()}")
    task.add_done_callback(done)
    return task
