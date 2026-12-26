"""Внутренний HTTP кассира — только для контейнера api (сеть docker). Два замка на каждом запросе:
общий секрет VAULT_SECRET и подпись, которую сделал сам Telegram (tgauth.signed_by_telegram). Номер человека кассир
берёт из неё: даже взломанный API с токеном бота не может попросить деньги за другого (26.12.2026).

Действия с деньгами — только в первый час после открытия приложения (MONEY_AGE), крупные — ещё и с кнопкой в чате
с ботом: её нажатие приносит бот на /confirm со своим секретом, которого у api нет."""
import hmac
import logging
import time

from aiohttp import web
from pytoniq_core.boc.address import AddressError

from tgauth import signed_by_telegram, verify_init_data
from vault import walletproof
from vault.chain import friendly, same_address
from models.money import NANO
from vault.ledger import DayLimit, NotEnough

log = logging.getLogger("vault.http")

MAX_STRIKES = 10
MONEY_AGE = 3600             # с — украденная подпись входа для денег бесполезна уже через час
PER_MINUTE = 20              # действий с деньгами от одного человека


def refuse(error: str, status: int) -> web.Response:
    return web.json_response({"error": error}, status=status)


def build_app(c) -> web.Application:
    """c — Cashier (vault/cashier.py)."""

    recent: dict[int, list[float]] = {}

    def slow_down(uid: int) -> bool:
        now = time.time()
        recent[uid] = [t for t in recent.get(uid, ()) if now - t < 60] + [now]
        return len(recent[uid]) > PER_MINUTE

    async def guard(req, handler, money):
        if not c.secret or not hmac.compare_digest(req.headers.get("X-Vault-Secret", ""), c.secret):
            return refuse("forbidden", 403)
        try:
            b = await req.json()
            init_data = b.get("init_data")
            user = verify_init_data(init_data, c.bot_token)
            if user and not signed_by_telegram(init_data, c.bot_token):
                log.warning("%s: подпись не от Telegram", req.path)
                user = None
            uid = user["id"] if user else (c.dev_user if not init_data else 0)     # dev_user — только локально
            if not uid:
                return refuse("Open from Telegram", 401)
            if c.users is not None and uid not in c.users:
                return refuse("Vault is not open yet", 403)
            b["fresh"] = not init_data or bool(verify_init_data(init_data, c.bot_token, MONEY_AGE))
            if money and not b["fresh"]:
                return refuse("expired", 409)
            if money and slow_down(uid):
                return refuse("slow_down", 429)
            return await handler(uid, b)
        except (KeyError, TypeError, ValueError, AttributeError, AddressError) as e:
            log.info("%s: плохой запрос: %r", req.path, e)
            return refuse("bad", 400)

    async def account(uid, _b):
        return web.json_response(c.view(uid))

    async def proof(uid, _b):
        return web.json_response({"payload": walletproof.payload(c.proof_key, uid)})

    async def wallet(uid, b):
        addr = friendly(b["address"]) if b.get("address") else None
        saved = c.led.account(uid)["wallet"]
        if addr and not (saved and same_address(saved, addr)):
            if not b["fresh"]:
                return refuse("expired", 409)
            if not walletproof.check(c.proof_key, uid, addr, b.get("proof"), c.used_proofs):
                return refuse("proof", 409)
            await c.change_wallet(uid, addr)
        elif not addr:
            c.led.set_wallet(uid, None)
        return web.json_response(c.view(uid))

    async def withdraw(uid, b):
        amount, a = int(b["amount"]), c.led.account(uid)
        if c.halted():
            return refuse("paused", 409)
        if not a["wallet"]:
            return refuse("no_wallet", 400)
        if b.get("to") and not same_address(b["to"], a["wallet"]):
            return refuse("wallet_changed", 409)
        if not c.led.payout_wallet(uid):
            return refuse("hold", 409)
        if not c.min_withdraw <= amount <= c.max_withdraw:
            return refuse("amount", 400)
        rid = str(b.get("rid") or "")[:64]
        big = c.led.withdrawn(time.time() - 86400, uid) + amount >= c.confirm_from      # за сутки вместе: частями кнопку не обойти
        try:
            number = c.led.request_withdraw(uid, amount, c.withdraw_fee, a["wallet"], rid, day_limit=c.day_limit, confirm=big)
        except NotEnough:
            return refuse("not_enough", 400)
        except DayLimit:
            return refuse("day_limit", 400)
        if number not in asked and c.led.waits_confirm(number):
            asked.add(number)
            if not await c.ask(uid, f"🏦 Vault: withdraw {amount / NANO:,.2f} GRAM to {a['wallet'][:4]}…{a['wallet'][-4:]}?\n"
                                    "The button works for 15 minutes.", "w", number):
                c.led.confirm_withdraw(uid, number, False)       # спросить не смогли — деньги сразу обратно
                return refuse("no_chat", 409)
        return web.json_response(c.view(uid))

    async def strikes(uid, _b):
        return web.json_response(c.strike_view(uid))

    async def strike_add(uid, b):
        if not c.engine:
            return refuse("offline", 503)
        markets = [m for m in (b.get("markets") or list(c.markets)) if m in c.markets]
        collection = str(b.get("collection") or "").strip()
        if not markets or not collection:
            return refuse("bad", 400)
        max_price, qty = int(b["max_price"]), int(b.get("qty") or 1)
        if not (NANO // 10 <= max_price <= 1_000_000 * NANO) or not 1 <= qty <= 100:
            return refuse("amount", 400)
        rid = str(b.get("rid") or "")[:64]
        old = c.led.strike_by_rid(uid, rid)                # связь пропала, человек нажал ещё раз — заявка уже есть
        if old:
            return web.json_response({**c.strike_view(uid), "id": old})
        if c.led.busy_strikes(uid) >= MAX_STRIKES:
            return refuse("limit", 400)
        hours = float(b.get("hours") or 0)                 # срок работы; 0 — пока не выключат
        expires = time.time() + hours * 3600 if 0 < hours <= 24 * 30 else None
        under = float(b.get("under_pct") or 0)             # «на N% ниже флора»; 0 — только max_price
        active = sum(s["max_price"] * (s["qty"] - s["bought"]) for s in c.led.strikes(uid, active_only=True))
        big = active + max_price * qty >= c.confirm_from                             # все заявки вместе: частями не обойти
        sid = c.led.add_strike(uid, collection, max_price, qty=qty, models=b.get("models"), backdrops=b.get("backdrops"),
                               markets=markets, expires=expires, under_pct=under if 0 < under < 90 else None, rid=rid, confirm=big,
                               skip_chain=b.get("skip_chain") is True)
        price = f"{under:g}% below floor" if 0 < under < 90 else f"up to {max_price / NANO:,.2f} GRAM"
        what = f"⚡ BOT BUY: {collection}, {price} × {qty}"
        todo = await c.before_first_gift(uid, markets)
        # не хватит даже на один подарок (так же считает приложение: orders.js, isWaiting; 27.12.2026)
        least = min(c.markets[m].delivery_fee for m in markets) + (1 if 0 < under < 90 else max_price)
        poor = c.led.balance(uid) < least
        if poor:
            todo = "\n\n💰 Not enough GRAM in your Vault yet. Top up in Overwatch and it starts by itself." + todo
        if not big:
            await c.tell(uid, f"{what} is {'saved' if poor else 'on'}.{todo}\nWasn't you? Turn it off in Overwatch.")
        elif not await c.ask(uid, f"{what}. Turn it on?{todo}", "s", sid):
            c.led.confirm_strike(uid, sid, False)
            return refuse("no_chat", 409)
        c.engine.reload()
        return web.json_response({**c.strike_view(uid), "id": sid})

    async def strike_active(uid, b):
        sid, on = int(b["id"]), bool(b["active"])
        if on:
            if not b["fresh"]:
                return refuse("expired", 409)
            if not any(s["id"] == sid and s["active"] for s in c.led.strikes(uid)) and c.led.busy_strikes(uid) >= MAX_STRIKES:
                return refuse("limit", 400)
            if any(s["id"] == sid and s["confirm"] for s in c.led.strikes(uid)):
                await c.ask(uid, "⚡ BOT BUY: turn this order on?", "s", sid)
        if not c.led.set_strike_active(uid, sid, on):
            return refuse("not_found", 404)
        if c.engine:
            c.engine.reload()
        return web.json_response(c.strike_view(uid))

    async def strike_delete(uid, b):
        if not c.led.delete_strike(uid, int(b["id"])):
            return refuse("not_found", 404)
        if c.engine:
            c.engine.reload()
        return web.json_response(c.strike_view(uid))

    async def confirm(req):
        """Бот передаёт нажатие кнопки: кто нажал, ему сказал сам Telegram."""
        if not c.bot_secret or not hmac.compare_digest(req.headers.get("X-Bot-Secret", "").encode(), c.bot_secret.encode()):
            return refuse("forbidden", 403)
        try:
            b = await req.json()
            return web.json_response({"ok": await c.answer(str(b["what"]), int(b["id"]), int(b["uid"]), b["yes"] is True)})
        except (KeyError, TypeError, ValueError):
            return refuse("bad", 400)

    app = web.Application(client_max_size=32 * 1024)
    app.router.add_post("/confirm", confirm)
    asked: set[int] = set()                                      # о каких выводах уже спросили: повтор запроса второй раз не спрашивает

    def post(path, handler):
        async def run(req):
            return await guard(req, handler, path in ("/withdraw", "/strike/add"))
        app.router.add_post(path, run)

    for path, handler in (("/account", account), ("/proof", proof), ("/wallet", wallet), ("/withdraw", withdraw),
                          ("/strikes", strikes), ("/strike/add", strike_add), ("/strike/active", strike_active),
                          ("/strike/delete", strike_delete)):
        post(path, handler)
    return app
