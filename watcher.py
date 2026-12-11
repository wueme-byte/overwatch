"""Наблюдатель слежек (watches.py): раз в TICK секунд проверяет коллекции, за которыми
кто-то следит, и бот пишет в чат о подходящих лотах (11.12.2026).

Устройство — одна проверка на коллекцию для всех, кто за ней следит:
  1. Лоты коллекции (`_lots`):
     * первая страница GetGems — 100 самых дешёвых лотов GetGems, MRKT и Portals,
       свежие (раз в TICK; при многих коллекциях — реже, см. _fp_every);
     * полная выдача всех 5 маркетов из кэша (orchestrator; сама обновляется раз в
       несколько минут) — для Fragment, Telegram и лотов дальше первой сотни;
     * сгоревшие и только что проданные убираются (live.hidden_set), как в /listings.
  2. Для каждой слежки: модели, фон, маркет, цена (`matching`), плюс маркет Telegram
     по её моделям и фону (routes.listings.telegram_filtered, кэш 2 мин).
  3. Что новое (`fresh`): каждая пара «лот|цена», подошедшая под слежку, запоминается
     в Redis (watch:known:<id>). Новая пара — сообщение. Тот же лот по той же цене
     второй раз не приходит; подешевел — придёт снова.
     У режима any первая проверка только запоминает то, что уже есть (иначе в первую же
     минуту пришли бы все выставленные лоты).
  4. Сообщение — Bot API (sendPhoto, без картинки — sendMessage) с кнопками. Больше
     MAX_SINGLE лотов сразу — одно сообщение-сводка. Бот не может написать
     (человек не разрешил / заблокировал бота) — слежки человека замирают (watches.block_user).
"""
import asyncio
import html
import logging
import time
from collections import defaultdict
from decimal import Decimal

import catalog
import net
import watches
from common import redis
from config.settings import settings
from fetchers.getgems import GetGemsClient
from filters import apply_filters
from live import hidden_set, is_hidden
from models import NFTListing

log = logging.getLogger("Watch")

TICK = 30                    # с — как часто проходим по коллекциям
FP_PER_5MIN = 120            # запросов первой страницы за 5 мин на ВСЕ коллекции (лимит GG общий)
TOP_N = 300                  # у слежки смотрим столько самых дешёвых подходящих лотов
KNOWN_TTL = 7 * 86400        # сколько помним «лот|цена», о которых уже знаем
MAX_SINGLE = 3               # больше подходящих за раз — одно сообщение-сводка
APP_LINK = "https://t.me/Overwatch_Gifts_bot?startapp={param}&mode=fullscreen"
TG_API = "https://api.telegram.org/bot{token}/{method}"

_fp_last: dict[str, float] = {}      # коллекция → когда брали её первую страницу
_fp_lots: dict[str, list] = {}       # коллекция → лоты с первой страницы (до следующего раза)


# ── какие лоты подходят ─────────────────────────────────────────────────

def matching(w: dict, lots: list[NFTListing]) -> list[NFTListing]:
    """Лоты, подходящие под слежку: модели, фон, маркет, цена в TON. Дешёвые первыми."""
    out = apply_filters(lots, w["models"] or None, backdrop=w["backdrops"] or None, exact_model=True)
    markets = set(w["markets"])
    out = [lot for lot in out if lot.marketplace.value in markets and lot.currency == "TON"]
    if w["price"] is not None and w["mode"] != "any":
        limit = Decimal(str(w["price"]))
        # cheaper — строго дешевле того, что было; price — «не дороже моей цены»
        out = [lot for lot in out if (lot.price_ton < limit if w["mode"] == "cheaper" else lot.price_ton <= limit)]
    out.sort(key=lambda lot: lot.price_ton)
    return out[:TOP_N]


def key_of(lot: NFTListing) -> str:
    return f"{lot.nft_address}|{lot.price_ton.normalize()}"


def fresh(w: dict, lots: list[NFTListing], known: set[str] | None) -> list[NFTListing]:
    """Что из подошедшего — новое. known=None: слежку проверяем впервые."""
    if known is None:
        # any: сначала просто запоминаем то, что уже выставлено. cheaper/price: всё, что
        # уже ниже порога, — сразу (человек как раз и хочет знать, что такое есть)
        return [] if w["mode"] == "any" or w["price"] is None else lots
    return [lot for lot in lots if key_of(lot) not in known]


# ── откуда лоты ──────────────────────────────────────────────────────────

def _fp_every(n_collections: int) -> float:
    """Как часто брать первую страницу одной коллекции: TICK, а при многих — реже,
    чтобы все вместе укладывались в FP_PER_5MIN запросов за 5 минут."""
    return max(TICK, 300 * n_collections / FP_PER_5MIN)


async def _first_page(name: str, col_addr: str, n_collections: int) -> list[NFTListing]:
    now = time.monotonic()
    if now - _fp_last.get(name, 0) < _fp_every(n_collections) - 1:
        return _fp_lots.get(name, [])
    _fp_last[name] = now
    gg = GetGemsClient(net.session(), settings.GETGEMS_API_KEY)
    try:
        items, _ = await gg._on_sale_page(col_addr, None)
    except Exception as e:
        log.warning(f"первая страница {name}: {type(e).__name__}: {e!r}")
        return _fp_lots.get(name, [])
    lots: list[NFTListing] = []
    gg._parse_items(items, name, col_addr, lots, set())
    _fp_lots[name] = lots
    return lots


async def _lots(name: str, n_collections: int) -> list[NFTListing]:
    """Все известные лоты коллекции: полная выдача + свежая первая страница поверх."""
    token = net.gg_background.set(True)      # обновление полной выдачи — фон, уступает людям
    try:
        name, full = await catalog.listings_of(name)
    finally:
        net.gg_background.reset(token)
    col_addr = full[0].collection_address if full else ""
    by_addr = {lot.nft_address: lot for lot in full}
    if col_addr:
        for lot in await _first_page(name, col_addr, n_collections):
            by_addr[lot.nft_address] = lot            # цена с первой страницы свежее
    hidden = await hidden_set(redis)
    return [lot for lot in by_addr.values() if not (hidden and is_hidden(lot, hidden))]


async def _telegram(w: dict, col_addr: str) -> list[NFTListing]:
    """Маркет Telegram по моделям и фону слежки (в общей выдаче — только дешёвые)."""
    if "Telegram" not in w["markets"] or not (w["models"] or w["backdrops"]):
        return []
    from fetchers.telegram import telegram_market
    from routes.listings import telegram_filtered
    if not telegram_market.enabled:
        return []
    return await telegram_filtered(w["collection"], col_addr, w["models"], w["backdrops"])


async def cheapest_now(name: str, models: list[str], backdrops: list[str], markets: list[str]) -> Decimal | None:
    """Самый дешёвый подходящий лот прямо сейчас — порог режима «дешевле, чем сейчас»."""
    w = {"collection": name, "models": models, "backdrops": backdrops, "markets": markets,
         "mode": "any", "price": None}
    lots = await _lots(name, 1)
    col_addr = lots[0].collection_address if lots else ""
    found = matching(w, lots + await _telegram(w, col_addr))
    return found[0].price_ton if found else None


# ── сообщения ───────────────────────────────────────────────────────────

async def _bot(method: str, payload: dict) -> dict:
    url = TG_API.format(token=settings.BOT_TOKEN, method=method)
    async with net.session().post(url, json=payload) as resp:
        return await resp.json(content_type=None)


def _condition(w: dict, lot: NFTListing) -> str:
    if w["mode"] == "cheaper" and w["price"] is not None:
        was = Decimal(str(w["price"]))
        pct = (lot.price_ton - was) / was * 100
        return f"Cheaper than {was.normalize()} ({pct:.1f}%)"
    if w["mode"] == "price" and w["price"] is not None:
        return f"Your price {Decimal(str(w['price'])).normalize()}"
    return "New listing"


def _buttons(w: dict, lot: NFTListing | None) -> dict:
    rows = []
    open_app = {"text": "Open in Overwatch", "url": APP_LINK.format(param=f"w{w['id']}")}
    rows.append([{"text": "Open lot ↗", "url": lot.listing_url}, open_app] if lot else [open_app])
    rows.append([{"text": "Pause 1 h", "callback_data": f"w:p:{w['id']}"},
                 {"text": "Stop watching", "callback_data": f"w:s:{w['id']}"}])
    return {"inline_keyboard": rows}


def _caption(w: dict, lots: list[NFTListing]) -> str:
    head = f"👁 <b>{html.escape(w['collection'])}</b> · watch"
    if len(lots) == 1:
        lot = lots[0]
        bg = lot.attributes.get("Backdrop")
        what = " · ".join(html.escape(x) for x in (lot.model, bg) if x)
        return (f"{head}\n<b>{html.escape(lot.name)}</b>{' · ' + what if what else ''}\n"
                f"<b>{lot.price_ton.normalize()} TON</b> on {lot.marketplace.value}\n{_condition(w, lot)}")
    lines = [f"{head}\n<b>{len(lots)} new lots</b>"]
    for lot in lots[:5]:
        lines.append(f"• {html.escape(lot.name)} — <b>{lot.price_ton.normalize()} TON</b> on {lot.marketplace.value}")
    if len(lots) > 5:
        lines.append(f"…and {len(lots) - 5} more")
    return "\n".join(lines)


async def _send(w: dict, lots: list[NFTListing]) -> bool:
    """Одно сообщение о лотах слежки. False — писать некуда (человек заблокирован ботом)."""
    single = lots[0] if len(lots) == 1 else None
    payload = {"chat_id": w["user_id"], "parse_mode": "HTML", "reply_markup": _buttons(w, single)}
    caption = _caption(w, lots)
    for attempt in range(2):
        if single and single.image_url:
            r = await _bot("sendPhoto", {**payload, "photo": single.image_url, "caption": caption})
            if not r.get("ok") and r.get("error_code") == 400:      # картинку не взял — без неё
                r = await _bot("sendMessage", {**payload, "text": caption, "link_preview_options": {"is_disabled": True}})
        else:
            r = await _bot("sendMessage", {**payload, "text": caption, "link_preview_options": {"is_disabled": True}})
        if r.get("ok"):
            return True
        if r.get("error_code") == 403:
            return False
        if r.get("error_code") == 429 and attempt == 0:
            await asyncio.sleep(min(int((r.get("parameters") or {}).get("retry_after", 5)), 30))
            continue
        log.warning(f"сообщение слежки {w['id']}: {r.get('error_code')} {r.get('description')}")
        return True
    return True


# ── проход ───────────────────────────────────────────────────────────────

async def _known(watch_id: int) -> set[str] | None:
    key = f"watch:known:{watch_id}"
    if not await redis.exists(key):
        return None
    return set(await redis.smembers(key))


async def _remember(watch_id: int, lots: list[NFTListing]) -> None:
    key = f"watch:known:{watch_id}"
    pipe = redis.pipeline()
    pipe.sadd(key, "·")                       # метка «уже проверяли», даже если лотов нет
    if lots:
        pipe.sadd(key, *(key_of(lot) for lot in lots))
    pipe.expire(key, KNOWN_TTL)
    await pipe.execute()


async def check_once() -> int:
    """Один проход по всем слежкам. Возвращает, сколько сообщений отправлено."""
    running = await asyncio.to_thread(watches.running)
    by_col: dict[str, list[dict]] = defaultdict(list)
    for w in running:
        by_col[w["collection"]].append(w)
    sent = 0
    blocked: set[int] = set()
    for name, group in by_col.items():
        try:
            lots = await _lots(name, len(by_col))
        except Exception as e:
            log.warning(f"{name}: {type(e).__name__}: {e!r}")
            continue
        col_addr = lots[0].collection_address if lots else ""
        for w in group:
            if w["user_id"] in blocked:
                continue
            try:
                found = matching(w, lots + await _telegram(w, col_addr))
                new = fresh(w, found, await _known(w["id"]))
                await _remember(w["id"], found)
                if not new:
                    continue
                batches = [[lot] for lot in new] if len(new) <= MAX_SINGLE else [new]
                for batch in batches:
                    if not await _send(w, batch):
                        blocked.add(w["user_id"])
                        await asyncio.to_thread(watches.block_user, w["user_id"])
                        log.info(f"слежки человека {w['user_id']}: бот не может написать — на паузе")
                        break
                    sent += 1
                    await asyncio.sleep(0.05)       # Telegram: не чаще ~20 сообщений в секунду
                await asyncio.to_thread(watches.hit, w["id"], len(new))
            except Exception as e:
                log.warning(f"слежка {w['id']}: {type(e).__name__}: {e!r}")
    return sent


async def watch_loop() -> None:
    await asyncio.sleep(20)  # дать API подняться
    while True:
        t0 = time.monotonic()
        try:
            n = await check_once()
            if n:
                log.info(f"отправлено {n} сообщений, проход {time.monotonic() - t0:.1f} с")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning(f"проход: {type(e).__name__}: {e!r}")
        await asyncio.sleep(max(1.0, TICK - (time.monotonic() - t0)))

