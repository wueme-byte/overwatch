"""Источники лотов — у каждого маркета своё место (13.12.2026, п.1 списка улучшений после аудита).

Раньше все маркеты были вписаны прямо в orchestrator._do_fetch_now. Теперь каждый источник —
отдельный объект с одним и тем же видом:

  * name          — имя в логах и в ответах («GetGems», «Fragment», «Telegram»);
  * markets       — какие маркеты он приносит (Marketplace);
  * priority      — кто главнее, когда один подарок есть на нескольких маркетах
                    (меньше — главнее; склейка orchestrator._one_card_per_gift);
  * timeout       — сколько ждать ответ (None — без своего предела);
  * keep_last_good — ключ запасной копии в Redis: источник не ответил — берём его прошлый ответ;
  * min_every      — одну коллекцию спрашивать не чаще (с), между запросами — та же запасная копия;
  * enabled(ctx)  — спрашивать ли его для этой коллекции;
  * fetch(ctx)    — все лоты коллекции в NFTListing;
  * check(lot)    — цена лота прямо сейчас (строка в TON) или None, если уже не продаётся;
                    проверка перед уведомлением (watcher._verify). Не умеет — checks = ().

Как подключить официальный API маркета (MRKT, Portals): новый класс здесь (или в fetchers/),
отдающий тот же NFTListing, и одна строка в SOURCES. Слежка, инструменты и приложение работают
с NFTListing и не меняются. Лоты MRKT и Portals приходят и через GetGems (ExternalSale) —
это «зеркало»: когда есть свой источник маркета, зеркальные лоты этого маркета заменяются его
лотами (replace_mirror). Свой источник не ответил — остаётся зеркало, как было.

Portals — свой источник с 15.12.2026 (PortalsSource, Partner API, только чтение).
"""
import asyncio
import logging
from dataclasses import dataclass, replace

import net

from config import tuning
from config.settings import get_fragment_cookies
from fetchers import FragmentClient, GetGemsClient, portals
from fetchers.telegram import telegram_market
from models import Marketplace, NFTListing

log = logging.getLogger("Sources")


@dataclass
class FetchCtx:
    """Что известно о коллекции перед загрузкой."""
    gg: GetGemsClient
    col_addr: str
    col_name: str          # "" — имя не определено
    display_name: str
    slug: str
    complete: bool = True  # False — часть лотов GetGems не загрузилась (двойник)


class ListingSource:
    name = ""
    markets: tuple[Marketplace, ...] = ()
    checks: tuple[Marketplace, ...] = ()   # для каких маркетов умеет check()
    priority = 9
    timeout: float | None = None
    keep_last_good: str | None = None
    min_every = 0              # с — одну коллекцию не чаще; между запросами — запасная копия

    def enabled(self, ctx: FetchCtx) -> bool:
        return True

    async def fetch(self, ctx: FetchCtx) -> list[NFTListing]:
        raise NotImplementedError

    async def check(self, lot: NFTListing) -> str | None:
        raise NotImplementedError

    async def run(self, ctx: FetchCtx) -> list[NFTListing]:
        """fetch с пределом времени источника."""
        if self.timeout is None:
            return await self.fetch(ctx)
        return await asyncio.wait_for(self.fetch(ctx), timeout=self.timeout)


class GetGemsSource(ListingSource):
    """GetGems: свои лоты и чужие (ExternalSale — MRKT и Portals), плюс коллекции-двойники.
    Без него загрузка не имеет смысла: его сбой пробрасывается (orchestrator)."""
    name = "GetGems"
    markets = (Marketplace.GETGEMS, Marketplace.MRKT, Marketplace.PORTALS)
    checks = markets

    async def fetch(self, ctx: FetchCtx) -> list[NFTListing]:
        gg = ctx.gg
        try:
            twins = await gg.twin_addresses(ctx.col_addr)
        except Exception as e:
            log.warning(f"Не удалось получить двойников {ctx.col_addr[:10]}...: {e}")
            twins, ctx.complete = [], False
        results = await asyncio.gather(
            gg.get_listings(ctx.col_addr, ctx.display_name),
            *(gg.get_listings(t, ctx.display_name, report_address=ctx.col_addr) for t in twins),
            return_exceptions=True,
        )
        if isinstance(results[0], Exception):
            raise results[0]
        listings = list(results[0])
        for twin, res in zip(twins, results[1:], strict=True):
            if isinstance(res, Exception):
                ctx.complete = False
                log.warning(f"Двойник {twin[:10]}... не загрузился: {res}")
            else:
                log.debug(f"Двойник {twin[:10]}...: +{len(res)} лотов")
                listings.extend(res)
        return listings

    async def check(self, lot: NFTListing) -> str | None:
        from firstpage import sale_price
        return await sale_price(net.session(), lot.nft_address)


class FragmentSource(ListingSource):
    name = "Fragment"
    markets = (Marketplace.FRAGMENT,)
    priority = 0               # подарок на Fragment — карточка Fragment (там он реально лежит)
    timeout = 30.0             # В2: медленный прокси; у Myth Masks 15 с не хватало (~1 раз из 6)
    keep_last_good = "frag"
    min_every = tuning.FRAG_EVERY   # платный трафик прокси

    def enabled(self, ctx: FetchCtx) -> bool:
        if not get_fragment_cookies():
            log.info("Fragment cookies not configured — skipping Fragment")
            return False
        if not ctx.col_name:
            # без имени Fragment вернёт чужие подарки — лучше пропустить источник
            log.warning(f"Имя коллекции {ctx.col_addr[:10]}... не определено — Fragment пропущен")
            return False
        return True

    async def fetch(self, ctx: FetchCtx) -> list[NFTListing]:
        return await FragmentClient(get_fragment_cookies()).get_listings(ctx.col_addr, ctx.col_name)


class TelegramSource(ListingSource):
    """Внутренний маркет Telegram (свой сборщик — fetchers/telegram.py)."""
    name = "Telegram"
    markets = (Marketplace.TELEGRAM,)
    priority = 1
    timeout = 25.0             # 3 страницы по 100 лотов с паузами 1.2 с — обычно 4–6 с
    keep_last_good = "tg"

    def enabled(self, ctx: FetchCtx) -> bool:
        return bool(telegram_market.enabled and ctx.col_name)

    async def fetch(self, ctx: FetchCtx) -> list[NFTListing]:
        return await telegram_market.get_listings(ctx.col_addr, ctx.col_name)


class PortalsSource(ListingSource):
    """Portals напрямую, Partner API (fetchers/portals.py): самые дешёвые лоты коллекции и
    проверка лота перед уведомлением. Заменяет зеркальные лоты Portals из GetGems
    (replace_mirror в orchestrator); не ответил — зеркало остаётся."""
    name = "Portals"
    markets = (Marketplace.PORTALS,)
    timeout = 30.0             # до 6 страниц при 1 запросе в секунду (+ очередь с другими)

    @property
    def checks(self) -> tuple[Marketplace, ...]:
        return (Marketplace.PORTALS,) if portals.enabled() else ()

    def enabled(self, ctx: FetchCtx) -> bool:
        return portals.enabled() and bool(ctx.col_name)

    async def fetch(self, ctx: FetchCtx) -> list[NFTListing]:
        # человек ждёт коллекцию — 100 самых дешёвых (2 запроса); фон дособирает до PT_MAX_LISTINGS
        limit = tuning.PT_MAX_LISTINGS if net.gg_background.get() else tuning.PT_USER_LISTINGS
        return await portals.listings(ctx.col_name, ctx.col_addr, limit)

    async def check(self, lot: NFTListing) -> str | None:
        try:
            return await portals.price_now(lot.name)
        except Exception as e:
            # Portals не ответил — проверим, как раньше, через GetGems (если у лота настоящий адрес)
            if lot.nft_address.startswith("pt:"):
                raise
            log.info(f"проверка на Portals не удалась ({type(e).__name__}: {e}) — через GetGems")
            return await PRIMARY.check(lot)


def replace_mirror(gg_lots: list[NFTListing], own: list[NFTListing], market: Marketplace,
                   addrs: dict[str, str] | None = None) -> list[NFTListing]:
    """Выдача GetGems, где зеркальные лоты `market` заменены лотами его собственного источника.

    own — самые дешёвые лоты маркета по его API, по возрастанию цены. own.complete (по умолчанию
    True) — это все лоты маркета, и зеркальные убираются все (зеркало показывало проданные и
    снятые). False — свой источник видел лоты только до своей самой высокой цены: зеркальные
    дороже неё остаются (их проверит слежка перед уведомлением), дешевле — убираются.
    Лот, который есть и в зеркале, берёт его адрес и картинку: по адресу его узнают живой опрос,
    первая страница GetGems и цели (live.py, firstpage.py, target_watch.py).
    addrs — постоянные адреса лотов {подарок: адрес} (ptfeed.ADDR_KEY): они главнее — по адресу
    слежка помнит, о чём писала, и смена адреса дала бы второе сообщение о том же лоте."""
    mirror = {lot.name: lot for lot in gg_lots if lot.marketplace is market}
    top = own[-1].price_ton if own and not getattr(own, "complete", True) else None
    names = {lot.name for lot in own}
    kept = [lot for lot in gg_lots
            if lot.marketplace is not market or (top is not None and lot.price_ton >= top and lot.name not in names)]
    fixed = [replace(lot, uid=m.uid, nft_address=m.nft_address, image_url=m.image_url or lot.image_url)
             if (m := mirror.get(lot.name)) else lot for lot in own]
    out = kept + fixed
    if addrs:
        out = [replace(lot, uid=f"{market.value.lower()}:{a}", nft_address=a)
               if lot.marketplace is market and (a := addrs.get(lot.name)) and a != lot.nft_address else lot
               for lot in out]
    return out


# Порядок важен: в нём лоты складываются в общую выдачу. Первый — главный (без него копии нет).
SOURCES: list[ListingSource] = [GetGemsSource(), FragmentSource(), TelegramSource(), PortalsSource()]
PRIMARY = SOURCES[0]


def by_name(name: str) -> ListingSource | None:
    return next((s for s in SOURCES if s.name == name), None)


def priority_of(market: Marketplace) -> int:
    """Приоритет маркета при склейке одного подарка (меньше — главнее)."""
    return min((s.priority for s in SOURCES if market in s.markets), default=9)


def checker_for(market: Marketplace) -> ListingSource | None:
    """Кто умеет проверить лот этого маркета перед уведомлением; None — проверить нечем.
    Свой источник маркета (меньше маркетов) точнее зеркала: Portals — через Portals, не GetGems."""
    able = [s for s in SOURCES if market in s.checks]
    return min(able, key=lambda s: len(s.markets), default=None)


def checked_markets() -> set[str]:
    """Маркеты, чьи лоты проверяются перед уведомлением (названия, как в Marketplace.value)."""
    return {m.value for s in SOURCES for m in s.checks}
