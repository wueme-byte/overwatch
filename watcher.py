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

13.12.2026 (п.2 списка улучшений после аудита): файл разделён. Здесь — цикл слежки и решения
«кому что писать» (candidates, intervals, _verify, _plan, _collection, check_once, watch_loop).
Остальное — рядом: watch_lots.py (откуда лоты), alert_compose.py (текст и карточка),
alert_send.py (отправка в Telegram), floor_drop.py (Floor drop), weekly.py (недельный отчёт),
target_watch.py (TARGET — один подарок, 14.12; решение «что изменилось» — target.py).
Их имена по-прежнему доступны как watcher.<имя>.
"""
import asyncio
from contextlib import suppress
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field, replace
from decimal import Decimal


import markets
import net
import sources
import target_watch
import quiet
import watches
import events
from events import WAKE_KEY
from common import orchestrator, redis
from status import BEAT_KEY, rss_mb
from models import Marketplace, NFTListing
from watch_match import LotIndex, fits, matching
# части слежки (13.12.2026, п.2 списка улучшений): здесь — только цикл и решения «кому что писать»
from alert_compose import (APP_LINK, CUR, MODEL_LEAD_PCT, CardSpec, _buttons, _caption, _card_lot,  # noqa: F401
                           _card_spec, _condition, _criterion, _headline, _model_leads, _num, _pct,
                           _rarest_models, _why)
from alert_send import (CHAT_GAP, MAX_PER_USER_HOUR, MAX_PER_WATCH_HOUR, TG_API, _bot, _bot_photo, _card_ids, _chat_last, _pace,  # noqa: F401
                        _remember_card, _render, _send, _send_card, _send_plain)
from floor_drop import DIP_REPEAT, _dip, _dip_card, _floors, _note_floor, dip_event, load_floors  # noqa: F401
from watch_lots import (FAST_EVERY, _apply_events, _details, _first_page, _fp_last,  # noqa: F401
                        _fp_lots, _lot_details, _lots, _refresh, _refresh_due, _refreshing, _sizes,
                        _telegram, cheapest_now)
from weekly import KYIV, TOOL_NAMES, WEEKLY_AT, _week_lines, weekly_report  # noqa: F401
from config import tuning   # «ручки» — в одном месте (п.10), переопределяются через .env
from logsetup import rarely
import resale
from models.money import NANO

log = logging.getLogger("Watch")

TICK = tuning.TICK   # с — как часто смотрим, каким коллекциям пора на проверку
WAKE_GAP = tuning.WAKE_GAP   # с — одну коллекцию по сигналу ленты проверяем не чаще
_watched: set[str] = set()     # коллекции, за которыми сейчас следят (сигналы об остальных не будят)
_woke: dict[str, float] = {}   # коллекция → когда последний раз проверяли по сигналу ленты
SLOW_EVERY = tuning.SLOW_EVERY   # с — обычная коллекция
ACTIVITY_UNIT = 10        # столько событий за час — коллекция «весит» вдвое больше тихой (intervals, шаг 8)
MAX_CHECK_EVERY = 600     # с — даже самую тихую коллекцию проверяем не реже
FAST_TOOLS = {"sniper", "model", "black", "rares", "numbers", "arb"}   # где решают секунды; список меняется здесь
FP_PER_5MIN = tuning.FP_PER_5MIN   # запросов первой страницы за 5 мин на ВСЕ коллекции (лимит GG общий)
MAX_SINGLE = tuning.MAX_SINGLE   # больше подходящих за раз — одно сообщение-сводка
MIN_DROP_PCT = Decimal("0.02")    # повтор по лоту — если подешевел хотя бы на 2 %…
MIN_DROP_TON = Decimal("0.1")     # …и хотя бы на 0.1 TON
LOT_COOLDOWN = tuning.LOT_COOLDOWN   # …и прошло 10 минут с прошлого сообщения о нём
VERIFY_PER_MIN = tuning.VERIFY_PER_MIN   # проверок лотов (/nft) в минуту на всех — бережём лимит GetGems
VERIFIED = sources.checked_markets()   # их лоты проверяем перед отправкой (GetGems, MRKT, Portals — sources.py)
TG_FRESH = tuning.TG_FRESH   # с — лот маркета Telegram пишем, только если ответ маркета не старше (13.12)
PARALLEL = 3                      # коллекций одновременно
COLLECTION_TIMEOUT = tuning.COLLECTION_TIMEOUT   # с на одну коллекцию — медленная не держит остальных (её загрузка
                                  # продолжается в фоне, в следующий проход она уже готова)

_checked: dict[str, float] = {}      # коллекция → когда её последний раз проверяли
_wrong_price: dict[tuple[str, Decimal], float] = {}   # (адрес, цена в копии) → когда проверка показала другую цену (_plan)
_verified_at: list[float] = []       # когда делали проверки лотов (последняя минута)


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

def intervals(groups: dict[str, list[dict]], activity: dict[str, int] | None = None) -> dict[str, float]:
    """Как часто проверять каждую коллекцию (с). Все вместе — не больше FP_PER_5MIN запросов
    первой страницы за 5 минут. Сначала всем SLOW_EVERY; что осталось от бюджета — быстрым
    коллекциям, по убыванию числа быстрых слежек (при равенстве — где больше событий), до FAST_EVERY.
    Не хватает даже на SLOW_EVERY — бюджет делится по живости (шаг 8 чек-листа, 14.12.2026):
    activity — событий ленты GetGems за последний час-два (events.activity); тихие коллекции
    проверяются реже, живые — чаще. Без событий — все поровну, как раньше."""
    if not groups:
        return {}
    act = activity or {}
    slow_cost = 300 / SLOW_EVERY
    if len(groups) * slow_cost > FP_PER_5MIN:
        weight = {name: 1 + act.get(name, 0) / ACTIVITY_UNIT for name in groups}
        total = sum(weight.values())
        return {name: max(float(SLOW_EVERY), min(MAX_CHECK_EVERY, 300 * total / (FP_PER_5MIN * w)))
                for name, w in weight.items()}
    out = {name: float(SLOW_EVERY) for name in groups}
    room = FP_PER_5MIN - len(groups) * slow_cost
    fast = sorted(((sum(w.get("tool", "sniper") in FAST_TOOLS for w in g), act.get(name, 0), name)
                   for name, g in groups.items()), reverse=True)
    for count, _, name in fast:
        if not count or room <= 0:
            break
        extra = min(room, 300 / FAST_EVERY - slow_cost)
        out[name] = 300 / (slow_cost + extra)
        room -= extra
    return out



# ── сообщения ───────────────────────────────────────────────────────────

def not_told(lots: list[NFTListing], told: dict[str, float]) -> list[NFTListing]:
    """Один подарок — одно сообщение (24.12.2026: Loot Bag #9671 за 300 пришёл трижды — с Telegram, GetGems
    и Fragment). told — цены подарков из прошлых сообщений слежки: снова пишем, только если стало дешевле."""
    out, names = [], set()
    for lot in lots:
        if "#" in (lot.name or ""):
            was = told.get(lot.name)
            if lot.name in names or (was is not None and Decimal(str(was)) - lot.price_ton
                                     < max(MIN_DROP_TON, Decimal(str(was)) * MIN_DROP_PCT)):
                continue
            names.add(lot.name)
        out.append(lot)
    return out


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
    """Лоты маркетов, которые умеют проверку (sources.checker_for: GetGems и MRKT — через /nft GetGems,
    Portals — на самом Portals, если есть ключ), перед отправкой проверяем.
    → (можно писать, не прошли — продан/подорожал, не успели — лимит проверок за проход).
    cache — ответы за этот проход (один лот проверяем один раз для всех слежек)."""
    ok, failed, later = [], [], []
    for lot in lots:
        fed = lot.attributes.get("pt_feed") if markets.has_feed(lot.marketplace) else None
        if fed and time.time() - float(fed) < tuning.PT_TRUST:
            ok.append(lot)                    # только что из ленты маркета — свежее проверки (ptfeed.py)
            continue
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
            except net.GGBusy:                # запрос не ушёл — место среди проверок возвращаем
                _verified_at.pop()
                later.append(lot)
                continue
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
            lot = replace(lot, price_ton=now_price, price_nano=int(now_price * NANO))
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
    worth: dict = field(default_factory=dict)    # адрес лота → сколько заработаешь (resale.py)
    shared: list = field(default_factory=list)   # о них пишет другая слежка этого человека (merge_by_user)


def merge_by_user(plans: list[Plan]) -> dict[tuple[int, str], list[str]]:
    """Шаг 4 чек-листа (14.12.2026): один лот — одно сообщение. Если лот нашли несколько слежек
    одного человека, пишет о нём первая по очереди (plans уже отсортированы), у остальных он уходит
    из ok в shared (они запомнят его как отправленный). → {(человек, адрес): инструменты остальных} —
    их называем в подписи («also: UNDER MODEL · RARES»)."""
    owner: dict[tuple[int, str], Plan] = {}
    also: dict[tuple[int, str], list[str]] = {}
    for plan in plans:
        uid, tool = plan.w["user_id"], plan.w.get("tool") or "sniper"
        keep = []
        for lot in plan.ok:
            key = (uid, lot.nft_address)
            if key not in owner:
                owner[key] = plan
                keep.append(lot)
                continue
            plan.shared.append(lot)
            first_tool = owner[key].w.get("tool") or "sniper"
            if tool != first_tool and tool not in also.setdefault(key, []):
                also[key].append(tool)
        plan.ok = keep
    return also


async def _plan(w: dict, idx: LotIndex, col_addr: str, cache: dict, now: float) -> Plan:
    first = w.get("checked_at") is None
    extra = await _telegram(w, col_addr)
    found, cheapest = await asyncio.to_thread(matching, w, idx, extra)
    memory = await asyncio.to_thread(watches.lots_of, w["id"])
    # 24.12.2026: в копии лот стоил 290, на деле 305 — и о нём писали каждые 10 минут как о подешевевшем.
    # Поэтому: цену, которую проверка уже опровергла, LOT_COOLDOWN не перепроверяем…
    for key in [k for k, at in _wrong_price.items() if now - at >= LOT_COOLDOWN]:
        del _wrong_price[key]
    cands = [lot for lot in candidates(w, found, memory, first, now)
             if (lot.nft_address, lot.price_ton) not in _wrong_price]
    told = await asyncio.to_thread(watches.told_prices, w["id"], now - tuning.SAME_GIFT) if cands else {}
    cands = not_told(cands, told)
    plan = Plan(w=w, idx=idx, first=first, found=found, cheapest=cheapest)
    if cands:
        ok, plan.failed, plan.later = await _verify(w, cands, idx, cache)
        # …и после проверки ещё раз решаем, стоит ли писать, — уже по настоящей цене
        plan.ok = not_told(candidates(w, ok, memory, first, now), told)
        fine = {lot.nft_address for lot in plan.ok + plan.later}
        _wrong_price.update({(lot.nft_address, lot.price_ton): now for lot in cands if lot.nft_address not in fine})
    await _check_by_sales(plan)
    if plan.ok:
        per_watch, _ = await asyncio.to_thread(watches.messages_last_hour, w["user_id"], w["id"], now)
        plan.room = MAX_PER_WATCH_HOUR - per_watch
    return plan


async def _check_by_sales(plan: Plan) -> None:
    """Проверка настоящими продажами (25.12.2026): сколько заработаешь на каждом лоте. Under model и Arbitrage
    обещают выгоду — о лоте, который по продажам её не даст, не пишем (запомним: подешевеет — посмотрим снова)."""
    tool = plan.w.get("tool", "sniper")
    if not plan.ok or tool not in resale.SHOWN:
        return
    plan.worth = await resale.assess(plan.w["collection"], plan.ok, plan.idx)
    if tool in resale.CHECKED:
        poor = [lot for lot in plan.ok if (r := plan.worth.get(lot.nft_address)) and r.profit <= 0]
        plan.failed += poor
        plan.ok = [lot for lot in plan.ok if lot not in poor]
        if poor:
            log.info(f"слежка {plan.w['id']}: по продажам невыгодно — {', '.join(lot.name for lot in poor[:5])}")


async def _collection(name: str, group: list[dict], cache: dict, now: float, fresh_page: bool = True) -> list[Plan]:
    lots = await _lots(name, fresh_page)
    col_addr = lots[0].collection_address if lots else ""
    rarity = {}
    try:
        # модель → «3%» / «Rare» (rarity.py): Rares отбирает по ней, а с 15.12 в каждом сообщении —
        # редкость модели лота и все проценты редкости коллекции (alert_compose.rarity_bits)
        rarity = await redis.hgetall(f"nft:rarity:{name}")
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
            if w.get("tool") == "target":              # TARGET — один подарок (target_watch.py)
                await target_watch.check(w, name, lots, col_addr,
                                         lambda found, w=w: _verify(w, found, idx, cache), now)
                continue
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
    sent.update({lot.nft_address: lot for lot in plan.shared})   # о нём написала другая слежка человека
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
    _watched.clear()
    _watched.update(by_col)
    try:
        await _refresh_due(by_col)
    except Exception as e:
        log.warning(f"расписание обновлений: {type(e).__name__}: {e!r}")
    due, woken = await _pick_due(by_col)
    plans, checked = await _check_collections(due, woken, now)
    await _heartbeat(checked)
    return await _send_plans(plans, now)


async def _pick_due(by_col: dict[str, list[dict]]) -> tuple[dict[str, list[dict]], set[str]]:
    """Каким коллекциям пора: по своему интервалу (шаг 12 — быстрые инструменты) и по сигналу ленты.
    Возвращает (что проверить, что из этого разбудила лента)."""
    try:
        act = await events.activity(redis)
    except Exception:
        act = {}
    every = intervals(by_col, act)
    mono = time.monotonic()
    due = {n: g for n, g in by_col.items() if mono - _checked.get(n, 0) >= every[n] - 0.5}
    for n in due:
        _checked[n] = mono
    # шаг 5 (14.12): лента GetGems что-то увидела — коллекцию проверяем сейчас же, но без нового
    # запроса первой страницы (лимит тот же; событие уже лежит поверх копии)
    woken = set()
    with suppress(Exception):
        woken = {n for n in await redis.spop(WAKE_KEY, 100) or [] if n in by_col and n not in due}
    # 15.12: лента Portals будит живые коллекции почти каждую секунду (боты двигают цены) — одну
    # коллекцию по сигналу проверяем не чаще WAKE_GAP; рано — сигнал возвращаем, проверим чуть позже
    early = {n for n in woken if mono - _woke.get(n, 0) < WAKE_GAP}
    if early:
        woken -= early
        with suppress(Exception):
            await redis.sadd(WAKE_KEY, *early)
    for n in woken:
        _woke[n] = mono
        due[n] = by_col[n]
    return due, woken


async def _check_collections(due: dict[str, list[dict]], woken: set[str], now: float) -> tuple[list[Plan], list[str]]:
    """Проверить коллекции (PARALLEL сразу): что кому писать и какие коллекции удалось проверить."""
    cache: dict = {}
    sem = asyncio.Semaphore(PARALLEL)
    checked: list[str] = []

    async def one(name: str, group: list[dict]) -> list[Plan]:
        # копии коллекции нет совсем (новая слежка; у огромных, как Lol Pops, первая загрузка —
        # минуты): не ждём, ставим загрузку в фон и проверяем остальные; появится — проверим и её
        if not await orchestrator.has_copy(name):
            orchestrator.prefetch(name)
            return []
        async with sem:
            try:
                plans = await asyncio.wait_for(_collection(name, group, cache, now, name not in woken), COLLECTION_TIMEOUT)
                checked.append(name)
                return plans
            except Exception as e:
                log.warning(f"{name}: {type(e).__name__}: {e!r}")
                return []

    plans = [p for ps in await asyncio.gather(*(one(n, g) for n, g in due.items())) for p in ps]
    return plans, checked


async def _send_plans(plans: list[Plan], now: float) -> int:
    """Очередь отправки: сначала слежки с одиночными лотами (они срочнее), потом сводки."""
    plans.sort(key=lambda p: (len(p.ok) > MAX_SINGLE, len(p.ok)))
    also = merge_by_user(plans)       # один лот — одно сообщение на человека (шаг 4)
    user_room: dict[int, int] = {}
    blocked: set[int] = set()
    sent_total = 0
    for plan in plans:
        w = plan.w
        uid = w["user_id"]
        if uid in blocked:
            continue
        done: list[list[NFTListing]] = []
        for batch in await _batches(plan, user_room, now):
            checked = all(lot.marketplace.value in VERIFIED for lot in batch)
            extra = also.get((uid, batch[0].nft_address), []) if len(batch) == 1 else []
            if not await _send(w, batch, plan.idx, checked, also=extra, worth=plan.worth):
                blocked.add(uid)
                await asyncio.to_thread(watches.block_user, uid)
                log.info(f"слежки человека {uid}: бот не может написать — на паузе")
                break
            done.append(batch)
            user_room[uid] -= 1
            sent_total += 1
            await asyncio.to_thread(watches.log_message, uid, w["id"], now)
            await asyncio.sleep(0.05)          # Telegram: не чаще ~20 сообщений в секунду
        if uid in blocked:
            continue
        try:
            await _finish(plan, done, now)
        except Exception as e:
            log.warning(f"слежка {w['id']}: память: {type(e).__name__}: {e!r}")
    return sent_total


async def _batches(plan: Plan, user_room: dict[int, int], now: float) -> list[list[NFTListing]]:
    """Как разложить лоты по сообщениям: поштучно или одной сводкой. Часовой потолок выбран —
    ничего, лоты ждут следующего часа (plan.later). user_room — сколько ещё можно каждому человеку."""
    if not plan.ok:
        return []
    uid = plan.w["user_id"]
    if uid not in user_room:
        user_room[uid] = MAX_PER_USER_HOUR - (await asyncio.to_thread(watches.messages_last_hour, uid, plan.w["id"], now))[1]
    room = min(plan.room, user_room[uid])
    if room <= 0:
        plan.later += plan.ok
        return []
    if len(plan.ok) <= min(MAX_SINGLE, room):
        return [[lot] for lot in plan.ok]
    return [plan.ok]                          # не влезает поштучно — одна сводка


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
        except Exception as e:
            rarely(log, "перенос памяти слежек", e)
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
    net.gg_patience.set(tuning.WATCH_PATIENCE)   # лимит занят — проход идёт дальше без этого запроса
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
    last_prune = last_morning = 0.0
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
            if t0 - last_morning > 60:          # утренние сводки после тихих часов (quiet.py, шаг 10)
                last_morning = t0
                m = await quiet.morning(_morning_send)
                if m:
                    log.info(f"утренняя сводка: {m} человек")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning(f"проход: {type(e).__name__}: {e!r}")
        await _nap(TICK - (time.monotonic() - t0))


async def _morning_send(chat_id: int, text: str) -> bool:
    r = await _bot("sendMessage", {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                                   "link_preview_options": {"is_disabled": True}, "disable_notification": False})
    return bool(r.get("ok"))


async def _nap(seconds: float) -> None:
    """Пауза между проходами; кончается раньше, если лента разбудила коллекцию (шаг 5) — только ту,
    за которой следят и которую уже можно проверить (WAKE_GAP). 23.12.2026: ленты будят все ~125
    коллекций, и проход шёл каждые 1.4 с вхолостую."""
    end = time.monotonic() + max(1.0, seconds)
    while time.monotonic() < end:
        await asyncio.sleep(1.0)
        with suppress(Exception):
            now = time.monotonic()
            if any(now - _woke.get(n, 0) >= WAKE_GAP for n in _watched & set(await redis.smembers(WAKE_KEY))):
                return
