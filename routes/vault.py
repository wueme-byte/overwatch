"""Vault — кошелёк Overwatch в приложении (20.12.2026).

Сам API денег не трогает: проверяет, кто это (initData Telegram), и передаёт запрос кассиру
(контейнер cashier, vault/cashier.py) по внутренней сети с секретом. Пока только VAULT_USERS
(по умолчанию владелец). Все запросы — POST: initData в теле, не в адресе.
"""
import aiohttp
from fastapi import APIRouter, HTTPException
from pydantic import Field

from config.settings import settings
from routes.watches import Auth, _user_id

router = APIRouter()


class WalletBody(Auth):
    address: str | None = Field(None, max_length=100)     # подключённый TON-кошелёк, None — отключил


class WithdrawBody(Auth):
    amount: int = Field(..., gt=0, lt=10**15)              # нано-GRAM
    to: str = Field(..., max_length=100)                   # адрес, который человек видит на экране


def _allowed(body: Auth) -> int:
    uid = _user_id(body)
    if uid not in settings.VAULT_USERS:
        raise HTTPException(status_code=403, detail="Vault is not open yet")
    return uid


async def _cashier(path: str, payload: dict) -> dict:
    if not settings.VAULT_SECRET:
        raise HTTPException(status_code=503, detail="Vault is offline")
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(f"{settings.VAULT_URL}{path}", json=payload,
                              headers={"X-Vault-Secret": settings.VAULT_SECRET},
                              timeout=aiohttp.ClientTimeout(total=10)) as r:
                data = await r.json()
                if r.status != 200:
                    raise HTTPException(status_code=r.status, detail=data.get("error", "error"))
                return data
    except aiohttp.ClientError as e:
        raise HTTPException(status_code=503, detail="Vault is offline") from e


@router.post("/vault/me")
async def vault_me(body: Auth):
    return await _cashier("/account", {"uid": _allowed(body)})


@router.post("/vault/wallet")
async def vault_wallet(body: WalletBody):
    return await _cashier("/wallet", {"uid": _allowed(body), "address": body.address})


@router.post("/vault/withdraw")
async def vault_withdraw(body: WithdrawBody):
    return await _cashier("/withdraw", {"uid": _allowed(body), "amount": body.amount, "to": body.to})


# ── Strike (21.12.2026): автовыкуп с баланса Vault — заявки живут у кассира ──
class StrikeBody(Auth):
    collection: str = Field(..., min_length=1, max_length=100)
    models: list[str] = Field(default_factory=list, max_length=50)
    backdrops: list[str] = Field(default_factory=list, max_length=50)
    markets: list[str] = Field(default_factory=lambda: ["portals"], max_length=5)
    max_price: int = Field(..., gt=0, lt=10**16)          # нано-GRAM
    qty: int = Field(1, ge=1, le=100)
    hours: float = Field(0, ge=0, le=720)                 # срок работы; 0 — пока не выключат
    under_pct: float = Field(0, ge=0, lt=90)              # «на N% ниже флора коллекции»; 0 — нет


class StrikeState(Auth):
    id: int
    active: bool


@router.post("/strike/list")
async def strike_list(body: Auth):
    return await _cashier("/strikes", {"uid": _allowed(body)})


@router.post("/strike/add")
async def strike_add(body: StrikeBody):
    return await _cashier("/strike/add", {"uid": _allowed(body), "collection": body.collection,
                                          "models": body.models, "backdrops": body.backdrops,
                                          "markets": body.markets, "max_price": body.max_price, "qty": body.qty,
                                          "hours": body.hours, "under_pct": body.under_pct})


@router.post("/strike/active")
async def strike_active(body: StrikeState):
    return await _cashier("/strike/active", {"uid": _allowed(body), "id": body.id, "active": body.active})
