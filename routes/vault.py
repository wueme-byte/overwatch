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
