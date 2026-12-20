"""Кассир Overwatch (20.12.2026) — отдельный процесс/контейнер, единственный, кто трогает деньги.

  * следит за входящими переводами казны и зачисляет их по коду в комментарии;
  * по одному отправляет выводы (подпись — здесь, секретная фраза — только здесь);
  * раз в 10 минут сверяет: в казне не меньше, чем мы должны людям; нет — стоп и сообщение владельцу.

Наружу не смотрит: внутренний HTTP только для контейнера api (сеть docker), каждый запрос —
с общим секретом VAULT_SECRET. Запуск: python -m vault.cashier
"""
import asyncio
import hmac
import logging
import os
import time

import aiohttp
from aiohttp import web

from vault.chain import Chain, comment_payload, friendly, same_address, VALID_FOR
from vault.ledger import Ledger, NotEnough, NANO

log = logging.getLogger("vault.cashier")

PORT = 8010
WITHDRAW_FEE = NANO // 100              # 0.01 GRAM: сеть берёт ~0.003, остаток — запас казне
MIN_WITHDRAW = NANO // 10               # 0.1 GRAM
MAX_WITHDRAW = int(float(os.getenv("VAULT_MAX_WITHDRAW", "50")) * NANO)   # за раз; поднимем после проверки
# Сколько казна оставляет себе на сетевую комиссию самого вывода (сеть берёт ~0.003–0.005).
# Было 0.05 — и вывод «всего баланса» не проходил (21.12: казна 1.0089, вывод 0.99 ждал).
# Комиссию 0.01 платит сам человек, она уже в казне — так что хватает и малого запаса.
RESERVE = NANO * 15 // 1000             # 0.015 GRAM
SCAN_EVERY, PAY_EVERY, CHECK_EVERY = 10, 5, 600


class Cashier:
    def __init__(self, ledger: Ledger, chain: Chain, bot_token: str = "", owner: int = 0, secret: str = ""):
        self.led, self.chain = ledger, chain
        self.bot_token, self.owner, self.secret = bot_token, owner, secret
        self._said: dict[str, float] = {}         # о чём уже писали владельцу (не спамить)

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
        w = self.led.in_flight()
        if w:
            await self._confirm(w)
            return
        if self.halted():
            return
        w = self.led.next_withdraw()
        if not w:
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
            tx = await self.chain.find_outgoing(m["to"], m["payout"], m["at"])
            self.led.mark(w["id"], "done", tx=tx)
            log.info("withdraw #%s done %s", w["id"], tx)
            await self.tell(w["uid"], f"Vault −{(m['payout']) / NANO:,.2f} GRAM → your wallet ✓")
        elif time.time() > m["valid_until"] + 30:
            # seqno не сдвинулся, а срок вышел — перевод уже не пройдёт никогда: деньги возвращаются
            self.led.mark(w["id"], "failed", reason="expired")
            log.warning("withdraw #%s expired — refunded", w["id"])
            await self.alarm(f"exp:{w['id']}", f"вывод #{w['id']} не прошёл, деньги вернулись человеку", 0)

    # ── сверка ──
    async def check(self) -> None:
        have, owe = await self.chain.balance(), self.led.total()
        if have + NANO // 100 < owe:
            self.led.set_state("halt", "1")
            await self.alarm("short", f"СТОП: в казне {have / NANO:,.2f}, должны людям {owe / NANO:,.2f} GRAM. Выводы остановлены.", 0)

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

        app = web.Application(middlewares=[guard], client_max_size=16 * 1024)
        app.add_routes([web.post("/account", account), web.post("/wallet", wallet), web.post("/withdraw", withdraw)])
        return app

    async def loop(self, fn, every: int) -> None:
        while True:
            try:
                await fn()
            except Exception as e:
                log.warning("%s: %s", fn.__name__, e)
                await self.alarm(f"err:{fn.__name__}", f"ошибка {fn.__name__}: {str(e)[:200]}")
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
    c = Cashier(led, chain, os.getenv("BOT_TOKEN", ""), int(os.getenv("ADMIN_CHAT_ID") or 0), os.getenv("VAULT_SECRET", ""))
    log.info("treasury %s", chain.address)
    runner = web.AppRunner(c.app())
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    await asyncio.gather(c.loop(c.scan, SCAN_EVERY), c.loop(c.pay, PAY_EVERY), c.loop(c.check, CHECK_EVERY))


if __name__ == "__main__":
    asyncio.run(main())
