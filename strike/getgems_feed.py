"""Новые лоты GetGems для Autobuy (24.12.2026). Работает в кассире.

Почему не в api, как лента Portals: кассир знает включённые Strike, поэтому
  * лента молчит, пока на GetGems никто ничего не ловит (лимит GetGems — 400 запросов за 5 минут на всё);
  * в событии нет модели и фона, их читаем вторым запросом — и только у лотов, подходящих по цене.

Читаем курсором (after), как просит документация: minTime у GetGems — для событий старше 10 минут.
Лоты MRKT приносит поток updates.py из api: там сразу и цена, и модель. Отсюда ему
только знак, что они кому-то нужны (STREAM_KEY).
Пока лента работает, она держит ключ net.GG_STRIKE_KEY — фоновые загрузки уступают ей место в лимите.
"""
import asyncio
import json
import logging
import time
from collections import deque
from dataclasses import replace

import aiohttp

import net
from config import tuning
from fetchers import getgems as api
from orchestrator import COLLECTIONS_CACHE_KEY
from strike.markets.getgems import buyable
from strike.offer import STREAM_KEY, Offer

log = logging.getLogger("strike.gg_feed")

IDLE = 2                     # с — как часто смотрим, не включил ли кто-нибудь Autobuy на GetGems
OLD = 120                    # с — событие старше (после сбоя) уже не ловим
PATIENCE = 2                 # с — ждём место в лимите не дольше
PAGE = 100


class Feed:
    def __init__(self, engine, market, redis):
        self.engine, self.market, self.redis = engine, market, redis
        self.cursor: str | None = None
        self.seen: deque = deque(maxlen=2000)
        self._tasks: set = set()

    def armed(self, *markets: str) -> bool:
        now = time.time()
        return not self.engine.halted() and any(
            set(markets or (self.market.name,)) & set(s.markets) and s.active and s.left > 0 and not (s.expires and s.expires < now)
            for s in self.engine.book.all())

    async def names(self) -> dict[str, str]:
        """Адрес коллекции → наше имя (список держит api)."""
        raw = await self.redis.get(COLLECTIONS_CACHE_KEY)
        return {c["address"]: c["name"] for c in json.loads(raw)} if raw else {}

    async def poll(self) -> bool:
        """Прочитать новое. True — страница полная, читать дальше сразу."""
        if not self.cursor:                          # начинаем с самого свежего события
            _, self.cursor = await api.gifts_history(limit=1)
            return False
        items, cursor = await api.gifts_history(limit=PAGE, reverse="true", after=self.cursor)
        self.cursor = cursor or self.cursor
        fresh = [e for e in items if (e.get("hash"), e.get("address")) not in self.seen]
        self.seen.extend((e.get("hash"), e.get("address")) for e in fresh)
        names = await self.names() if fresh else {}
        for ev in fresh:
            try:
                o = self.offer(ev, names)
            except Exception as e:
                log.warning("событие %s: %s", ev.get("hash"), e)
                continue
            if o is None:
                continue
            if self.engine.may_want(o):
                t = asyncio.create_task(self.catch(o))
                self._tasks.add(t)
                t.add_done_callback(self._tasks.discard)
            else:
                self.engine.note(o)                  # дешёвый лот всё равно двигает «живой флор»
        return len(items) >= PAGE

    def offer(self, ev: dict, names: dict[str, str]) -> Offer | None:
        td, name = ev.get("typeData") or {}, names.get(ev.get("collectionAddress") or "")
        at = int(ev.get("timestamp") or 0) / 1000
        if (not name or td.get("type") != "putUpForSale" or ev.get("isOffchain") or td.get("currency") != "TON"
                or not td.get("price") or time.time() - at > OLD):
            return None
        return Offer(self.market.name, ev["address"], str(td["price"]), ev.get("name") or name, name, onchain=True, listed_at=at)

    async def catch(self, o: Offer) -> str | None:
        """Лот подходит по цене: прочитать модель и фон, проверить объявление и отдать движку."""
        try:
            item = await api.nft(o.lot_id)
            sale = item.get("sale")
            if not buyable(sale) or int(sale["fullPrice"]) != o.price_nano:
                return None
            attrs = {a.get("traitType"): a.get("value") for a in item.get("attributes") or []}
            self.market.quote(o.lot_id, sale)
            return await self.engine.on_offer(replace(
                o, model=attrs.get("Model"), backdrop=attrs.get("Backdrop"), symbol=attrs.get("Symbol")))
        except Exception as e:
            log.warning("%s: %s: %s", o.gift, type(e).__name__, e)
            return None

    async def loop(self) -> None:
        net.gg_strike.set(True)
        net.gg_patience.set(PATIENCE)
        while True:
            pause = IDLE
            try:
                if self.armed(self.market.name, "mrkt"):
                    await self.redis.set(net.GG_STRIKE_KEY, "1", ex=60)
                if self.armed("mrkt"):
                    await self.redis.set(STREAM_KEY, "1", ex=60)
                if self.armed():
                    pause = tuning.GG_STRIKE_EVERY
                    if await self.poll():
                        pause = 0.2
                else:
                    self.cursor = None               # включат снова — начнём со свежего, а не со старого
            except net.GGBusy as e:
                log.info("%s", e)
            except (aiohttp.ClientError, TimeoutError, api.ApiError) as e:
                log.warning("лента: %s: %s", type(e).__name__, e)
            except Exception:
                log.exception("лента")
            await asyncio.sleep(pause)
