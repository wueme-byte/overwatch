"""Связь процесса слежки (watch_main.py) с API — шаг 8 чек-листа уведомлений (12.12.2026).

Слежка живёт в своём процессе, но две вещи умеет только API:
  * загрузка коллекции (GetGems + Fragment через прокси) — её делает orchestrator API, итог
    кладёт в Redis, откуда слежка и читает. Две загрузки одного и того же из двух процессов
    тратили бы лимит GetGems и платный прокси вдвое;
  * маркет Telegram — технический аккаунт подключён только в API (одна сессия — один процесс).
Для этого у API есть внутренние адреса /internal/* (routes/internal.py). Наружу они тоже
видны (nginx проксирует весь API), поэтому каждый запрос несёт секрет — token(), выведенный из
BOT_TOKEN: отдельной переменной в .env не нужно, а без токена бота адреса закрыты.

remote = True ставит только watch_main; в самом API всё идёт как раньше, напрямую.
"""
import hashlib
import hmac
import os

import aiohttp

import net
from config.settings import settings
from models import NFTListing
from orchestrator import deserialize_listing

API_URL = os.getenv("API_INTERNAL_URL", "http://api:8001")
HEADER = "X-Internal-Token"
# с — большая коллекция ждёт лимит GetGems до 19 мин (замер 21.12.2026). Было 120: слежка сдавалась и
# писала «копия упала», хотя загрузка в API шла дальше и сохранялась
LOAD_TIMEOUT = 25 * 60
TELEGRAM_TIMEOUT = 30   # с — в API сам запрос к Telegram ограничен 15 с

remote = False          # True — мы процесс слежки, за загрузкой и Telegram ходим в API


def token() -> str:
    """Секрет внутренних адресов; пустой, если BOT_TOKEN не задан (тогда адреса закрыты)."""
    if not settings.BOT_TOKEN:
        return ""
    return hmac.new(settings.BOT_TOKEN.encode(), b"overwatch-internal", hashlib.sha256).hexdigest()


def allowed(value: str | None) -> bool:
    """Верный ли секрет пришёл (сравнение без утечки по времени)."""
    secret = token()
    return bool(secret and value and hmac.compare_digest(secret.encode(), value.encode()))


async def _post(path: str, body: dict, limit: float):
    async with net.session().post(
        f"{API_URL}{path}", json=body, headers={HEADER: token()},
        timeout=aiohttp.ClientTimeout(total=limit),
    ) as resp:
        if resp.status == 404:
            raise ValueError(f"API: {path} {body.get('collection')!r} — нет такой коллекции")
        resp.raise_for_status()
        return await resp.json()


async def load_collection(name: str, max_age: int | None = None) -> None:
    """Попросить API загрузить коллекцию (если свежей — моложе max_age — в Redis нет) и дождаться конца."""
    body = {"collection": name} if max_age is None else {"collection": name, "max_age": max_age}
    await _post("/internal/load", body, LOAD_TIMEOUT)


async def telegram_filtered(collection: str, col_addr: str, models: list[str], backdrops: list[str]) -> list[NFTListing]:
    """Маркет Telegram по фильтру — через API (там подключён аккаунт)."""
    items = await _post("/internal/telegram", {"collection": collection, "col_addr": col_addr,
                                               "models": models, "backdrops": backdrops}, TELEGRAM_TIMEOUT)
    return [deserialize_listing(i) for i in items]
