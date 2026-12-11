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
  3. О чём писать (`candidates`): новый лот — да; о котором уже писали — только если
     заметно подешевел (шаг 2 ниже). Память «видели / писали» — в SQLite (watches.py).
     У режима any первая проверка только запоминает то, что уже есть (иначе в первую же
     минуту пришли бы все выставленные лоты).
  4. Сообщение — Bot API (sendPhoto, без картинки — sendMessage) с кнопками. Больше
     MAX_SINGLE лотов сразу — одно сообщение-сводка. Бот не может написать
     (человек не разрешил / заблокировал бота) — слежки человека замирают (watches.block_user).

12.12 — чек-лист уведомлений (Claude Doc «Уведомления Overwatch», вкладка «Чек-лист»):
  * шаг 1: перед отправкой лот GetGems/MRKT/Portals проверяется (/nft/<адрес>): ещё в продаже
    и по какой цене. Продан или подорожал выше условия — молчим (`_verify`);
  * шаг 2: повтор по тому же лоту — только если подешевел заметно (на MIN_DROP_PCT и
    MIN_DROP_TON) и прошло LOT_COOLDOWN с прошлого сообщения (`candidates`);
  * шаг 3: не больше MAX_PER_WATCH_HOUR сообщений в час на слежку и MAX_PER_USER_HOUR на
    человека; больше лотов, чем можно сообщений, — одна сводка;
  * шаг 4: память «что видели / о чём писали» — в SQLite (watches.py), не в Redis;
  * шаг 6: первая проверка в режиме цены пишет «уже сейчас в продаже N», а не «new lots».
"""
import asyncio
import html
import logging
import time
from collections import defaultdict
from dataclasses import replace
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
MAX_SINGLE = 3               # больше подходящих за раз — одно сообщение-сводка
MIN_DROP_PCT = Decimal("0.02")    # повтор по лоту — если подешевел хотя бы на 2 %…
MIN_DROP_TON = Decimal("0.1")     # …и хотя бы на 0.1 TON
LOT_COOLDOWN = 600                # …и прошло 10 минут с прошлого сообщения о нём
MAX_PER_WATCH_HOUR = 10           # сообщений в час на одну слежку
MAX_PER_USER_HOUR = 30            # сообщений в час на человека, все слежки вместе
VERIFY_PER_PASS = 20              # проверок лотов (/nft) за один проход — бережём лимит GetGems
VERIFIED = {"GetGems", "MRKT", "Portals"}   # их лоты проверяем перед отправкой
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


def is_any(w: dict) -> bool:
    """«Любой новый лот»: и сам режим any, и «дешевле, чем сейчас», когда тогда ничего не продавалось."""
    return w["mode"] == "any" or w["price"] is None


def candidates(w: dict, found: list[NFTListing], memory: dict[str, dict], first: bool, now: float) -> list[NFTListing]:
    """О каких из подошедших лотов стоит написать.
    first — слежку проверяем впервые: any — только запоминаем, цена — всё, что уже ниже порога.
    Потом: новый лот — да; уже писали — только если подешевел заметно и прошла пауза;
    видели, но не писали (проверка не прошла) — если цена с тех пор поменялась."""
    if first:          # не повторяем то, что уже отправили в прошлый «первый» проход
        return [] if is_any(w) else [lot for lot in found
                                     if (memory.get(lot.nft_address) or {}).get("sent_price") is None]
    out = []
    for lot in found:
        m = memory.get(lot.nft_address)
        if m is None:
            out.append(lot)
            continue
        if is_any(w):
            continue                                   # «любой новый» — только новые лоты
        if m["sent_price"] is None:
            if m["seen_price"] is None or Decimal(str(m["seen_price"])) != lot.price_ton:
                out.append(lot)
            continue
        was = Decimal(str(m["sent_price"]))
        drop = was - lot.price_ton
        if drop >= MIN_DROP_TON and drop >= was * MIN_DROP_PCT and now - (m["sent_at"] or 0) >= LOT_COOLDOWN:
            out.append(lot)
    return out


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


def _caption(w: dict, lots: list[NFTListing], first: bool = False) -> str:
    head = f"👁 <b>{html.escape(w['collection'])}</b> · watch"
    if len(lots) == 1:
        lot = lots[0]
        bg = lot.attributes.get("Backdrop")
        what = " · ".join(html.escape(x) for x in (lot.model, bg) if x)
        return (f"{head}\n<b>{html.escape(lot.name)}</b>{' · ' + what if what else ''}\n"
                f"<b>{lot.price_ton.normalize()} TON</b> on {lot.marketplace.value}\n{_condition(w, lot)}"
                + ("\nAlready for sale when you started watching" if first else ""))
    title = f"Already for sale now: {len(lots)} lots" if first else f"{len(lots)} new lots"
    lines = [f"{head}\n<b>{title}</b>"]
    for lot in lots[:5]:
        lines.append(f"• {html.escape(lot.name)} — <b>{lot.price_ton.normalize()} TON</b> on {lot.marketplace.value}")
    if len(lots) > 5:
        lines.append(f"…and {len(lots) - 5} more")
    return "\n".join(lines)


async def _send(w: dict, lots: list[NFTListing], first: bool = False) -> bool:
    """Одно сообщение о лотах слежки. False — писать некуда (человек заблокирован ботом)."""
    single = lots[0] if len(lots) == 1 else None
    payload = {"chat_id": w["user_id"], "parse_mode": "HTML", "reply_markup": _buttons(w, single)}
    caption = _caption(w, lots, first)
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

async def _verify(w: dict, lots: list[NFTListing], cache: dict, budget: list[int]) -> tuple[list, list, list]:
    """Шаг 1: лоты GetGems/MRKT/Portals перед отправкой проверяем по /nft/<адрес>.
    → (можно писать, не прошли проверку — продан/подорожал, не успели — лимит проверок за проход).
    cache — ответы за этот проход (один лот проверяем один раз для всех слежек)."""
    from firstpage import _sale_price
    ok, failed, later = [], [], []
    for lot in lots:
        if lot.marketplace.value not in VERIFIED:
            ok.append(lot)                    # Telegram — свежий ответ по фильтру, Fragment — без /nft
            continue
        addr = lot.nft_address
        if addr not in cache:
            if budget[0] <= 0:
                later.append(lot)
                continue
            budget[0] -= 1
            try:
                cache[addr] = await _sale_price(net.session(), addr)
            except Exception as e:
                log.info(f"проверка лота {addr[:10]}…: {type(e).__name__}")
                later.append(lot)
                continue
        price = cache[addr]
        if price is None:
            failed.append(lot)                # уже не продаётся
            continue
        now_price = Decimal(price)
        if now_price != lot.price_ton:
            lot = replace(lot, price_ton=now_price, price_nano=int(now_price * 10**9))
            if not matching(w, [lot]):
                failed.append(lot)            # подорожал и больше не подходит
                continue
        ok.append(lot)
    return ok, failed, later


async def _check_watch(w: dict, lots: list[NFTListing], col_addr: str, cache: dict, budget: list[int]) -> int | None:
    """Одна слежка за проход. → сколько сообщений отправлено; None — бот не может написать."""
    now = time.time()
    first = w.get("checked_at") is None
    found = matching(w, lots + await _telegram(w, col_addr))
    memory = await asyncio.to_thread(watches.lots_of, w["id"])
    cands = candidates(w, found, memory, first, now)
    ok, failed, later = await _verify(w, cands, cache, budget) if cands else ([], [], [])

    # шаг 3: потолок сообщений; не влезает — ждёт следующего прохода (не запоминаем)
    if ok:
        per_watch, per_user = await asyncio.to_thread(watches.messages_last_hour, w["user_id"], w["id"], now)
        room = min(MAX_PER_WATCH_HOUR - per_watch, MAX_PER_USER_HOUR - per_user)
        if room <= 0:
            later += ok
            ok = []
    batches = [] if not ok else ([[lot] for lot in ok] if len(ok) <= min(MAX_SINGLE, room) else [ok])

    sent = 0
    for batch in batches:
        if not await _send(w, batch, first):
            return None
        sent += 1
        await asyncio.to_thread(watches.log_message, w["user_id"], w["id"])
        await asyncio.sleep(0.05)       # Telegram: не чаще ~20 сообщений в секунду

    hold = {lot.nft_address for lot in later}
    seen = {lot.nft_address: float(lot.price_ton) for lot in found if lot.nft_address not in hold}
    seen.update({lot.nft_address: float(lot.price_ton) for lot in failed})
    sent_map = {lot.nft_address: float(lot.price_ton) for batch in batches for lot in batch}
    for a in sent_map:
        seen.pop(a, None)
    # первая проверка закончена, только когда не осталось отложенных лотов
    await asyncio.to_thread(watches.remember, w["id"], seen, sent_map, now, first and not later)
    if sent_map:
        await asyncio.to_thread(watches.hit, w["id"], len(sent_map))
    return sent


async def check_once() -> int:
    """Один проход по всем слежкам. Возвращает, сколько сообщений отправлено."""
    running = await asyncio.to_thread(watches.running)
    by_col: dict[str, list[dict]] = defaultdict(list)
    for w in running:
        by_col[w["collection"]].append(w)
    sent = 0
    blocked: set[int] = set()
    cache: dict = {}
    budget = [VERIFY_PER_PASS]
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
                n = await _check_watch(w, lots, col_addr, cache, budget)
            except Exception as e:
                log.warning(f"слежка {w['id']}: {type(e).__name__}: {e!r}")
                continue
            if n is None:
                blocked.add(w["user_id"])
                await asyncio.to_thread(watches.block_user, w["user_id"])
                log.info(f"слежки человека {w['user_id']}: бот не может написать — на паузе")
            else:
                sent += n
    return sent


async def migrate_from_redis() -> int:
    """Шаг 4, один раз: память слежек из Redis (watch:known:<id>, «адрес|цена») — в SQLite.
    Без этого первая же проверка после выкладки сочла бы слежки новыми и прислала
    всё подходящее заново. Возвращает, сколько слежек перенесено."""
    moved = 0
    for w in await asyncio.to_thread(watches.running):
        if w.get("checked_at") is not None:
            continue
        key = f"watch:known:{w['id']}"
        try:
            members = await redis.smembers(key)
        except Exception:
            continue
        if not members:
            continue
        sent = {}
        for m in members:
            addr, _, price = m.partition("|")
            if addr and price:
                sent[addr] = float(price)
        await asyncio.to_thread(watches.remember, w["id"], {}, sent, None, True)
        moved += 1
    return moved


async def watch_loop() -> None:
    await asyncio.sleep(20)  # дать API подняться
    try:
        moved = await migrate_from_redis()
        if moved:
            log.info(f"память {moved} слежек перенесена из Redis в SQLite")
    except Exception as e:
        log.warning(f"перенос памяти слежек: {type(e).__name__}: {e!r}")
    last_prune = 0.0
    while True:
        if time.monotonic() - last_prune > 3600:      # раз в час — забыть давно пропавшие лоты
            last_prune = time.monotonic()
            await asyncio.to_thread(watches.prune)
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

