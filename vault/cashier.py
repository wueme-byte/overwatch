"""Кассир Overwatch (20.12.2026) — отдельный процесс/контейнер, единственный, кто трогает деньги.

  * следит за входящими переводами казны и зачисляет их по коду в комментарии;
  * по одному отправляет выводы (подпись — здесь, секретная фраза — только здесь);
  * раз в 10 минут сверяет: в казне не меньше, чем мы должны людям; нет — стоп и сообщение владельцу.

Наружу не смотрит: внутренний HTTP только для контейнера api (vault/http.py); кто человек —
кассир проверяет сам, по подписи Telegram. Запуск: python -m vault.cashier
"""
import asyncio
import json
import logging
import os
import secrets
import time

import aiohttp
from aiohttp import web

from vault.chain import Chain, comment_payload, friendly, same_address, VALID_FOR
from vault.http import build_app
from models.money import NANO
from vault.ledger import Ledger
from config.settings import settings
from strike import courier
from strike.markets.base import Refused
from strike.offer import CHANNEL, Offer
from strike.prices import unseal
from logsetup import rarely

log = logging.getLogger("vault.cashier")

PORT = 8010
WITHDRAW_FEE = NANO // 100              # 0.01 GRAM: сеть берёт ~0.003, остаток — запас казне
MIN_WITHDRAW = NANO // 10               # 0.1 GRAM
MAX_WITHDRAW = int(float(os.getenv("VAULT_MAX_WITHDRAW", "50")) * NANO)   # за раз; поднимем после проверки
# Сколько казна оставляет себе на сетевую комиссию самого вывода (сеть берёт ~0.003–0.005).
# Было 0.05 — и вывод «всего баланса» не проходил (21.12: казна 1.0089, вывод 0.99 ждал).
# Комиссию 0.01 платит сам человек, она уже в казне — так что хватает и малого запаса.
RESERVE = NANO * 15 // 1000             # 0.015 GRAM
SCAN_EVERY, PAY_EVERY, CHECK_EVERY, CONFIG_EVERY = 10, 5, 600, 3600
FUND_MIN = NANO // 2                    # довоз на кассу площадки — от 0.5 GRAM (мелочь не гоняем)
FUND_PAD = NANO                         # +1 GRAM сверху: следующий выстрел не ждёт довоза
FAILS_ALARM = 3                         # сбоев подряд, после которых пишем владельцу
WALLET_HOLD = int(float(os.getenv("VAULT_WALLET_HOLD_H", "24")) * 3600)   # пауза вывода после смены кошелька
DAY_LIMIT = int(float(os.getenv("VAULT_DAY_LIMIT", "100")) * NANO)          # столько за сутки может вывести один человек…
HOUSE_DAY_LIMIT = int(float(os.getenv("VAULT_HOUSE_DAY_LIMIT", "300")) * NANO)   # …и все вместе; больше — «да» владельца
CONFIRM_FROM = int(float(os.getenv("VAULT_CONFIRM_FROM", "25")) * NANO)     # вывод и заявка от этой суммы ждут кнопку в чате с ботом
HOT_MAX = int(float(os.getenv("VAULT_HOT_MAX", "200")) * NANO)              # больше держать на сервере незачем — напомним владельцу
SLACK = NANO // 2                       # комиссии сети: на столько казна может отстать от долга людям
OFFER_MAX_AGE = 60                      # с — предложение из ленты старше не берём (повтор старого сообщения)
DUST = NANO // 20                       # 0.05 GRAM: мельче и без кода — пыль
BACK_MIN = NANO // 2                    # меньше 0.5 GRAM с кассы под заявку не возвращаем (под вывод — от 0.2: мельче не отличить от чужой пыли)
BACK_FEE = NANO // 10                   # столько площадка и сеть могут удержать с возврата в казну
BACK_LOST = 2 * 86400
BACK_LATE = 1800                        # с — возврат не пришёл: говорим владельцу
BACK_AGAIN = 600                        # с — площадка отказала: раньше не просим
TRANSIT_S = 600                         # с — довоз «в пути», пока площадка не зачислит (для сверки)


class Cashier:
    withdraw_fee, min_withdraw, max_withdraw = WITHDRAW_FEE, MIN_WITHDRAW, MAX_WITHDRAW
    day_limit, confirm_from = DAY_LIMIT, CONFIRM_FROM

    def __init__(self, ledger: Ledger, chain: Chain, *, bot_token: str = "", owner: int = 0, secret: str = "",
                 markets: dict | None = None, users: frozenset | None = frozenset(), dev_user: int = 0, bot_secret: str = ""):
        self.led, self.chain = ledger, chain
        self.bot_token, self.owner, self.secret = bot_token, owner, secret
        self.bot_secret = bot_secret              # им представляется бот, передавая нажатие кнопки (vault/http.py)
        self.used_proofs: dict[str, float] = {}   # подписи кошельков, которые уже пригодились
        self.users, self.dev_user = users, dev_user        # кому открыт Vault (None — всем); dev_user — локально без Telegram
        self.proof_key = secrets.token_bytes(32)  # отметка на подтверждениях кошелька (walletproof)
        self._said: dict[str, float] = {}         # о чём уже писали владельцу (не спамить)
        self.markets = markets or {}              # Strike: площадки с ключом кассы (strike/markets)
        self.engine = None
        self._tasks: set = set()                  # выстрелы в работе (ссылки держим, чтобы их не собрал GC)
        if self.markets:
            from strike.engine import Engine
            self.engine = Engine(ledger, self.markets, self.tell, self.alarm, self.halted)

    # ── сообщения ──
    async def tell(self, chat: int, text: str, **extra) -> bool:
        return bool(chat) and await self._bot("sendMessage", chat_id=chat, text=text, **extra) is not None

    async def _bot(self, method: str, **params) -> dict | None:
        """Вызов Bot API; None — не вышло."""
        if not self.bot_token:
            return None
        try:
            async with aiohttp.ClientSession() as s, s.post(
                    f"https://api.telegram.org/bot{self.bot_token}/{method}",
                    json=params, timeout=aiohttp.ClientTimeout(total=15)) as r:
                return (await r.json())["result"] if r.status == 200 else None
        except Exception as e:
            log.warning("%s: %s", method, type(e).__name__)         # в тексте ошибки может быть адрес с токеном
            return None

    # ── для курьера (strike/courier.py): познакомить его с человеком ──
    async def username(self, uid: int) -> str:
        """Имя пользователя человека; 0 — самого бота. Нет имени — ""."""
        d = await self._bot("getChat", chat_id=uid) if uid else await self._bot("getMe")
        return (d or {}).get("username") or ""

    async def mention(self, chat: int, uid: int) -> bool:
        """Написать в chat упоминание человека. Он сам об этом не узнаёт."""
        return await self.tell(chat, "🎁", disable_notification=True, entities=[
            {"type": "text_mention", "offset": 0, "length": 2, "user": {"id": uid, "is_bot": False, "first_name": "-"}}])

    async def ask(self, chat: int, text: str, what: str, number: int) -> bool:
        """Вопрос с кнопками «да / нет»: what — w вывод, s заявка, a разрешение владельца. Ответ приносит бот (/confirm)."""
        row = [{"text": "✅ Yes", "callback_data": f"v:{what}:1:{number}", "style": "success"},
               {"text": "✖ Cancel", "callback_data": f"v:{what}:0:{number}", "style": "danger"}]
        return await self.tell(chat, text, reply_markup={"inline_keyboard": [row]})

    async def alarm(self, key: str, text: str, every: int = 3600) -> None:
        if time.time() - self._said.get(key, 0) > every:
            self._said[key] = time.time()
            await self.tell(self.owner, f"🏦 Vault: {text}")

    def halted(self) -> bool:
        return self.led.get_state("halt") == "1"

    # ── пополнения ──
    async def scan(self) -> None:
        last = self.led.get_state("lt")
        if last is None:
            # первый запуск: всё, что было до него, не наше — начинаем с текущего места
            self.led.set_state("lt", str(await self.chain.latest_lt()))
            return
        while True:                     # страницами, от старых к новым: место двигаем, только когда страница зачислена
            page, reached = await self.chain.incoming(int(last))
            await self._credit(page)
            if reached is None:
                return
            last = str(reached)
            self.led.set_state("lt", last)

    async def _credit(self, transfers: list[dict]) -> None:
        for p in transfers:
            if not self.led.seen_deposit(p["hash"]):
                uid = self.led.credit_deposit(p["hash"], p["comment"], p["amount"], friendly(p["sender"]))
                g = p["amount"] / NANO
                if uid:
                    log.info("deposit uid=%s %.4f", uid, g)
                    await self.tell(uid, f"Vault +{g:,.2f} GRAM ✓")
                elif self._came_back(p):
                    continue
                elif p["amount"] < DUST:                  # спам копейками — одно сообщение в час, а не тысячи
                    await self.alarm("dust", "в казну сыплются мелкие переводы без кода (спам) — на балансы не влияет")
                elif p["comment"].upper() != "RESERVE":   # RESERVE — владелец пополняет запас казны сам
                    await self.alarm(f"orphan:{p['hash']}", f"перевод {g:,.2f} GRAM без кода (комментарий «{p['comment'][:40]}»)", 0)

    # ── выводы ──
    async def pay(self) -> None:
        """Всё, что уходит из казны, — строго по одному (один seqno): выводы людям, потом довоз
        на кассы площадок (Strike)."""
        w = self.led.in_flight()
        if w:
            await self._confirm(w)
            return
        f = self._fund_state()
        if f and f.get("status") == "sent":
            await self._confirm_fund(f)
            return
        self.led.drop_unconfirmed()
        if self.halted():
            return
        w = await self._payable()
        if not w:
            await self.fund()
            await self.recall()
            return
        await self.check()                       # сошлось ли всё — перед КАЖДОЙ выплатой (26.12); не узнали — не платим
        if self.halted():
            return
        payout, to = w["meta"]["payout"], w["meta"]["to"]
        seqno = await self.chain.seqno()
        valid_until = int(time.time()) + VALID_FOR
        # сначала запись «отправлен» (с seqno и сроком), потом отправка: если процесс упадёт
        # между ними, после перезапуска _confirm сам разберётся по seqno и сроку
        self.led.mark(w["id"], "sent", seqno=seqno, valid_until=valid_until, at=time.time())
        try:
            await self.chain.send(to, payout, "Overwatch Vault", seqno=seqno, valid_until=valid_until)
        except Exception as e:
            log.warning("send #%s: %s", w["id"], e)     # не дошло до сети — истечёт и вернётся само

    async def _payable(self) -> dict | None:
        """Первый вывод, который можно отправить, не залезая в чужие деньги. Чьи деньги сейчас на кассе площадки,
        тот ждёт их возвращения, а остальные проходят вперёд (26.12: один человек мог остановить всех)."""
        queue = self.led.waiting_withdraws()
        if not queue:
            return None
        bal, home, day = await self.chain.balance(), self.led.at_home(), self.led.withdrawn(time.time() - 86400)
        for w in queue:
            payout, own = w["meta"]["payout"], home.get(w["uid"], 0)
            others = sum(home.values()) - own
            if day + payout > HOUSE_DAY_LIMIT and not w["meta"].get("approved"):
                if not w["meta"].get("asked"):
                    self.led.mark(w["id"], "pending", asked=True)
                    await self.ask(self.owner, f"🏦 Vault: за сутки уже выведено {day / NANO:,.2f} GRAM. Отправить вывод "
                                               f"#{w['id']} на {payout / NANO:,.2f}?", "a", w["id"])
                continue
            if bal >= payout + RESERVE and bal - payout + SLACK >= others + max(0, own - payout):
                return w
            if not w["meta"].get("late"):
                self.led.mark(w["id"], "pending", late=True)
                await self.tell(w["uid"], "Vault: your GRAM is on its way back from the market. We'll send it as soon as it's here.")
            await self.alarm("low", f"вывод {payout / NANO:,.2f} GRAM ждёт: деньги на кассе площадки. Верни их в казну {self.chain.address}")
        return None

    async def answer(self, what: str, number: int, uid: int, ok: bool) -> bool:
        """Нажали кнопку под вопросом (ask). False — не твоё, уже решено или поздно."""
        if what == "w":
            return self.led.confirm_withdraw(uid, number, ok)
        if what == "s":
            done = self.led.confirm_strike(uid, number, ok)
            if done and self.engine:
                self.engine.reload()
            return done
        w = next((w for w in self.led.waiting_withdraws() if w["id"] == number), None)
        if what != "a" or uid != self.owner or not w:
            return False
        self.led.mark(number, "pending" if ok else "failed", approved=ok, reason="" if ok else "declined")
        return True

    async def _confirm(self, w: dict) -> None:
        m = w["meta"]
        if await self.chain.seqno() > m["seqno"]:
            # seqno сдвигает ЛЮБОЙ перевод казны (владелец отправил из Tonkeeper) — «выполнен» только
            # когда перевод виден в сети. Не виден — сами ничего не возвращаем (вдруг индексатор
            # отстал и человек получил бы дважды): выводы ждут, владельцу — сообщение
            tx = await self.chain.find_outgoing(m["to"], m["payout"], m["at"])
            if not tx:
                if time.time() > m["valid_until"] + 30:
                    await self.alarm(f"lost:{w['id']}", f"вывод #{w['id']} на {m['payout'] / NANO:,.2f} GRAM не виден в сети, "
                                                        f"хотя казна что-то отправила. Выводы ждут — нужно проверить руками.")
                return
            self.led.mark(w["id"], "done", tx=tx)
            log.info("withdraw #%s done %s", w["id"], tx)
            await self.tell(w["uid"], f"Vault −{(m['payout']) / NANO:,.2f} GRAM → your wallet ✓")
        elif time.time() > m["valid_until"] + 30:
            # seqno не сдвинулся, а срок вышел — перевод уже не пройдёт никогда: деньги возвращаются
            self.led.mark(w["id"], "failed", reason="expired")
            log.warning("withdraw #%s expired — refunded", w["id"])
            await self.alarm(f"exp:{w['id']}", f"вывод #{w['id']} не прошёл, деньги вернулись человеку", 0)

    # ── довоз на кассы площадок (Strike) ──
    def _fund_state(self) -> dict | None:
        raw = self.led.get_state("fund")
        return json.loads(raw) if raw else None

    def desks(self) -> dict:
        """Кассы площадок, каждая один раз: MRKT покупает с кассы GetGems, её деньги дважды не считаем."""
        return {n: m for n, m in self.markets.items() if not getattr(m, "desk", "")}

    def transit(self) -> int:
        """Довоз, отправленный из казны, который площадка, возможно, ещё не зачислила."""
        f = self._fund_state()
        if not f or f.get("status") in ("failed", "arrived"):
            return 0
        if f.get("status") == "sent" or time.time() - f.get("done_at", 0) < TRANSIT_S:
            return int(f["amount"])
        return 0

    async def fund(self) -> None:
        if not self.engine:
            return
        for name, m in self.desks().items():
            shares, have = self.engine.shares(name), await m.balance() + self.transit()
            away, missing = self._share_out(name, shares, have - m.keep + self.coming(name))
            home, queued = self.led.at_home(), self._queued()
            missing = {u: min(v, max(0, home.get(u, 0) - queued.get(u, 0))) for u, v in missing.items()}      # остальное ещё на другой кассе — см. recall
            short = sum(shares.values()) + m.keep - have - sum(self._elsewhere(name, shares, away).values())
            if short < FUND_MIN:
                continue
            bal, own = await self.chain.balance() - RESERVE, sum(missing.values())
            # из казны увозим деньги тех, чьи заявки включены, и запас самого Overwatch; чужие остаются для вывода
            spare = max(0, bal - sum(self.led.at_home().values()))
            left = max(0, bal)
            for u, v in missing.items():                          # записываем за людьми ровно то, что уедет
                missing[u] = min(v, left)
                left -= missing[u]
            amount = sum(missing.values()) + min(max(0, short - own) + (FUND_PAD if shares else 0), spare)
            if amount < FUND_MIN:
                await self.alarm(f"fundlow:{name}", f"в казне нет денег довезти на кассу {name} ({short / NANO:,.2f} GRAM)", 6 * 3600)
                continue
            await self.check()
            if self.halted():
                return
            to, memo = await m.deposit_target()
            known = self.led.get_state(f"pin:{name}")      # меняет только владелец: vault/admin.py
            if not known:                           # первый довоз: запоминаем адрес, дальше — только он
                self.led.set_state(f"pin:{name}", to)
            elif not same_address(known, to) and known != to:
                await self.alarm(f"pin:{name}", f"СТОП довоз: {name} прислал ДРУГОЙ адрес пополнения {to}. Был {known}. "
                                                f"Проверь на площадке; верно — python -m vault.admin pin {name} {to}", 6 * 3600)
                continue
            seqno = await self.chain.seqno()
            valid_until = int(time.time()) + VALID_FOR
            self.led.set_state("fund", json.dumps({"market": name, "to": to, "memo": memo, "amount": amount,
                                                   "seqno": seqno, "valid_until": valid_until, "at": time.time(),
                                                   "status": "sent", "before": await m.funds(), "people": missing}))
            self.led.set_away(name, {u: away.get(u, 0) + missing.get(u, 0) for u in {*away, *missing}})
            log.info("fund %s +%.2f GRAM (need %.2f, have %.2f)", name, amount / NANO, sum(shares.values()) / NANO, have / NANO)
            try:
                await self.chain.send(to, amount, memo, seqno=seqno, valid_until=valid_until)
            except Exception as e:
                log.warning("fund send: %s", e)
            return                                  # один перевод за раз

    # ── деньги с кассы обратно в казну (26.12.2026): под вывод или на другую кассу, где дешевле ──
    def _back(self) -> dict | None:
        b = json.loads(self.led.get_state("back") or "null")
        return b if b and b["status"] == "sent" else None

    def coming(self, desk: str = "") -> int:
        """Сколько едет в казну с этой кассы (или со всех)."""
        b = self._back()
        return b["amount"] if b and desk in ("", b["market"]) else 0

    def _elsewhere(self, desk: str, shares: dict[int, int], away: dict[int, int]) -> dict[int, int]:
        """Чьих денег сколько не хватает на кассе, потому что они на другой: их привезёт recall, а не запас Overwatch."""
        out = {}
        for u, v in shares.items():
            other = sum(max(0, self.led.away(n).get(u, 0) - self.engine.shares(n).get(u, 0)) for n in self.desks() if n != desk)
            if lack := min(other, max(0, v - away.get(u, 0))):
                out[u] = lack
        return out

    def _queued(self) -> dict[int, int]:
        """Кто сколько ждёт в очереди на вывод: эти деньги на кассы не везём."""
        out: dict[int, int] = {}
        for w in self.led.waiting_withdraws():
            out[w["uid"]] = out.get(w["uid"], 0) + w["meta"]["payout"]
        return out

    async def recall(self) -> None:
        b = self._back()
        if b and time.time() - b["at"] > BACK_LOST:      # двое суток нет — больше на них не рассчитываем (сверка)
            self.led.set_state("back", json.dumps({**b, "status": "lost"}))
            return
        if b:
            if time.time() - b["at"] > BACK_LATE:
                await self.alarm("back", f"{b['amount'] / NANO:,.2f} GRAM вышли с кассы {b['market']}, но в казну не пришли. "
                                         "Проверь на площадке.", 6 * 3600)
            return
        if not self.engine or self.halted():
            return
        urgent, lack = self._queued(), {}
        home, shares = self.led.at_home(), {n: self.engine.shares(n) for n in self.desks()}
        for u in {*urgent, *(u for s in shares.values() for u in s)}:
            want = urgent.get(u, 0) + sum(max(0, s.get(u, 0) - self.led.away(n).get(u, 0)) for n, s in shares.items())
            if want > home.get(u, 0):
                lack[u] = want - home.get(u, 0)
        for name, m in self.desks().items():
            if time.time() - float(self.led.get_state(f"back:{name}") or 0) < BACK_AGAIN:
                continue
            people = {u: x for u, a in self.led.away(name).items() if (x := min(lack.get(u, 0), a - shares[name].get(u, 0))) > 0}
            left = max(0, await m.balance() - m.keep) if people else 0
            for u in people:
                people[u] = min(people[u], left)
                left -= people[u]
            amount = sum(people.values())
            if amount >= (2 * BACK_FEE if urgent.keys() & people.keys() else BACK_MIN):
                await self.check()
                if self.halted():
                    return
                await self.send_back(name, amount, {u: a for u, a in people.items() if a})
                return

    async def send_back(self, name: str, amount: int, people: dict[int, int]) -> bool:
        """Вернуть деньги с кассы в казну. Записываем до отправки: ответ может потеряться, а деньги — уйти."""
        b = {"market": name, "amount": amount, "people": people, "at": time.time(), "status": "sent"}
        self.led.set_state("back", json.dumps(b))
        log.info("back %s %.2f GRAM", name, amount / NANO)
        try:
            await self.markets[name].send_back(amount, self.chain.address)
        except Refused as e:
            self.led.set_state("back", json.dumps({**b, "status": "failed"}))
            self.led.set_state(f"back:{name}", str(time.time()))
            await self.alarm(f"back:{name}", f"{name} не отдаёт {amount / NANO:,.2f} GRAM в казну: {e}", 6 * 3600)
            return False
        except Exception as e:
            log.warning("back %s: %s: %s", name, type(e).__name__, e)      # могли и уйти — увидим по казне
        return True

    def _came_back(self, p: dict) -> bool:
        """Перевод без кода — это наш возврат с кассы?"""
        b = self._back()
        if not b or p["comment"].upper().startswith(("OW-", "RESERVE")) or not b["amount"] - BACK_FEE <= p["amount"] <= b["amount"]:
            return False
        self.led.set_state("back", json.dumps({**b, "status": "done"}))
        away = self.led.away(b["market"])
        self.led.set_away(b["market"], {u: a - b["people"].get(str(u), 0) for u, a in away.items()})
        log.info("back %s arrived", b["market"])
        return True

    def _share_out(self, desk: str, shares: dict[int, int], cash: int) -> tuple[dict[int, int], dict[int, int]]:
        """Кому сейчас принадлежат деньги на кассе: сначала включённым заявкам, что осталось — тем, чьё там лежало.
        → (записано за людьми, кому сколько ещё довезти)."""
        away = self.led.away(desk)
        gone = max(0, sum(away.values()) - max(0, cash))                # владелец вернул деньги в казну — они снова дома
        for u in sorted(away, key=lambda u: u in shares):
            back = min(gone, away[u])
            away[u] -= back
            gone -= back
        free = max(0, cash - sum(away.values()))                       # ничьё: запас Overwatch
        missing = {u: v - away.get(u, 0) for u, v in shares.items() if v > away.get(u, 0)}
        for u in list(missing):
            take = min(free, missing[u])
            free, got = free - take, take
            for v in away:                                             # заявку выключили — деньги пригодятся другому
                extra = min(max(0, away[v] - shares.get(v, 0)), missing[u] - got)
                away[v] -= extra
                got += extra
            if got:
                away[u] = away.get(u, 0) + got
                missing[u] -= got
        self.led.set_away(desk, away)
        return away, {u: v for u, v in missing.items() if v > 0}

    async def _confirm_fund(self, f: dict) -> None:
        if await self.chain.seqno() > f["seqno"]:
            f.update(status="done", done_at=time.time())
            log.info("fund %s done", f["market"])
        elif time.time() > f["valid_until"] + 30:
            f.update(status="failed")
            away = self.led.away(f["market"])                          # не уехали — снова дома
            self.led.set_away(f["market"], {u: a - (f.get("people") or {}).get(str(u), 0) for u, a in away.items()})
            log.warning("fund %s expired", f["market"])
        else:
            return
        self.led.set_state("fund", json.dumps(f))

    async def configs(self) -> None:
        """Комиссии площадок: доставка на Portals подорожала 0.35 → 0.6, а мы брали бы по-старому."""
        for m in self.markets.values():
            await m.refresh_config()

    # ── сверка ──
    async def check(self) -> None:
        """Казна + кассы площадок + довоз в пути ≥ сколько должны людям. Нет — стоп всего."""
        treasury = await self.chain.balance()
        if treasury > HOT_MAX:
            await self.alarm("hot", f"в казне на сервере {treasury / NANO:,.2f} GRAM. Перенеси лишнее на холодный кошелёк.", 86400)
        have, f = treasury, self._fund_state()
        for name, m in self.desks().items():
            cash = await m.funds()
            have += cash
            if f and f.get("status") == "done" and f["market"] == name and "before" in f and cash >= f["before"] + f["amount"] - DUST:
                self.led.set_state("fund", json.dumps({**f, "status": "arrived"}))      # дошёл — второй раз не считаем
        have += self.transit() + self.coming()
        owe = self.led.total() + self.led.unpaid()
        if have + NANO // 100 < owe:
            self.led.set_state("halt", "1")
            await self.alarm("short", f"СТОП: в казне и на кассах {have / NANO:,.2f}, должны людям {owe / NANO:,.2f} GRAM. Выводы и Autobuy остановлены.", 0)

    # ── Strike: предложения из лент площадок (Redis-канал) ──
    async def listen(self, redis) -> None:
        while True:
            try:
                ps = redis.pubsub()
                await ps.subscribe(CHANNEL)
                async for msg in ps.listen():
                    if msg.get("type") != "message":
                        continue
                    try:
                        o = Offer.loads(unseal(msg["data"]))       # подпись api: чужой лот в Redis не подсунуть
                        if o.market == "getgems" or time.time() - o.seen_at > OFFER_MAX_AGE:
                            raise ValueError("не из этой ленты или старое")
                    except Exception as e:
                        rarely(log, "лот из ленты не прочитался", e)
                        continue
                    if self.engine:
                        t = asyncio.create_task(self.engine.on_offer(o))   # не ждём покупку — следующий лот сразу
                        self._tasks.add(t)
                        t.add_done_callback(self._tasks.discard)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("listen: %s", e)
                await asyncio.sleep(2)

    # ── внутренний HTTP для api ──
    def view(self, uid: int) -> dict:
        a = self.led.account(uid)
        return {"code": a["code"], "wallet": a["wallet"], "balance": self.led.balance(uid),
                "history": self.led.history(uid), "totals": self.led.totals(uid), "treasury": self.chain.address,
                "payload": comment_payload(a["code"]), "fee": WITHDRAW_FEE,
                "min": MIN_WITHDRAW, "max": MAX_WITHDRAW, "confirm_from": CONFIRM_FROM, "paused": self.halted(),
                "hold_until": None if self.led.payout_wallet(uid) or not self.led.balance(uid) else a["hold_until"]}

    async def before_first_gift(self, uid: int, markets: list[str]) -> str:
        """Чего не хватает, чтобы купленное дошло, — говорим, когда заявку включают, а не после покупки."""
        todo = []
        for n in markets:
            try:
                todo.append(await asyncio.wait_for(self.markets[n].first(uid), 5))
            except Exception as e:                    # не узнали — скажем при доставке
                log.info("%s: знаком ли человек, не узнали: %s", n, type(e).__name__)
        return "".join(f"\n\n❗ So gifts can reach you, {t}. Once is enough." for t in todo if t)

    def strike_view(self, uid: int) -> dict:
        return {"strikes": self.led.strikes(uid), "shots": self.led.last_shots(uid), "balance": self.led.balance(uid),
                "delivery_fee": max((m.delivery_fee for m in self.markets.values()), default=0),
                "fees": {n: m.delivery_fee for n, m in self.markets.items()},
                "markets": list(self.markets), "paused": self.halted(), "wallet": bool(self.led.account(uid)["wallet"])}

    async def change_wallet(self, uid: int, wallet: str) -> None:
        """Новый подтверждённый кошелёк — человек об этом узнаёт. Вывод на паузе, если деньги пришли не с него."""
        first = not self.led.account(uid)["wallet"] and not self.led.account(uid)["safe_wallet"]
        until = self.led.set_wallet(uid, wallet, WALLET_HOLD)
        log.info("wallet uid=%s changed, hold=%s", uid, bool(until))
        if until and first:
            await self.tell(uid, f"🔐 Vault: wallet {wallet[:4]}…{wallet[-4:]} is connected.\n"
                                 "Wasn't you? Connect your own wallet in Overwatch before you top up.")
        elif until:
            wait = "" if self.led.payout_wallet(uid) else f"Withdrawals to it open in {WALLET_HOLD // 3600} h.\n"
            await self.tell(uid, f"🔐 Vault: your withdrawal wallet was changed to {wallet[:4]}…{wallet[-4:]}\n{wait}"
                                 "Wasn't you? Reconnect your old wallet in Overwatch — this cancels the change.")

    async def loop(self, fn, every: int) -> None:
        """21.12: разовый сетевой сбой (toncenter закрыл соединение — «Cannot write to closing
        transport») следующий проход сам исправляет — владельцу пишем, только если не прошло
        FAILS_ALARM раз подряд."""
        fails = 0
        while True:
            try:
                await fn()
                fails = 0
            except Exception as e:
                fails += 1
                log.warning("%s: %s (подряд %d)", fn.__name__, e, fails)
                if fails >= FAILS_ALARM:
                    await self.alarm(f"err:{fn.__name__}", f"ошибка {fn.__name__} {fails} раз подряд: {str(e)[:200]}")
            await asyncio.sleep(every)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    key_file = os.getenv("VAULT_KEY_FILE", "/vault/treasury.key")
    with open(key_file) as f:
        mnemonic = f.read().strip()
    chain = Chain(mnemonic, os.getenv("TONCENTER_KEY"))
    del mnemonic
    await chain.start()
    led = Ledger(os.getenv("VAULT_DB", "/vault/vault.db"))
    # Strike: площадка подключается, если в папке кассира лежит ключ её кассы
    markets = {}
    hand, broken = None, ""
    if courier.ready():
        hand = courier.Courier()
        try:
            await hand.start()
        except Exception as e:                       # вышли из аккаунта, сеть — касса работает и без курьера
            hand, broken = None, f"курьер не запустился: {type(e).__name__}. Подарки пойдут людям напрямую."
            log.warning(broken)
    pt_key = os.getenv("PORTALS_KEY_FILE", "/vault/portals.key")
    if os.path.exists(pt_key):
        from strike.markets.portals import Portals
        with open(pt_key) as f:
            markets["portals"] = Portals(f.read().strip(), hand)
    gg_key = os.getenv("GETGEMS_KEY_FILE", "/vault/getgems.key")
    if os.path.exists(gg_key):
        import net
        from strike.markets.getgems import GetGems
        from strike.markets.mrkt import Mrkt
        # все запросы кассира к GetGems — покупки Autobuy: выше фона и слежки, место в лимите долго не ждём
        net.gg_strike.set(True)
        net.gg_patience.set(5)
        with open(gg_key) as f:
            desk = Chain(f.read().strip(), os.getenv("TONCENTER_KEY"))
        await desk.start()
        markets["getgems"] = GetGems(desk)
        # без курьера отдать подарок с MRKT некому; кошелёк кассы должен быть привязан к его аккаунту на GetGems (admin mrkt)
        if hand and led.get_state("mrkt") == "1":
            markets["mrkt"] = Mrkt(markets["getgems"], hand)
        log.info("getgems desk %s", desk.address)
    c = Cashier(led, chain, bot_token=os.getenv("BOT_TOKEN", ""), owner=int(os.getenv("ADMIN_CHAT_ID") or 0),
                secret=os.getenv("VAULT_SECRET", ""), markets=markets, users=None if settings.VAULT_OPEN else settings.VAULT_USERS, dev_user=settings.HQ_DEV_USER,
                bot_secret=os.getenv("VAULT_BOT_SECRET", ""))
    if hand:
        hand.bot = c
    if broken:
        await c.alarm("courier", broken, 0)
    log.info("treasury %s · strike markets: %s", chain.address, ", ".join(markets) or "none")
    runner = web.AppRunner(build_app(c))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    jobs = [c.loop(c.scan, SCAN_EVERY), c.loop(c.pay, PAY_EVERY), c.loop(c.check, CHECK_EVERY)]
    if c.engine:
        import redis.asyncio as aioredis
        from strike.engine import RESOLVE_EVERY
        r = aioredis.from_url(os.getenv("REDIS_URL", "redis://redis:6379"), decode_responses=True)
        jobs += [c.loop(c.configs, CONFIG_EVERY), c.loop(c.engine.resolve, RESOLVE_EVERY), c.listen(r),
                 c.engine.floors_loop(r), c.engine.sweep_loop(), c.engine.shelf_loop(r), c.engine.keepwarm_loop()]
        if "getgems" in markets:
            from strike.getgems_feed import Feed
            net.use_shared(r)                      # лимит GetGems общий с api и watcher
            jobs.append(Feed(c.engine, markets["getgems"], r).loop())
    await asyncio.gather(*jobs)


if __name__ == "__main__":
    asyncio.run(main())
