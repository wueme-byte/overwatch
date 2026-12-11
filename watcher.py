"""Наблюдатель слежек (watches.py): раз в SLOW_EVERY секунд (быстрые — FAST_EVERY) проверяет коллекции, за которыми
кто-то следит, и бот пишет в чат о подходящих лотах (11.12.2026, переработан 12.12).

Устройство — одна проверка на коллекцию для всех, кто за ней следит:
  1. Лоты коллекции (`_lots`): полная выдача всех 5 маркетов из кэша + свежая первая
     страница GetGems (100 самых дешёвых GetGems/MRKT/Portals) поверх; сгоревшие и только
     что проданные убираются (live.hidden_set), как в /listings. Раскладываются один раз
     по цене, модели и фону (watch_match.LotIndex) — в потоке, сайт не ждёт.
  2. Для каждой слежки — её инструмент (watch_match.matching): sniper (сохранённый поиск),
     model (Model floor), black (Black hunter); плюс маркет Telegram по её фильтру.
  3. О чём писать (`candidates`): новый лот — да; о котором уже писали — только если
     заметно подешевел. Память «видели / писали» — в SQLite (watches.py).
  4. Перед отправкой лоты GetGems/MRKT/Portals проверяются по /nft/<адрес> (`_verify`).
  5. Потолок: MAX_PER_WATCH_HOUR сообщений в час на слежку, MAX_PER_USER_HOUR на человека;
     больше лотов, чем можно сообщений, — одна сводка. Очередь: сначала одиночные лоты,
     потом сводки (`check_once`).
  6. Сообщение — на языке человека (alerts_text.py), с «почему пришло»: на сколько дешевле
     флора модели или коллекции и сколько таких в продаже (watch_match.context).
  7. Каждое срабатывание — в историю (watches.log_hits), раз в неделю — отчёт (`weekly_report`).

Чек-лист уведомлений (Claude Doc «Уведомления Overwatch», вкладка «Чек-лист»):
шаги 1–6 — пункты 3–5 и первая сводка; шаги 7–10 — пункты 1, 2, 6, 7.
Отдельный процесс для наблюдателя отложен до сервера на 2 ГБ: второй процесс съел бы
~200 МБ и делил бы лимит GetGems с API (счётчик net.gg_slot живёт в памяти процесса).

Шаг 12 — быстрые инструменты: у каждой коллекции свой интервал (`intervals`). Коллекции,
за которыми следят инструменты из FAST_TOOLS, проверяются раз в FAST_EVERY секунд, остальные —
раз в SLOW_EVERY; всё вместе укладывается в FP_PER_5MIN запросов первой страницы за 5 минут
(лимит GetGems общий): кому не хватило — реже, первыми ускоряются коллекции, за которыми
быстрыми инструментами следит больше людей. Проверки лотов перед отправкой — не больше
VERIFY_PER_MIN в минуту на всех.
"""
import asyncio
import html
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import catalog
import net
import watches
from alerts_text import t
from common import redis
from config.settings import settings
from fetchers.getgems import GetGemsClient
from live import hidden_set, is_hidden
from models import NFTListing
from watch_match import LotIndex, context, fits, matching

log = logging.getLogger("Watch")

TICK = 5                     # с — как часто смотрим, каким коллекциям пора на проверку
SLOW_EVERY = 30              # с — обычная коллекция
FAST_EVERY = 10              # с — коллекция, за которой следит быстрый инструмент (шаг 12)
FAST_TOOLS = {"sniper", "model", "black"}   # где решают секунды; список меняется здесь
FP_PER_5MIN = 120            # запросов первой страницы за 5 мин на ВСЕ коллекции (лимит GG общий)
MAX_SINGLE = 3               # больше подходящих за раз — одно сообщение-сводка
MIN_DROP_PCT = Decimal("0.02")    # повтор по лоту — если подешевел хотя бы на 2 %…
MIN_DROP_TON = Decimal("0.1")     # …и хотя бы на 0.1 TON
LOT_COOLDOWN = 600                # …и прошло 10 минут с прошлого сообщения о нём
MAX_PER_WATCH_HOUR = 10           # сообщений в час на одну слежку
MAX_PER_USER_HOUR = 30            # сообщений в час на человека, все слежки вместе
VERIFY_PER_MIN = 20               # проверок лотов (/nft) в минуту на всех — бережём лимит GetGems
VERIFIED = {"GetGems", "MRKT", "Portals"}   # их лоты проверяем перед отправкой
PARALLEL = 3                      # коллекций одновременно
COLLECTION_TIMEOUT = 60           # с на одну коллекцию — медленная не держит остальных
KYIV = ZoneInfo("Europe/Kyiv")
WEEKLY_AT = (6, 12)               # недельный отчёт: воскресенье (weekday 6), с 12:00 по Киеву
TOOL_NAMES = {"model": "Model floor", "black": "Black hunter"}
APP_LINK = "https://t.me/Overwatch_Gifts_bot?startapp={param}&mode=fullscreen"
TG_API = "https://api.telegram.org/bot{token}/{method}"

_fp_last: dict[str, float] = {}      # коллекция → когда брали её первую страницу
_fp_lots: dict[str, list] = {}       # коллекция → лоты с первой страницы (до следующего раза)
_checked: dict[str, float] = {}      # коллекция → когда её последний раз проверяли
_verified_at: list[float] = []       # когда делали проверки лотов (последняя минута)


# ── о чём писать ─────────────────────────────────────────────────────────

def is_any(w: dict) -> bool:
    """«Любой новый лот»: сам режим any и «дешевле, чем сейчас», когда тогда ничего не продавалось.
    У Model floor / Black hunter условие своё (mode = tool) — это не any."""
    return w["mode"] == "any" or (w["mode"] in ("cheaper", "price") and w["price"] is None)


def candidates(w: dict, found: list[NFTListing], memory: dict[str, dict], first: bool, now: float) -> list[NFTListing]:
    """О каких из подошедших лотов стоит написать.
    first — слежку проверяем впервые: any — только запоминаем, остальные — всё, что уже подходит.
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

def intervals(groups: dict[str, list[dict]]) -> dict[str, float]:
    """Как часто проверять каждую коллекцию (с). Все вместе — не больше FP_PER_5MIN запросов
    первой страницы за 5 минут. Сначала всем SLOW_EVERY; что осталось от бюджета — быстрым
    коллекциям, по убыванию числа быстрых слежек, до FAST_EVERY. Не хватает даже на
    SLOW_EVERY — все поровну реже."""
    if not groups:
        return {}
    slow_cost = 300 / SLOW_EVERY
    if len(groups) * slow_cost > FP_PER_5MIN:
        every = 300 * len(groups) / FP_PER_5MIN
        return {name: every for name in groups}
    out = {name: float(SLOW_EVERY) for name in groups}
    room = FP_PER_5MIN - len(groups) * slow_cost
    fast = sorted(((sum(w.get("tool", "sniper") in FAST_TOOLS for w in g), name) for name, g in groups.items()),
                  reverse=True)
    for count, name in fast:
        if not count or room <= 0:
            break
        extra = min(room, 300 / FAST_EVERY - slow_cost)
        out[name] = 300 / (slow_cost + extra)
        room -= extra
    return out


async def _first_page(name: str, col_addr: str) -> list[NFTListing]:
    """Первая страница GetGems. Расписание задаёт check_once (`intervals`); здесь — только
    защита от двойного запроса подряд (например, слежку создали во время проверки)."""
    now = time.monotonic()
    if now - _fp_last.get(name, 0) < FAST_EVERY - 1:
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


async def _lots(name: str) -> list[NFTListing]:
    """Все известные лоты коллекции: полная выдача + свежая первая страница поверх."""
    token = net.gg_background.set(True)      # обновление полной выдачи — фон, уступает людям
    try:
        name, full = await catalog.listings_of(name)
    finally:
        net.gg_background.reset(token)
    col_addr = full[0].collection_address if full else ""
    by_addr = {lot.nft_address: lot for lot in full}
    if col_addr:
        for lot in await _first_page(name, col_addr):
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
         "mode": "any", "price": None, "tool": "sniper"}
    lots = await _lots(name)
    col_addr = lots[0].collection_address if lots else ""
    idx = await asyncio.to_thread(LotIndex, lots)
    _, cheapest = matching(w, idx, await _telegram(w, col_addr))
    return cheapest


# ── сообщения ───────────────────────────────────────────────────────────

async def _bot(method: str, payload: dict) -> dict:
    url = TG_API.format(token=settings.BOT_TOKEN, method=method)
    async with net.session().post(url, json=payload) as resp:
        return await resp.json(content_type=None)


def _num(d: Decimal) -> str:
    return f"{d.quantize(Decimal('0.01')).normalize():f}"


def _condition(w: dict, lot: NFTListing, ctx: dict) -> str:
    lang = w.get("lang")
    if w.get("tool") == "model" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return t(lang, "vs_model", pct=f"{pct:+.1f}", floor=_num(floor))
    if w.get("tool") == "black" and "vs_floor" in ctx:
        pct, floor = ctx["vs_floor"]
        bg = lot.attributes.get("Backdrop") or ""
        return f"{html.escape(bg)} · " + t(lang, "vs_floor", pct=f"{pct:+.1f}", floor=_num(floor))
    if w["mode"] == "cheaper" and w["price"] is not None:
        was = Decimal(str(w["price"]))
        return t(lang, "cheaper", was=_num(was), pct=f"{(lot.price_ton - was) / was * 100:.1f}")
    if w["mode"] == "price" and w["price"] is not None:
        return t(lang, "your_price", p=_num(Decimal(str(w["price"]))))
    return t(lang, "new_listing")


def _why(w: dict, ctx: dict) -> str:
    """Строка «почему это интересно» (шаг 7): у поиска — флор модели и сколько таких в продаже,
    у Model floor — сколько таких в продаже (флор уже в условии)."""
    lang, parts = w.get("lang"), []
    if w.get("tool", "sniper") == "sniper" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        parts.append(t(lang, "vs_model", pct=f"{pct:+.1f}", floor=_num(floor)))
    if w.get("tool") != "black" and ctx.get("on_sale"):
        parts.append(t(lang, "on_sale", n=ctx["on_sale"]))
    return " · ".join(parts)


def _buttons(w: dict, lot: NFTListing | None) -> dict:
    lang = w.get("lang")
    open_app = {"text": t(lang, "btn_app"), "url": APP_LINK.format(param=f"w{w['id']}")}
    rows = [[{"text": t(lang, "btn_open"), "url": lot.listing_url}, open_app] if lot else [open_app]]
    rows.append([{"text": t(lang, "btn_pause"), "callback_data": f"w:p:{w['id']}"},
                 {"text": t(lang, "btn_stop"), "callback_data": f"w:s:{w['id']}"}])
    return {"inline_keyboard": rows}


def _caption(w: dict, lots: list[NFTListing], first: bool = False, idx: LotIndex | None = None,
             checked: bool = False) -> str:
    lang = w.get("lang")
    label = TOOL_NAMES.get(w.get("tool", "sniper"), t(lang, "watch"))
    head = f"👁 <b>{html.escape(w['collection'])}</b> · {label}"
    if len(lots) == 1:
        lot = lots[0]
        ctx = context(w, lot, idx) if idx else {}
        bg = lot.attributes.get("Backdrop")
        what = " · ".join(html.escape(x) for x in (lot.model, bg) if x)
        lines = [head, f"<b>{html.escape(lot.name)}</b>{' · ' + what if what else ''}",
                 f"<b>{_num(lot.price_ton)} TON</b> {t(lang, 'on')} {lot.marketplace.value}",
                 _condition(w, lot, ctx)]
        why = _why(w, ctx)
        if why:
            lines.append(why)
        if checked:
            lines.append(f"<i>{t(lang, 'checked')}</i>")
        if first:
            lines.append(t(lang, "first_one"))
        return "\n".join(lines)
    title = t(lang, "first_many", n=len(lots)) if first else t(lang, "new_many", n=len(lots))
    lines = [f"{head}\n<b>{title}</b>"]
    for lot in lots[:5]:
        lines.append(f"• {html.escape(lot.name)} — <b>{_num(lot.price_ton)} TON</b> {t(lang, 'on')} {lot.marketplace.value}")
    if len(lots) > 5:
        lines.append(t(lang, "more", n=len(lots) - 5))
    return "\n".join(lines)


async def _send(w: dict, lots: list[NFTListing], first: bool = False, idx: LotIndex | None = None,
                checked: bool = False) -> bool:
    """Одно сообщение о лотах слежки. False — писать некуда (человек заблокировал бота)."""
    single = lots[0] if len(lots) == 1 else None
    payload = {"chat_id": w["user_id"], "parse_mode": "HTML", "reply_markup": _buttons(w, single)}
    caption = _caption(w, lots, first, idx, checked)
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

def _verify_slot(now: float) -> bool:
    """Можно ли сделать ещё одну проверку лота: не больше VERIFY_PER_MIN за последнюю минуту."""
    while _verified_at and now - _verified_at[0] > 60:
        _verified_at.pop(0)
    if len(_verified_at) >= VERIFY_PER_MIN:
        return False
    _verified_at.append(now)
    return True


async def _verify(w: dict, lots: list[NFTListing], idx: LotIndex, cache: dict):
    """Лоты GetGems/MRKT/Portals перед отправкой проверяем по /nft/<адрес>.
    → (можно писать, не прошли — продан/подорожал, не успели — лимит проверок за проход).
    cache — ответы за этот проход (один лот проверяем один раз для всех слежек)."""
    from firstpage import _sale_price
    ok, failed, later = [], [], []
    for lot in lots:
        if lot.marketplace.value not in VERIFIED:
            ok.append(lot)                    # Telegram — свежий ответ по фильтру, Fragment — без /nft
            continue
        addr = lot.nft_address
        if addr not in cache:
            if not _verify_slot(time.monotonic()):
                later.append(lot)
                continue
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
            if not fits(w, lot, idx):
                failed.append(lot)            # подорожал и больше не подходит
                continue
        ok.append(lot)
    return ok, failed, later


@dataclass
class Plan:
    """Что сделать по одной слежке за проход (отправка — потом, общей очередью)."""
    w: dict
    idx: LotIndex
    first: bool
    found: list
    ok: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    later: list = field(default_factory=list)
    cheapest: Decimal | None = None
    room: int = 0                     # сколько сообщений ещё можно этой слежке в этот час


async def _plan(w: dict, idx: LotIndex, col_addr: str, cache: dict, now: float) -> Plan:
    first = w.get("checked_at") is None
    extra = await _telegram(w, col_addr)
    found, cheapest = await asyncio.to_thread(matching, w, idx, extra)
    memory = await asyncio.to_thread(watches.lots_of, w["id"])
    cands = candidates(w, found, memory, first, now)
    plan = Plan(w=w, idx=idx, first=first, found=found, cheapest=cheapest)
    if cands:
        plan.ok, plan.failed, plan.later = await _verify(w, cands, idx, cache)
    if plan.ok:
        per_watch, _ = await asyncio.to_thread(watches.messages_last_hour, w["user_id"], w["id"], now)
        plan.room = MAX_PER_WATCH_HOUR - per_watch
    return plan


async def _collection(name: str, group: list[dict], cache: dict, now: float) -> list[Plan]:
    lots = await _lots(name)
    col_addr = lots[0].collection_address if lots else ""
    idx = await asyncio.to_thread(LotIndex, lots)
    plans = []
    for w in group:
        try:
            plans.append(await _plan(w, idx, col_addr, cache, now))
        except Exception as e:
            log.warning(f"слежка {w['id']}: {type(e).__name__}: {e!r}")
    return plans


async def _finish(plan: Plan, batches: list[list[NFTListing]], now: float) -> None:
    """Запомнить, что видели и о чём написали; история и самое дешёвое за неделю."""
    w = plan.w
    hold = {lot.nft_address for lot in plan.later}
    seen = {lot.nft_address: float(lot.price_ton) for lot in plan.found if lot.nft_address not in hold}
    seen.update({lot.nft_address: float(lot.price_ton) for lot in plan.failed})
    sent = {lot.nft_address: lot for batch in batches for lot in batch}
    for a in sent:
        seen.pop(a, None)
    await asyncio.to_thread(watches.remember, w["id"], seen, {a: float(lot.price_ton) for a, lot in sent.items()},
                            now, plan.first and not plan.later)
    if sent:
        await asyncio.to_thread(watches.hit, w["id"], len(sent))
        await asyncio.to_thread(watches.log_hits, w["id"], w["user_id"],
                                [(lot.name, float(lot.price_ton), lot.marketplace.value, lot.listing_url)
                                 for lot in sent.values()], now)
    if plan.cheapest is not None:
        await asyncio.to_thread(watches.note_cheapest, w["id"], float(plan.cheapest), now)


async def check_once() -> int:
    """Один проход по всем слежкам. Возвращает, сколько сообщений отправлено."""
    now = time.time()
    running = await asyncio.to_thread(watches.running, now)
    by_col: dict[str, list[dict]] = defaultdict(list)
    for w in running:
        by_col[w["collection"]].append(w)
    cache: dict = {}
    sem = asyncio.Semaphore(PARALLEL)
    # каким коллекциям пора: у каждой свой интервал (шаг 12 — быстрые инструменты)
    every = intervals(by_col)
    mono = time.monotonic()
    due = {n: g for n, g in by_col.items() if mono - _checked.get(n, 0) >= every[n] - 0.5}
    for n in due:
        _checked[n] = mono

    async def one(name: str, group: list[dict]) -> list[Plan]:
        async with sem:
            try:
                return await asyncio.wait_for(_collection(name, group, cache, now), COLLECTION_TIMEOUT)
            except Exception as e:
                log.warning(f"{name}: {type(e).__name__}: {e!r}")
                return []

    plans = [p for ps in await asyncio.gather(*(one(n, g) for n, g in due.items())) for p in ps]

    # очередь отправки: сначала слежки с одиночными лотами (они срочнее), потом сводки
    plans.sort(key=lambda p: (len(p.ok) > MAX_SINGLE, len(p.ok)))
    user_room: dict[int, int] = {}
    blocked: set[int] = set()
    sent_total = 0
    for plan in plans:
        w = plan.w
        if w["user_id"] in blocked:
            continue
        batches: list[list[NFTListing]] = []
        if plan.ok:
            uid = w["user_id"]
            if uid not in user_room:
                user_room[uid] = MAX_PER_USER_HOUR - (await asyncio.to_thread(watches.messages_last_hour, uid, w["id"], now))[1]
            room = min(plan.room, user_room[uid])
            if room <= 0:
                plan.later += plan.ok          # потолок — подождут следующего часа
            elif len(plan.ok) <= min(MAX_SINGLE, room):
                batches = [[lot] for lot in plan.ok]
            else:
                batches = [plan.ok]            # не влезает поштучно — одна сводка
        done: list[list[NFTListing]] = []
        for batch in batches:
            checked = all(lot.marketplace.value in VERIFIED for lot in batch)
            if not await _send(w, batch, plan.first, plan.idx, checked):
                blocked.add(w["user_id"])
                await asyncio.to_thread(watches.block_user, w["user_id"])
                log.info(f"слежки человека {w['user_id']}: бот не может написать — на паузе")
                break
            done.append(batch)
            user_room[w["user_id"]] -= 1
            sent_total += 1
            await asyncio.to_thread(watches.log_message, w["user_id"], w["id"], now)
            await asyncio.sleep(0.05)          # Telegram: не чаще ~20 сообщений в секунду
        if w["user_id"] in blocked:
            continue
        try:
            await _finish(plan, done, now)
        except Exception as e:
            log.warning(f"слежка {w['id']}: память: {type(e).__name__}: {e!r}")
    return sent_total


# ── недельный отчёт (шаг 10) ─────────────────────────────────────────────

def _week_lines(items: list[dict]) -> tuple[str, list[str]]:
    lang = items[0]["lang"]
    lines = []
    for it in items:
        name = html.escape(it["collection"]) + (f" · {TOOL_NAMES[it['tool']]}" if it["tool"] in TOOL_NAMES else "")
        if it["hits"]:
            lines.append(t(lang, "week_hits", name=name, n=it["hits"]))
        elif it["week_min"] is not None:
            lines.append(t(lang, "week_quiet", name=name, p=_num(Decimal(str(it["week_min"])))))
        else:
            lines.append(t(lang, "week_empty", name=name))
    return lang, lines


async def weekly_report(now: float | None = None) -> int:
    """Раз в неделю (воскресенье, с 12:00 по Киеву) — каждому: сколько сработала каждая слежка,
    а у тихих — самое дешёвое подходящее за неделю. Тихая слежка не выглядит сломанной."""
    now = now or time.time()
    local = datetime.fromtimestamp(now, KYIV)
    if local.weekday() != WEEKLY_AT[0] or local.hour < WEEKLY_AT[1]:
        return 0
    stamp = local.strftime("%G-W%V")
    if await asyncio.to_thread(watches.meta_get, "weekly_last") == stamp:
        return 0
    await asyncio.to_thread(watches.meta_set, "weekly_last", stamp)
    sent = 0
    for uid, items in (await asyncio.to_thread(watches.week_report, now)).items():
        lang, lines = _week_lines(items)
        text = f"👁 <b>{t(lang, 'week_title')}</b>\n" + "\n".join(f"• {line}" for line in lines)
        r = await _bot("sendMessage", {"chat_id": uid, "text": text, "parse_mode": "HTML"})
        if r.get("ok"):
            sent += 1
        elif r.get("error_code") == 403:
            await asyncio.to_thread(watches.block_user, uid)
        await asyncio.sleep(0.05)
    return sent


async def migrate_from_redis() -> int:
    """Один раз: память слежек из Redis (watch:known:<id>, «адрес|цена») — в SQLite.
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
        t0 = time.monotonic()
        try:
            if t0 - last_prune > 3600:      # раз в час — забыть давно пропавшие лоты
                last_prune = t0
                await asyncio.to_thread(watches.prune)
            n = await check_once()
            if n:
                log.info(f"отправлено {n} сообщений, проход {time.monotonic() - t0:.1f} с")
            r = await weekly_report()
            if r:
                log.info(f"недельный отчёт: {r} человек")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning(f"проход: {type(e).__name__}: {e!r}")
        await asyncio.sleep(max(1.0, TICK - (time.monotonic() - t0)))
