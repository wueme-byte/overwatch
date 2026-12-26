"""Vault — кошелёк Overwatch в приложении (20.12.2026).

Сам API денег не трогает: проверяет, кто это, и передаёт запрос вместе с подписью Telegram кассиру
(контейнер cashier, vault/http.py) — тот проверяет её ещё раз сам (24.12.2026). Кому открыт —
VAULT_OPEN и VAULT_USERS (config/settings.py). Все запросы — POST: initData в теле, не в адресе.
"""
import aiohttp
from fastapi import APIRouter, HTTPException
from pydantic import Field

from config.settings import settings
from routes.watches import Auth, _user_id

router = APIRouter()


class WalletBody(Auth):
    address: str | None = Field(None, max_length=100)     # подключённый TON-кошелёк, None — отключил
    proof: dict | None = None                              # подпись кошелька (vault/walletproof.py)


class WithdrawBody(Auth):
    amount: int = Field(..., gt=0, lt=10**15)              # нано-GRAM
    to: str = Field(..., max_length=100)                   # адрес, который человек видит на экране
    rid: str = Field("", max_length=64)                    # номер запроса: повтор не создаёт второй вывод


def _allowed(body: Auth) -> dict:
    """Vault открыт этому человеку → его подпись для кассира (номер кассир возьмёт из неё сам)."""
    uid = _user_id(body)
    if not settings.VAULT_OPEN and uid not in settings.VAULT_USERS:
        raise HTTPException(status_code=403, detail="Vault is not open yet")
    return {"init_data": body.init_data}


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
    except (aiohttp.ClientError, TimeoutError, ValueError) as e:      # нет связи, молчит, ответил не тем
        raise HTTPException(status_code=503, detail="Vault is offline") from e


@router.post("/vault/me")
async def vault_me(body: Auth):
    return await _cashier("/account", _allowed(body))


@router.post("/vault/proof")
async def vault_proof(body: Auth):
    """Строка, которую кошелёк подпишет при подключении."""
    return await _cashier("/proof", _allowed(body))


@router.post("/vault/wallet")
async def vault_wallet(body: WalletBody):
    return await _cashier("/wallet", {**_allowed(body), "address": body.address, "proof": body.proof})


@router.post("/vault/withdraw")
async def vault_withdraw(body: WithdrawBody):
    return await _cashier("/withdraw", {**_allowed(body), "amount": body.amount, "to": body.to, "rid": body.rid})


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
    skip_chain: bool = False                              # не брать подарки в блокчейне
    rid: str = Field("", max_length=64)                    # номер запроса: повтор не создаёт вторую заявку


class StrikeState(Auth):
    id: int
    active: bool


class StrikeId(Auth):
    id: int


@router.post("/strike/delete")
async def strike_delete(body: StrikeId):
    return await _cashier("/strike/delete", {**_allowed(body), "id": body.id})


@router.post("/strike/list")
async def strike_list(body: Auth):
    return await _cashier("/strikes", _allowed(body))


@router.post("/strike/add")
async def strike_add(body: StrikeBody):
    return await _cashier("/strike/add", {**_allowed(body), "collection": body.collection,
                                          "models": body.models, "backdrops": body.backdrops,
                                          "markets": body.markets, "max_price": body.max_price, "qty": body.qty,
                                          "hours": body.hours, "under_pct": body.under_pct, "skip_chain": body.skip_chain, "rid": body.rid})


@router.post("/strike/active")
async def strike_active(body: StrikeState):
    return await _cashier("/strike/active", {**_allowed(body), "id": body.id, "active": body.active})
