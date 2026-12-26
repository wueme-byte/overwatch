import os
import time
import asyncio
import json
from collections import OrderedDict
from dataclasses import dataclass, field
import aiohttp
from decimal import Decimal
from redis.asyncio import Redis
import badgifts
import markets
import parsehealth
import events
import ptfeed
import net
from jobs import start_once
import sources
import tgsales
import mirror
import refresh
import updates
from fetchers import GetGemsClient
from filters import backdrop_floors, cheapest_peers, model_floors
from lotcodec import copy_text, deserialize_listing, pack_copy
from models import NFTListing
from strike.prices import PEERS_KEY
from config.settings import settings
import logging
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env

log = logging.getLogger("Orchestrator")

if settings.FRAGMENT_PROXY:
    os.environ.setdefault("HTTPS_PROXY", settings.FRAGMENT_PROXY)

CACHE_TTL = settings.CACHE_TTL
TON_PRICE_FALLBACK = Decimal("3.0")
COLLECTIONS_CACHE_KEY = "nft:collections"
# флор по фонам коллекции: hash {фон: цена TON}; пишется при каждой загрузке (_store), живёт
# как запасная копия лотов. Читает штаб (hq.py) — без ожидания загрузки
PEERS_TTL = 3600                   # старше часа Autobuy не верит: лучше пропустить, чем переплатить
BACKDROP_FLOOR_KEY = "nft:bdfloor:{}"
MODEL_FLOOR_KEY = "nft:mfloor:{}"     # то же по моделям (на любом фоне): {модель: цена TON}
# Запасная копия листингов: когда свежий кэш (CACHE_TTL) истёк, отдаём её сразу,
# а свежие данные подтягиваем в фоне — чтобы пользователь не ждал полную загрузку.
STALE_TTL = 6 * 3600
# В1: сколько коллекций держать разобранными в памяти процесса (самые недавние).
# 12 → 6 (30.11): сервер 1 ГБ, API занимал ~350 МБ и уже уходил в swap.
# Myth Masks ~17 800 лотов — самая крупная; остальные в разы меньше.
MEM_MAX_COLLECTIONS = 6
# Фоновых полных загрузок (подогрев, слежка) одновременно — не больше стольких (13.12.2026, шаг 5).
# Раньше после перезапуска грузилось 8 коллекций разом: они делили потолок фона в лимите GetGems
# и все ползли по 5+ минут; по очереди каждая готова за минуту-две. Загрузки людей — без очереди.
BG_LOADS = tuning.BG_LOADS
# пределы времени Fragment и Telegram — у их источников (sources.py)


TON_PRICE_TTL = 5 * 60   # курс спрашиваем не чаще раза в 5 минут: бесплатный CoinGecko режет
                         # частые запросы, а подогрев грузит много коллекций подряд (09.12.2026)


async def _fetch_ton_price(session: aiohttp.ClientSession) -> Decimal | None:
    """Получает курс TON/USD с CoinGecko. Не ответил — None (оставим прошлый курс)."""
    try:
        async with session.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={"ids": "the-open-network", "vs_currencies": "usd"},
            timeout=aiohttp.ClientTimeout(total=5),
        ) as resp:
            data = await resp.json()
            return Decimal(str(data["the-open-network"]["usd"]))
    except Exception as e:
        log.warning(f"Не удалось получить курс TON: {e!r} — оставляю прошлый")
        return None


def usd_sort_key(listing: NFTListing, ton_price: Decimal) -> Decimal:
    """Приводит цену к USD для единой сортировки TON и USDT лотов."""
    return listing.price.usd(ton_price)


@dataclass
class Load:
    """Одна полная загрузка коллекции: что про неё знают все шаги (_do_fetch_now)."""
    slug: str
    title: str                     # имя для логов
    col_addr: str
    ctx: sources.FetchCtx
    started: float                 # time.time() — для сверки с лентой событий (events.on_store)
    clock: float                   # time.monotonic() — сколько длилась
    mirrored: tuple | None = None  # (лоты, на какой момент) из зеркала; None — качали
    gen: str | None = None         # поколение, под которым сохранить новое зеркало
    asked: set[str] = field(default_factory=set)
    took: dict[str, float] = field(default_factory=dict)


async def _quietly(what: str, job) -> None:
    """Дождаться дела, от которого загрузка не зависит: сбой — только в лог."""
    try:
        await job
    except Exception as e:
        log.warning(f"{what}: {type(e).__name__}: {e!r}")


class NFTOrchestrator:
    def __init__(self, redis: Redis):
        self.redis = redis
        self._inflight: dict[str, asyncio.Task] = {}
        self._loading_since: dict[str, float] = {}   # когда началась идущая загрузка (loading())
        self._urgent: dict[str, asyncio.Event] = {}  # идущая загрузка → её начал ждать человек (net.gg_urgent)
        self._ahead: dict[str, None] = {}            # очередь prefetch: по одной
        self._ahead_job: dict[str, asyncio.Task] = {}
        self._bg_loads = asyncio.Semaphore(BG_LOADS)  # очередь фоновых полных загрузок
        self._queued: dict[str, float] = {}           # сколько загрузка ждала в очереди (замер 21.12)
        # последний известный курс TON/USD — для общей сортировки, когда в выдачу
        # подмешиваются лоты не из кэша (маркет Telegram по фильтру)
        self.ton_price: Decimal = TON_PRICE_FALLBACK
        self._ton_at: float | None = None      # когда курс последний раз получен (None — ещё ни разу)
        # В1: slug → (версия данных, готовый список NFTListing). Раньше на КАЖДЫЙ запрос
        # из Redis приходил JSON (у Myth Masks 15 МБ) и разбирался заново: ~0.7–0.85 с
        # на сервере с одним ядром, и всё это время API больше никому не отвечал.
        # Теперь разбираем один раз на каждую новую версию данных.
        self.mem_max = MEM_MAX_COLLECTIONS       # у слежки своё число (watch_main.py)
        self._mem: OrderedDict[str, tuple[str, list[NFTListing]]] = OrderedDict()
        # Загрузка в другом процессе (12.12.2026): в процессе слежки (watch_main.py) здесь
        # apilink.load_collection — коллекцию грузит API и кладёт в Redis, мы только читаем.
        # None — грузим сами (API).
        self.load_elsewhere = None

    def _cache_key(self, slug: str) -> str:
        return f"nft:listings:{slug}"

    def ver_key(self, slug: str) -> str:
        # метка версии: меняется при каждой записи свежих данных (см. _do_fetch);
        # по ней видно, что разобранная копия в памяти всё ещё актуальна
        return f"nft:listings:ver:{slug}"

    def _mem_put(self, slug: str, ver: str, listings: list[NFTListing]) -> None:
        self._mem[slug] = (ver, listings)
        self._mem.move_to_end(slug)
        while len(self._mem) > self.mem_max:
            self._mem.popitem(last=False)

    def _stale_key(self, slug: str) -> str:
        return f"nft:listings:stale:{slug}"

    @property
    def ton_known(self) -> bool:
        """Настоящий курс уже получен (а не запасной TON_PRICE_FALLBACK)."""
        return self._ton_at is not None

    async def _current_ton_price(self, session) -> Decimal:
        """Курс TON/USD: свежий (≤ TON_PRICE_TTL) — из памяти; иначе спросить CoinGecko.
        CoinGecko отказал — остаётся последний удачный курс, а не запасные 3$ (раньше при
        отказе курс сбрасывался на 3$, и сортировка по доллару в поиске ехала)."""
        if self._ton_at is not None and time.time() - self._ton_at < TON_PRICE_TTL:
            return self.ton_price
        price = await _fetch_ton_price(session)
        if price is not None:
            self.ton_price, self._ton_at = price, time.time()
        return self.ton_price

    async def ton_rate(self) -> Decimal | None:
        """Курс TON/USD для штаба — сам по себе, не дожидаясь загрузки коллекций (они могут ждать
        лимит GetGems). Те же правила: не чаще раза в TON_PRICE_TTL. Курса нет — None."""
        price = await self._current_ton_price(net.session())
        return price if self.ton_known else None

    def prefetch(self, collection_slug: str) -> None:
        """Загрузить коллекцию в фоне, ничего не ждать (штаб: впервые увиденная коллекция).
        По одной и с правами фона (27.12.2026): Portfolio с десятками коллекций грузил их все разом и как
        «срочно для человека» — лимит GetGems кончался, и поиск у всех стоял по 10 минут."""
        self._ahead[collection_slug] = None
        start_once(self._ahead_job, "", self._load_ahead, log=log, what="Загрузка наперёд")

    async def _load_ahead(self) -> None:
        net.gg_background.set(True)
        while self._ahead:
            slug = next(iter(self._ahead))
            try:
                if not await self.has_copy(slug):
                    await asyncio.shield(self._start_fetch(slug))
            except Exception as e:
                log.warning(f"Загрузка наперёд {slug}: {type(e).__name__}: {e!r}")
            finally:
                self._ahead.pop(slug, None)

    async def _attr_floors(self, names: list[str], key_fmt: str, compute) -> dict[str, dict[str, float]]:
        """Флор по признаку (фон, модель) из Redis: {коллекция: {значение: цена}}. Таблички нет
        (её пишет _store), но есть лоты в кэше или запасной копии — считаем из них сразу, без сети.
        Ни того ни другого (коллекцию 6 часов никто не открывал) — коллекции в ответе нет."""
        pipe = self.redis.pipeline()
        for n in names:
            pipe.hgetall(key_fmt.format(n))
            pipe.exists(self._cache_key(n), self._stale_key(n))
        res = await pipe.execute()
        out = {}
        for n, h, cached in zip(names, res[::2], res[1::2], strict=True):
            if h:
                out[n] = {k: float(v) for k, v in h.items()}
            elif cached:
                out[n] = compute(await self.fetch_listings(n))   # из кэша: без ожидания сети
        return out

    async def backdrop_floors(self, names: list[str]) -> dict[str, dict[str, float]]:
        return await self._attr_floors(names, BACKDROP_FLOOR_KEY, backdrop_floors)

    async def model_floors(self, names: list[str]) -> dict[str, dict[str, float]]:
        return await self._attr_floors(names, MODEL_FLOOR_KEY, model_floors)

    def _start_fetch(self, collection_slug: str) -> asyncio.Task:
        """Запускает загрузку коллекции, если она ещё не идёт; возвращает задачу."""
        if collection_slug not in self._inflight:
            self._loading_since[collection_slug] = time.time()
            self._urgent[collection_slug] = asyncio.Event()
        mark = net.gg_urgent.set(self._urgent.get(collection_slug))    # уйдёт в задачу загрузки, а не в вызвавшего
        fetch = self._fetch_elsewhere if self.load_elsewhere else self._do_fetch
        try:
            return start_once(self._inflight, collection_slug, lambda: fetch(collection_slug),
                              log=log, what=f"Загрузка {collection_slug}")
        finally:
            net.gg_urgent.reset(mark)

    def loading(self) -> dict[str, float]:
        """Какие коллекции грузятся сейчас и сколько секунд (экран состояния)."""
        now = time.time()
        for slug in [s for s in self._loading_since if s not in self._inflight]:
            del self._loading_since[slug]
            self._urgent.pop(slug, None)
        return {s: now - t for s, t in self._loading_since.items()}

    async def has_copy(self, collection_slug: str) -> bool:
        """Есть ли хоть какая-то копия (свежая или запасная) — можно работать, не дожидаясь загрузки."""
        return bool(await self.redis.exists(self._cache_key(collection_slug), self._stale_key(collection_slug)))

    async def is_fresh(self, collection_slug: str) -> bool:
        """Есть ли свежая копия (моложе CACHE_TTL)."""
        return bool(await self.redis.exists(self._cache_key(collection_slug)))

    async def ensure_fresh(self, collection_slug: str, max_age: float | None = None) -> None:
        """Копия моложе max_age (не задан — свежая по CACHE_TTL) есть — сразу; нет — загрузить и
        дождаться (для apilink; max_age задаёт расписание слежки, refresh.py)."""
        if max_age is None:
            stale = not await self.is_fresh(collection_slug)
        else:
            age = await self.copy_age(collection_slug)
            stale = age is None or age > max_age
        if stale:
            await asyncio.shield(self._start_fetch(collection_slug))

    async def _fetch_elsewhere(self, collection_slug: str) -> list[NFTListing]:
        """Загрузку делает другой процесс (load_elsewhere); итог берём из Redis."""
        await self.load_elsewhere(collection_slug)
        pipe = self.redis.pipeline()
        pipe.get(self._cache_key(collection_slug))
        pipe.get(self._stale_key(collection_slug))
        pipe.get(self.ver_key(collection_slug))
        fresh, stale, ver = await pipe.execute()
        raw = copy_text(stale) or copy_text(fresh)     # 13.12: копия — в запасном ключе (_store)
        if not raw:
            raise ValueError(f"{collection_slug}: после загрузки в Redis пусто")
        listings = [deserialize_listing(item) for item in json.loads(raw)]
        if ver:
            self._mem_put(collection_slug, ver, listings)
        return listings

    async def _resolve_collection_name(self, gg: GetGemsClient, address: str) -> str:
        """Имя коллекции по адресу: сперва кэш /collections, затем GetGems.

        Fragment ищет подарки по имени коллекции, а не по адресу, поэтому без
        настоящего имени его фетчер бесполезен. Возвращает "" если имя не найдено.
        """
        try:
            cached = await self.redis.get(COLLECTIONS_CACHE_KEY)
            if cached:
                for col in json.loads(cached):
                    if col.get("address") == address:
                        return col.get("name") or ""
        except Exception as e:
            log.warning(f"Кэш коллекций недоступен: {e}")

        try:
            return await gg.name_by_address(address)
        except Exception as e:
            log.warning(f"Не удалось определить имя коллекции: {e}")
            return ""

    async def _tg_missing(self, key: str, title: str, lots: list[NFTListing]) -> None:
        if before := await self.redis.get(key):
            tgsales.on_load(title, json.loads(before), lots)

    async def _with_last_good(self, short: str, source: str, slug: str, display_name: str,
                              result, asked: bool):
        """Удачный ответ источника запоминаем; при ошибке подставляем прошлый удачный."""
        key = f"nft:{short}:{slug}"
        if isinstance(result, Exception):
            saved = await self.redis.get(key)
            if saved:
                log.warning(f"{source} не ответил ({type(result).__name__}) — беру прошлый ответ для {display_name}")
                return [deserialize_listing(i) for i in json.loads(saved)]
            return result
        if asked:
            if short == "tg":                 # какие лоты пропали с прошлого раза — проданы? (tgsales.py)
                await _quietly(f"пропавшие с маркета Telegram ({display_name})", self._tg_missing(key, display_name, result))
            await self.redis.setex(key, STALE_TTL, json.dumps([vars(lot) for lot in result], default=str))
        return result

    async def _recent_answer(self, s: sources.ListingSource, slug: str) -> list[NFTListing] | None:
        """Прошлый ответ источника, если он моложе s.min_every (Fragment — платный трафик); иначе None."""
        if not (s.min_every and s.keep_last_good) or not await self.redis.exists(f"nft:{s.keep_last_good}:at:{slug}"):
            return None
        saved = await self.redis.get(f"nft:{s.keep_last_good}:{slug}")
        return [deserialize_listing(i) for i in json.loads(saved)] if saved else None

    async def _last_primary(self, slug: str) -> list[NFTListing]:
        """Лоты главного источника (GetGems) из прошлой копии, не старше GG_KEEP. 22.12.2026 GetGems
        отвечал 402, и копии записывались без его лотов: 11.7 тыс. → 600. Проданные отсеют живой
        опрос и проверка перед уведомлением."""
        oldest = time.time() - tuning.GG_KEEP
        return [lot for lot in await self.read_copy(slug)
                if lot.marketplace in sources.PRIMARY.markets and lot.fetched_at > oldest]

    async def _from_cache(self, collection_slug: str) -> tuple[list[NFTListing] | None, bool]:
        """Копия из памяти или Redis, без загрузки: (лоты или None, свежая ли)."""
        key = self._cache_key(collection_slug)
        # одним обращением к Redis: жив ли свежий кэш и какая версия данных
        pipe = self.redis.pipeline()
        pipe.exists(key)
        pipe.get(self.ver_key(collection_slug))
        fresh_alive, ver = await pipe.execute()

        mem = self._mem.get(collection_slug)
        if mem and ver and mem[0] == ver:
            self._mem.move_to_end(collection_slug)
            return mem[1], bool(fresh_alive)

        # в памяти нет или там старая версия — разбираем из Redis (один раз).
        # 13.12.2026: копия лежит один раз, сжатой, в запасном ключе; свежий ключ — только метка
        # «моложе CACHE_TTL» (_store). Копии старого вида (JSON прямо в свежем ключе) тоже читаются.
        pipe = self.redis.pipeline()
        pipe.get(self._stale_key(collection_slug))
        pipe.get(key)
        stale_raw, fresh_raw = await pipe.execute()
        raw = copy_text(stale_raw) or copy_text(fresh_raw)
        fresh = bool(fresh_alive)
        if not raw:
            return None, False
        listings = [deserialize_listing(item) for item in json.loads(raw)]
        if ver:
            self._mem_put(collection_slug, ver, listings)
        return listings, fresh

    async def fetch_listings(self, collection_slug: str, force_refresh: bool = False) -> list[NFTListing]:
        if not force_refresh:
            listings, fresh = await self._from_cache(collection_slug)
            if listings is not None:
                if not fresh:
                    self._start_fetch(collection_slug)   # копия устарела — обновим в фоне
                return listings

        # данных нет совсем (или force_refresh) — ждём загрузку;
        # если она уже идёт для этой коллекции, ждём её же
        if collection_slug in self._inflight:
            log.debug(f"Waiting for inflight request: {collection_slug}")
            if not net.gg_background.get() and collection_slug in self._urgent:
                self._urgent[collection_slug].set()
        return await asyncio.shield(self._start_fetch(collection_slug))

    async def read_copy(self, collection_slug: str) -> list[NFTListing]:
        """Копия как есть, ничего не загружая (слежка сама решает, когда обновлять — refresh.py)."""
        listings, _ = await self._from_cache(collection_slug)
        return listings or []

    async def copy_age(self, collection_slug: str) -> float | None:
        """Сколько секунд назад записана копия; копии нет — None."""
        ver = await self.redis.get(self.ver_key(collection_slug))
        return time.time() - float(ver) if ver else None

    async def _resolve(self, gg: GetGemsClient, collection_slug: str) -> tuple[str, str]:
        """(адрес, имя) коллекции: передан адрес — берём его, иначе ищем по имени."""
        if collection_slug.startswith(("EQ", "UQ")) and len(collection_slug) > 40:
            return collection_slug, await self._resolve_collection_name(gg, collection_slug)
        result = await gg.search_collection(collection_slug)
        if not result:
            raise ValueError(f"Коллекция «{collection_slug}» не найдена")
        return result

    async def _do_fetch(self, collection_slug: str) -> list[NFTListing]:
        """Полная загрузка. В очередь по BG_LOADS встают только фоновые ОБНОВЛЕНИЯ (копия уже есть);
        загрузки людей и первая загрузка коллекции, у которой копии нет совсем, — сразу (13.12:
        новая слежка на Lol Pops ждала в очереди, и весь проход слежки стоял по 60 с)."""
        net.gg_patience.set(None)      # загрузка ждёт лимит сколько нужно, даже если её начала слежка
        if not net.gg_background.get() or not await self.redis.exists(self._stale_key(collection_slug)):
            return await self._do_fetch_now(collection_slug)
        t0 = time.monotonic()
        async with self._bg_loads:
            self._queued[collection_slug] = time.monotonic() - t0     # для замера в _do_fetch_now
            return await self._do_fetch_now(collection_slug)

    async def _do_fetch_now(self, collection_slug: str) -> list[NFTListing]:
        """Полная загрузка по шагам: что уже есть → спросить остальных → свести ответы → сохранить → сверки."""
        load = await self._start_load(collection_slug)
        ready = await self._ready_answers(load)
        got = await self._ask_sources(load, ready)
        ton_price = got["ton"] if isinstance(got["ton"], Decimal) else self.ton_price
        log.debug(f"Курс TON: ${ton_price}")
        results = await self._keep_last_answers(load, ready, got)
        gg_lots = results[sources.PRIMARY.name]      # сырой ответ — для сверки с лентой (_after_store)
        pt_addrs = await self._merge_answers(load, results)

        all_listings: list[NFTListing] = []
        for name, result in results.items():
            if isinstance(result, Exception):
                log.warning(f"Fetcher error [{name}] ({load.title}): {type(result).__name__}: {result!r}")
            else:
                all_listings.extend(result)
        deduped = _one_card_per_gift(badgifts.clean(all_listings), ton_price)
        await self._store(collection_slug, deduped)
        # 21.12.2026: замер «копия упала по таймауту» — сколько ждали очередь и сколько грузился каждый маркет
        log.info("load %s: %squeue %.0fs, total %.0fs, %s, lots %d, bg=%s", load.title,
                 "mirror, " if load.mirrored else "", self._queued.pop(collection_slug, 0.0),
                 time.monotonic() - load.clock, " ".join(f"{k}={v:.0f}s" for k, v in sorted(load.took.items())),
                 len(deduped), bool(net.gg_background.get()))
        await self._after_store(load, gg_lots, deduped, pt_addrs)
        return deduped

    async def _start_load(self, collection_slug: str) -> "Load":
        gg = GetGemsClient(net.session(), api_key=settings.GETGEMS_API_KEY)
        started, clock = time.time(), time.monotonic()
        col_addr, col_name = await self._resolve(gg, collection_slug)
        title = col_name or col_addr[:10] + "..."
        ctx = sources.FetchCtx(gg, col_addr, col_name or "", title, collection_slug)
        return Load(collection_slug, title, col_addr, ctx, started, clock)

    async def _ready_answers(self, load: "Load") -> dict[str, list[NFTListing]]:
        """Кого спрашивать не нужно: свежий прошлый ответ маркета или зеркало GetGems."""
        slug = load.slug
        ready = {s.name: lots for s in sources.SOURCES if s.enabled(load.ctx)
                 if (lots := await self._recent_answer(s, slug)) is not None}
        # зеркало (mirror.py, 24.12.2026): лоты GetGems уже есть у нас и поправлены потоком — не качаем
        if settings.UPDATES_LIVE:
            try:
                load.mirrored = await mirror.read(self.redis, slug, load.col_addr)
            except Exception as e:          # зеркало не прочиталось — обычная полная загрузка
                log.warning(f"зеркало ({load.title}): {type(e).__name__}: {e!r}")
            if load.mirrored:
                ready[sources.PRIMARY.name] = load.mirrored[0]
            else:
                load.gen = await mirror.begin(self.redis, slug)
        return ready

    async def _ask_sources(self, load: "Load", ready: dict) -> dict:
        """Источники — из реестра (sources.py, 13.12.2026): каждый маркет — свой источник; загружаются
        параллельно вместе с курсом. {имя: ответ или исключение, "ton": курс}."""
        async def timed(name, coro):
            t = time.monotonic()
            try:
                return await coro
            finally:
                load.took[name] = time.monotonic() - t
        jobs = {s.name: timed(s.name, s.run(load.ctx)) for s in sources.SOURCES
                if s.enabled(load.ctx) and s.name not in ready}
        load.asked = set(jobs)
        jobs["ton"] = self._current_ton_price(net.session())
        return dict(zip(jobs, await asyncio.gather(*jobs.values(), return_exceptions=True), strict=True))

    async def _keep_last_answers(self, load: "Load", ready: dict, got: dict) -> dict[str, list[NFTListing] | Exception]:
        """В2: последний удачный ответ источника с keep_last_good (Fragment, Telegram) храним
        отдельно. Не ответил (таймаут, прокси, FLOOD_WAIT) — берём его прошлый ответ, иначе его
        лоты пропадали из выдачи до следующего обновления. Проданные из этой копии всё равно
        уберёт живой опрос. Источник, который не спрашивали, — пустой список."""
        results: dict[str, list[NFTListing] | Exception] = {}
        for s in sources.SOURCES:
            asked = s.name in load.asked
            res = got[s.name] if asked else ready.get(s.name, [])
            if s.keep_last_good:
                if asked:                           # п.13: ответил ли маркет (Fragment, Telegram)
                    await parsehealth.note(s.name, not isinstance(res, Exception), self.redis)
                res = await self._with_last_good(s.keep_last_good, s.name, load.slug, load.title, res, asked)
                if asked and s.min_every and not isinstance(got[s.name], Exception):
                    await self.redis.setex(f"nft:{s.keep_last_good}:at:{load.slug}", s.min_every, "1")
            results[s.name] = res
        return results

    async def _merge_answers(self, load: "Load", results: dict) -> dict | None:
        """Свести ответы маркетов в results. Возвращает постоянные адреса лотов Portals (ptfeed.py),
        если Portals ответил сам."""
        main = sources.PRIMARY.name
        if isinstance(gg := results[main], Exception) and (old := await self._last_primary(load.slug)):
            log.warning(f"GetGems не ответил ({type(gg).__name__}) — {len(old)} прошлых лотов для {load.title}")
            results[main] = old
        base, frag = results[main], results.get("Fragment")
        if frag is not None and not isinstance(base, Exception) and not isinstance(frag, Exception):
            results["Fragment"] = _enrich_fragment(base, frag)
        # свой источник маркета, который GetGems показывает зеркалом (Portals, 15.12.2026): ответил —
        # его лоты вместо зеркальных; не спрашивали или ошибка — зеркало как есть
        pt_addrs = None
        for s in sources.SOURCES[1:]:
            own = results.get(s.name)
            if (s.name not in load.asked or not set(s.markets) <= set(sources.PRIMARY.markets)
                    or isinstance(own, Exception) or isinstance(results[main], Exception)):
                continue
            for market in s.markets:
                mine = own if len(s.markets) == 1 else [x for x in own if x.marketplace is market]
                addrs = None
                if markets.has_feed(market):
                    pt_addrs = addrs = await ptfeed.known_addresses(self.redis, load.slug)
                results[main] = sources.replace_mirror(results[main], mine, market, addrs)
            results[s.name] = []
        return pt_addrs

    async def _after_store(self, load: "Load", gg_lots, deduped: list[NFTListing], pt_addrs: dict | None) -> None:
        """После сохранения: память, счётчики, сверки с лентами. Ни один сбой здесь загрузку не роняет."""
        r, slug, mirrored = self.redis, load.slug, load.mirrored
        if pt_addrs is not None:             # не запомнили — в следующий раз
            await _quietly(f"адреса Portals ({load.title})", ptfeed.remember_addresses(r, slug, deduped, pt_addrs))
        if isinstance(gg_lots, Exception):
            return
        if settings.UPDATES_LIVE:            # только счётчик для пульта
            await _quietly("счётчик зеркала", mirror.count_load(r, int(refresh.cost(len(gg_lots))) if mirrored else 0))
        if load.gen and load.ctx.complete:   # не сохранили — следующая загрузка снова полная
            await _quietly(f"зеркало ({load.title})", mirror.save(r, slug, load.gen, gg_lots, load.started))
        if settings.EVENTS_SHADOW:
            # сверяем с СЫРЫМ ответом GetGems: в deduped у подарка одна карточка (самая
            # дешёвая по маркетам), и лот GetGems «пропадал», когда тот же подарок дешевле на MRKT
            await _quietly(f"сверка с лентой ({load.title})", events.on_store(
                r, slug, gg_lots, mirrored[1] if mirrored else load.started, judge=not mirrored))
        if settings.UPDATES_SHADOW and not mirrored:
            await _quietly(f"сверка с updates ({load.title})", updates.on_store(r, slug, gg_lots, load.started))

    async def _store(self, collection_slug: str, deduped: list[NFTListing]) -> None:
        """Свежая выдача — в кэш (CACHE_TTL), в запасную копию (STALE_TTL) и в память процесса."""
        payload = json.dumps([vars(lot) for lot in deduped], default=str)
        ver = f"{time.time():.6f}"
        pipe = self.redis.pipeline()
        # 13.12.2026 (п.8 списка улучшений): копия — один раз и сжатой (Myth Masks 10.8 МБ → ~2 МБ);
        # свежий ключ — только метка «копия моложе CACHE_TTL». Раньше одна и та же копия лежала
        # дважды, и копии занимали 116 из 200 МБ Redis.
        pipe.setex(self._cache_key(collection_slug), CACHE_TTL, "1")
        pipe.setex(self._stale_key(collection_slug), STALE_TTL, pack_copy(payload))
        pipe.setex(self.ver_key(collection_slug), STALE_TTL, ver)
        for key_fmt, compute in ((BACKDROP_FLOOR_KEY, backdrop_floors), (MODEL_FLOOR_KEY, model_floors)):
            k, fl = key_fmt.format(collection_slug), compute(deduped)
            pipe.delete(k)
            if fl:
                pipe.hset(k, mapping={m: str(v) for m, v in fl.items()})
                pipe.expire(k, STALE_TTL)
        k, peers = PEERS_KEY.format(collection_slug), cheapest_peers(deduped)
        pipe.delete(k)
        if peers:
            pipe.hset(k, mapping={key: json.dumps(lots, ensure_ascii=False) for key, lots in peers.items()})
            pipe.expire(k, PEERS_TTL)
        await pipe.execute()
        # в памяти — копия «как из Redis» (Decimal/Enum те же), чтобы ответы не отличались.
        # Только если коллекция там уже есть (её смотрят): фоновый подогрев качает 15+
        # коллекций по кругу и иначе вытеснял из памяти те, что открывают люди, — Myth Masks
        # разбиралась из Redis (15 МБ, ~0.3 с) на каждый запрос (аудит, шаг 6, 09.12.2026).
        if collection_slug in self._mem:
            self._mem_put(collection_slug, ver, [deserialize_listing(i) for i in json.loads(payload)])


def _enrich_fragment(gg_lots: list[NFTListing], frag_lots: list[NFTListing]) -> list[NFTListing]:
    """Лотам Fragment без фона дописываем атрибуты (и модель) того же подарка из GetGems."""
    gg_attrs_by_name = {lot.name: lot.attributes for lot in gg_lots if lot.attributes.get("Backdrop")}
    out = []
    for lot in frag_lots:
        if not lot.attributes.get("Backdrop") and lot.name in gg_attrs_by_name:
            gg_a = gg_attrs_by_name[lot.name]
            lot = NFTListing(**{**vars(lot), "attributes": {**gg_a, **lot.attributes}, "model": lot.model or gg_a.get("Model")})
        out.append(lot)
    return out


def _one_card_per_gift(listings: list[NFTListing], ton_price: Decimal) -> list[NFTListing]:
    """Один подарок — одна карточка, по возрастанию цены.

    Ключ — название с номером («Myth Mask #43880»): номер уникален в коллекции, а адреса
    у одного подарка на разных маркетах разные (маркет Telegram выставляет подарки и через
    контракт в блокчейне, и GetGems видит тот же лот как свой). Приоритет: Fragment,
    затем Telegram, затем дешевле.
    """
    rank = sources.priority_of        # Fragment 0, Telegram 1, остальные 9 (sources.py)
    seen: dict[str, NFTListing] = {}
    for listing in listings:
        card = listing.name if "#" in (listing.name or "") else listing.nft_address
        cur = seen.get(card)
        if cur is None:
            seen[card] = listing
            continue
        a, b = rank(listing.marketplace), rank(cur.marketplace)
        if a < b or (a == b and usd_sort_key(listing, ton_price) < usd_sort_key(cur, ton_price)):
            seen[card] = listing
    return sorted(seen.values(), key=lambda x: usd_sort_key(x, ton_price))
