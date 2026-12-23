"""Запросы к Telegram от имени @overwatch_sniper_bot и приём подключений (business_connection)."""
import asyncio
import logging

import aiohttp

import net
from config.settings import settings

from . import store

log = logging.getLogger("NumberSniper")

API = "https://api.telegram.org"
POLL = 25                 # с — Telegram держит запрос открытым, пока нет новостей
RETRY = 5                 # с — пауза после сбоя


class BotError(Exception):
    """Telegram отказал: текст его ответа (без адреса запроса — в адресе токен)."""


class Offline(Exception):
    """Telegram не ответил."""


async def call(method: str, wait: float = 10, **params):
    try:
        async with net.session().post(f"{API}/bot{settings.SNIPER_BOT_TOKEN}/{method}", json=params,
                                      timeout=aiohttp.ClientTimeout(total=wait)) as r:
            data = await r.json(content_type=None)
    except (TimeoutError, aiohttp.ClientError, ValueError) as e:
        raise Offline(type(e).__name__) from None
    if not isinstance(data, dict):
        raise Offline("bad answer")
    if not data.get("ok"):
        if data.get("error_code", 0) >= 500 or data.get("error_code") == 429:
            raise Offline(str(data.get("error_code")))
        raise BotError(str(data.get("description", "")))
    return data["result"]


async def download(file_id: str) -> bytes:
    path = (await call("getFile", file_id=file_id))["file_path"]
    try:
        async with net.session().get(f"{API}/file/bot{settings.SNIPER_BOT_TOKEN}/{path}",
                                     timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status != 200:
                raise Offline(str(r.status))
            return await r.read()
    except (TimeoutError, aiohttp.ClientError) as e:
        raise Offline(type(e).__name__) from None


def remember(update: dict) -> None:
    c = update.get("business_connection")
    if c:
        rights = [k for k, v in (c.get("rights") or {}).items() if v is True]
        store.save(c["user"]["id"], c["id"], bool(c.get("is_enabled")), rights)
        log.info("подключение: включено %s, прав %d", bool(c.get("is_enabled")), len(rights))


async def connections_loop() -> None:
    """Слушаем подключения. Подтверждаем (offset) только записанное: сбой записи — придёт ещё раз."""
    offset = 0
    while True:
        try:
            for u in await call("getUpdates", wait=POLL + 10, timeout=POLL, offset=offset,
                                allowed_updates=["business_connection"]):
                await asyncio.to_thread(remember, u)
                offset = u["update_id"] + 1
        except (Offline, BotError) as e:
            log.warning("getUpdates: %s %s", type(e).__name__, e)
            await asyncio.sleep(RETRY)
        except Exception as e:
            log.error("подключения: %s", type(e).__name__)
            await asyncio.sleep(RETRY)
