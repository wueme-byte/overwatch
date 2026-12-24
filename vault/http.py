"""Внутренний HTTP кассира — только для контейнера api (сеть docker). Два замка на каждом запросе:
общий секрет VAULT_SECRET и подпись Telegram. Номер человека кассир берёт из подписи сам: даже
взломанный API не может попросить деньги за другого (аудит, 24.12.2026)."""
import hmac
import logging
import time

from aiohttp import web
from pytoniq_core.boc.address import AddressError

from tgauth import verify_init_data
from vault import walletproof
from vault.chain import friendly, same_address
from models.money import NANO
from vault.ledger import NotEnough

log = logging.getLogger("vault.http")

MAX_STRIKES = 10


def refuse(error: str, status: int) -> web.Response:
    return web.json_response({"error": error}, status=status)


def build_app(c) -> web.Application:
    """c — Cashier (vault/cashier.py)."""

    async def guard(req, handler):
        if not c.secret or not hmac.compare_digest(req.headers.get("X-Vault-Secret", ""), c.secret):
            return refuse("forbidden", 403)
        try:
            b = await req.json()
            init_data = b.get("init_data")
            user = verify_init_data(init_data, c.bot_token)
            uid = user["id"] if user else (c.dev_user if not init_data else 0)     # dev_user — только локально
            if not uid:
                return refuse("Open from Telegram", 401)
            if uid not in c.users:
                return refuse("Vault is not open yet", 403)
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
            if not walletproof.check(c.proof_key, uid, addr, b.get("proof")):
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
        try:
            c.led.request_withdraw(uid, amount, c.withdraw_fee, a["wallet"], str(b.get("rid") or "")[:64])
        except NotEnough:
            return refuse("not_enough", 400)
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
        if len(c.led.strikes(uid, active_only=True)) >= MAX_STRIKES:
            return refuse("limit", 400)
        hours = float(b.get("hours") or 0)                 # срок работы; 0 — пока не выключат
        expires = time.time() + hours * 3600 if 0 < hours <= 24 * 30 else None
        under = float(b.get("under_pct") or 0)             # «на N% ниже флора»; 0 — только max_price
        sid = c.led.add_strike(uid, collection, max_price, qty=qty, models=b.get("models"), backdrops=b.get("backdrops"),
                               markets=markets, expires=expires, under_pct=under if 0 < under < 90 else None, rid=rid)
        c.engine.reload()
        return web.json_response({**c.strike_view(uid), "id": sid})

    async def strike_active(uid, b):
        if not c.led.set_strike_active(uid, int(b["id"]), bool(b["active"])):
            return refuse("not_found", 404)
        if c.engine:
            c.engine.reload()
        return web.json_response(c.strike_view(uid))

    app = web.Application(client_max_size=32 * 1024)

    def post(path, handler):
        async def run(req):
            return await guard(req, handler)
        app.router.add_post(path, run)

    for path, handler in (("/account", account), ("/proof", proof), ("/wallet", wallet), ("/withdraw", withdraw),
                          ("/strikes", strikes), ("/strike/add", strike_add), ("/strike/active", strike_active)):
        post(path, handler)
    return app
