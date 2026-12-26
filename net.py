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
  С 12.12.2026 счётчик общий для api и процесса слежки — в Redis (use_shared).
  С 13.12.2026 три класса (каждый останавливается, когда всего за окно набралось столько):
    фон (gg_background: полные загрузки, подогрев, флор)  — GG_BG_CAP    = 300;
    слежка (gg_watch: первые страницы, проверки лотов)     — GG_WATCH_CAP = 330;
    люди (всё остальное)                                    — GG_USER_CAP  = 380.
  Значит, людям всегда остаётся не меньше 50 запросов за окно, а слежке — не меньше 30
  сверх фона (Doc «Overwatch — скорость и лимиты», шаг 2). Порог фона 210 → 250 (13.12.2026):
  слежка сама тратит ~165 за окно (первые страницы, проверки, лента), и при 210 фону
  оставалось ~45 — Myth Masks грузилась 20 минут. 250 → 300 — 21.12.2026 (config/tuning.py).
"""
import asyncio
import contextvars
import logging
import random
import time
from collections import deque

import aiohttp

from config.settings import settings
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env

GG_HOST = "api.getgems.io"
GETGEMS_API = f"https://{GG_HOST}/public-api/v1"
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
        _session = aiohttp.ClientSession(trace_configs=[_gg_watchful()])
        _loop = loop
    return _session


async def close() -> None:
    global _session
    if _session is not None and not _session.closed:
        await _session.close()
    _session = None


# --- пускает ли GetGems по ключу ---------------------------------------------------------
# 22.12.2026 кончилась оплата ключа (402 «Read API token is expired»), и узнали об этом по пропавшим
# лотам. Теперь отказ виден с любого запроса общей сессии: gg:denied {code, since} в Redis, сторож
# (watchdog.py) пишет владельцу. Первый же удачный ответ запись стирает.
GG_DENIED_KEY = "gg:denied"
GG_DENIED_TTL = 15 * 60        # с — отказы продлевают; запросов совсем нет — запись уйдёт сама
_gg_ok: bool | None = None     # что этот процесс видел последним (None — ещё ничего)


async def gg_answer(status: int) -> None:
    """Запомнить, пускает ли GetGems по ключу (по коду ответа)."""
    global _gg_ok
    denied = status in (401, 402, 403)
    if _shared is None or not (denied or status == 200) or (_gg_ok and not denied):
        return
    try:
        if denied:
            await _shared.hsetnx(GG_DENIED_KEY, "since", f"{time.time():.0f}")
            await _shared.hset(GG_DENIED_KEY, "code", str(status))
            await _shared.expire(GG_DENIED_KEY, GG_DENIED_TTL)
        else:
            await _shared.delete(GG_DENIED_KEY)
        _gg_ok = not denied
    except Exception as e:
        _fallback(e)


def _gg_watchful() -> aiohttp.TraceConfig:
    async def done(_session, _ctx, params):
        r = params.response
        # ответ из кэша Cloudflare приходит и с негодным ключом (проверено 23.12.2026) — не в счёт
        if params.url.host != GG_HOST or r.headers.get("cf-cache-status") in ("HIT", "STALE", "UPDATING"):
            return
        status = r.status
        if status == 400 and "Invalid authorization" in await r.text():
            status = 401                 # отозванный ключ GetGems отвечает так (текст остаётся в r для чтения)
        await gg_answer(status)
    trace = aiohttp.TraceConfig()
    trace.on_request_end.append(done)
    return trace


# --- общий учёт запросов к GetGems -------------------------------------------------------
GG_WINDOW = tuning.GG_WINDOW   # окно лимита GetGems, с
GG_USER_CAP = tuning.GG_USER_CAP   # люди: почти весь лимит (небольшой запас на неточность нашего окна)
GG_WATCH_CAP = tuning.GG_WATCH_CAP   # слежка останавливается здесь — 50 запросов за окно всегда остаются людям
GG_BG_CAP = tuning.GG_BG_CAP   # фон останавливается здесь — слежке сверх него остаётся 30
GG_STREAM_CAP = tuning.GG_STREAM_CAP   # поток изменений: 15 запросов за окно не отдаёт никому
GG_BG_PER_SEC = tuning.GG_BG_PER_SEC   # фон: не больше запросов за секунду — залп GetGems режет (429)
GG_PER_SEC = tuning.GG_PER_SEC   # люди и слежка: то же; Autobuy (gg_strike) не ждёт
GG_BG_PAUSE = tuning.GG_BG_PAUSE   # после 429 фон молчит столько секунд

# True — запрос делает фоновая задача. Ставится один раз в начале её цикла
# (warm_loop, floor_loop) и сам переходит во все её вложенные задачи.
gg_background: contextvars.ContextVar[bool] = contextvars.ContextVar("gg_background", default=False)
# True — запрос делает слежка (первая страница, проверка лота): ей важны секунды, но люди
# важнее. Ставится в начале watch_loop. Фон (gg_background) сильнее: полная загрузка из слежки — фон.
gg_watch: contextvars.ContextVar[bool] = contextvars.ContextVar("gg_watch", default=False)

# True — запрос делает поток изменений GetGems (updates_loop): потолок выше, чем у людей (27.12.2026).
gg_stream: contextvars.ContextVar[bool] = contextvars.ContextVar("gg_stream", default=False)

# True — запрос делает Autobuy (strike/getgems_feed.py): потолок как у людей, а фон и слежка на это время
# ужимаются на GG_STRIKE_RESERVE (пока жив ключ GG_STRIKE_KEY, его держит лента Autobuy).
gg_strike: contextvars.ContextVar[bool] = contextvars.ContextVar("gg_strike", default=False)

# Сколько секунд запрос готов ждать место в лимите; None — сколько угодно. Ставит слежка (watch_loop):
# при исчерпанном лимите её проход стоял по 25 с вместе со всеми коллекциями, и с Portals тоже (23.12.2026).
gg_patience: contextvars.ContextVar[float | None] = contextvars.ContextVar("gg_patience", default=None)

# Метка загрузки коллекции: фоновую загрузку начал ждать человек — дальше она идёт с правами людей (27.12.2026).
gg_urgent: contextvars.ContextVar[asyncio.Event | None] = contextvars.ContextVar("gg_urgent", default=None)


def _is_bg() -> bool:
    urgent = gg_urgent.get()
    return gg_background.get() and not (urgent and urgent.is_set())


class GGBusy(Exception):
    """Лимит GetGems занят дольше, чем готов ждать этот запрос (gg_patience)."""


_gg_sent: deque[float] = deque()   # моменты отправленных запросов за последнее окно
_gg_bg_pause_until = 0.0


# Общий счётчик в Redis (12.12.2026): с выносом слежки в отдельный процесс (watch_main.py) к
# GetGems ходят два процесса, а лимит один на ключ. Включается use_shared(redis) при старте
# процесса; без него (тесты, скрипты) — счётчик в памяти, как раньше. Redis не ответил —
# тоже память: лучше на минуту потерять точность, чем остановить запросы.
GG_KEY = "gg:sent"            # zset: «класс:момент:случайное» → момент запроса (time.time)
GG_429_KEY = "gg:429"         # zset: моменты ответов 429 за последний час (экран состояния)
GG_PAUSE_KEY = "gg:bgpause"   # есть ключ — фон молчит (ставит gg_429, живёт GG_BG_PAUSE с)
GG_STRIKE_KEY = "gg:strike"   # есть ключ — сейчас работает лента Autobuy на GetGems
_shared = None                # клиент Redis или None
_shared_warned = False
_pause_tasks: set = set()

# Одной атомарной операцией: забыть старые запросы, проверить паузу фона, потолок и залп за секунду, занять
# место. 0 — место занято; иначе — сколько секунд подождать (строкой: Lua режет дроби).
_GG_LUA = """
local now, window, cap, bg = tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3]), ARGV[4]
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if bg == '1' then
  local left = redis.call('PTTL', KEYS[2])
  if left > 0 then return tostring(left / 1000) end
end
if tonumber(ARGV[6]) > 0 and redis.call('EXISTS', KEYS[3]) == 1 then cap = cap - tonumber(ARGV[6]) end
local n = redis.call('ZCARD', KEYS[1])
if n < cap then
  local burst = tonumber(ARGV[7])
  if burst > 0 and n >= burst then
    local nth = redis.call('ZRANGE', KEYS[1], n - burst, n - burst, 'WITHSCORES')
    local left = 1 - (now - tonumber(nth[2]))
    if left > 0 then return tostring(left) end
  end
  redis.call('ZADD', KEYS[1], now, ARGV[5])
  redis.call('EXPIRE', KEYS[1], math.ceil(window) + 5)
  return 0
end
local oldest = redis.call('ZRANGE', KEYS[1], n - cap, n - cap, 'WITHSCORES')
return tostring(window - (now - tonumber(oldest[2])))
"""


def use_shared(redis) -> None:
    """Считать запросы к GetGems в Redis — вместе со всеми процессами (api, watcher)."""
    global _shared
    _shared = redis


def _fallback(e: Exception) -> None:
    global _shared_warned
    if not _shared_warned:
        _shared_warned = True
        logging.getLogger("net").warning(f"счётчик GetGems в Redis недоступен, считаю в памяти: {e!r}")


def _klass() -> str:
    """Класс запроса для учёта: s — Autobuy, b — фон, w — слежка, u — люди."""
    return "s" if gg_strike.get() else "b" if _is_bg() else "w" if gg_watch.get() else "u"


def _per_sec() -> int:
    """Сколько запросов за секунду можно этому классу; 0 — без ограничения."""
    return {"s": 0, "b": GG_BG_PER_SEC}.get(_klass(), GG_PER_SEC)


async def gg_usage(redis) -> dict[str, int]:
    """Сколько запросов к GetGems за окно у каждого класса (для экрана состояния)."""
    now = time.time()
    members = await redis.zrangebyscore(GG_KEY, now - GG_WINDOW, "+inf")
    out = {"bg": 0, "watch": 0, "user": 0, "strike": 0}
    names = {"b": "bg", "w": "watch", "u": "user", "s": "strike"}
    for m in members:
        out[names.get(m.split(":", 1)[0], "bg")] += 1   # без класса (до 13.12) — считаем фоном
    return out


async def _shared_wait(bg: bool, cap: int) -> float | None:
    """Занять место в общем счётчике: 0 — занято, > 0 — ждать столько секунд, None — Redis недоступен."""
    global _shared_warned
    now = time.time()
    try:
        r = await _shared.eval(_GG_LUA, 3, GG_KEY, GG_PAUSE_KEY, GG_STRIKE_KEY, now, GG_WINDOW, cap,
                               "1" if bg else "0", f"{_klass()}:{now:.6f}:{random.random():.6f}",
                               tuning.GG_STRIKE_RESERVE if _klass() in "bw" and not gg_stream.get() else 0, _per_sec())
    except Exception as e:
        _fallback(e)
        return None
    _shared_warned = False
    return float(r)


async def gg_slot() -> None:
    """Дождаться права на один запрос к GetGems (вызывать прямо перед запросом).
    Ждать дольше gg_patience — GGBusy (фон ждёт всегда)."""
    start = time.monotonic()
    while True:
        bg = _is_bg()                         # каждый раз заново: загрузка могла стать срочной
        patience = None if bg else gg_patience.get()
        cap = GG_STREAM_CAP if gg_stream.get() else GG_BG_CAP if bg else GG_WATCH_CAP if gg_watch.get() else GG_USER_CAP
        now = time.monotonic()
        while _gg_sent and now - _gg_sent[0] >= GG_WINDOW:
            _gg_sent.popleft()
        wait = await _shared_wait(bg, cap) if _shared is not None else None
        if wait is not None:
            if wait <= 0:
                _gg_sent.append(now)          # и в памяти — для gg_used() и на случай отказа Redis
                return
        elif bg and now < _gg_bg_pause_until:
            wait = _gg_bg_pause_until - now
        elif len(_gg_sent) >= cap:
            wait = GG_WINDOW - (now - _gg_sent[len(_gg_sent) - cap])
        elif 0 < (burst := _per_sec()) <= len(_gg_sent) and now - _gg_sent[-burst] < 1:
            wait = 1 - (now - _gg_sent[-burst])
        else:
            _gg_sent.append(now)
            return
        if patience is not None and now - start + wait > patience:
            raise GGBusy(f"лимит GetGems занят ещё {wait:.0f} с")
        await asyncio.sleep(min(max(wait, 0.05), 5))   # не дольше 5 с — потом пересчёт


def gg_429() -> None:
    """GetGems ответил 429: фон замирает на GG_BG_PAUSE (во всех процессах), людей не задерживаем."""
    global _gg_bg_pause_until
    _gg_bg_pause_until = max(_gg_bg_pause_until, time.monotonic() + GG_BG_PAUSE)
    if _shared is not None:
        try:
            task = asyncio.get_running_loop().create_task(_set_pause())
            _pause_tasks.add(task)            # держим ссылку, пока задача не кончится
            task.add_done_callback(_pause_tasks.discard)
        except RuntimeError:
            pass                              # вне цикла событий — хватит паузы в памяти


async def _set_pause() -> None:
    try:
        now = time.time()
        await _shared.set(GG_PAUSE_KEY, "1", ex=GG_BG_PAUSE)
        await _shared.zadd(GG_429_KEY, {f"{now:.6f}": now})
        await _shared.zremrangebyscore(GG_429_KEY, "-inf", now - 3600)
        await _shared.expire(GG_429_KEY, 3600)
    except Exception as e:
        _fallback(e)


def gg_used() -> int:
    """Сколько запросов к GetGems ушло за последнее окно (для проверок и логов)."""
    now = time.monotonic()
    return sum(1 for t in _gg_sent if now - t < GG_WINDOW)
