"""Площадка для Strike — что умеет любой модуль покупки (21.12.2026).

Portals — strike/markets/portals.py. MRKT и Telegram добавляются так же: класс с этими
методами + регистрация в MARKETS кассира. Остальное (книга, резерв денег, учёт выстрелов,
доставка, касса) от площадки не зависит.
"""
from dataclasses import dataclass


@dataclass
class Fill:
    ok: bool
    reason: str = ""          # почему нет: 'taken' (перехватили), 'price_changed', 'no_funds', 'error: …'
    gift_id: str = ""         # что купили — по нему доставляем
    spent: int = 0            # нано-GRAM, сколько списала площадка
    unsure: bool = False      # ответ потерялся: могла купить, могла нет — решит Market.bought (engine.resolve)


@dataclass
class Delivery:
    ok: bool
    ref: str = ""             # номер вывода у площадки
    onchain: bool = False     # ушёл на TON-кошелёк, а не в Telegram
    hold_until: str = ""      # площадка придержала (новый получатель) — до этого времени
    reason: str = ""          # NO_WALLET — подарок в блокчейне, а кошелёк не подключён: ждём его


NO_WALLET = "no_wallet"


class Market:
    name = "base"
    delivery_fee: int = 0     # нано-GRAM: доставка подарка в Telegram (платит покупатель)
    keep: int = 0             # нано-GRAM: столько всегда должно лежать на кассе сверх денег под покупки

    async def buy(self, lot_id: str, price: str) -> Fill: ...
    async def bought(self, lot_id: str, since: float) -> bool: ...   # покупали ли МЫ этот лот после since (unix)
    async def deliver(self, gift_id: str, tg_user_id: int, wallet: str | None = None) -> Delivery: ...
    async def balance(self) -> int: ...                       # свободные деньги на кассе площадки
    async def funds(self) -> int: ...                         # все деньги на кассе, с замороженными (сверка)
    async def refresh_config(self) -> None: ...               # комиссии площадки — при старте и раз в час
    async def deposit_target(self) -> tuple[str, str]: ...    # (адрес, комментарий) — пополнить кассу
