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
Шаг 8 (12.12.2026, сервер 2 ГБ): наблюдатель может жить в своём процессе — watch_main.py,
контейнер watcher, включается WATCHER_SEPARATE=1. Лимит GetGems тогда общий через Redis
(net.use_shared), загрузку коллекций и маркет Telegram делает API (apilink.py).

Шаг 12 — быстрые инструменты: у каждой коллекции свой интервал (`intervals`). Коллекции,
за которыми следят инструменты из FAST_TOOLS, проверяются раз в FAST_EVERY секунд, остальные —
раз в SLOW_EVERY; всё вместе укладывается в FP_PER_5MIN запросов первой страницы за 5 минут
(лимит GetGems общий): кому не хватило — реже, первыми ускоряются коллекции, за которыми
быстрыми инструментами следит больше людей. Проверки лотов перед отправкой — не больше
VERIFY_PER_MIN в минуту на всех.
"""
import asyncio
import html
import json
import logging
import hashlib
import time
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import aiohttp

import alertcard
import apilink
import badgifts
import events
import net
import refresh
import sources
import watches
from alerts_text import t
from common import orchestrator, redis
from status import BEAT_KEY, rss_mb
from config.settings import settings
from fetchers.getgems import GetGemsClient
from jobs import start_once
from live import hidden_set, is_hidden
from models import Marketplace, NFTListing
from watch_match import LotIndex, context, fits, matching, number_of

log = logging.getLogger("Watch")

TICK = 5                     # с — как часто смотрим, каким коллекциям пора на проверку
SLOW_EVERY = 30              # с — обычная коллекция
FAST_EVERY = 10              # с — коллекция, за которой следит быстрый инструмент (шаг 12)
FAST_TOOLS = {"sniper", "model", "black", "rares", "numbers", "arb"}   # где решают секунды; список меняется здесь
FP_PER_5MIN = 120            # запросов первой страницы за 5 мин на ВСЕ коллекции (лимит GG общий)
MAX_SINGLE = 3               # больше подходящих за раз — одно сообщение-сводка
MIN_DROP_PCT = Decimal("0.02")    # повтор по лоту — если подешевел хотя бы на 2 %…
MIN_DROP_TON = Decimal("0.1")     # …и хотя бы на 0.1 TON
LOT_COOLDOWN = 600                # …и прошло 10 минут с прошлого сообщения о нём
MAX_PER_WATCH_HOUR = 10           # сообщений в час на одну слежку
MAX_PER_USER_HOUR = 30            # сообщений в час на человека, все слежки вместе
VERIFY_PER_MIN = 20               # проверок лотов (/nft) в минуту на всех — бережём лимит GetGems
VERIFIED = sources.checked_markets()   # их лоты проверяем перед отправкой (GetGems, MRKT, Portals — sources.py)
CUR = alertcard.CUR               # как называем монету в сообщениях (13.12: GRAM — просьба владельца)
MODEL_LEAD_PCT = 1                # Sniper: флор модели — главная причина, только если дешевле него хотя бы на 1 %
TG_FRESH = 300                    # с — лот маркета Telegram пишем, только если ответ маркета не старше (13.12)
PARALLEL = 3                      # коллекций одновременно
COLLECTION_TIMEOUT = 25           # с на одну коллекцию — медленная не держит остальных (её загрузка
                                  # продолжается в фоне, в следующий проход она уже готова)
KYIV = ZoneInfo("Europe/Kyiv")
WEEKLY_AT = (6, 12)               # недельный отчёт: воскресенье (weekday 6), с 12:00 по Киеву
# названия — как в приложении (frontend/src/pages/equipment/tools.js); 12.12: Model floor → Under model,
# Floor break → Floor drop
TOOL_NAMES = {"model": "Under model", "black": "Black hunter", "rares": "Rares", "numbers": "Numbers", "dip": "Floor drop", "arb": "Arbitrage"}
DIP_REPEAT = 6 * 3600        # Floor drop: повтор не раньше, чем через 6 ч, если флор не упал ещё глубже
APP_LINK = "https://t.me/Overwatch_Gifts_bot?startapp={param}&mode=fullscreen"
TG_API = "https://api.telegram.org/bot{token}/{method}"

_fp_last: dict[str, float] = {}      # коллекция → когда брали её первую страницу
_fp_lots: dict[str, list] = {}       # коллекция → лоты с первой страницы (до следующего раза)
_checked: dict[str, float] = {}      # коллекция → когда её последний раз проверяли
_verified_at: list[float] = []       # когда делали проверки лотов (последняя минута)
DETAILS_PER_MIN = 10                 # новых лотов из ленты дозапрашиваем (/nft: модель, фон, картинка) в минуту
DETAILS_MAX = 3000                   # их помним (адрес → лот без цены; цену даёт событие)
_details_at: list[float] = []
_details: OrderedDict[str, NFTListing | None] = OrderedDict()
_floors: dict[str, list[tuple[float, Decimal]]] = {}   # коллекция → [(время, флор)] за сутки (Floor drop; копия — в базе, floor_points)


# ── о чём писать ─────────────────────────────────────────────────────────

def is_any(w: dict) -> bool:
    """«Любой новый лот»: сам режим any и «дешевле, чем сейчас», когда тогда ничего не продавалось.
    У Model floor / Black hunter условие своё (mode = tool) — это не any."""
    return w["mode"] == "any" or (w["mode"] in ("cheaper", "price") and w["price"] is None)


def candidates(w: dict, found: list[NFTListing], memory: dict[str, dict], first: bool, now: float) -> list[NFTListing]:
    """О каких из подошедших лотов стоит написать.
    first — слежку проверяем впервые: ничего не пишем, только запоминаем, что уже продаётся (13.12.2026,
    решение владельца: что есть сейчас, человек видит в Search; слежка пишет только о новом).
    Потом: новый лот — да; уже писали — только если подешевел заметно и прошла пауза;
    видели, но не писали (проверка не прошла) — если цена с тех пор поменялась."""
    if first:
        return []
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


_sizes: dict[str, int] = {}             # коллекция → лотов GetGems в копии (цена перекачки, refresh.cost)
_refreshing: dict[str, asyncio.Task] = {}   # идущие обновления копий по расписанию
GG_SIDE = {"GetGems", "MRKT", "Portals"}    # эти лоты приходят из выдачи GetGems — их число и есть цена


async def _lots(name: str) -> list[NFTListing]:
    """Все известные лоты коллекции: копия как есть (обновляет её расписание — _refresh_due) +
    свежая первая страница поверх."""
    full = await orchestrator.read_copy(name)
    _sizes[name] = sum(1 for lot in full if lot.marketplace.value in GG_SIDE)
    col_addr = full[0].collection_address if full else ""
    by_addr = {lot.nft_address: lot for lot in full}
    if col_addr and settings.EVENTS_LIVE:
        try:
            await _apply_events(name, col_addr, by_addr)
        except Exception as e:                       # лента — только ускорение: без неё как раньше
            log.warning(f"лента {name}: {type(e).__name__}: {e!r}")
    if col_addr:
        for lot in await _first_page(name, col_addr):
            by_addr[lot.nft_address] = lot            # цена с первой страницы свежее
    hidden = await hidden_set(redis)
    return [lot for lot in badgifts.clean(list(by_addr.values())) if not (hidden and is_hidden(lot, hidden))]


def _details_slot(now: float) -> bool:
    while _details_at and now - _details_at[0] > 60:
        _details_at.pop(0)
    if len(_details_at) >= DETAILS_PER_MIN:
        return False
    _details_at.append(now)
    return True


async def _lot_details(addr: str, name: str, col_addr: str) -> NFTListing | None:
    """Лот, которого нет в копии: модель, фон, картинку берём одним запросом /nft/<адрес>.
    None — не разобрать / лимит запросов на эту минуту (тогда спросим в следующий проход)."""
    if addr in _details:
        return _details[addr]
    if not _details_slot(time.monotonic()):
        return None
    await net.gg_slot()
    async with net.session().get(f"{net.GETGEMS_API}/nft/{addr}", headers=net.gg_headers(),
                                 timeout=aiohttp.ClientTimeout(total=10)) as resp:
        if resp.status == 429:
            net.gg_429()
        resp.raise_for_status()
        item = (await resp.json()).get("response") or {}
    if not item.get("address"):
        return None
    # нужны только модель, фон, картинка: продажа в ответе /nft может ещё не появиться (или быть
    # лотом MRKT) — цену и маркет всё равно ставит событие (_apply_events)
    item = {**item, "sale": {"fullPrice": "1", "currency": "TON"}}
    lots: list[NFTListing] = []
    GetGemsClient(net.session(), settings.GETGEMS_API_KEY)._parse_items([item], name, col_addr, lots, set())
    lot = lots[0] if lots else None
    _details[addr] = lot
    while len(_details) > DETAILS_MAX:
        _details.popitem(last=False)
    return lot


async def _apply_events(name: str, col_addr: str, by_addr: dict[str, NFTListing]) -> None:
    """Лента событий поверх копии (шаг 3): то, что случилось после начала её последней загрузки.
    Снятие / продажа / сжигание — лот убираем; выставление и новая цена — лот GetGems по цене
    из ленты. Ошибётся лента (0.3 %) — лот GetGems перед сообщением всё равно проверяется (_verify),
    а следующая полная загрузка всё выправит."""
    puts, gones = await events.pending(redis, name)
    for addr, (kind, _) in gones.items():
        lot = by_addr.get(addr)
        # снятие с GetGems не трогает лот того же подарка на MRKT/Portals; продажа и сжигание — трогают
        if lot and (kind != "cancelSale" or lot.marketplace is Marketplace.GETGEMS):
            del by_addr[addr]
    if not puts:
        return
    by_name = {lot.name: addr for addr, lot in by_addr.items() if "#" in (lot.name or "")}
    for addr, (price, ts) in puts.items():
        base = by_addr.get(addr)
        if base is None:
            try:
                base = await _lot_details(addr, name, col_addr)
            except Exception as e:
                log.info(f"лот из ленты {addr[:10]}…: {type(e).__name__}")
                continue
            if base is None:
                continue
        if base.marketplace is Marketplace.GETGEMS and base.price_ton == price:
            continue
        other = by_name.get(base.name)
        if other and other != addr and other in by_addr:
            if by_addr[other].currency == "TON" and by_addr[other].price_ton <= price:
                continue                              # тот же подарок уже есть дешевле на другом маркете
            del by_addr[other]                        # одна карточка на подарок, как в копии
        by_name[base.name] = addr
        by_addr[addr] = replace(base, uid=f"getgems:{addr}", price_ton=price, price_nano=int(price * 10**9),
                                price_usd=None, currency="TON", marketplace=Marketplace.GETGEMS,
                                listing_url=f"https://getgems.io/nft/{addr}", fetched_at=ts / 1000)


async def _refresh(name: str, every: float) -> None:
    """Обновить копию, если она старше `every` (фон — уступает людям в лимите GetGems)."""
    token = net.gg_background.set(True)
    try:
        if apilink.remote:
            await apilink.load_collection(name, max_age=int(every))
        else:
            await orchestrator.ensure_fresh(name, every)
    finally:
        net.gg_background.reset(token)


async def _refresh_due(by_col: dict[str, list[dict]]) -> None:
    """Расписание обновлений копий (refresh.py): у каждой коллекции свой интервал по формуле."""
    known = {n: g for n, g in by_col.items() if n in _sizes}
    every = refresh.intervals({n: refresh.cost(_sizes[n]) for n in known},
                              {n: refresh.weight([w.get("tool", "sniper") for w in g]) for n, g in known.items()})
    for name, limit in every.items():
        age = await orchestrator.copy_age(name)
        if age is not None and age > limit:
            start_once(_refreshing, name, lambda name=name, limit=limit: _refresh(name, limit),
                       log=log, what=f"обновление копии {name}")


async def _telegram(w: dict, col_addr: str) -> list[NFTListing]:
    """Маркет Telegram по моделям и фону слежки (в общей выдаче — только дешёвые)."""
    if "Telegram" not in w["markets"] or not (w["models"] or w["backdrops"]):
        return []
    if apilink.remote:                  # мы отдельный процесс: аккаунт Telegram подключён в API
        try:
            return await apilink.telegram_filtered(w["collection"], col_addr, w["models"], w["backdrops"])
        except Exception as e:
            log.warning(f"Telegram через API ({w['collection']}): {type(e).__name__}: {e!r}")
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


async def _bot_photo(payload: dict, image: bytes) -> dict:
    """sendPhoto с картинкой из памяти (карточка alertcard): multipart, поля — как у _bot."""
    form = aiohttp.FormData()
    for k, v in payload.items():
        form.add_field(k, json.dumps(v) if isinstance(v, (dict, list)) else str(v))
    form.add_field("photo", image, filename="overwatch.jpg", content_type="image/jpeg")
    url = TG_API.format(token=settings.BOT_TOKEN, method="sendPhoto")
    async with net.session().post(url, data=form, timeout=aiohttp.ClientTimeout(total=30)) as resp:
        return await resp.json(content_type=None)


def _num(d: Decimal) -> str:
    return f"{d.quantize(Decimal('0.01')).normalize():f}"


def _condition(w: dict, lot: NFTListing, ctx: dict) -> str:
    lang = w.get("lang")
    if w.get("tool") == "model" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return t(lang, "vs_model", pct=f"{pct:+.1f}", floor=_num(floor))
    if w.get("tool") == "black" and "vs_black" in ctx:
        pct, floor = ctx["vs_black"]
        bg = html.escape(lot.attributes.get("Backdrop") or "")
        return t(lang, "vs_black", pct=f"{pct:+.1f}", floor=_num(floor), bg=bg)
    if w.get("tool") == "rares" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return (t(lang, "rare", rarity=html.escape(ctx.get("rarity") or "?")) + "\n"
                + t(lang, "vs_model", pct=f"{pct:+.1f}", floor=_num(floor)))
    if w.get("tool") == "arb" and "arb" in ctx:
        market, floor, pct = ctx["arb"]
        return t(lang, "arb", m=market, floor=_num(floor), pct=f"{pct:+.1f}")
    if w.get("tool") == "numbers":
        return t(lang, "special", n=number_of(lot), p=_num(Decimal(str((w.get("params") or {}).get("max_price") or 0))))
    if w["mode"] == "cheaper" and w["price"] is not None:
        was = Decimal(str(w["price"]))
        return t(lang, "cheaper", was=_num(was), pct=f"{(lot.price_ton - was) / was * 100:.1f}")
    if w["mode"] == "price" and w["price"] is not None:
        return t(lang, "your_price", p=_num(Decimal(str(w["price"]))))
    return t(lang, "new_listing")


def _model_leads(w: dict, lot: NFTListing, ctx: dict) -> bool:
    """Sniper: скидка к флору модели больше, чем к цене слежки, — она и главная (13.12.2026: на
    карточке было «−0.1% дешевле 546.73», а в тексте ниже «−10.5% от флора модели» — разное)."""
    if w.get("tool", "sniper") != "sniper" or "vs_model" not in ctx or ctx["vs_model"][0] > -MODEL_LEAD_PCT:
        return False                            # почти как флор модели («−0.0%») — не выгода, не главное
    if w.get("mode") == "cheaper" and w.get("price"):
        was = Decimal(str(w["price"]))
        return ctx["vs_model"][0] < (lot.price_ton - was) / was * 100
    return True


def _why(w: dict, ctx: dict) -> str:
    """Строка «почему это интересно» (шаг 7): у поиска — флор модели и сколько таких в продаже,
    у Model floor — сколько таких в продаже (флор уже в условии)."""
    lang, parts = w.get("lang"), []
    if w.get("tool", "sniper") == "sniper" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        parts.append(t(lang, "vs_model", pct=f"{pct:+.1f}", floor=_num(floor)))
    if w.get("tool") in ("rares", "numbers") and "vs_floor" in ctx:     # насколько это близко к обычным лотам
        pct, floor = ctx["vs_floor"]
        parts.append(t(lang, "vs_floor", pct=f"{pct:+.1f}", floor=_num(floor)))
    if w.get("tool") not in ("black", "rares", "arb", "numbers") and ctx.get("on_sale"):
        parts.append(t(lang, "on_sale", n=ctx["on_sale"]))
    return "\n".join(parts) if w.get("tool") == "rares" else " · ".join(parts)


def _buttons(w: dict, lot: NFTListing | None) -> dict:
    lang = w.get("lang")
    open_app = {"text": t(lang, "btn_app"), "url": APP_LINK.format(param=f"w{w['id']}")}
    # цвет кнопок (style, Bot API 9.4): «открыть лот» — зелёная, «остановить» — красная
    rows = [[{"text": t(lang, "btn_open"), "url": lot.listing_url, "style": "success"}, open_app] if lot else [open_app]]
    rows.append([{"text": t(lang, "btn_pause"), "callback_data": f"w:p:{w['id']}"},
                 {"text": t(lang, "btn_stop"), "callback_data": f"w:s:{w['id']}", "style": "danger"}])
    return {"inline_keyboard": rows}


def _rarest_models(idx: LotIndex, limit: int = 3) -> str:
    """«Uncle Sam 0.5%, Stan Lee 0.6% +2» — модели двух самых редких категорий (как берёт Rares)."""
    tiers = idx.rarest(2)
    models = sorted(((str(r).strip(), m) for m, r in idx.rarity.items() if str(r).strip() in tiers),
                    key=lambda x: (float(x[0].rstrip("%")), x[1]))
    shown = ", ".join(f"{m} {r}" for r, m in models[:limit])
    return shown + (f" +{len(models) - limit}" if len(models) > limit else "")


def _caption(w: dict, lots: list[NFTListing], idx: LotIndex | None = None, checked: bool = False) -> str:
    """Подпись под карточкой — блоками, чтобы читалось с одного взгляда (13.12.2026, просьба владельца):
    шапка (инструмент · коллекция) / модель и лот / крупно цена / в рамке — почему пришло / пометки.
    Сводка: шапка и заголовок / пояснение / в рамке — лоты, по строке на каждый."""
    lang = w.get("lang")
    name, _, icon = alertcard.tool_of(w.get("tool"))
    head = f"{icon} <b>{name} · {alertcard.collection_emoji(w['collection'])}{html.escape(w['collection'])}</b>"
    if len(lots) == 1:
        lot = lots[0]
        ctx = context(w, lot, idx) if idx else {}
        bg = lot.attributes.get("Backdrop")
        model = (alertcard.model_emoji(w["collection"], lot.model) + f"<b>{html.escape(lot.model)}</b>"
                 if lot.model else f"<b>{html.escape(lot.name)}</b>")
        reasons = [_condition(w, lot, ctx), _why(w, ctx)]
        if _model_leads(w, lot, ctx):
            reasons.reverse()                       # главная причина — первой, как на карточке
        reasons = [x for x in reasons if x]
        blocks = [head,
                  model + (f" · {html.escape(bg)}" if bg else "") + (f"\n{html.escape(lot.name)}" if lot.model else ""),
                  f"💎 <b>{_num(lot.price_ton)} {CUR}</b> · {lot.marketplace.value}"]
        if reasons:
            blocks.append("<blockquote>" + "\n".join(reasons) + "</blockquote>")
        if checked:
            blocks.append(f"<i>✓ {t(lang, 'checked')}</i>")
        return "\n\n".join(blocks)
    blocks = [f"{head}\n<b>{t(lang, 'new_many', n=len(lots))}</b>"]
    if w.get("tool") == "rares" and idx:
        rarest = _rarest_models(idx)
        if rarest:
            blocks.append(f"🔹 {t(lang, 'rarest')}: {html.escape(rarest)}")
    rows = []
    for lot in lots[:5]:
        r = idx.rarity.get(lot.model or "") if idx else None
        n = number_of(lot)
        what = html.escape(lot.model or lot.name) + (f" {html.escape(str(r))}" if r else "") + (f" · #{n}" if n else "")
        rows.append(f"{alertcard.model_emoji(w['collection'], lot.model)}{what}"
                    f" — <b>{_num(lot.price_ton)} {CUR}</b> · {lot.marketplace.value}")
    blocks.append("<blockquote>" + "\n".join(rows) + "</blockquote>"
                  + (f"\n{t(lang, 'more', n=len(lots) - 5)}" if len(lots) > 5 else ""))
    return "\n\n".join(blocks)


def _pct(x) -> str:
    """«−19.0%» с настоящим минусом (на карточке дефис выглядит обрубком)."""
    return f"{x:+.1f}%".replace("-", "−")


def _headline(w: dict, lot: NFTListing, ctx: dict) -> tuple[str, str]:
    """Главная цифра карточки и пояснение к ней (на языке человека)."""
    lang, tool = w.get("lang"), w.get("tool", "sniper")
    if tool == "arb" and "arb" in ctx:
        market, _, pct = ctx["arb"]
        return _pct(pct), t(lang, "card_arb", m=market)
    if tool == "rares" and "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return _pct(pct), t(lang, "card_rare", rarity=str(ctx.get("rarity") or "?"), floor=_num(floor))
    if tool == "black" and "vs_black" in ctx:
        pct, floor = ctx["vs_black"]
        return _pct(pct), t(lang, "card_black", floor=_num(floor), bg=lot.attributes.get("Backdrop") or "")
    if tool == "numbers":
        n = number_of(lot)
        p = Decimal(str((w.get("params") or {}).get("max_price") or 0))
        return (f"#{n}" if n else "#"), t(lang, "card_number", p=_num(p))
    if _model_leads(w, lot, ctx):
        pct, floor = ctx["vs_model"]
        return _pct(pct), t(lang, "card_model", floor=_num(floor))
    if tool == "sniper" and w.get("mode") == "cheaper" and w.get("price"):
        was = Decimal(str(w["price"]))
        return _pct((lot.price_ton - was) / was * 100), t(lang, "card_cheaper", was=_num(was))
    if "vs_model" in ctx:
        pct, floor = ctx["vs_model"]
        return _pct(pct), t(lang, "card_model", floor=_num(floor))
    if tool == "sniper" and w.get("mode") == "price" and w.get("price"):
        return f"≤ {_num(Decimal(str(w['price'])))}", t(lang, "card_your", p=_num(Decimal(str(w["price"]))))
    return "NEW", t(lang, "card_new")


def _card_lot(w: dict, lot: NFTListing, image) -> alertcard.Lot:
    n = number_of(lot)
    sub = " · ".join(x for x in (lot.attributes.get("Backdrop"), lot.attributes.get("Symbol")) if x)
    return alertcard.Lot(collection=w["collection"], number=f"#{n}" if n else lot.name, model=lot.model or "",
                         sub=sub, price=_num(lot.price_ton), market=lot.marketplace.value, image=image)


def _criterion(w: dict, idx: LotIndex | None) -> str:
    """Правило инструмента для карточки сводки («самые редкие: Uncle Sam 0.5%…»)."""
    lang, tool = w.get("lang"), w.get("tool", "sniper")
    if tool == "rares":
        return t(lang, "card_crit_rares", list=_rarest_models(idx)) if idx else ""
    if tool == "numbers":
        return t(lang, "card_crit_numbers", p=_num(Decimal(str((w.get("params") or {}).get("max_price") or 0))))
    return t(lang, f"card_crit_{tool}") if tool in ("sniper", "model", "arb", "black") else ""


# Одна карточка на всех (шаг 6, 13.12.2026): одинаковую картинку (тот же лот, те же цифры, тот же
# язык) рисуем и загружаем в Telegram один раз, дальше шлём по её file_id — мгновенно и без загрузки.
# Важно, когда за одним лотом следит много людей.
_card_ids: "OrderedDict[str, str]" = OrderedDict()   # ключ карточки → file_id в Telegram
CARD_IDS_MAX = 500


@dataclass
class CardSpec:
    key: str                  # одинаковый ключ — одинаковая картинка
    kind: str                 # "lot" | "summary"
    card: alertcard.Card      # без картинок подарков (их качаем, только если рисуем)
    urls: list


def _card_spec(w: dict, lots: list[NFTListing], idx: LotIndex | None) -> CardSpec:
    """Что будет на карточке — без рисования и без скачивания картинок."""
    shown = lots[:4]
    cards = [_card_lot(w, lot, None) for lot in shown]
    words = (w.get("lang") or "en") in alertcard.CARD_LANGS
    if len(lots) == 1:
        big, what = _headline(w, lots[0], context(w, lots[0], idx) if idx else {})
        kind, card = "lot", alertcard.Card(w.get("tool", "sniper"), big, what if words else "", cards)
    else:
        for lot, c in zip(shown, cards, strict=True):
            r = idx.rarity.get(lot.model or "") if idx else None
            c.note = f"{lot.model} · {r}" if lot.model and r else (lot.model or "")
        title = t(w.get("lang"), "card_new_many", n=len(lots)) if words else ""
        kind, card = "summary", alertcard.Card(w.get("tool", "sniper"), "", _criterion(w, idx) if words else "",
                                               cards, total=len(lots), title=title)
    urls = [lot.image_url or alertcard.alt_ref(lot.name, lot.model) for lot in shown]   # у лотов Telegram своей нет
    key = hashlib.sha1(repr((kind, card, urls)).encode()).hexdigest()
    return CardSpec(key, kind, card, urls)


async def _render(spec: CardSpec) -> bytes:
    images = await asyncio.gather(*(alertcard.gift_image(u) for u in spec.urls))
    for c, img in zip(spec.card.lots, images, strict=True):
        c.image = img
    render = alertcard.render_lot if spec.kind == "lot" else alertcard.render_summary
    return await asyncio.to_thread(render, spec.card)


def _remember_card(key: str, r: dict) -> None:
    """Запомнить file_id карточки из ответа sendPhoto (берём самый крупный размер)."""
    photos = ((r.get("result") or {}).get("photo") or [])
    if photos:
        _card_ids[key] = photos[-1]["file_id"]
        _card_ids.move_to_end(key)
        while len(_card_ids) > CARD_IDS_MAX:
            _card_ids.popitem(last=False)


async def _send_card(payload: dict, spec: CardSpec) -> dict:
    """Карточка: уже загружали такую — по file_id; нет — рисуем, загружаем и запоминаем.
    Не вышло нарисовать — {"ok": False, "error_code": 400}: отправим по-старому."""
    fid = _card_ids.get(spec.key)
    if fid:
        r = await _bot("sendPhoto", {**payload, "photo": fid})
        if r.get("ok") or r.get("error_code") != 400:
            return r
        _card_ids.pop(spec.key, None)          # Telegram забыл картинку — загрузим заново
    try:
        image = await _render(spec)
    except Exception as e:
        log.warning(f"карточка: {type(e).__name__}: {e!r}")
        return {"ok": False, "error_code": 400, "description": "card not rendered"}
    r = await _bot_photo(payload, image)
    if r.get("ok"):
        _remember_card(spec.key, r)
    return r


async def _send_plain(payload: dict, single: NFTListing | None, caption: str) -> dict:
    """Без карточки — как до 13.12: фото лота по ссылке или просто текст."""
    if single and single.image_url:
        r = await _bot("sendPhoto", {**payload, "photo": single.image_url, "caption": caption})
        if r.get("ok") or r.get("error_code") != 400:
            return r
    return await _bot("sendMessage", {**payload, "text": caption, "link_preview_options": {"is_disabled": True}})


CHAT_GAP = 1.0                     # с — одному человеку не чаще (правило Telegram: ~1 сообщение в секунду в чат)
_chat_last: dict[int, float] = {}  # человек → когда ему последний раз писали (monotonic)


async def _pace(chat_id: int) -> None:
    """Подождать, если этому человеку только что писали (шаг 6: ровная отправка)."""
    wait = CHAT_GAP - (time.monotonic() - _chat_last.get(chat_id, -CHAT_GAP))
    if wait > 0:
        await asyncio.sleep(wait)
    _chat_last[chat_id] = time.monotonic()


async def _send(w: dict, lots: list[NFTListing], idx: LotIndex | None = None,
                checked: bool = False) -> bool:
    """Одно сообщение о лотах слежки: карточка (стиль B) с подписью. False — писать некуда
    (человек заблокировал бота)."""
    single = lots[0] if len(lots) == 1 else None
    payload = {"chat_id": w["user_id"], "parse_mode": "HTML", "reply_markup": _buttons(w, single)}
    caption = _caption(w, lots, idx, checked)
    try:
        spec = _card_spec(w, lots, idx)
    except Exception as e:
        log.warning(f"карточка слежки {w.get('id')}: {type(e).__name__}: {e!r}")
        spec = None
    await _pace(w["user_id"])
    for attempt in range(2):
        if spec:
            r = await _send_card({**payload, "caption": caption}, spec)
            if not r.get("ok") and r.get("error_code") == 400:      # карточку не взял — по-старому
                log.warning(f"карточка слежки {w['id']} не принята: {r.get('description')}")
                spec = None
                r = await _send_plain(payload, single, caption)
        else:
            r = await _send_plain(payload, single, caption)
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
    """Лоты маркетов, которые умеют проверку (sources.checker_for: сейчас GetGems, MRKT, Portals —
    через /nft GetGems), перед отправкой проверяем.
    → (можно писать, не прошли — продан/подорожал, не успели — лимит проверок за проход).
    cache — ответы за этот проход (один лот проверяем один раз для всех слежек)."""
    ok, failed, later = [], [], []
    for lot in lots:
        checker = sources.checker_for(lot.marketplace)    # кто умеет проверить лот этого маркета
        if checker is None:
            # Telegram — без /nft, поэтому только из свежего ответа маркета (в копии лот бывает
            # старше часа и давно продан); Fragment — без проверки
            if lot.marketplace is Marketplace.TELEGRAM and time.time() - lot.fetched_at > TG_FRESH:
                later.append(lot)             # спросим, когда маркет ответит заново (копия, фильтр)
                continue
            ok.append(lot)
            continue
        addr = lot.nft_address
        if addr not in cache:
            if not _verify_slot(time.monotonic()):
                later.append(lot)
                continue
            try:
                cache[addr] = await checker.check(lot)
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
    rarity = {}
    if any(w.get("tool") == "rares" for w in group):
        try:
            rarity = await redis.hgetall(f"nft:rarity:{name}")     # модель → «3%» / «Rare» (rarity.py)
        except Exception as e:
            log.warning(f"редкость {name}: {type(e).__name__}")
    idx = await asyncio.to_thread(LotIndex, lots, rarity)
    if _note_floor(name, idx.floor, now):
        await asyncio.to_thread(watches.floor_add, name, float(idx.floor), now)
    plans = []
    for w in group:
        try:
            if w.get("tool") == "dip":
                await _dip(w, name, idx, now)          # Floor drop — не про лоты, про флор
                continue
            plans.append(await _plan(w, idx, col_addr, cache, now))
        except Exception as e:
            log.warning(f"слежка {w['id']}: {type(e).__name__}: {e!r}")
    return plans


# ── Floor drop: флор коллекции резко упал ───────────────────────────────

def _note_floor(name: str, floor: Decimal | None, now: float) -> bool:
    """Запомнить флор коллекции (не чаще раза в минуту, за последние сутки).
    True — точка новая: её надо записать и в базу (watches.floor_add), чтобы пережить перезапуск."""
    if floor is None:
        return False
    pts = _floors.setdefault(name, [])
    added = not pts or now - pts[-1][0] >= 60
    if added:
        pts.append((now, floor))
    while pts and now - pts[0][0] > watches.FLOOR_KEEP:
        pts.pop(0)
    return added


def load_floors(now: float | None = None) -> int:
    """После перезапуска — история флора из базы (12.12): Floor drop видит её сразу, а не копит
    заново полчаса. Возвращает, у скольких коллекций она нашлась."""
    now = now or time.time()
    for name, pts in watches.floors_since(now - watches.FLOOR_KEEP).items():
        _floors[name] = [(t, Decimal(str(f))) for t, f in pts]
    return len(_floors)


def dip_event(points: list[tuple[float, Decimal]], window: int, drop: int, now: float) -> tuple[Decimal, Decimal] | None:
    """(пик за окно, флор сейчас), если флор упал от пика на drop % и больше; иначе None.
    Истории должно быть хотя бы на половину окна (после перезапуска сервера — подождём)."""
    inside = [(ts, f) for ts, f in points if now - ts <= window]
    if len(inside) < 2 or now - inside[0][0] < min(window, 3600) / 2:
        return None
    peak, cur = max(f for _, f in inside), inside[-1][1]
    if peak > 0 and (peak - cur) / peak * 100 >= drop:
        return peak, cur
    return None


async def _dip_card(w: dict, name: str, idx: LotIndex, peak: Decimal, cur: Decimal, pct: Decimal,
                    window: int, now: float) -> bytes | None:
    """Карточка Floor drop: было → стало, линия флора за окно, самый дешёвый лот сейчас."""
    try:
        if not idx.lots:
            return None
        lot = idx.lots[0]
        image = await alertcard.gift_image(lot.image_url or alertcard.alt_ref(lot.name, lot.model))
        points = [float(f) for ts, f in _floors.get(name, []) if now - ts <= window]
        words = (w.get("lang") or "en") in alertcard.CARD_LANGS
        what = t(w.get("lang"), "card_dip", window=t(w.get("lang"), f"w{window}")) if words else ""
        card = alertcard.Card("dip", f"−{pct:.1f}%", what, [_card_lot(w, lot, image)])
        return await asyncio.to_thread(alertcard.render_dip, card, _num(peak), _num(cur), points)
    except Exception as e:
        log.warning(f"карточка Floor drop {w.get('id')}: {type(e).__name__}: {e!r}")
        return None


async def _dip(w: dict, name: str, idx: LotIndex, now: float) -> None:
    p = w.get("params") or {}
    window, drop = int(p.get("window") or 3600), int(p.get("drop") or 10)
    ev = dip_event(_floors.get(name, []), window, drop, now)
    if not ev:
        return
    peak, cur = ev
    key = f"dip:{w['id']}"
    last = json.loads(await asyncio.to_thread(watches.meta_get, key) or "null")
    # тот же провал второй раз не шлём: только через DIP_REPEAT или если флор ушёл ещё на drop % ниже
    if last and now - last["t"] < DIP_REPEAT and cur > Decimal(str(last["floor"])) * (1 - Decimal(drop) / 100):
        return
    per_watch, per_user = await asyncio.to_thread(watches.messages_last_hour, w["user_id"], w["id"], now)
    if per_watch >= MAX_PER_WATCH_HOUR or per_user >= MAX_PER_USER_HOUR:
        return
    lang = w.get("lang")
    pct = (peak - cur) / peak * 100
    tname, _, icon = alertcard.tool_of("dip")
    text = (f"{icon} <b>{tname} · {alertcard.collection_emoji(name)}{html.escape(name)}</b>\n\n"
            f"📉 <b>{t(lang, 'dip_title', pct=f'{pct:.1f}', window=t(lang, f'w{window}'))}</b>\n"
            f"<blockquote>{t(lang, 'dip_line', was=_num(peak), now=_num(cur))}</blockquote>")
    payload = {"chat_id": w["user_id"], "parse_mode": "HTML", "reply_markup": _buttons(w, None)}
    card = await _dip_card(w, name, idx, peak, cur, pct, window, now)
    await _pace(w["user_id"])
    r = await _bot_photo({**payload, "caption": text}, card) if card else {"ok": False, "error_code": 400}
    if not r.get("ok") and r.get("error_code") == 400:          # без карточки — текстом, как раньше
        r = await _bot("sendMessage", {**payload, "text": text})
    if r.get("error_code") == 403:
        await asyncio.to_thread(watches.block_user, w["user_id"])
        return
    if not r.get("ok"):
        log.warning(f"Floor drop {w['id']}: {r.get('error_code')} {r.get('description')}")
        return
    await asyncio.to_thread(watches.meta_set, key, json.dumps({"t": now, "floor": float(cur)}))
    await asyncio.to_thread(watches.log_message, w["user_id"], w["id"], now)
    await asyncio.to_thread(watches.hit, w["id"], 1)
    await asyncio.to_thread(watches.log_hits, w["id"], w["user_id"],
                            [(f"{name} floor −{pct:.1f}%", float(cur), "", "")], now)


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



async def _heartbeat(checked: list[str]) -> None:
    """Для экрана состояния (status.py): когда слежка последний раз проверила каждую коллекцию."""
    now = f"{time.time():.0f}"
    try:
        await redis.hset(BEAT_KEY, mapping={"at": now, "rss": rss_mb(), **{f"col:{n}": now for n in checked}})
        await redis.expire(BEAT_KEY, 86400)
    except Exception as e:
        log.warning(f"сердцебиение: {e!r}")


async def check_once() -> int:
    """Один проход по всем слежкам. Возвращает, сколько сообщений отправлено."""
    now = time.time()
    running = await asyncio.to_thread(watches.running, now)
    by_col: dict[str, list[dict]] = defaultdict(list)
    for w in running:
        by_col[w["collection"]].append(w)
    try:
        await _refresh_due(by_col)
    except Exception as e:
        log.warning(f"расписание обновлений: {type(e).__name__}: {e!r}")
    cache: dict = {}
    sem = asyncio.Semaphore(PARALLEL)
    # каким коллекциям пора: у каждой свой интервал (шаг 12 — быстрые инструменты)
    every = intervals(by_col)
    mono = time.monotonic()
    due = {n: g for n, g in by_col.items() if mono - _checked.get(n, 0) >= every[n] - 0.5}
    for n in due:
        _checked[n] = mono

    checked_ok: list[str] = []

    async def one(name: str, group: list[dict]) -> list[Plan]:
        # копии коллекции нет совсем (новая слежка; у огромных, как Lol Pops, первая загрузка —
        # минуты): не ждём, ставим загрузку в фон и проверяем остальные; появится — проверим и её
        if not await orchestrator.has_copy(name):
            orchestrator.prefetch(name)
            return []
        async with sem:
            try:
                plans = await asyncio.wait_for(_collection(name, group, cache, now), COLLECTION_TIMEOUT)
                checked_ok.append(name)
                return plans
            except Exception as e:
                log.warning(f"{name}: {type(e).__name__}: {e!r}")
                return []

    plans = [p for ps in await asyncio.gather(*(one(n, g) for n, g in due.items())) for p in ps]
    await _heartbeat(checked_ok)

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
            if not await _send(w, batch, plan.idx, checked):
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
        name = (alertcard.collection_emoji(it["collection"]) + html.escape(it["collection"])
                + (f" · {TOOL_NAMES[it['tool']]}" if it["tool"] in TOOL_NAMES else ""))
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
    net.gg_watch.set(True)   # запросы слежки к GetGems — свой класс, люди впереди (net.gg_slot)
    await asyncio.sleep(20)  # дать API подняться
    try:
        moved = await migrate_from_redis()
        if moved:
            log.info(f"память {moved} слежек перенесена из Redis в SQLite")
    except Exception as e:
        log.warning(f"перенос памяти слежек: {type(e).__name__}: {e!r}")
    try:
        n = await asyncio.to_thread(load_floors)
        if n:
            log.info(f"история флора из базы: {n} коллекций")
    except Exception as e:
        log.warning(f"история флора: {type(e).__name__}: {e!r}")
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
