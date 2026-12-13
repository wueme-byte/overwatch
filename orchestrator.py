import os
import time
import asyncio
import json
from collections import OrderedDict
import aiohttp
from decimal import Decimal
from redis.asyncio import Redis
import badgifts
import events
import net
from jobs import start_once
from fetchers import GetGemsClient, FragmentClient
from fetchers.telegram import telegram_market
from filters import backdrop_floors, model_floors
from models import NFTListing, Marketplace
from config.settings import settings, get_fragment_cookies
import logging
log = logging.getLogger("Orchestrator")

if settings.FRAGMENT_PROXY:
    os.environ.setdefault("HTTPS_PROXY", settings.FRAGMENT_PROXY)

CACHE_TTL = settings.CACHE_TTL
TON_PRICE_FALLBACK = Decimal("3.0")
COLLECTIONS_CACHE_KEY = "nft:collections"
# флор по фонам коллекции: hash {фон: цена TON}; пишется при каждой загрузке (_store), живёт
# как запасная копия лотов. Читает штаб (hq.py) — без ожидания загрузки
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
BG_LOADS = 2
# В2: Fragment ходит через медленный прокси; у Myth Masks 15 с не хватало (~1 раз из 6).
FRAGMENT_TIMEOUT = 30.0
# маркет Telegram: 3 страницы по 100 лотов с паузами 1.2 с — обычно 4–6 с
TELEGRAM_TIMEOUT = 25.0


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


def _deserialize_listing(item: dict) -> NFTListing:
    """Восстанавливает NFTListing из JSON-кэша, приводя поля к нужным типам."""
    item = dict(item)
    item["price_ton"] = Decimal(item["price_ton"])
    if item.get("price_usd") is not None:
        item["price_usd"] = Decimal(item["price_usd"])
    item["marketplace"] = Marketplace(item["marketplace"])
    return NFTListing(**item)


def _usd_sort_key(listing: NFTListing, ton_price: Decimal) -> Decimal:
    """Приводит цену к USD для единой сортировки TON и USDT лотов."""
    return listing.price.usd(ton_price)


class NFTOrchestrator:
    def __init__(self, redis: Redis):
        self.redis = redis
        self._inflight: dict[str, asyncio.Task] = {}
        self._loading_since: dict[str, float] = {}   # когда началась идущая загрузка (loading())
        self._bg_loads = asyncio.Semaphore(BG_LOADS)  # очередь фоновых полных загрузок
        # последний известный курс TON/USD — для общей сортировки, когда в выдачу
        # подмешиваются лоты не из кэша (маркет Telegram по фильтру)
        self.ton_price: Decimal = TON_PRICE_FALLBACK
        self._ton_at: float | None = None      # когда курс последний раз получен (None — ещё ни разу)
        # В1: slug → (версия данных, готовый список NFTListing). Раньше на КАЖДЫЙ запрос
        # из Redis приходил JSON (у Myth Masks 15 МБ) и разбирался заново: ~0.7–0.85 с
        # на сервере с одним ядром, и всё это время API больше никому не отвечал.
        # Теперь разбираем один раз на каждую новую версию данных.
        self._mem: OrderedDict[str, tuple[str, list[NFTListing]]] = OrderedDict()
        # Загрузка в другом процессе (12.12.2026): в процессе слежки (watch_main.py) здесь
        # apilink.load_collection — коллекцию грузит API и кладёт в Redis, мы только читаем.
        # None — грузим сами (API).
        self.load_elsewhere = None

    def _cache_key(self, slug: str) -> str:
        return f"nft:listings:{slug}"

    def _ver_key(self, slug: str) -> str:
        # метка версии: меняется при каждой записи свежих данных (см. _do_fetch);
        # по ней видно, что разобранная копия в памяти всё ещё актуальна
        return f"nft:listings:ver:{slug}"

    def _mem_put(self, slug: str, ver: str, listings: list[NFTListing]) -> None:
        self._mem[slug] = (ver, listings)
        self._mem.move_to_end(slug)
        while len(self._mem) > MEM_MAX_COLLECTIONS:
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
        """Загрузить коллекцию в фоне, ничего не ждать (штаб: впервые увиденная коллекция)."""
        self._start_fetch(collection_slug)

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
        fetch = self._fetch_elsewhere if self.load_elsewhere else self._do_fetch
        return start_once(self._inflight, collection_slug, lambda: fetch(collection_slug),
                          log=log, what=f"Загрузка {collection_slug}")

    def loading(self) -> dict[str, float]:
        """Какие коллекции грузятся сейчас и сколько секунд (экран состояния)."""
        now = time.time()
        for slug in [s for s in self._loading_since if s not in self._inflight]:
            del self._loading_since[slug]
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
        pipe.get(self._ver_key(collection_slug))
        fresh, stale, ver = await pipe.execute()
        raw = fresh or stale
        if not raw:
            raise ValueError(f"{collection_slug}: после загрузки в Redis пусто")
        listings = [_deserialize_listing(item) for item in json.loads(raw)]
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

    async def _getgems_with_twins(self, gg: GetGemsClient, col_addr: str, display_name: str) -> list[NFTListing]:
        """Лоты GetGems по коллекции плюс лоты её двойников (см. split_twins).

        Сбой основной коллекции пробрасывается, сбой двойника только логируется.
        """
        try:
            twins = await gg.twin_addresses(col_addr)
        except Exception as e:
            log.warning(f"Не удалось получить двойников {col_addr[:10]}...: {e}")
            twins = []

        results = await asyncio.gather(
            gg.get_listings(col_addr, display_name),
            *(gg.get_listings(t, display_name, report_address=col_addr) for t in twins),
            return_exceptions=True,
        )
        if isinstance(results[0], Exception):
            raise results[0]

        listings = list(results[0])
        for twin, res in zip(twins, results[1:], strict=True):
            if isinstance(res, Exception):
                log.warning(f"Двойник {twin[:10]}... не загрузился: {res}")
            else:
                log.debug(f"Двойник {twin[:10]}...: +{len(res)} лотов")
                listings.extend(res)
        return listings

    async def _with_last_good(self, short: str, source: str, slug: str, display_name: str,
                              result, asked: bool):
        """Удачный ответ источника запоминаем; при ошибке подставляем прошлый удачный."""
        key = f"nft:{short}:{slug}"
        if isinstance(result, Exception):
            saved = await self.redis.get(key)
            if saved:
                log.warning(f"{source} не ответил ({type(result).__name__}) — беру прошлый ответ для {display_name}")
                return [_deserialize_listing(i) for i in json.loads(saved)]
            return result
        if asked:
            await self.redis.setex(key, STALE_TTL, json.dumps([vars(lot) for lot in result], default=str))
        return result

    async def _from_cache(self, collection_slug: str) -> tuple[list[NFTListing] | None, bool]:
        """Копия из памяти или Redis, без загрузки: (лоты или None, свежая ли)."""
        key = self._cache_key(collection_slug)
        # одним обращением к Redis: жив ли свежий кэш и какая версия данных
        pipe = self.redis.pipeline()
        pipe.exists(key)
        pipe.get(self._ver_key(collection_slug))
        fresh_alive, ver = await pipe.execute()

        mem = self._mem.get(collection_slug)
        if mem and ver and mem[0] == ver:
            self._mem.move_to_end(collection_slug)
            return mem[1], bool(fresh_alive)

        # в памяти нет или там старая версия — разбираем из Redis (один раз)
        raw = await self.redis.get(key) if fresh_alive else None
        fresh = raw is not None
        if raw is None:
            raw = await self.redis.get(self._stale_key(collection_slug))
        if not raw:
            return None, False
        listings = [_deserialize_listing(item) for item in json.loads(raw)]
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
        return await asyncio.shield(self._start_fetch(collection_slug))

    async def read_copy(self, collection_slug: str) -> list[NFTListing]:
        """Копия как есть, ничего не загружая (слежка сама решает, когда обновлять — refresh.py)."""
        listings, _ = await self._from_cache(collection_slug)
        return listings or []

    async def copy_age(self, collection_slug: str) -> float | None:
        """Сколько секунд назад записана копия; копии нет — None."""
        ver = await self.redis.get(self._ver_key(collection_slug))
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
        if not net.gg_background.get() or not await self.redis.exists(self._stale_key(collection_slug)):
            return await self._do_fetch_now(collection_slug)
        async with self._bg_loads:
            return await self._do_fetch_now(collection_slug)

    async def _do_fetch_now(self, collection_slug: str) -> list[NFTListing]:
        started = time.time()      # для сверки с лентой событий (events.on_store)
        session = net.session()
        gg = GetGemsClient(session, api_key=settings.GETGEMS_API_KEY)
        col_addr, col_name = await self._resolve(gg, collection_slug)
        display_name = col_name or col_addr[:10] + "..."

        # источники загружаются параллельно; ответ каждого — по его имени
        sources = {
            "GetGems": self._getgems_with_twins(gg, col_addr, display_name),
            "ton": self._current_ton_price(session),
        }
        frag_cookies = get_fragment_cookies()
        if not frag_cookies:
            log.info("Fragment cookies not configured — skipping Fragment")
        elif not col_name:
            # без имени Fragment вернёт чужие подарки — лучше пропустить источник
            log.warning(f"Имя коллекции {col_addr[:10]}... не определено — Fragment пропущен")
        else:
            sources["Fragment"] = asyncio.wait_for(
                FragmentClient(frag_cookies).get_listings(col_addr, col_name), timeout=FRAGMENT_TIMEOUT)
        # внутренний маркет Telegram (отдельный маркет, свой сборщик — fetchers/telegram.py)
        if telegram_market.enabled and col_name:
            sources["Telegram"] = asyncio.wait_for(
                telegram_market.get_listings(col_addr, col_name), timeout=TELEGRAM_TIMEOUT)
        got = dict(zip(sources, await asyncio.gather(*sources.values(), return_exceptions=True), strict=True))

        ton_price = got["ton"] if isinstance(got["ton"], Decimal) else self.ton_price
        log.debug(f"Курс TON: ${ton_price}")

        # В2: последний удачный ответ Fragment и Telegram храним отдельно. Если источник
        # не ответил (таймаут, прокси, FLOOD_WAIT), берём его прошлый ответ — иначе его
        # лоты пропадали из выдачи до следующего обновления. Проданные из этой копии
        # всё равно уберёт живой опрос.
        frag = await self._with_last_good("frag", "Fragment", collection_slug, display_name,
                                          got.get("Fragment", []), "Fragment" in sources)
        tg = await self._with_last_good("tg", "Telegram", collection_slug, display_name,
                                        got.get("Telegram", []), "Telegram" in sources)
        gg_lots = got["GetGems"]
        if not isinstance(gg_lots, Exception) and not isinstance(frag, Exception):
            frag = _enrich_fragment(gg_lots, frag)

        all_listings: list[NFTListing] = []
        for source, result in (("GetGems", gg_lots), ("Fragment", frag), ("Telegram", tg)):
            if isinstance(result, Exception):
                log.warning(f"Fetcher error [{source}] ({display_name}): "
                            f"{type(result).__name__}: {result!r}")
            else:
                all_listings.extend(result)

        deduped = _one_card_per_gift(badgifts.clean(all_listings), ton_price)
        await self._store(collection_slug, deduped)
        if settings.EVENTS_SHADOW and not isinstance(gg_lots, Exception):
            try:
                # сверяем с СЫРЫМ ответом GetGems: в deduped у подарка одна карточка (самая
                # дешёвая по маркетам), и лот GetGems «пропадал», когда тот же подарок дешевле на MRKT
                await events.on_store(self.redis, collection_slug, gg_lots, started)
            except Exception as e:      # сверка — только статистика, загрузку не роняет
                log.warning(f"сверка с лентой ({display_name}): {type(e).__name__}: {e!r}")
        return deduped

    async def _store(self, collection_slug: str, deduped: list[NFTListing]) -> None:
        """Свежая выдача — в кэш (CACHE_TTL), в запасную копию (STALE_TTL) и в память процесса."""
        payload = json.dumps([vars(lot) for lot in deduped], default=str)
        ver = f"{time.time():.6f}"
        pipe = self.redis.pipeline()
        pipe.setex(self._cache_key(collection_slug), CACHE_TTL, payload)
        pipe.setex(self._stale_key(collection_slug), STALE_TTL, payload)
        pipe.setex(self._ver_key(collection_slug), STALE_TTL, ver)
        for key_fmt, compute in ((BACKDROP_FLOOR_KEY, backdrop_floors), (MODEL_FLOOR_KEY, model_floors)):
            k, fl = key_fmt.format(collection_slug), compute(deduped)
            pipe.delete(k)
            if fl:
                pipe.hset(k, mapping={m: str(v) for m, v in fl.items()})
                pipe.expire(k, STALE_TTL)
        await pipe.execute()
        # в памяти — копия «как из Redis» (Decimal/Enum те же), чтобы ответы не отличались.
        # Только если коллекция там уже есть (её смотрят): фоновый подогрев качает 15+
        # коллекций по кругу и иначе вытеснял из памяти те, что открывают люди, — Myth Masks
        # разбиралась из Redis (15 МБ, ~0.3 с) на каждый запрос (аудит, шаг 6, 09.12.2026).
        if collection_slug in self._mem:
            self._mem_put(collection_slug, ver, [_deserialize_listing(i) for i in json.loads(payload)])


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
    rank = {Marketplace.FRAGMENT: 0, Marketplace.TELEGRAM: 1}
    seen: dict[str, NFTListing] = {}
    for listing in listings:
        card = listing.name if "#" in (listing.name or "") else listing.nft_address
        cur = seen.get(card)
        if cur is None:
            seen[card] = listing
            continue
        a, b = rank.get(listing.marketplace, 9), rank.get(cur.marketplace, 9)
        if a < b or (a == b and _usd_sort_key(listing, ton_price) < _usd_sort_key(cur, ton_price)):
            seen[card] = listing
    return sorted(seen.values(), key=lambda x: _usd_sort_key(x, ton_price))
