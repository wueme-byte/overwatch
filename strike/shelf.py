"""Что уже продаётся на маркетах, у которых сами не спрашиваем, — из Search (26.12.2026).

Bot Buy берёт самый дешёвый подходящий лот из всех маркетов заявки. Portals ищет сам (markets/portals.on_sale).
Для остальных кассир пишет в Redis, что ему нужно, а api отвечает лотами из копии Search — той же, что видят люди,
без новых запросов к маркетам. Ответ подписан (prices.seal). Цену маркет сверит ещё раз перед оплатой.
"""
import asyncio
import json
import logging
import time
from dataclasses import asdict

from filters import apply_filters
from models import NFTListing
from strike.offer import Offer
from strike.prices import seal, unseal

log = logging.getLogger("strike.shelf")

WANT_KEY = "strike:want"          # [{id, collection, models, backdrops, markets}] — пишет кассир
SHELF_KEY = "strike:shelf:{}"     # лоты под заявку — пишет api
EVERY = 5                         # с
TTL = 120                         # с — старше кассир не возьмёт
KEEP = 20                         # лотов с маркета на заявку


def want(s, markets: list[str]) -> dict:
    return {"id": s.id, "collection": s.collection, "models": s.models, "backdrops": s.backdrops, "markets": sorted(markets)}


def pick(listings: list[NFTListing], w: dict) -> list[Offer]:
    """Самые дешёвые лоты Search под заявку, до KEEP с каждого маркета. Только цены в GRAM."""
    out, count = [], {}
    fit = apply_filters(listings, w["models"], backdrop=w["backdrops"], exact_model=True)
    for lot in sorted((x for x in fit if x.ton), key=lambda x: x.ton):
        name = lot.marketplace.value.lower()
        if name in w["markets"] and count.get(name, 0) < KEEP:
            count[name] = count.get(name, 0) + 1
            out.append(Offer(name, lot.nft_address, f"{lot.ton:f}", lot.name, w["collection"], lot.model,
                             lot.attributes.get("Backdrop"), lot.attributes.get("Symbol"), onchain=name == "getgems"))
    return out


async def shelf_loop(redis, read_copy) -> None:
    """Живёт в api. read_copy — копия Search (orchestrator.read_copy)."""
    while True:
        try:
            for w in json.loads(await redis.get(WANT_KEY) or "[]"):
                lots = await asyncio.to_thread(pick, await read_copy(w["collection"]), w)
                raw = json.dumps({"at": time.time(), "want": w, "lots": [asdict(o) for o in lots]}, ensure_ascii=False)
                await redis.set(SHELF_KEY.format(w["id"]), seal(raw), ex=TTL)
        except Exception as e:
            log.warning("лоты Search для Bot Buy: %s: %s", type(e).__name__, e)
        await asyncio.sleep(EVERY)


class Shelf:
    """Сторона кассира."""

    def __init__(self):
        self.data: dict[int, dict] = {}

    async def load(self, redis, strikes: list, markets: dict) -> None:
        asks = [want(s, names) for s in strikes
                if (names := [n for n in s.markets if n in markets and not markets[n].searches])]
        await redis.set(WANT_KEY, json.dumps(asks, ensure_ascii=False), ex=TTL)
        self.data = {}
        for w in asks:
            raw = await redis.get(SHELF_KEY.format(w["id"]))
            if not raw:
                continue
            try:
                d = json.loads(unseal(raw))
            except ValueError as e:
                log.warning("лоты Search для заявки %s: %s", w["id"], e)
                continue
            if d["want"] == w:
                self.data[w["id"]] = d

    def of(self, s, market: str) -> list[Offer] | None:
        """Лоты маркета под заявку; None — Search ещё не ответил."""
        d = self.data.get(s.id)
        if not d or time.time() - d["at"] > TTL:
            return None
        return [Offer(**x) for x in d["lots"] if x["market"] == market]
