"""Общее для походов во внешние сервисы (GetGems, t.me, changes.tg, CoinGecko).

* GETGEMS_API, gg_headers() — адрес публичного API GetGems и заголовки с нашим ключом.
  Раньше адрес был объявлен в 5 файлах, а заголовок собирался в 6 местах (04.12.2026).
* BROWSER_UA — подпись браузера: t.me и CDN картинок без неё отвечают хуже.
* session() — ОДНА HTTP-сессия aiohttp на весь процесс. Раньше каждый запрос открывал
  свою: заново соединение и TLS — лишние десятки мс на каждый живой опрос.
  Сессия привязана к циклу событий: если цикл другой (тесты, отдельный скрипт),
  создаётся новая. close() — при остановке API (lifespan) и в конце скриптов.
"""
import asyncio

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
