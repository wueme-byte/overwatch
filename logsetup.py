"""Единая настройка логов (В8): время, уровень и источник в каждой строке.

Уровень задаётся переменной LOG_LEVEL (по умолчанию INFO). DEBUG показывает и мелочи
(каждую пачку лотов GetGems, каждую страницу Fragment).
"""
import logging
import time
import os


class _NoSync(logging.Filter):
    """Снайпер отмечается раз в 2 с — 43 тысячи одинаковых строк в сутки; ошибки оставляем."""

    def filter(self, r: logging.LogRecord) -> bool:
        return not ("/internal/number-sniper/sync" in (msg := r.getMessage()) and msg.rstrip().endswith("200"))


def setup_logging() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)-7s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # httpx (через него ходят pyfragment и бот) пишет КАЖДЫЙ запрос, вместе со служебными
    # параметрами сессии Fragment в адресе — это шум и лишнее в логах
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").addFilter(_NoSync())


RARELY_EVERY = 600
_told: dict[tuple[str, str], float] = {}


def rarely(log: logging.Logger, what: str, e: BaseException) -> None:
    """Сбой, который мы переживаем молча (вернём пусто, спросим позже): одна строка в лог раз
    в 10 минут — видно, что он есть, а тысяча одинаковых подряд лог не забьёт."""
    now = time.monotonic()
    if now - _told.get((log.name, what), -RARELY_EVERY) >= RARELY_EVERY:
        _told[(log.name, what)] = now
        log.warning(f"{what}: {type(e).__name__}: {str(e)[:120]}")
