"""Portals — официальный Partner API (15.12.2026). Только чтение.

Ключ — PORTALS_API_KEY в .env (выдан в приложении Portals → Partner API, «Разрешить запись»
выключено: ключ не может ни купить, ни выставить, ни вывести). Документация:
https://docs.portals.tg/ru/developers/api/

Раньше лоты Portals приходили только «зеркалом» через GetGems (ExternalSale): с опозданием,
а проданные на Portals висели, пока GetGems их не уберёт. Теперь:
  * listings() — самые дешёвые лоты коллекции прямо с Portals (sources.PortalsSource);
  * check()    — лот ещё продаётся и по какой цене (проверка перед уведомлением).

Лимит бесплатного тарифа — 1 запрос в секунду на ключ, общий для всех методов. Ходят к Portals
два процесса (api и watcher), поэтому очередь общая, в Redis (pt_slot): ключ живёт PT_GAP мс,
кто успел его поставить — тот и спрашивает. Redis недоступен — очередь в памяти процесса.
Люди и слежка — первыми: пока они ждут очереди (ключ PT_BUSY_KEY), фон (gg_background — подогрев,
обновления копий) не спрашивает. Превысили всё же (429) — ждём, сколько сказал Portals, и повторяем. Деньги за превышение
не списываются: Portals просто отказывает в запросе.
"""
import asyncio
import contextvars
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import aiohttp

import net
from config import tuning
from fetchers.telegram import _gift_title_candidates, _norm
from giftnames import tme_slug
from models import Marketplace, NFTListing, Sale
from models.money import NANO
from kept import Kept

log = logging.getLogger("Portals")

BASE = "https://portal-market.com/partners"
SOLD_PAGE = 20                # продаж за запрос (/market/actions/)
PAGE = 50                     # больше Portals за раз не отдаёт (limit=500 → 50)
SLOT_KEY = "pt:slot"
BUSY_KEY = "pt:busy"          # есть ключ — кто-то не из фона ждёт очереди
DENIED_KEY = "pt:denied"      # Portals закрыл доступ (401/403): {code, since} — пишет сторож (watchdog.py)
COLLECTIONS_TTL = 6 * 3600    # список коллекций Portals (название → id)
TRIES = 3


class Lots(list):
    """Лоты маркета и complete — все ли лоты коллекции в них (False — только самые дешёвые)."""
    complete = True


class PortalsError(Exception):
    """Portals не ответил как надо. code — их код ошибки (PARTNER_INVALID_KEY, RATE_LIMITED…)."""
    def __init__(self, status: int, code: str = "", message: str = ""):
        super().__init__(f"{status} {code} {message}".strip())
        self.status, self.code = status, code


def api_key() -> str:
    return os.getenv("PORTALS_API_KEY", "").strip()


def enabled() -> bool:
    return bool(api_key())


# --- общая очередь: не чаще одного запроса в PT_GAP мс на все процессы -------------------
_next_local = 0.0
# True — лента событий (ptfeed.py): идёт раз в пару секунд всё время, поэтому не отмечает
# «человек ждёт» (иначе фон не дождался бы очереди никогда) и сама фон не ждёт
quiet: contextvars.ContextVar[bool] = contextvars.ContextVar("pt_quiet", default=False)


async def pt_slot() -> None:
    """Дождаться своей очереди к Portals (вызывать прямо перед запросом)."""
    global _next_local
    gap = tuning.PT_GAP_MS
    r = net._shared
    bg = net.gg_background.get()
    mark = not bg and not quiet.get()
    while True:
        if r is not None:
            try:
                if mark:
                    await r.set(BUSY_KEY, "1", px=3 * gap)
                elif await r.exists(BUSY_KEY):
                    await asyncio.sleep(gap / 1000)
                    continue
                if await r.set(SLOT_KEY, "1", nx=True, px=gap):
                    return
                left = await r.pttl(SLOT_KEY)
                await asyncio.sleep(max(left, 20) / 1000)
                continue
            except Exception as e:      # Redis не ответил — очередь в памяти
                net._fallback(e)
        now = time.monotonic()
        if now >= _next_local:
            _next_local = now + gap / 1000
            return
        await asyncio.sleep(_next_local - now)


_denied = False                # последний ответ был отказом в доступе (чтобы не стирать ключ на каждом запросе)


async def _note_access(code: str | None) -> None:
    """Запомнить в Redis, что Portals закрыл доступ (code) или снова пускает (None)."""
    global _denied
    r = net._shared
    if r is None or (code is None and not _denied):
        return
    try:
        if code is None:
            await r.delete(DENIED_KEY)
        else:
            await r.hsetnx(DENIED_KEY, "since", str(time.time()))
            await r.hset(DENIED_KEY, mapping={"code": code})
            await r.expire(DENIED_KEY, 3600)
        _denied = code is not None
    except Exception as e:
        net._fallback(e)


USE_KEY = "pt:use:{}"          # hash за день (по Киеву, как отчёт — stats.KYIV): n — запросов, e429, denied, err
KYIV = timezone(timedelta(hours=2))


async def _count(field: str) -> None:
    """Счётчик запросов к Portals за день — для ежедневного отчёта (хватает ли бесплатного тарифа)."""
    r = net._shared
    if r is None:
        return
    try:
        k = USE_KEY.format(datetime.now(KYIV).strftime("%Y-%m-%d"))
        await r.hincrby(k, field, 1)
        await r.expire(k, 8 * 86400)
    except Exception as e:
        net._fallback(e)


async def usage(redis, day: str) -> dict[str, int]:
    """Счётчики запросов к Portals за день `day` (YYYY-MM-DD, по Киеву)."""
    return {k: int(v) for k, v in (await redis.hgetall(USE_KEY.format(day)) or {}).items()}


async def _get(path: str, params: dict | None = None) -> dict:
    headers = {"Authorization": f"partners {api_key()}", "Accept": "application/json"}
    for attempt in range(TRIES):
        await pt_slot()
        await _count("n")
        async with net.session().get(f"{BASE}{path}", params=params, headers=headers,
                                     timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status == 200:
                await _note_access(None)
                return await resp.json(content_type=None)
            try:
                body = await resp.json(content_type=None)
            except Exception:
                body = {}
            err = PortalsError(resp.status, str(body.get("code") or ""), str(body.get("message") or ""))
            if resp.status in (401, 403):
                await _note_access(err.code or str(resp.status))
            await _count("e429" if resp.status == 429 else "denied" if resp.status in (401, 403) else "err")
            if resp.status in (429, 503) and attempt < TRIES - 1:
                wait = float(resp.headers.get("X-RateLimit-Reset") or 1)
                log.info(f"{path}: {err} — жду {wait:.0f} с")
                await asyncio.sleep(min(max(wait, 1), 10))
                continue
            raise err
    raise PortalsError(0, "", "нет ответа")


# --- коллекции: наше название → id у Portals ----------------------------------------------
_collections = Kept(COLLECTIONS_TTL)


def _name_candidates(collection_name: str) -> list[str]:
    """Как коллекция может называться у Portals: «Myth Masks» → mythmask, «Jelly Bunnies» → jellybunny,
    «Jacks-in-the-Box» → jackinthebox (проверено по их списку 15.12.2026)."""
    out = _gift_title_candidates(collection_name)
    n = _norm(collection_name)
    if n.endswith("ies"):
        out.append(n[:-3] + "y")
    first, *rest = re.split(r"[\s-]+", collection_name.strip(), maxsplit=1)
    if rest and first.lower().endswith("s"):
        out.append(_norm(first[:-1] + rest[0]))
    return out


async def collection_id(collection_name: str) -> str | None:
    """«Hoarse Horses» → id коллекции у Portals (там названия в единственном числе)."""
    if not _collections.fresh():
        data = await _get("/collections/preview")
        ids: dict[str, str] = {}
        for c in data.get("collections") or []:
            for n in (c.get("short_name"), c.get("name")):
                if n and c.get("id"):
                    ids.setdefault(_norm(n), c["id"])
        _collections.put(ids)
    ids = _collections.value
    return next((ids[c] for c in _name_candidates(collection_name) if c in ids), None)


# --- лоты -------------------------------------------------------------------------------------
def _price(raw) -> Decimal | None:
    try:
        p = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return p if p > 0 else None


def slug_of(name: str) -> str:
    """«Hoarse Horse #9710» → «HoarseHorse-9710» (так Portals зовёт подарок в tg_ids; как t.me/nft)."""
    return tme_slug(name or "")


def to_listing(item: dict, collection_name: str, collection_address: str) -> NFTListing | None:
    """Лот из ответа Portals → NFTListing. Не в продаже или без цены — None."""
    price = _price(item.get("price"))
    num = item.get("external_collection_number")
    if item.get("status") != "listed" or price is None or not num or not item.get("id"):
        return None
    attrs = {a.get("type", "").capitalize(): a.get("value", "")
             for a in item.get("attributes") or [] if a.get("type") and a.get("value")}
    name = f"{item.get('name') or collection_name} #{num}"
    # у большинства подарков на Portals нет адреса в блокчейне (лежат в Telegram);
    # свой ключ по названию — orchestrator заменит его адресом того же лота из GetGems, если он там есть
    addr = item.get("ton_address") or f"pt:{slug_of(name)}"
    return NFTListing(
        uid=f"portals:{addr}",
        name=name,
        collection_name=collection_name,
        collection_address=collection_address,
        nft_address=addr,
        price_nano=int(price * NANO),
        price_ton=price,
        price_usd=None,
        marketplace=Marketplace.PORTALS,
        listing_url=f"https://t.me/portals/market?startapp=gift_{item['id']}",
        image_url=item.get("photo_url") or None,
        fetched_at=time.time(),
        model=attrs.get("Model"),
        attributes=attrs,
    )


async def listings(collection_name: str, collection_address: str, limit: int) -> Lots:
    """Самые дешёвые лоты коллекции на Portals (не больше limit) по возрастанию цены;
    .complete — все ли лоты коллекции поместились."""
    cid = await collection_id(collection_name)
    if cid is None:
        raise PortalsError(0, "NO_COLLECTION", f"нет коллекции «{collection_name}» на Portals")
    out = Lots()
    offset = 0
    while offset < limit:
        data = await _get("/nfts/search", {"collection_id": cid, "status": "listed",
                                           "sort_by": "price asc", "limit": PAGE, "offset": offset})
        items = data.get("results") or []
        out.extend(lot for it in items if (lot := to_listing(it, collection_name, collection_address)))
        if len(items) < PAGE:
            return out
        offset += len(items)
    out.complete = False
    return out


async def price_now(name: str) -> str | None:
    """Цена лота на Portals прямо сейчас (строка, GRAM) или None — уже не продаётся."""
    data = await _get("/nfts/search", {"tg_ids": slug_of(name), "limit": 1})
    for it in data.get("results") or []:
        if it.get("status") == "listed" and (p := _price(it.get("price"))) is not None:
            return str(p)
    return None


SOLD = ("purchase", "lucky_buy_win")          # события-продажи; у обоих amount — цена подарка


def sale_of(ev: dict, collection: str) -> Sale | None:
    """Событие Portals → продажа для истории (sales.py); не продажа или без цены — None."""
    nft, price = ev.get("nft") or {}, _price(ev.get("amount"))
    number = nft.get("external_collection_number")
    if ev.get("type") not in SOLD or price is None or not number:
        return None
    try:
        ts = datetime.fromisoformat(str(ev.get("created_at")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None
    a = {x.get("type"): x.get("value") for x in nft.get("attributes") or []}
    return Sale(collection, int(number), price, Marketplace.PORTALS.value, ts,
                a.get("model"), a.get("backdrop"), a.get("symbol"))


async def sold(collection_name: str, model: str | None, backdrop: str | None, pages: int) -> list[Sale]:
    """Последние продажи модели и/или фона (по 20 на запрос; Portals помнит месяцы), новые первыми."""
    cid = await collection_id(collection_name)
    if cid is None:
        return []
    params = {"collection_id": cid, "action_types": "buy,lucky_buy", "limit": SOLD_PAGE}
    if model:
        params["filter_by_models"] = model
    if backdrop:
        params["filter_by_backdrops"] = backdrop
    out: list[Sale] = []
    for page in range(pages):
        actions = (await _get("/market/actions/", {**params, "offset": page * SOLD_PAGE})).get("actions") or []
        out += [s for ev in actions if (s := sale_of(ev, collection_name))]
        if len(actions) < SOLD_PAGE:
            break
    return out


async def feed(after: str) -> tuple[list[dict], str]:
    """Лента событий всего маркета после `after` (RFC 3339, не старше 15 мин), от старых к новым:
    (события, курсор для следующего запроса). /market/actions/after — до 100 событий за запрос."""
    data = await _get("/market/actions/after", {"after": after, "limit": 100})
    return data.get("actions") or [], str(data.get("next") or after)
