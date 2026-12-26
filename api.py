"""Overwatch API: приложение FastAPI, фоновые циклы и подключение разделов (routes/).

Раньше всё было в одном файле на 540 строк; разнесено по разделам (аудит, шаг 10, 09.12.2026):
  common.py           — Redis, orchestrator, вид лота, ответ 500
  catalog.py          — список коллекций и белый список имён
  routes/listings.py  — /listings, /listings/live
  routes/info.py      — /collections, /collections/trends, /rarity, /models/*
  routes/portfolio.py — /hq
  routes/visits.py    — /visit
  routes/themes.py    — /themes
  routes/watches.py   — /watches (слежки «Следить»; проверяет их watcher.py)
  routes/sales.py     — /sales (история продаж модели и фона)
  routes/access.py    — /access (технические работы: кому открыто приложение)
  routes/internal.py  — /internal/* (для процесса слежки, watch_main.py; по секрету)
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import catalog
import net
import sales
import sprites
import stats
import watchdog
from common import orchestrator, redis
from fetchers.telegram import telegram_market
from floor import floor_loop
from logsetup import setup_logging
from number_sniper.bot import connections_loop
from rarity import load_seed
from config.settings import settings
from routes import access, info, internal, listings, portfolio, status, themes, visits, watches
from routes import clicks as clicks_route
from routes import number_alerts as number_alerts_route
from routes import number_sniper as number_sniper_route
from routes import sales as sales_route
from routes import vault as vault_route
from supply import load_supply_seed, supply_loop
from sales_gg_past import gg_past_loop
from strike.prices import prices_loop
from strike.shelf import shelf_loop
from tgfeed import tgfeed_loop
from tgsales import tgsales_loop
from events import events_loop
from fetchers import portals
from ptfeed import feed_loop as portals_feed_loop
from updates import updates_loop
from warm import ready_loop, warm_loop
from watcher import watch_loop

setup_logging()
log = logging.getLogger("api")


async def _stats_cleanup_loop():
    """Раз в сутки — убрать старое: статистику (stats.KEEP_DAYS) и продажи (SALES_KEEP_DAYS)."""
    while True:
        try:
            await asyncio.to_thread(stats.cleanup)
            await asyncio.to_thread(sales.cleanup)
        except Exception as e:
            log.warning(f"stats cleanup: {type(e).__name__}: {e!r}")
        await asyncio.sleep(86400)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # лимит GetGems считаем в Redis — общий с процессом слежки (net.py)
    net.use_shared(redis)
    # заранее собранная редкость моделей (rarity_seed.json) — сразу в Redis
    try:
        await load_seed(redis)
    except Exception as e:
        log.warning(f"seed not loaded: {e}")
    # supply подарков: файл supply_seed.json → Redis, дальше фон обновляет раз в сутки
    try:
        await load_supply_seed(redis)
    except Exception as e:
        log.warning(f"seed not loaded: {e}")
    # статистика посетителей: из Redis в data/stats.db — один раз (stats.py)
    try:
        moved = await stats.migrate_from_redis(redis)
        if moved:
            log.info(f"stats: перенесено из Redis {moved}")
    except Exception as e:
        log.error(f"stats: перенос из Redis не удался: {type(e).__name__}: {e!r}")
    stats_task = asyncio.create_task(_stats_cleanup_loop())
    # маркет внутри Telegram — до флора, чтобы первый же подсчёт его учёл.
    # Нет сессии — просто выключен (fetchers/telegram.py)
    await telegram_market.start()
    supply_task = asyncio.create_task(supply_loop(redis, catalog.collections_list))
    # флор по коллекциям для карточек на Search — фон, раз в 15 минут
    floor_task = asyncio.create_task(floor_loop(redis, catalog.collections_list))
    # коллекции из NEW держим загруженными, чтобы открывались сразу
    warm_task = asyncio.create_task(warm_loop(orchestrator))
    ready_task = asyncio.create_task(ready_loop(orchestrator))
    # картинки моделей всех коллекций — заранее, по одной (sprites.py)
    sprites_task = asyncio.create_task(sprites.sprites_loop(redis, catalog.collections_list))
    # слежки «Следить»: проверяет коллекции, бот пишет в чат (watcher.py). С WATCHER_SEPARATE —
    # в своём контейнере (watch_main.py), здесь не запускаем
    watch_task = None if settings.WATCHER_SEPARATE else asyncio.create_task(watch_loop())
    # лента событий GetGems — пока в теневом режиме: только сверка с полными загрузками (events.py)
    events_task = asyncio.create_task(events_loop(redis, catalog.collections_list)) if settings.EVENTS_SHADOW else None
    # поток изменений GetGems (updates.py): лоты MRKT для Autobuy, а с UPDATES_SHADOW — ещё и сверка
    # с полными загрузками. Не нужен ни тому, ни другому — молчит
    updates_task = asyncio.create_task(updates_loop(redis))
    # лента событий Portals (15.12.2026): продажи, снятия, новые лоты и цены — за секунды (ptfeed.py)
    pt_feed_task = asyncio.create_task(portals_feed_loop(redis, catalog.collections_list)) if portals.enabled() else None
    # маркет Telegram: что нового в коллекциях, открытых на экране (tgfeed.py)
    tgfeed_task = asyncio.create_task(tgfeed_loop())
    gg_past_task = asyncio.create_task(gg_past_loop(redis, catalog.collections_list))   # прошлые продажи GetGems, один раз
    tgsales_task = asyncio.create_task(tgsales_loop(redis))      # продажи маркета Telegram (tgsales.py)
    strike_prices_task = asyncio.create_task(prices_loop(redis))      # цены для Autobuy — кассиру, с подписью
    strike_shelf_task = asyncio.create_task(shelf_loop(redis, orchestrator.read_copy))     # и лоты из Search
    # сторож: слежка встала или GetGems ограничивает — бот пишет владельцу (watchdog.py)
    watchdog_task = asyncio.create_task(watchdog.watchdog_loop(redis))
    # Number Sniper: кто подключил бота @overwatch_sniper_bot и с какими правами
    ns_task = asyncio.create_task(connections_loop()) if settings.SNIPER_BOT_TOKEN else None
    yield
    if ns_task:
        ns_task.cancel()
    watchdog_task.cancel()
    strike_prices_task.cancel()
    strike_shelf_task.cancel()
    tgfeed_task.cancel()
    tgsales_task.cancel()
    gg_past_task.cancel()
    await telegram_market.stop()
    supply_task.cancel()
    floor_task.cancel()
    warm_task.cancel()
    ready_task.cancel()
    sprites_task.cancel()
    if watch_task:
        watch_task.cancel()
    if events_task:
        events_task.cancel()
    updates_task.cancel()
    if pt_feed_task:
        pt_feed_task.cancel()
    stats_task.cancel()
    await net.close()          # общая HTTP-сессия (net.py)
    await redis.aclose()


# описание API наружу не показываем (аудит, 26.12.2026)
app = FastAPI(title="Overwatch API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


app.add_middleware(
    CORSMiddleware,
    # 13.12.2026 (п.7 списка улучшений): только наше приложение и локальная разработка, а не любой сайт
    allow_origins=list(settings.CORS_ORIGINS),
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def remember_client_ip(request, call_next):
    """Адрес человека (nginx кладёт его в X-Real-IP) — для предела холодных загрузок (catalog)."""
    token = catalog.client_ip.set(request.headers.get("x-real-ip") or (request.client.host if request.client else ""))
    try:
        return await call_next(request)
    finally:
        catalog.client_ip.reset(token)


@app.get("/health")
async def health():
    """В6: для проверки здоровья контейнера (docker healthcheck). Отвечает, только если
    API живой и видит Redis; ничего тяжёлого не делает."""
    await redis.ping()
    return {"ok": True}


for section in (listings, info, portfolio, visits, themes, watches, access, internal, status, clicks_route, vault_route,
                number_sniper_route, number_alerts_route, sales_route):
    app.include_router(section.router)
