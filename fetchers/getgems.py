import time
from urllib.parse import urlparse
import asyncio
import aiohttp
from decimal import Decimal
from models import NFTListing, Marketplace
import logging
import weakref

import net
from net import GETGEMS_API

log = logging.getLogger("GetGems")

# Параллельная загрузка больших коллекций (см. GetGemsClient.get_listings)
SEQUENTIAL_PAGES = 3          # столько страниц грузим по очереди, прежде чем делить по цене
GG_CONCURRENCY = 6            # одновременных запросов к GetGems на одну загрузку
# 14.12.2026: и не больше GG_TOTAL на весь процесс — друзья открыли сразу несколько больших коллекций,
# 3 загрузки × 6 = 18 запросов в одну секунду, и GetGems 14 раз ответил 429 (у него есть и лимит на пачки)
GG_TOTAL = 8
WAIT_429 = (5, 10, 20, 40, 60)   # с — паузы перед повторами страницы: лимит GetGems…
WAIT_FAIL = (1, 4)               # …и сбой сервера или сети
_total: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


def _total_sem() -> asyncio.Semaphore:
    """Общий на процесс семафор (свой у каждого цикла событий — в тестах их много)."""
    loop = asyncio.get_running_loop()
    if loop not in _total:
        _total[loop] = asyncio.Semaphore(GG_TOTAL)
    return _total[loop]
# границы участков: цена после первых страниц × множитель (у пола лотов гуще всего)
LANE_MULTS = (1.03, 1.07, 1.12, 1.2, 1.3, 1.45, 1.65, 2, 2.6, 3.5, 5, 8, 15, 40)


class ApiError(Exception):
    """GetGems отказал: status — HTTP, code — его код ошибки (например SALE_PRICE_CHANGED)."""

    def __init__(self, status: int, code: str, text: str = ""):
        super().__init__(f"{status} {code} {text}".strip())
        self.status, self.code = status, code


# ── отдельные запросы для Autobuy (strike/, 24.12.2026) ──
async def _call(method: str, path: str, **kw) -> dict:
    await net.gg_slot()
    async with net.session().request(method, f"{GETGEMS_API}{path}", headers=net.gg_headers(),
                                     timeout=aiohttp.ClientTimeout(total=10), **kw) as r:
        if r.status == 429:
            net.gg_429()
        try:
            data = await r.json(content_type=None) or {}
        except ValueError:
            data = {}
        if not r.ok:
            err = (data.get("errors") or [{}])[0]
            raise ApiError(r.status, str(err.get("errorCode") or ""), str(err.get("message") or "")[:200])
        return data.get("response") or {}


async def gifts_history(**params) -> tuple[list[dict], str | None]:
    """Выставления подарков на продажу по всем коллекциям: (события, курсор)."""
    d = await _call("GET", "/nfts/history/gifts", params={"types": "putUpForSale", **params})
    return d.get("items") or [], d.get("cursor")


async def updates(**params) -> tuple[list[dict], str | None]:
    """Поток изменившихся NFT всего GetGems, с sale любого маркета: (NFT, курсор). Без after — только последний."""
    d = await _call("GET", "/nfts/updates", params=params)
    return d.get("items") or [], d.get("cursor")


async def nft(address: str) -> dict:
    """Подарок сейчас: признаки (attributes) и объявление (sale)."""
    return await _call("GET", f"/nft/{address}")


async def buy_tx(address: str, version: str, buyer: str) -> dict:
    """Готовый перевод для покупки. Денег не трогает: подписать и отправить должны мы сами."""
    return await _call("POST", f"/nfts/buy-fix-price/{address}", json={"version": version, "userAddress": buyer})


async def tx_status(tx: dict) -> str:
    """Чем кончилась покупка по переводу из buy_tx: NotReady, Ready (подарок наш) или Failed (опередили)."""
    m = tx["list"][0]
    d = await _call("POST", "/check-tx-status", json={"uuid": tx["uuid"], **{k: m[k] for k in (
        "to", "amount", "check", "context")}})
    return d.get("state") or "NotReady"


async def move_to_tg(address: str, owner: str) -> dict:
    """Готовый перевод, который выводит подарок с релеера GetGems в Telegram; подписать должен владелец подарка."""
    return await _call("POST", "/gifts/offchain/move-to-tg", json={"nftAddress": address, "userAddress": owner})


def cursor_price(cursor: str | None) -> float | None:
    """Цена из курсора GetGems "2,9.5,41515" → 9.5 (None, если формат другой)."""
    try:
        return float(cursor.split(",")[1])
    except (AttributeError, IndexError, ValueError):
        return None


def _normalize(s: str) -> str:
    """Нижний регистр + нормализация апострофов."""
    return s.lower().replace("\u2019", "'").replace("\u2018", "'")


async def fetch_gift_collections(api_key: str = "") -> list[dict]:
    """Все gift-коллекции GetGems (сырые записи, вместе с двойниками).
    Бросает исключение, если GetGems ответил ошибкой или не вернул ничего —
    чтобы вызывающий НЕ закэшировал пустой список.
    Обход страниц — тот же, что у GetGemsClient (раньше был свой второй экземпляр)."""
    client = GetGemsClient(net.session(), api_key)
    raw = [c async for c in client._iter_collections()]
    if not raw:
        raise RuntimeError("GetGems вернул пустой список коллекций")
    return raw


# ── Внешние маркеты ────────────────────────────────────────────────────────────
# GetGems отдаёт в /nfts/on-sale и чужие лоты: sale.type == "ExternalSale",
# sale.link — прямая ссылка на лот в маркете. fullPrice — сумма для покупателя
# (у MRKT GetGems уже прибавил его 2%, у Portals цена как на самом маркете).
# В4: бот маркетплейса на t.me → маркетплейс. Раньше ссылку проверяли «содержит ли
# она кусок t.me/mrkt» — проходила любая строка с этим куском где угодно, в том числе
# javascript:-ссылка. Теперь разбираем ссылку: только https, только t.me, бот — первым в пути.
_EXTERNAL_MARKETS = {
    "mrkt": Marketplace.MRKT,
    "portals": Marketplace.PORTALS,
}


def marketplace_of(link: str) -> Marketplace | None:
    try:
        u = urlparse(link)
    except ValueError:
        return None
    if u.scheme != "https" or u.hostname != "t.me":
        return None
    bot = u.path.lstrip("/").split("/", 1)[0].lower()
    return _EXTERNAL_MARKETS.get(bot)


def is_mrkt_sale(sale: dict | None) -> bool:
    """Лот MRKT, который GetGems продаёт через API (есть version). У лотов Portals её нет."""
    s = sale or {}
    return bool(s.get("type") == "ExternalSale" and s.get("version") and s.get("currency") == "TON"
                and int(s.get("fullPrice") or 0) > 0 and marketplace_of(s.get("link") or "") is Marketplace.MRKT)


# ── Коллекции-двойники ─────────────────────────────────────────────────────────
# У обычной gift-коллекции ownerAddress == address. Но GetGems заводит и свои
# коллекции-двойники (owner — кошелёк GetGems): подарки, лежащие на его релеере.
# Пример: «Myth Mask» (76 лотов, только GetGems) при основной «Myth Masks».
# Двойник прячется из списка, а его лоты подмешиваются в основную коллекцию.

def _stem(name: str) -> str:
    """«Myth Masks» и «Myth Mask» → «myth mask»."""
    n = _normalize(name).strip()
    return n[:-1] if n.endswith("s") else n


def split_twins(cols: list[dict]) -> tuple[list[dict], dict[str, list[str]]]:
    """Делит коллекции на основные и двойники.

    Возвращает (основные коллекции, {адрес основной: [адреса двойников]}).
    Коллекция, у которой не нашлось основной пары, считается основной.
    """
    def is_own(c: dict) -> bool:
        return not c.get("ownerAddress") or c.get("ownerAddress") == c.get("address")

    main_by_stem = {_stem(c.get("name") or ""): c for c in cols if is_own(c)}
    mains: list[dict] = []
    twins: dict[str, list[str]] = {}
    for c in cols:
        main = None if is_own(c) else main_by_stem.get(_stem(c.get("name") or ""))
        if main is None:
            mains.append(c)
        else:
            twins.setdefault(main["address"], []).append(c["address"])
    return mains, twins


_COLLECTIONS_TTL = 3600
_collections_cache: tuple[float, list[dict]] | None = None


class GetGemsClient:
    def __init__(self, session: aiohttp.ClientSession, api_key: str = ""):
        self.session = session
        self.headers = net.gg_headers(api_key)

    async def _iter_collections(self):
        """Постранично отдаёт gift-коллекции GetGems."""
        cursor = None

        while True:
            params = {"limit": 100}
            if cursor:
                params["after"] = cursor

            await net.gg_slot()
            async with self.session.get(
                f"{GETGEMS_API}/gifts/collections",
                params=params,
                headers=self.headers,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()

            response = data.get("response", {})
            items = response.get("items") or []
            cursor = response.get("cursor")

            for col in items:
                yield col

            if not cursor or len(items) < 100:
                break

    async def _all_collections(self) -> list[dict]:
        """Все gift-коллекции, кэш в памяти процесса на час."""
        global _collections_cache
        if _collections_cache and time.time() - _collections_cache[0] < _COLLECTIONS_TTL:
            return _collections_cache[1]
        try:
            cols = [c async for c in self._iter_collections()]
        except Exception as e:
            if _collections_cache is None:
                raise
            # список почти не меняется: без него не загрузились бы и остальные маркеты
            log.warning(f"список коллекций не обновился ({type(e).__name__}) — беру прошлый")
            return _collections_cache[1]
        _collections_cache = (time.time(), cols)
        return cols

    async def _main_collections(self) -> list[dict]:
        return split_twins(await self._all_collections())[0]

    async def twin_addresses(self, main_address: str) -> list[str]:
        """Адреса коллекций-двойников, чьи лоты надо подмешать в main_address."""
        return split_twins(await self._all_collections())[1].get(main_address, [])

    async def search_collection(self, query: str) -> tuple[str, str] | None:
        """Ищет коллекцию по имени среди gift коллекций. Возвращает (address, name) или None.

        Приоритет совпадений: точное → starts with → contains.
        Апострофы нормализуются перед сравнением.
        """
        query_norm = _normalize(query)

        exact: tuple[str, str] | None = None
        starts: tuple[str, str] | None = None
        contains: tuple[str, str] | None = None

        for col in await self._main_collections():
            name = col.get("name") or ""
            name_norm = _normalize(name)
            pair = (col["address"], name)

            if name_norm == query_norm:
                return pair  # точное — сразу возвращаем
            if starts is None and name_norm.startswith(query_norm):
                starts = pair
            if contains is None and query_norm in name_norm:
                contains = pair

        return exact or starts or contains

    async def name_by_address(self, address: str) -> str:
        """Обратный поиск: имя коллекции по её адресу. Пустая строка, если не нашли."""
        for col in await self._all_collections():
            if col.get("address") == address:
                return col.get("name") or ""
        return ""

    def _sem(self) -> asyncio.Semaphore:
        # не больше GG_CONCURRENCY одновременных запросов на клиента — лимит GetGems 400 запросов / 5 мин с IP
        if not hasattr(self, "_semaphore"):
            self._semaphore = asyncio.Semaphore(GG_CONCURRENCY)
        return self._semaphore

    async def _on_sale_page(self, collection_address: str, cursor: str | None) -> tuple[list[dict], str | None]:
        """Одна страница /nfts/on-sale (100 лотов). 429, сбой сервера или сети — повторяем: раньше одна
        неудачная страница выбрасывала всю загрузку (до ~130 запросов). Слежка (gg_patience) не ждёт:
        ей ошибка сразу, она возьмёт прошлую страницу."""
        params = {"limit": 100}
        if cursor:
            params["after"] = cursor
        limited = failed = 0
        while True:
            try:
                async with self._sem(), _total_sem():
                    await net.gg_slot()
                    async with self.session.get(
                        f"{GETGEMS_API}/nfts/on-sale/{collection_address}",
                        params=params,
                        headers=self.headers,
                        timeout=aiohttp.ClientTimeout(total=15),
                    ) as resp:
                        if resp.status == 429:
                            net.gg_429()
                        resp.raise_for_status()
                        data = await resp.json()
            except (aiohttp.ClientError, TimeoutError) as e:
                status = getattr(e, "status", 0)
                if status == 429 and limited < len(WAIT_429):
                    wait = WAIT_429[limited]
                    limited += 1
                elif (status == 0 or status >= 500) and failed < len(WAIT_FAIL):
                    wait = WAIT_FAIL[failed]
                    failed += 1
                else:
                    raise
                if net.gg_patience.get() is not None:
                    raise
                log.warning(f"страница GetGems: {type(e).__name__} {status or ''} — повтор через {wait} с")
                await asyncio.sleep(wait)          # место в очереди загрузок уже отдали другим
                continue
            response = data.get("response", {})
            items = response.get("items") or []
            next_cursor = response.get("cursor")
            log.debug(f"fetched batch: {len(items)} items, cursor={bool(next_cursor)}")
            await asyncio.sleep(0.2)
            return items, next_cursor

    async def _on_sale_lane(self, collection_address: str, start: str | None, stop_price: float | None) -> list[dict]:
        """Листает страницы от курсора start, пока цена в курсоре не дойдёт до stop_price
        (None — до конца). Лоты на границе могут попасть и в соседний участок — дубли
        потом убираются по адресу NFT."""
        out: list[dict] = []
        cursor = start
        while True:
            items, cursor = await self._on_sale_page(collection_address, cursor)
            out.extend(items)
            if not cursor or len(items) < 100:
                return out
            if stop_price is not None:
                p = cursor_price(cursor)
                if p is None or p >= stop_price:
                    return out

    async def first_page(self, collection_address: str) -> list[dict]:
        """Первая страница /nfts/on-sale (100 самых дешёвых лотов) — сырые лоты GetGems.
        Публично (13.12.2026, п.9 списка улучшений): ей пользуется слежка (watch_lots)."""
        items, _ = await self._on_sale_page(collection_address, None)
        return items

    def parse(self, items: list[dict], collection_name: str, report_address: str) -> list[NFTListing]:
        """Сырые лоты GetGems → NFTListing (без повторов по адресу). Публично (13.12.2026, п.9)."""
        listings: list[NFTListing] = []
        self._parse_items(items, collection_name, report_address, listings, set())
        return listings

    def _parse_items(self, items: list[dict], collection_name: str, report_address: str,
                     listings: list[NFTListing], seen: set[str]) -> None:
        """Превращает сырые лоты GetGems в NFTListing (без повторов по адресу NFT)."""
        for item in items:
            sale = item.get("sale")
            if not sale:
                continue

            price_nano = int(sale.get("fullPrice", 0))
            if price_nano == 0:
                continue

            currency = sale.get("currency", "TON")  # "TON" или "USDT"

            nft_addr = item.get("address", "")
            if nft_addr in seen:
                continue
            seen.add(nft_addr)

            marketplace = Marketplace.GETGEMS
            listing_url = f"https://getgems.io/nft/{nft_addr}"
            if sale.get("type") == "ExternalSale":
                # лот на MRKT/Portals: ведём прямо туда. Незнакомый маркет —
                # оставляем страницу GetGems, кнопка «купить» там перекинет сама
                link = sale.get("link") or ""
                external = marketplace_of(link)
                if external:
                    marketplace, listing_url = external, link
            name = item.get("name") or "Unknown"
            raw_attrs = item.get("attributes") or []
            attributes = {
                a.get("traitType", ""): a.get("value", "")
                for a in raw_attrs
                if a.get("traitType")
            }
            model = attributes.get("Model") or attributes.get("model") or None

            divisor = Decimal(10**6) if currency == "USDT" else Decimal(10**9)
            price_amount = Decimal(price_nano) / divisor
            # для сортировки храним цену в единых единицах (нано-единицы исходной валюты)
            # USDT-лоты хранятся с price_nano как есть — сортируются отдельно от TON
            listings.append(NFTListing(
                uid=f"{marketplace.value.lower()}:{nft_addr}",
                name=name,
                collection_name=collection_name,
                collection_address=report_address,
                nft_address=nft_addr,
                price_nano=price_nano,
                price_ton=price_amount,
                price_usd=price_amount if currency == "USDT" else None,
                marketplace=marketplace,
                listing_url=listing_url,
                image_url=item.get("image"),
                fetched_at=time.time(),
                model=model,
                attributes=attributes,
                currency=currency,
            ))


    async def get_listings(
        self,
        collection_address: str,
        collection_name: str,
        report_address: str | None = None,
    ) -> list[NFTListing]:
        """Лоты коллекции. report_address — адрес, под которым записать лоты
        (для двойника — адрес основной коллекции).

        GetGems отдаёт лоты по возрастанию цены, курсор вида "2,<цена>,<id>".
        Первые SEQUENTIAL_PAGES страниц грузим по очереди (маленьким коллекциям
        этого хватает). Если лотов больше — делим остаток по цене на участки
        и грузим их параллельно: курсор "2,<цена>,0" начинает выдачу с этой цены.
        """
        report_address = report_address or collection_address
        listings: list[NFTListing] = []
        seen: set[str] = set()

        cursor = None
        for _ in range(SEQUENTIAL_PAGES):
            items, cursor = await self._on_sale_page(collection_address, cursor)
            self._parse_items(items, collection_name, report_address, listings, seen)
            if not cursor or len(items) < 100:
                log.info(f"total listings: {len(listings)}")
                return listings

        parts = cursor.split(",")
        base = cursor_price(cursor)
        if len(parts) != 3 or base is None or base <= 0:
            # незнакомый формат курсора — по-старому, страница за страницей
            log.warning(f"unknown cursor format {cursor!r}, sequential fetch")
            lanes = [(cursor, None)]
        else:
            prefix = parts[0]
            bounds = [round(base * m, 6) for m in LANE_MULTS]
            lanes = [(cursor, bounds[0])]
            for i, b in enumerate(bounds):
                stop = bounds[i + 1] if i + 1 < len(bounds) else None
                lanes.append((f"{prefix},{b},0", stop))

        t0 = time.time()
        results = await asyncio.gather(
            *(self._on_sale_lane(collection_address, start, stop) for start, stop in lanes),
            return_exceptions=True,
        )
        for r in results:
            if isinstance(r, Exception):
                raise r
        for items in results:
            self._parse_items(items, collection_name, report_address, listings, seen)

        log.info(f"total listings: {len(listings)} ({len(lanes)} lanes, {time.time() - t0:.1f}s)")
        return listings
