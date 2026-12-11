"""Общее для походов во внешние сервисы (GetGems, t.me, changes.tg, CoinGecko).

* GETGEMS_API, gg_headers() — адрес публичного API GetGems и заголовки с нашим ключом.
  Раньше адрес был объявлен в 5 файлах, а заголовок собирался в 6 местах (04.12.2026).
* BROWSER_UA — подпись браузера: t.me и CDN картинок без неё отвечают хуже.
* session() — ОДНА HTTP-сессия aiohttp на весь процесс. Раньше каждый запрос открывал
  свою: заново соединение и TLS — лишние десятки мс на каждый живой опрос.
  Сессия привязана к циклу событий: если цикл другой (тесты, отдельный скрипт),
  создаётся новая. close() — при остановке API (lifespan) и в конце скриптов.
* gg_slot() / gg_429() — ОБЩИЙ учёт запросов к GetGems (11.12.2026). Лимит GetGems —
  400 запросов за 5 минут на весь сервер, а ходят к нему несколько мест сразу. Раньше
  подогрев (warm.py) один выбирал весь лимит (~420 страниц за пару минут), и запросы
  людей получали 429 — экран коллекции висел до 1.5 мин. Теперь фон (подогрев, флор;
  помечается gg_background) тратит не больше GG_BG_CAP за окно, остальное — людям;
  после 429 фон ещё и замирает на GG_BG_PAUSE секунд.
"""
import asyncio
import contextvars
import time
from collections import deque

import aiohttp

from config.settings import settings

GETGEMS_API = "https://api.getgems.io/public-api/v1"
BROWSER_UA = {"User-Agent": "Mozilla/5.0"}

_session: aiohttp.ClientSession | None = None
_loop: asyncio.AbstractEventLoop | None = None


def gg_headers(api_key: str | None = None) -> dict:
    """Заголовки для API GetGems; ключ по умолчанию — из настроек."""
    key = settings.GETGEMS_API_KEY if api_key is None else api_key
    h = {"Accept": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    return h


def session() -> aiohttp.ClientSession:
    """Общая сессия (создаётся при первом обращении внутри работающего цикла событий)."""
    global _session, _loop
    loop = asyncio.get_running_loop()
    if _session is None or _session.closed or _loop is not loop:
        _session = aiohttp.ClientSession()
        _loop = loop
    return _session


async def close() -> None:
    global _session
    if _session is not None and not _session.closed:
        await _session.close()
    _session = None


# --- общий учёт запросов к GetGems -------------------------------------------------------
GG_WINDOW = 300      # окно лимита GetGems, с
GG_USER_CAP = 380    # люди: почти весь лимит (небольшой запас на неточность нашего окна)
GG_BG_CAP = 240      # фон останавливается здесь — ~140 запросов за 5 мин всегда остаются людям
GG_BG_PAUSE = 60     # после 429 фон молчит столько секунд

# True — запрос делает фоновая задача. Ставится один раз в начале её цикла
# (warm_loop, floor_loop) и сам переходит во все её вложенные задачи.
gg_background: contextvars.ContextVar[bool] = contextvars.ContextVar("gg_background", default=False)

_gg_sent: deque[float] = deque()   # моменты отправленных запросов за последнее окно
_gg_bg_pause_until = 0.0


async def gg_slot() -> None:
    """Дождаться права на один запрос к GetGems (вызывать прямо перед запросом)."""
    bg = gg_background.get()
    cap = GG_BG_CAP if bg else GG_USER_CAP
    while True:
        now = time.monotonic()
        while _gg_sent and now - _gg_sent[0] >= GG_WINDOW:
            _gg_sent.popleft()
        if bg and now < _gg_bg_pause_until:
            wait = _gg_bg_pause_until - now
        elif len(_gg_sent) >= cap:
            wait = GG_WINDOW - (now - _gg_sent[len(_gg_sent) - cap])
        else:
            _gg_sent.append(now)
            return
        await asyncio.sleep(min(max(wait, 0.05), 5))   # не дольше 5 с — потом пересчёт


def gg_429() -> None:
    """GetGems ответил 429: фон замирает на GG_BG_PAUSE, людей не задерживаем."""
    global _gg_bg_pause_until
    _gg_bg_pause_until = max(_gg_bg_pause_until, time.monotonic() + GG_BG_PAUSE)


def gg_used() -> int:
    """Сколько запросов к GetGems ушло за последнее окно (для проверок и логов)."""
    now = time.monotonic()
    return sum(1 for t in _gg_sent if now - t < GG_WINDOW)
