"""Кассир Overwatch (20.12.2026) — отдельный процесс/контейнер, единственный, кто трогает деньги.

  * следит за входящими переводами казны и зачисляет их по коду в комментарии;
  * по одному отправляет выводы (подпись — здесь, секретная фраза — только здесь);
  * раз в 10 минут сверяет: в казне не меньше, чем мы должны людям; нет — стоп и сообщение владельцу.

Наружу не смотрит: внутренний HTTP только для контейнера api (сеть docker), каждый запрос —
с общим секретом VAULT_SECRET. Запуск: python -m vault.cashier
"""
import asyncio
import hmac
import json
import logging
import os
import time

import aiohttp
from aiohttp import web

from vault.chain import Chain, comment_payload, friendly, same_address, VALID_FOR
from vault.ledger import Ledger, NotEnough, NANO
from strike.offer import CHANNEL, Offer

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
TRANSIT_S = 600                         # с — довоз «в пути», пока площадка не зачислит (для сверки)


class Cashier:
    def __init__(self, ledger: Ledger, chain: Chain, bot_token: str = "", owner: int = 0, secret: str = "",
                 markets: dict | None = None):
        self.led, self.chain = ledger, chain
        self.bot_token, self.owner, self.secret = bot_token, owner, secret
        self._said: dict[str, float] = {}         # о чём уже писали владельцу (не спамить)
        self.markets = markets or {}              # Strike: площадки с ключом кассы (strike/markets)
        self.engine = None
        self._tasks: set = set()                  # выстрелы в работе (ссылки держим, чтобы их не собрал GC)
        if self.markets:
            from strike.engine import Engine
            self.engine = Engine(ledger, self.markets, self.tell, self.alarm, self.halted)

    # ── сообщения ──
    async def tell(self, chat: int, text: str) -> None:
        if not (self.bot_token and chat):
            return
        try:
            async with aiohttp.ClientSession() as s:
                await s.post(f"https://api.telegram.org/bot{self.bot_token}/sendMessage",
                             json={"chat_id": chat, "text": text}, timeout=aiohttp.ClientTimeout(total=15))
        except Exception as e:
            log.warning("tell %s: %s", chat, e)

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
        for p in await self.chain.incoming(int(last)):
            if not self.led.seen_deposit(p["hash"]):
                uid = self.led.credit_deposit(p["hash"], p["comment"], p["amount"], friendly(p["sender"]))
                g = p["amount"] / NANO
                if uid:
                    log.info("deposit uid=%s %.4f", uid, g)
                    await self.tell(uid, f"Vault +{g:,.2f} GRAM ✓")
                elif p["comment"].upper() != "RESERVE":   # RESERVE — владелец пополняет запас казны сам
                    await self.alarm(f"orphan:{p['hash']}", f"перевод {g:,.2f} GRAM без кода (комментарий «{p['comment'][:40]}»)", 0)
            self.led.set_state("lt", str(p["lt"]))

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
        if self.halted():
            return
        w = self.led.next_withdraw()
        if not w:
            await self.fund()
            return
        payout, to = w["meta"]["payout"], w["meta"]["to"]
        if await self.chain.balance() < payout + RESERVE:
            await self.alarm("low", f"в казне не хватает на вывод {payout / NANO:,.2f} GRAM — пополни казну {self.chain.address}")
            return
        seqno = await self.chain.seqno()
        valid_until = int(time.time()) + VALID_FOR
        # сначала запись «отправлен» (с seqno и сроком), потом отправка: если процесс упадёт
        # между ними, после перезапуска _confirm сам разберётся по seqno и сроку
        self.led.mark(w["id"], "sent", seqno=seqno, valid_until=valid_until, at=time.time())
        try:
            await self.chain.send(to, payout, "Overwatch Vault", seqno, valid_until)
        except Exception as e:
            log.warning("send #%s: %s", w["id"], e)     # не дошло до сети — истечёт и вернётся само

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
        if not f or f.get("status") == "failed":
            return 0
        if f.get("status") == "sent" or time.time() - f.get("done_at", 0) < TRANSIT_S:
            return int(f["amount"])
        return 0

    async def fund(self) -> None:
        if not self.engine:
            return
        for name, m in self.desks().items():
            need = self.engine.need(name)
            have = await m.balance() + self.transit()
            short = need + m.keep - have
            if short < FUND_MIN:
                continue
            amount = short + (FUND_PAD if need else 0)
            free = await self.chain.balance() - RESERVE
            if not need:
                # включённых Strike нет — возвращаем только запас кассы (keep) после покупки, и только
                # из того, что сверх долга людям: их деньги должны оставаться доступны для вывода
                free -= self.led.total()
            if free < FUND_MIN:
                await self.alarm(f"fundlow:{name}", f"в казне нет денег довезти на кассу {name} ({short / NANO:,.2f} GRAM)", 6 * 3600)
                continue
            amount = min(amount, free)
            to, memo = await m.deposit_target()
            seqno = await self.chain.seqno()
            valid_until = int(time.time()) + VALID_FOR
            self.led.set_state("fund", json.dumps({"market": name, "to": to, "memo": memo, "amount": amount,
                                                   "seqno": seqno, "valid_until": valid_until, "at": time.time(),
                                                   "status": "sent"}))
            log.info("fund %s +%.2f GRAM (need %.2f, have %.2f)", name, amount / NANO, need / NANO, have / NANO)
            try:
                await self.chain.send(to, amount, memo, seqno, valid_until)
            except Exception as e:
                log.warning("fund send: %s", e)
            return                                  # один перевод за раз

    async def _confirm_fund(self, f: dict) -> None:
        if await self.chain.seqno() > f["seqno"]:
            f.update(status="done", done_at=time.time())
            log.info("fund %s done", f["market"])
        elif time.time() > f["valid_until"] + 30:
            f.update(status="failed")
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
        have = await self.chain.balance() + self.transit()
        for m in self.desks().values():
            have += await m.funds()
        owe = self.led.total()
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
                        o = Offer.loads(msg["data"])
                    except Exception:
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
                "history": self.led.history(uid), "treasury": self.chain.address,
                "payload": comment_payload(a["code"]), "fee": WITHDRAW_FEE,
                "min": MIN_WITHDRAW, "max": MAX_WITHDRAW, "paused": self.halted()}

    def app(self) -> web.Application:
        @web.middleware
        async def guard(req, handler):
            if not self.secret or not hmac.compare_digest(req.headers.get("X-Vault-Secret", ""), self.secret):
                return web.json_response({"error": "forbidden"}, status=403)
            return await handler(req)

        async def account(req):
            b = await req.json()
            return web.json_response(self.view(int(b["uid"])))

        async def wallet(req):
            b = await req.json()
            addr = b.get("address") or None
            self.led.set_wallet(int(b["uid"]), friendly(addr) if addr else None)
            return web.json_response(self.view(int(b["uid"])))

        async def withdraw(req):
            b = await req.json()
            uid, amount = int(b["uid"]), int(b["amount"])
            a = self.led.account(uid)
            if self.halted():
                return web.json_response({"error": "paused"}, status=409)
            if not a["wallet"]:
                return web.json_response({"error": "no_wallet"}, status=400)
            if b.get("to") and not same_address(b["to"], a["wallet"]):
                return web.json_response({"error": "wallet_changed"}, status=409)
            if not MIN_WITHDRAW <= amount <= MAX_WITHDRAW:
                return web.json_response({"error": "amount"}, status=400)
            try:
                self.led.request_withdraw(uid, amount, WITHDRAW_FEE, a["wallet"])
            except NotEnough:
                return web.json_response({"error": "not_enough"}, status=400)
            return web.json_response(self.view(uid))

        def strike_view(uid: int) -> dict:
            return {"strikes": self.led.strikes(uid), "shots": self.led.last_shots(uid), "balance": self.led.balance(uid),
                    "delivery_fee": max((m.delivery_fee for m in self.markets.values()), default=0),
                    "fees": {n: m.delivery_fee for n, m in self.markets.items()},
                    "markets": list(self.markets), "paused": self.halted()}

        async def strikes(req):
            b = await req.json()
            return web.json_response(strike_view(int(b["uid"])))

        async def strike_add(req):
            b = await req.json()
            uid = int(b["uid"])
            if not self.engine:
                return web.json_response({"error": "offline"}, status=503)
            markets = [m for m in (b.get("markets") or list(self.markets)) if m in self.markets]
            if not markets or not str(b.get("collection") or "").strip():
                return web.json_response({"error": "bad"}, status=400)
            max_price, qty = int(b["max_price"]), int(b.get("qty") or 1)
            if not (NANO // 10 <= max_price <= 1_000_000 * NANO) or not 1 <= qty <= 100:
                return web.json_response({"error": "amount"}, status=400)
            if len(self.led.strikes(uid, active_only=True)) >= 10:
                return web.json_response({"error": "limit"}, status=400)
            hours = float(b.get("hours") or 0)                 # срок работы; 0 — пока не выключат
            expires = time.time() + hours * 3600 if 0 < hours <= 24 * 30 else None
            under = float(b.get("under_pct") or 0)            # «на N% ниже флора»; 0 — только max_price
            under = under if 0 < under < 90 else None
            sid = self.led.add_strike(uid, str(b["collection"]).strip(), max_price, qty,
                                      b.get("models") or [], b.get("backdrops") or [], markets, expires, under)
            self.engine.reload()
            return web.json_response({**strike_view(uid), "id": sid})

        async def strike_active(req):
            b = await req.json()
            uid = int(b["uid"])
            if not self.led.set_strike_active(uid, int(b["id"]), bool(b["active"])):
                return web.json_response({"error": "not_found"}, status=404)
            if self.engine:
                self.engine.reload()
            return web.json_response(strike_view(uid))

        app = web.Application(middlewares=[guard], client_max_size=16 * 1024)
        app.add_routes([web.post("/account", account), web.post("/wallet", wallet), web.post("/withdraw", withdraw),
                        web.post("/strikes", strikes), web.post("/strike/add", strike_add),
                        web.post("/strike/active", strike_active)])
        return app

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
    pt_key = os.getenv("PORTALS_KEY_FILE", "/vault/portals.key")
    if os.path.exists(pt_key):
        from strike.markets.portals import Portals
        with open(pt_key) as f:
            markets["portals"] = Portals(f.read().strip())
    gg_key = os.getenv("GETGEMS_KEY_FILE", "/vault/getgems.key")
    if os.path.exists(gg_key):
        import net
        from strike import courier
        from strike.markets.getgems import GetGems
        from strike.markets.mrkt import Mrkt
        # все запросы кассира к GetGems — покупки Autobuy: выше фона и слежки, место в лимите долго не ждём
        net.gg_strike.set(True)
        net.gg_patience.set(5)
        with open(gg_key) as f:
            desk = Chain(f.read().strip(), os.getenv("TONCENTER_KEY"))
        await desk.start()
        markets["getgems"] = GetGems(desk)
        if courier.ready():                          # без курьера отдать подарок с MRKT некому — не покупаем
            hand = courier.Courier()
            await hand.start()
            markets["mrkt"] = Mrkt(markets["getgems"], hand)
        log.info("getgems desk %s", desk.address)
    c = Cashier(led, chain, os.getenv("BOT_TOKEN", ""), int(os.getenv("ADMIN_CHAT_ID") or 0), os.getenv("VAULT_SECRET", ""),
                markets)
    log.info("treasury %s · strike markets: %s", chain.address, ", ".join(markets) or "none")
    runner = web.AppRunner(c.app())
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    jobs = [c.loop(c.scan, SCAN_EVERY), c.loop(c.pay, PAY_EVERY), c.loop(c.check, CHECK_EVERY)]
    if c.engine:
        import redis.asyncio as aioredis
        from strike.engine import RESOLVE_EVERY
        r = aioredis.from_url(os.getenv("REDIS_URL", "redis://redis:6379"), decode_responses=True)
        jobs += [c.loop(c.configs, CONFIG_EVERY), c.loop(c.engine.resolve, RESOLVE_EVERY), c.listen(r), c.engine.floors_loop(r), c.engine.keepwarm_loop()]
        if "getgems" in markets:
            from strike.getgems_feed import Feed
            net.use_shared(r)                      # лимит GetGems общий с api и watcher
            jobs.append(Feed(c.engine, markets["getgems"], r).loop())
    await asyncio.gather(*jobs)


if __name__ == "__main__":
    asyncio.run(main())
