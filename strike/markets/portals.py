"""Strike на Portals (21.12.2026): покупка, доставка в Telegram, касса — через Partner API.

Ключ КАССЫ (отдельный аккаунт, не тот, что читает ленту) — файл PORTALS_KEY_FILE в папке
кассира, виден только контейнеру cashier. Запись по ключу включается в мини-аппе Portals и
действует через 24 ч; без неё — 403 PARTNER_READ_ONLY.

Скорость: одна долгоживущая сессия (keep-alive) — в момент покупки не тратим время на
TLS-рукопожатие; keepwarm() раз в 25 с дёргает баланс, чтобы соединение не остыло.
Бесплатный тариф (замечено вживую 23.12.2026): 1 запрос в секунду на ВСЕ методы — доставка сразу после
покупки получала бы 429. Обычные вызовы идут через паузу GAP, покупка — без очереди; 429 значит
«не выполнено», такой вызов безопасно повторить. Ключ живёт, пока на кассе ≥ 10 GRAM (keep).
Docs: https://docs.portals.tg/ru/developers/api/
"""
import asyncio
import logging
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation

import aiohttp

from fetchers.portals import candidates, norm, slug_of
from strike.markets.base import (
    ARRIVED, AT_MARKET, NO_CHAT, NO_WALLET, NOT_HERE, RETURNED, STUCK, TROUBLE, Delivery, Fill, Market, Refused, locked,
)
from models.money import NANO
from strike.offer import Offer

log = logging.getLogger("strike.portals")

BASE = "https://portal-market.com/partners"
GAP = 1.05               # с — между вызовами (кроме покупки)
COURIER_LATE = 1800      # с — столько подарок идёт к курьеру; дольше — говорим владельцу и просим отправку снова
PAGE, PAGES = 50, 4      # лотов за один поиск; страниц, если на первых ничего подходящего
TRIES = 3                # попыток при 429
RELAYER = "GiftsToPortals"       # аккаунт Portals, который передаёт подарки (user_bot); обычно они называют его сами
CLOCK_SKEW = 30          # с — на столько часы Portals могут расходиться с нашими


def _nano(v) -> int:
    try:
        return int(Decimal(str(v)) * NANO)
    except (InvalidOperation, TypeError, ValueError):
        return 0


def when(iso) -> float:
    """Время от Portals → unix; нет или непонятно — 0."""
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0


class PortalsError(Exception):
    def __init__(self, status: int, code: str, text: str = ""):
        super().__init__(f"{status} {code} {text}".strip())
        self.status, self.code = status, code


class Portals(Market):
    name = "portals"
    searches = True

    def __init__(self, key: str, courier=None):
        self.key = key
        self.courier = courier                      # strike/courier.py: передаёт подарок тому, кого не знает релеер Portals
        self._hand: dict[str, float] = {}           # подарок → когда попросили отправить его курьеру
        self.delivery_fee = 60 * NANO // 100        # 0.6 GRAM (23.12.2026); точное — refresh_config
        self.keep = 10 * NANO                       # меньше — бесплатный ключ отключится
        self._last = 0.0                            # когда был последний вызов
        self._queue = asyncio.Lock()
        self._s: aiohttp.ClientSession | None = None
        self._wallet: str = ""
        self._cols: dict[str, str] = {}             # коллекция → её id у Portals

    def session(self) -> aiohttp.ClientSession:
        if self._s is None or self._s.closed:
            self._s = aiohttp.ClientSession(
                headers={"Authorization": f"partners {self.key}", "Accept": "application/json"},
                connector=aiohttp.TCPConnector(keepalive_timeout=60, limit=8),
                timeout=aiohttp.ClientTimeout(total=10))
        return self._s

    async def close(self) -> None:
        if self._s and not self._s.closed:
            await self._s.close()

    async def _call(self, method: str, path: str, urgent: bool = False, **kw) -> dict:
        """Вызов с учётом лимита. urgent (покупка) — сразу, без паузы и очереди."""
        for attempt in range(TRIES):
            try:
                if urgent:
                    self._last = time.monotonic()
                    return await self._send(method, path, **kw)
                async with self._queue:
                    while (left := self._last + GAP - time.monotonic()) > 0:      # noqa: ASYNC110
                        await asyncio.sleep(left)          # пока спали, могла пройти покупка — поэтому while
                    self._last = time.monotonic()
                    return await self._send(method, path, **kw)
            except PortalsError as e:
                if e.status != 429 or attempt == TRIES - 1:
                    raise
                await asyncio.sleep(GAP)

    async def _send(self, method: str, path: str, **kw) -> dict:
        async with self.session().request(method, f"{BASE}{path}", **kw) as r:
            data = await r.json(content_type=None) if r.content_length != 0 else {}
            if r.status >= 400:
                data = data or {}
                raise PortalsError(r.status, str(data.get("code") or data.get("detail") or ""), str(data.get("message") or ""))
            return data or {}

    # ── что уже продаётся ──
    async def _col(self, name: str) -> str:
        if not self._cols:
            d = await self._call("GET", "/collections/preview")
            self._cols = {norm(n): c["id"] for c in d["collections"] for n in (c.get("name"), c.get("short_name")) if n}
        return next(self._cols[c] for c in candidates(name) if c in self._cols)

    async def on_sale(self, s, cap: int) -> list[Offer]:
        """Самые дешёвые лоты под заявку прямо сейчас — у самого Portals, а не из копии Search: цена нужна точная."""
        q = {"collection_id": await self._col(s.collection), "status": "listed", "sort_by": "price asc", "limit": str(PAGE),
             "max_price": f"{Decimal(cap) / NANO:f}"}
        if s.models:
            q["filter_by_models"] = ",".join(s.models)
        if s.backdrops:
            q["filter_by_backdrops"] = ",".join(s.backdrops)
        out: list[Offer] = []
        for page in range(PAGES):
            found = (await self._call("GET", "/nfts/search", params={**q, "offset": str(page * PAGE)})).get("results") or []
            out += self._offers(found, s.collection)
            if len(found) < PAGE or any(not (o.onchain and s.skip_chain) for o in out):
                break                                     # дальше только дороже; пусто бывает, если все — в блокчейне
        return out

    def _offers(self, found: list[dict], collection: str) -> list[Offer]:
        out = []
        for n in found:
            if n.get("status") != "listed" or n.get("is_owned") or not n.get("price"):
                continue
            a = {str(x.get("type")).capitalize(): x.get("value") for x in n.get("attributes") or []}
            out.append(Offer(self.name, str(n["id"]), str(n["price"]), f"{n['name']} #{n['external_collection_number']}",
                             collection, a.get("Model"), a.get("Backdrop"), a.get("Symbol"),
                             onchain=n.get("import_source") == "onchain", listed_at=when(n.get("listed_at"))))
        return out

    # ── покупка ──
    async def buy(self, lot_id: str, price: str) -> Fill:
        try:
            d = await self._call("POST", "/nfts", urgent=True, json={"nft_details": [{"id": lot_id, "price": price}]})
        except PortalsError as e:
            return Fill(False, f"error: {e}", unsure=e.status >= 500)      # 4xx — точно отказ
        except aiohttp.ClientConnectorError as e:
            return Fill(False, f"error: {type(e).__name__}: {e}")          # не соединились — запрос не ушёл
        except Exception as e:                                             # таймаут, обрыв: запрос мог дойти
            return Fill(False, f"error: {type(e).__name__}: {e}", unsure=True)
        if not d:
            return Fill(False, "error: empty answer", unsure=True)
        res = (d.get("purchase_results") or [{}])[0]
        if res.get("status") == "success" or int(d.get("total_purchased") or 0) > 0:
            return Fill(True, gift_id=str(res.get("id") or res.get("nft_id") or lot_id),
                        spent=_nano(d.get("total_spent") or price))
        reason = str(res.get("reason") or "")
        low = reason.lower()
        if d.get("updated_nfts") or "price" in low:
            return Fill(False, "price_changed")
        if "balance" in low or "fund" in low:
            return Fill(False, "no_funds")
        return Fill(False, f"taken: {reason}" if reason else "taken")

    async def was_right(self, o) -> bool | None:
        """Номер подарка в Telegram → его id у Portals: тот ли, что мы купили."""
        d = await self._call("GET", "/nfts/search", params={"tg_ids": slug_of(o.gift), "limit": "1"})
        found = (d.get("results") or [{}])[0]
        return found["id"] == o.lot_id if found.get("id") and found.get("tg_id") == slug_of(o.gift) else None

    async def bought(self, lot_id: str, since: float) -> bool:
        """Есть ли среди наших последних действий покупка этого лота. initiator_user_id Portals
        присылает, только когда покупатель — владелец ключа (то есть мы)."""
        d = await self._call("GET", "/users/actions", params={"action_types": "buy", "limit": "20"})
        for a in d["actions"] or []:
            if (a.get("type") == "purchase" and a.get("nft_id") == lot_id and a.get("initiator_user_id")
                    and datetime.fromisoformat(a["created_at"].replace("Z", "+00:00")).timestamp() >= since - CLOCK_SKEW):
                return True
        return False

    # ── доставка в Telegram ──
    async def deliver(self, gift_id: str, tg_user_id: int, wallet: str | None = None, gift: str = "") -> Delivery:
        """Обычный подарок уходит в Telegram; выпущенный в блокчейне (NFT) Portals шлёт только на
        TON-адрес — wallet, кошелёк человека из Vault (первая живая покупка 23.12.2026).

        Подарок, пришедший на Portals через их аккаунт-релеер (user_bot), дойдёт, только если человек этому
        аккаунту знаком, — проверяем заранее, иначе Portals через 15 минут вернёт его нам (26.12.2026).
        Незнакомому подарок передаёт курьер: Portals → курьер → человек, от него самого ничего не нужно."""
        try:
            item = await self._ours(gift_id)
            if self.courier and item is None:             # уже у курьера, в пути к нему — или Portals его ещё не показал
                return await self._from_courier(gift_id, tg_user_id, gift)
            wait = await self._not_yet(item or {}, tg_user_id, wallet)
            if self.courier and wait and wait.reason == NO_CHAT:
                return await self._to_courier(gift_id, gift)
        except Exception as e:                            # не узнали — ничего ещё не отправляли, попробуем позже
            return self._trouble(gift, e)
        if wait:
            return wait
        body = {"gift_ids": [gift_id], "recipient_id": int(tg_user_id)}
        if wallet:
            body["onchain_destination"] = wallet          # для обычных подарков Portals его не смотрит
        try:
            d = await self._call("POST", "/nfts/withdraw", json=body)
        except PortalsError as e:
            if e.code == "ONCHAIN_DESTINATION_REQUIRED" and not wallet:
                return Delivery(False, reason=NO_WALLET)
            return self._trouble(gift, e, unsure=e.status >= 500)      # 4xx — точно не отправлено
        except aiohttp.ClientConnectorError as e:
            return self._trouble(gift, e)                 # не соединились — запрос не ушёл
        except Exception as e:                            # таймаут, обрыв: запрос мог дойти
            return self._trouble(gift, e, unsure=True)
        onchain = d.get("onchain_withdrawal_ids") or []
        ids = onchain or d.get("withdrawals_ids") or []
        hold = d.get("onchain_hold_until" if onchain else "hold_until")
        if not ids:
            return self._trouble(gift, "пустой ответ", unsure=True)
        return Delivery(True, ref=str(ids[0]), hold_until=str(hold or ""), onchain=bool(onchain), track=not onchain)

    @staticmethod
    def _trouble(gift: str, why, unsure: bool = False) -> Delivery:
        what = f"{type(why).__name__}: {why}" if isinstance(why, Exception) else why
        log.warning("доставка %s: %s", gift, what)
        return Delivery(False, reason=TROUBLE, unsure=unsure, ask=f"Portals не отправляет {gift}: {what}"[:300])

    async def _ours(self, gift_id: str) -> dict | None:
        """Подарок на нашей кассе; None — его там нет."""
        d = await self._call("GET", "/nfts/owned", params={"ids": gift_id, "limit": "1"})
        return next((n for n in d["nfts"] or [] if n.get("id") == gift_id and n.get("status") != "withdrawn"), None)

    # ── через курьера ──
    async def _to_courier(self, gift_id: str, gift: str) -> Delivery:
        """Отправить подарок курьеру. Просим один раз: пока он идёт, resolve спрашивает снова каждые 15 с."""
        now = time.time()
        if now - self._hand.get(gift_id, 0) < COURIER_LATE:
            return Delivery(False, reason=NOT_HERE)
        todo = await self._stranger(self.courier.me)
        if todo:
            return Delivery(False, reason=TROUBLE, ask=f"с аккаунта курьера один раз: {todo} — иначе Portals не отдаёт ему подарки")
        self._hand[gift_id] = now                         # до отправки: ответ может потеряться, а подарок — уйти
        try:
            await self._call("POST", "/nfts/withdraw", json={"gift_ids": [gift_id], "recipient_id": self.courier.me})
        except PortalsError as e:
            if e.status < 500:                            # точно не отправлено
                del self._hand[gift_id]
            return self._trouble(gift, e)
        except aiohttp.ClientConnectorError as e:
            del self._hand[gift_id]
            return self._trouble(gift, e)
        except Exception as e:                            # мог и уйти — увидим по тому, где подарок
            return self._trouble(gift, e)
        return Delivery(False, reason=NOT_HERE)

    async def _from_courier(self, gift_id: str, uid: int, gift: str) -> Delivery:
        d = await self.courier.deliver(gift, uid)
        since = self._hand.setdefault(gift_id, time.time())
        if d.ok:
            del self._hand[gift_id]
        elif d.reason == NOT_HERE and time.time() - since > COURIER_LATE:
            d.ask = f"{gift} куплен на Portals, но уже полчаса не приходит курьеру — проверь аккаунт и Portals"
        return d

    async def _not_yet(self, n: dict, uid: int, wallet: str | None) -> Delivery | None:
        """Чего не хватает, чтобы отправить; None — можно (или подарка ещё не видно — решит сам Portals)."""
        opens = when(n.get("unlocks_at"))
        if opens > time.time():
            return Delivery(False, reason=TROUBLE, again_at=opens, note=locked(opens))
        if n.get("import_source") == "onchain" and not wallet:
            return Delivery(False, reason=NO_WALLET)
        if n.get("import_source") == "user_bot":
            todo = await self._stranger(uid)
            if todo:
                return Delivery(False, reason=NO_CHAT, note=f"To get it, {todo}. We'll send the gift right after")
        return None

    async def first(self, tg_user_id: int) -> str:
        return "" if self.courier else await self._stranger(tg_user_id)

    async def _stranger(self, tg_user_id: int) -> str:
        """Что сделать, чтобы релеер Portals его узнал; "" — уже знаком.
        Релеер Portals шлёт подарки только знакомым; 26.12.2026 через него шли 49 из 50 новых лотов.
        Кого нет на Portals, тот для них незнаком всегда — такому сначала открыть Portals."""
        who = await self._call("GET", f"/users/{int(tg_user_id)}")
        if who.get("relayer_chat"):
            return ""
        sticker = f"send any sticker to https://t.me/{who.get('relayer') or RELAYER}"
        return sticker if who.get("exists") else f"open https://t.me/portals once and {sticker}"

    async def gone(self, gift_id: str) -> bool:
        return await self._ours(gift_id) is None

    async def landed(self, ref: str) -> str:
        """Итог отправки в Telegram. recovered — Portals вернул подарок: нам или на аккаунт человека на Portals."""
        d = await self._call("GET", "/nfts/withdrawals/statuses", params={"ids": ref})
        s = next((x for x in d["statuses"] or [] if str(x.get("id")) == ref), {})
        if s.get("status") == "recovered":
            return AT_MARKET if "returned to recipient" in str(s.get("details")) else RETURNED
        return {"completed": ARRIVED, "errored": STUCK}.get(s.get("status"), "")

    # ── касса ──
    async def balance(self) -> int:
        d = await self._call("GET", "/users/wallets/")
        return _nano(d.get("balance"))

    async def funds(self) -> int:
        d = await self._call("GET", "/users/wallets/")
        return _nano(d.get("balance")) + _nano(d.get("frozen_funds"))

    async def send_back(self, amount: int, to: str) -> str:
        try:
            d = await self._call("POST", "/users/wallets/withdraw", json={"amount": f"{Decimal(amount) / NANO:f}", "external_address": to})
        except PortalsError as e:
            if e.status < 500:
                raise Refused(str(e)) from e
            raise
        except aiohttp.ClientConnectorError as e:
            raise Refused(type(e).__name__) from e        # не соединились — запрос не ушёл
        if d.get("hold_until"):
            log.warning("Portals придержал возврат в казну до %s", d["hold_until"])
        return str(d.get("id") or "")

    async def refresh_config(self) -> None:
        d = await self._call("GET", "/market/config")
        self._wallet = str(d.get("deposit_wallet") or "")
        fee = _nano(d.get("withdrawal_fee"))
        if fee > 0:
            self.delivery_fee = fee

    async def deposit_target(self) -> tuple[str, str]:
        """Куда и с каким комментарием перевести GRAM, чтобы пополнить кассу Portals."""
        if not self._wallet:
            await self.refresh_config()
        d = await self._call("POST", "/deposits")
        return self._wallet, str(d["id"])

    async def keepwarm(self) -> None:
        try:
            await self.balance()
        except Exception as e:
            log.info("keepwarm: %s", e)
