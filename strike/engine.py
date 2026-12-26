"""Движок Strike (21.12.2026) — живёт в кассире: от предложения до подарка в Telegram.

  offer (Redis-канал strike:offers) → book.match → резерв денег (ledger.reserve_buy, атомарно)
  → market.buy → да: учёт, доставка в Telegram, сообщение; нет: деньги вернулись сами.

Один лот покупаем один раз: подошло несколько Strike — первый в очереди (кто поставил раньше);
не хватило денег у него — следующий. Повтор того же лота с той же ценой (лента шлёт его
и как listing, и как price_update) — пропускаем.

Касса площадки: покупать мгновенно можно только с денег, которые уже лежат у площадки.
need() — сколько нужно включённым Strike (по каждому человеку — не больше его баланса);
не хватает — кассир довозит из казны (без потолка, решение владельца 21.12).

Ответ площадки потерялся (таймаут, обрыв) или кассир перезапустился посреди покупки — деньги
остаются отложенными, пока resolve() не спросит площадку, купился ли лот (23.12.2026: раньше
таймаут считался отказом, и Strike на 1 подарок мог купить несколько за счёт кассы).

КПД: каждый выстрел — в ledger.shots (когда лот появился, когда увидели, когда купили, итог).
"""
import asyncio
import json
import logging
import time
from contextlib import suppress
from decimal import Decimal

from strike.book import Book, Strike, norm
from strike.fair import MAX_OVER, Fair
from strike.markets.base import (
    ARRIVED, AT_MARKET, NO_WALLET, NOT_HERE, RETURNED, STUCK, TROUBLE, WAITING, Delivery, Fill, Market,
)
from strike.markets.portals import when
from strike.offer import Offer
from strike.shelf import Shelf
from strike.prices import FAIR_KEY, WANTED_KEY, unseal
from models.money import NANO
from vault.ledger import Ledger, NotEnough

log = logging.getLogger("strike.engine")

SEEN_TTL = 120          # с — тот же лот по той же цене не стреляем повторно
RESOLVE_EVERY = 15      # с — как часто разбираем покупки без итога
HOLDUPS = {             # чего ждёт доставка — для человека
    NO_WALLET: "To get it, connect your TON wallet in Vault — we'll send the gift there",
    NOT_HERE: "On its way to your Telegram",
    TROUBLE: "On its way to your Telegram",
}
NEW_WALLET = "Your wallet was changed recently — we'll send the gift there when withdrawals to it open"
AGAIN_MAX = 300         # с — между попытками доставки: 15, 30, 60… но не реже этого
TROUBLE_TELL = 3        # столько неудач подряд — пора сказать владельцу (одиночный сбой пройдёт сам)
RETURN_WAIT = 900       # с — площадка вернула подарок: пауза перед новой отправкой, каждый раз вчетверо длиннее
RETURN_MAX = 6 * 3600
PRICEY_EVERY = 86400    # с — об одной заявке «пропустил дорогой лот» пишем не чаще
PRICES_EVERY = 30       # с — обновляем цены для сравнения
SWEEP_EVERY = 60        # с — раз в столько смотрим всё, что продаётся: лента могла что-то пропустить, а баланс — вырасти
SWEEP_GAP = 5           # с — между такими повторными просмотрами разных заявок
SWEEP_FAILS = 3         # столько раз подряд не узнали, что продаётся, — ловим новые лоты и без этого
SWEEP_TRIES = 5         # столько лотов пробуем за один просмотр: дешёвые часто перехватывают
LIVE_S = 15 * 60        # с — сколько помним дешёвые лоты из ленты для «живого» флора


def to_strike(row: dict) -> Strike:
    return Strike(id=row["id"], uid=row["uid"], collection=row["collection"], max_price=row["max_price"],
                  qty=row["qty"], bought=row["bought"], models=row["models"], backdrops=row["backdrops"],
                  markets=row["markets"], active=row["active"], created=row["created"], expires=row.get("expires"),
                  under_pct=row.get("under_pct"), skip_chain=bool(row.get("skip_chain")))


class Engine:
    def __init__(self, led: Ledger, markets: dict[str, Market], tell, alarm, halted):
        self.led, self.markets = led, markets
        self.tell, self.alarm, self.halted = tell, alarm, halted
        self.book = Book()
        self._seen: dict[tuple, float] = {}
        self._busy: set[str] = set()            # лоты, по которым сейчас идёт покупка
        self._open: set[str] = {e["meta"]["lot"] for e in led.open_buys()}   # лоты без итога — ждут resolve()
        self.floors: dict[str, int] = {}         # флор коллекций (нано) из Redis — обновляется раз в ~15 мин
        # Живой минимум: самые дешёвые лоты, что лента показала за последние LIVE_S секунд.
        # Флор из Redis может отстать на 15 мин: выставили дешевле — правило «ниже флора»
        # должно считать уже от нового минимума, иначе переплатим. Берём min(Redis, живой).
        self._live: dict[str, list[tuple[float, int]]] = {}
        self.fair = Fair()                       # сколько стоят такие же лоты — чтобы не переплатить
        self._changed = asyncio.Event()          # заявки изменились — цены для сравнения нужны сразу
        self.shelf = Shelf()                     # что продаётся на маркетах, которые сами не ищут, — из Search
        self._swept: dict[int, float] = {}       # заявка → когда просмотрели всё, что уже продаётся
        self._fails: dict[int, int] = {}
        self._told: dict[int, float] = {}        # заявка → когда писали, что пропустили дорогой лот
        self.reload()

    def reload(self) -> None:
        self.book.load([to_strike(r) for r in self.led.strikes(active_only=True)])
        ids = {s.id for s in self.book.all()}            # выключили и включили снова — просмотрим всё заново
        self._swept = {i: t for i, t in self._swept.items() if i in ids}
        self._changed.set()

    def may_want(self, o: Offer) -> bool:
        """Есть ли Strike, готовый на такую цену, — до того, как узнали модель и фон (getgems_feed)."""
        col = o.collection.strip().lower()
        floor = self.floor_now(col)
        return any(s.pays(o, floor) for s in self.book.by_col.get(col, ()))

    def note(self, o: Offer) -> None:
        """Лот никому не нужен, но для «живого флора» его цена важна."""
        self._remember(o.collection.strip().lower(), o)

    # ── предложение ──
    async def on_offer(self, o: Offer) -> str | None:
        """→ 'bought' / 'taken…' / None (не подошло). Возвращает итог для тестов и логов."""
        col = o.collection.strip().lower()
        floors = {col: f} if (f := self.floor_now(col)) else {}
        self._remember(col, o)                  # каждый лот — в живой минимум, ПОСЛЕ сравнения: не сравниваем с собой
        if self.halted() or o.market not in self.markets:
            return None
        # заявка ещё не просмотрела то, что уже продаётся: там может быть дешевле, и этот лот она увидит там же
        cands = [s for s in self.book.match(o, floors) if s.id in self._swept]
        if not cands:
            return None
        similar = self.fair.similar(o)
        if similar is None or o.price_nano > similar * MAX_OVER:
            await self._pricey(cands[0], o, similar)
            return "pricey"
        return await self._take(cands, o)

    async def _take(self, cands: list[Strike], o: Offer) -> str | None:
        """Купить лот первому из заявок, у кого хватает денег."""
        key, now = (o.market, o.lot_id, o.price), time.time()
        if now - self._seen.get(key, 0) < SEEN_TTL or o.lot_id in self._busy | self._open:
            return None
        self._seen[key] = now
        if len(self._seen) > 5000:
            self._seen = {k: t for k, t in self._seen.items() if now - t < SEEN_TTL}
        m = self.markets[o.market]
        for s in cands:
            try:
                entry = self.led.reserve_buy(s.id, s.uid, price=o.price_nano, fee=m.delivery_fee, gift=o.gift,
                                             lot_id=o.lot_id, market=o.market)
            except NotEnough:
                continue
            self._busy.add(o.lot_id)
            try:
                return await self._fire(s, o, m, entry)
            finally:
                self._busy.discard(o.lot_id)
        return None

    # ── что уже продаётся ──
    async def sweep_loop(self) -> None:
        """Новая заявка — сразу смотрим всё, что под неё продаётся, и берём самое дешёвое. Остальные — раз в SWEEP_EVERY."""
        last = 0.0
        while True:
            now = time.time()
            todo = [s for s in self.book.all() if not (s.expires and s.expires < now)]
            s = next((s for s in todo if s.id not in self._swept), None)
            if s is None and now - last > SWEEP_GAP:
                s = min((s for s in todo if now - self._swept[s.id] > SWEEP_EVERY), key=lambda s: self._swept[s.id], default=None)
            if s and not self.halted():
                last = now
                await self.sweep(s)
            await asyncio.sleep(1)

    async def sweep(self, s: Strike) -> None:
        try:
            done = await self._sweep(s)
            self._fails.pop(s.id, None)
        except Exception as e:                       # площадка не ответила — попробуем ещё, но не бесконечно
            n = self._fails[s.id] = self._fails.get(s.id, 0) + 1
            log.info("strike #%s: что продаётся, не узнали (%d): %s: %s", s.id, n, type(e).__name__, e)
            done = n >= SWEEP_FAILS
        if done:
            self._swept[s.id] = time.time()

    async def _sweep(self, s: Strike) -> bool:
        """Купить самое дешёвое из того, что уже продаётся, — по цене вместе с доставкой, на всех маркетах заявки.
        True — дешевле брать нечего: дальше любой новый подходящий лот и есть самый дешёвый, его берём сразу.
        False — рано (нет цен для сравнения, деньги ещё едут на кассу): скоро повторим."""
        col = norm(s.collection)
        floor = self.floor_now(col)
        cap = s.cap(floor)
        if cap is None:
            return True
        lots: list[Offer] = []
        for name in set(s.markets) & set(self.markets):
            found = await self.markets[name].on_sale(s, cap)
            if found is None and (found := self.shelf.of(s, name)) is None:
                return False
            lots += found
        lots = [o for o in lots if s.fits(o, floor)]
        lots.sort(key=lambda o: o.price_nano + self.markets[o.market].delivery_fee)
        tries = 0
        for o in lots:
            m = self.markets[o.market]
            cost = o.price_nano + m.delivery_fee
            if s.left <= 0 or tries >= SWEEP_TRIES or self.led.balance(s.uid) < cost:
                break
            similar = self.fair.similar(o)
            if similar is None:
                return False
            if o.price_nano > similar * MAX_OVER:
                continue
            if await m.balance() < o.price_nano:
                return False
            tries += 1
            if await self._take([s], o) == "unsure":
                break                                # деньги отложены, пока не узнаем итог
        return True

    async def _pricey(self, s: Strike, o: Offer, similar: int | None) -> None:
        """Лот намного дороже таких же — не покупаем. Человеку говорим, если есть с чем сравнить."""
        log.warning("strike #%s %s за %s — пропущен: такие же от %s", s.id, o.gift, o.price,
                    f"{similar / NANO:.2f}" if similar else "неизвестно")
        if similar is None or time.time() - self._told.get(s.id, 0) < PRICEY_EVERY:
            return
        self._told[s.id] = time.time()
        await self.tell(s.uid, f"⚡ BOT BUY · SKIPPED\n{o.gift} for {o.price_nano / NANO:,.2f}\n"
                               f"Similar gifts go for about {similar / NANO:,.2f}. Bot Buy never pays more than {MAX_OVER}× that.")

    async def _fire(self, s: Strike, o: Offer, m: Market, entry: int) -> str:
        fired = time.time()
        shot = self.led.shot(strike_id=s.id, uid=s.uid, market=o.market, lot_id=o.lot_id, gift=o.gift,
                             price=o.price_nano, listed_at=o.listed_at or None, seen_at=o.seen_at, fired_at=fired)
        fill = await m.buy(o.lot_id, o.price) if await self._honest(m, o) else Fill(False, "error: not the lot we were told about")
        if fill.unsure:
            self._open.add(o.lot_id)             # запись остаётся pending: деньги и место в qty заняты
            log.warning("strike #%s %s %s — исход неизвестен (%s), проверю", s.id, o.gift, o.price, fill.reason)
            return "unsure"
        if not fill.ok:
            self.led.settle_buy(entry, False, reason=fill.reason)
            self.led.shot_done(shot, fill.reason.split(":")[0], fill.reason)
            log.info("strike #%s %s %s — %s", s.id, o.gift, o.price, fill.reason)
            if fill.reason == "no_funds":
                await self.alarm(f"nofunds:{o.market}", f"касса {o.market} пуста — Autobuy не купил {o.gift} за {o.price}")
            return fill.reason
        self.led.settle_buy(entry, True, gift_id=fill.gift_id, spent=fill.spent)
        self.led.spend_away(m.desk or o.market, s.uid, o.price_nano + m.delivery_fee)
        self.led.shot_done(shot, "bought")
        s.bought += 1
        self.book.put(s)
        took = time.time() - (o.listed_at or o.seen_at)
        log.info("strike #%s BOUGHT %s for %s in %.2fs (seen→bought %.2fs)", s.id, o.gift, o.price, took, time.time() - o.seen_at)
        left = f" · {s.left} left" if s.left else " · done"
        await self._deliver(m, entry, s.uid, fill.gift_id, gift=o.gift, price=o.price_nano, fee=m.delivery_fee,
                            left=left, about=f"{o.model or ''} · {o.backdrop or ''}\n")
        await self._was_right(m, o)
        return "bought"

    async def _honest(self, m: Market, o: Offer) -> bool:
        """Тот ли это лот, что обещала лента: спрашиваем у самой площадки до оплаты (где это не стоит скорости)."""
        try:
            return await m.honest(o)
        except Exception as e:
            log.warning("%s: лот не проверился: %s", o.gift, type(e).__name__)
            return False

    async def _was_right(self, m: Market, o: Offer) -> None:
        """Portals проверяем после покупки: до неё — потеряли бы лот. Купили не то — лента врёт, стоп всему."""
        try:
            right = await m.was_right(o)
        except Exception as e:
            log.info("%s: покупка не сверилась: %s", o.gift, type(e).__name__)
            return
        if right is False:
            self.led.set_state("halt", "1")
            await self.alarm(f"wrong:{o.lot_id}", f"СТОП: вместо {o.gift} куплен другой лот {o.lot_id}. Bot Buy и выводы остановлены.", 0)

    async def _deliver(self, m: Market, entry: int, uid: int, gift_id: str, *, gift: str, price: int, fee: int,
                       left: str = "", about: str = "", waited: str = "") -> None:
        """Куплено → отправить подарок (в Telegram или, если он в блокчейне, на кошелёк) и написать человеку.
        waited — чего доставка ждала в прошлый раз: об одном и том же дважды не пишем."""
        x = self.led.meta(entry)
        if x.get("unsure") and await self._gone(m, gift_id):      # тогда ответ потерялся, но подарок ушёл
            d = Delivery(True)
            await self.alarm(f"noref:{entry}", f"{m.name}: {gift} ушёл человеку {uid}, но номера отправки нет — за ней не слежу", 0)
        else:
            d = await m.deliver(gift_id, uid, self.led.payout_wallet(uid), gift=gift)
        tries = x.get("tries", 0) + 1
        paid = f"⚡ BOT BUY · BOUGHT\n{gift}\n{about}Paid {price / NANO:,.2f} + {fee / NANO:.2f} delivery{left}\n"
        if d.reason in WAITING:
            pause = 0 if d.reason in (NO_WALLET, NOT_HERE) else min(AGAIN_MAX, RESOLVE_EVERY * 2 ** min(tries - 1, 10))
            self.led.mark(entry, "done", waiting=d.reason, tries=tries, unsure=d.unsure or bool(x.get("unsure")),
                          again_at=max(d.again_at, time.time() + pause))      # delivered нет — resolve попробует ещё
            text = d.note or HOLDUPS[d.reason]
            if d.reason == NO_WALLET and self.led.account(uid)["wallet"]:
                text = NEW_WALLET                                # подключён, но на паузе после смены
            if d.reason != waited and text != HOLDUPS.get(waited):
                await self.tell(uid, paid + text)
            if d.ask and (d.reason != TROUBLE or tries >= TROUBLE_TELL):
                await self.alarm(f"wait:{entry}", d.ask, 6 * 3600)
            return
        self.led.mark(entry, "done", delivery=d.ref, hold_until=d.hold_until, delivered=d.ok, delivery_error=d.reason,
                      onchain=d.onchain, waiting="", unsure=False, tries=0, tracking=d.ok and d.track,
                      again_at=max(when(d.hold_until), time.time() + RESOLVE_EVERY))
        if not d.ok:
            await self.alarm(f"deliver:{entry}", f"куплен {gift}, но не доставлен человеку {uid}: {d.reason}", 0)
        where = "wallet" if d.onchain else "Telegram"
        hours = round((when(d.hold_until) - time.time()) / 3600)
        soon = f" in about {hours} h: the market holds the first gift to a new address" if hours > 0 else ""
        await self.tell(uid, paid + ((d.note or f"On its way to your {where}{soon}") if d.ok else "Delivery is being sorted out"))

    async def _gone(self, m: Market, gift_id: str) -> bool:
        try:
            return await m.gone(gift_id)
        except Exception as e:                       # не узнали: повторная отправка того же подарка безвредна — откажут
            log.info("%s: не узнали, ушёл ли: %s", gift_id, type(e).__name__)
            return False

    # ── принятые отправки: дошли ли ──
    async def follow(self) -> None:
        """Площадка приняла подарок к отправке — следим, пока он не дойдёт. Вернула — отправим снова."""
        for e in self.led.on_the_way():
            x, m = e["meta"], self.markets.get(e["meta"]["market"])
            if m is None or time.time() < x.get("again_at", 0):
                continue
            try:
                end = await m.landed(x["delivery"])
            except Exception as err:
                log.info("%s: итог отправки не узнали: %s", x["gift"], type(err).__name__)
                end = ""
            if end == RETURNED:
                await self._returned(e)
            elif end in (ARRIVED, AT_MARKET):
                self.led.mark(e["id"], "done", tracking=False, tries=0)
                where = "in your Telegram" if end == ARRIVED else f"in your {m.name.capitalize()} account, take it from there"
                await self.tell(e["uid"], f"🎁 {x['gift']} is {where}")
            else:
                tries = x.get("tries", 0) + 1
                self.led.mark(e["id"], "done", tries=tries, again_at=time.time() + min(AGAIN_MAX, RESOLVE_EVERY * 2 ** min(tries, 10)))
                if end == STUCK:
                    await self.alarm(f"stuck:{e['id']}", f"{m.name} не смог отправить {x['gift']} человеку {e['uid']} "
                                                         f"(отправка {x['delivery']}). Напиши в их поддержку.", 6 * 3600)

    async def _returned(self, e: dict) -> None:
        x = e["meta"]
        times = x.get("returns", 0) + 1
        self.led.mark(e["id"], "done", delivered=None, tracking=False, waiting="", returns=times, tries=0,
                      again_at=time.time() + min(RETURN_MAX, RETURN_WAIT * 4 ** min(times - 1, 5)))
        log.warning("%s вернулся на кассу (%d раз)", x["gift"], times)
        if times == 1:
            await self.tell(e["uid"], f"🎁 {x['gift']} didn't get through. Check that Telegram lets you receive gifts "
                                      "(Settings → Privacy → Gifts). We'll try again soon.")
        elif times >= TROUBLE_TELL:
            await self.alarm(f"returns:{e['id']}", f"{x['gift']} возвращается от человека {e['uid']} уже {times} раз.", 6 * 3600)

    # ── покупки без итога ──
    async def resolve(self) -> None:
        """Довести до конца покупки, у которых потерялся ответ или кассир перезапустился на середине."""
        for e in self.led.open_buys():
            x = e["meta"]
            lot, m = x["lot"], self.markets.get(x["market"])
            if lot in self._busy or m is None:         # покупка идёт прямо сейчас / площадка отключена
                continue
            if x.get("waiting") == NO_WALLET and not self.led.payout_wallet(e["uid"]):
                continue                               # кошелёк ещё не подключён или на паузе после смены
            if e["status"] == "done" and time.time() < x.get("again_at", 0):
                continue                               # недавно пробовали
            if e["status"] == "pending":
                ok = await m.bought(lot, e["created"])
                if not ok and time.time() - e["created"] < m.give_up:
                    continue                           # ещё может появиться — деньги пока отложены
                self.led.settle_buy(e["id"], ok, gift_id=lot, reason="" if ok else "not bought")
                if ok:
                    self.led.spend_away(m.desk or x["market"], e["uid"], x["price"] + x["fee"])
                shot = self.led.open_shot(x["strike"], lot)
                if shot:
                    self.led.shot_done(shot, "bought" if ok else "error", "" if ok else "no answer")
                self.reload()
                log.warning("strike #%s %s — проверено: %s", x["strike"], x["gift"], "куплен" if ok else "не куплен")
                if not ok:
                    self._open.discard(lot)
                    continue
            await self._deliver(m, e["id"], e["uid"], x.get("gift_id") or lot, gift=x["gift"], price=x["price"], fee=x["fee"],
                                waited=x.get("waiting") or "")
            self._open.discard(lot)
        await self.follow()

    # ── касса площадки ──
    def need(self, market: str) -> int:
        return sum(self.shares(market).values())

    def shares(self, market: str) -> dict[int, int]:
        """Чьих денег сколько должно лежать на кассе площадки под включённые Strike: по каждому человеку —
        сумма (цена+доставка)×сколько осталось купить, но не больше его баланса. Касса на две площадки
        (GetGems и MRKT) считает Strike один раз, даже если в нём выбраны обе.

        Одни и те же деньги на двух кассах лежать не могут: площадки получают их по порядку, и если
        баланса не хватает на все, последним достаётся остаток (24.12.2026)."""
        left = {s.uid: max(0, self.led.balance(s.uid)) for s in self.book.all()}
        desks: dict[str, set[str]] = {}
        for name, m in self.markets.items():
            desks.setdefault(getattr(m, "desk", "") or name, set()).add(name)
        for name, group in desks.items():
            fee = max(self.markets[n].delivery_fee for n in group)
            per_user: dict[int, int] = {}
            for s in self.book.all():
                if group & set(s.markets) and s.left > 0:
                    per_user[s.uid] = per_user.get(s.uid, 0) + (s.max_price + fee) * s.left
            got = {uid: min(v, left[uid]) for uid, v in per_user.items()}
            if name == market:
                return got
            for uid, v in got.items():
                left[uid] -= v
        return {}

    def floor_now(self, col: str) -> int | None:
        """Флор для правила «ниже флора»: меньшее из Redis-флора и самых дешёвых свежих лотов ленты."""
        now = time.time()
        live = [p for t, p in self._live.get(col, ()) if now - t < LIVE_S]
        vals = [v for v in (self.floors.get(col), min(live) if live else None) if v]
        return min(vals) if vals else None

    def _remember(self, col: str, o: Offer) -> None:
        now = time.time()
        xs = [(t, p) for t, p in self._live.get(col, ()) if now - t < LIVE_S]
        xs.append((now, o.price_nano))
        self._live[col] = sorted(xs, key=lambda x: x[1])[:5]     # пяти самых дешёвых хватает

    async def floors_loop(self, redis) -> None:
        """Цены для сравнения из Redis: раз в PRICES_EVERY и сразу, как изменились заявки."""
        while True:
            self._changed.clear()
            try:
                await self.load_prices(redis)
            except Exception as e:
                log.info("floors: %s", e)
            with suppress(TimeoutError):
                await asyncio.wait_for(self._changed.wait(), PRICES_EVERY)

    async def load_prices(self, redis) -> None:
        """Флоры коллекций (nft:floor — их же показывает Search) и самые дешёвые лоты моделей и фонов."""
        raw = await redis.hgetall("nft:floor") or {}
        self.floors = {norm(k): int(Decimal(v) * NANO) for k, v in raw.items() if v}
        await self.shelf.load(redis, self.book.all(), self.markets)
        cols = sorted({s.collection for s in self.book.all()})
        await redis.set(WANTED_KEY, json.dumps(cols), ex=PRICES_EVERY * 4)       # warm.py держит их свежими
        for col in cols:
            raw = await redis.get(FAIR_KEY.format(col))
            if raw:
                try:
                    self.fair.put(unseal(raw))
                except ValueError as e:                  # подменили в Redis — остаёмся с прежними, пока не устареют
                    log.warning("цены %s: %s", col, e)

    async def keepwarm_loop(self) -> None:
        while True:
            for m in self.markets.values():
                warm = getattr(m, "keepwarm", None)
                if warm:
                    await warm()
            await asyncio.sleep(25)
