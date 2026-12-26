"""Площадка для Strike — что умеет любой модуль покупки (21.12.2026).

Portals — portals.py, GetGems — getgems.py, MRKT (через GetGems) — mrkt.py. Telegram добавляется так же: класс с этими
методами + регистрация в MARKETS кассира. Остальное (книга, резерв денег, учёт выстрелов,
доставка, касса) от площадки не зависит.
"""
from dataclasses import dataclass
from datetime import UTC, datetime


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
    reason: str = ""          # из WAITING — это не сбой: engine.resolve попробует ещё
    note: str = ""            # что написать человеку вместо обычного текста
    ask: str = ""             # что нужно сделать владельцу Overwatch, чтобы доставка пошла дальше
    unsure: bool = False      # ответ потерялся: могла отправить, могла нет — перед повтором спросим Market.gone
    track: bool = False       # площадка приняла, но ещё не отправила — итог узнаём по ref (Market.landed)
    again_at: float = 0       # unix: раньше пробовать незачем (Telegram пока не даёт передать подарок)


# Чем кончилась принятая отправка (Market.landed)
ARRIVED, RETURNED, AT_MARKET, STUCK = "arrived", "returned", "at_market", "stuck"


NO_WALLET = "no_wallet"      # подарок отдают на кошелёк, а он не подключён
NOT_HERE = "not_here"        # куплен, но ещё не пришёл на аккаунт курьера (strike/courier.py)
NO_CHAT = "no_chat"          # человек ни разу не писал курьеру — Telegram не даст отправить
TROUBLE = "trouble"          # Telegram не ответил, кончились Stars и т. п. — подарок цел, пробуем дальше
WAITING = (NO_WALLET, NOT_HERE, NO_CHAT, TROUBLE)


def locked(until: float) -> str:
    """Человеку: Telegram пока не даёт передать подарок."""
    day = datetime.fromtimestamp(until, UTC)
    return f"Telegram lets this gift move from {day:%b} {day.day}. We'll send it then"


class Refused(Exception):
    """Площадка точно не выполнила просьбу — можно просить снова."""


class Market:
    name = "base"
    delivery_fee: int = 0     # нано-GRAM: доставка подарка в Telegram (платит покупатель)
    searches: bool = False    # сама находит, что продаётся (on_sale); нет — берём из Search (strike/shelf.py)
    desk: str = ""            # у чьей кассы берёт деньги; пусто — у своей (mrkt покупает с кассы getgems)
    give_up: int = 120        # с — столько площадка не показывает покупку → её точно не было, деньги назад
    extra: int = 0            # нано-GRAM: столько сверх цены должно быть на кассе в момент покупки (вернётся)
    keep: int = 0             # нано-GRAM: столько всегда должно лежать на кассе сверх денег под покупки

    async def honest(self, o) -> bool:                        # до оплаты: лот тот самый (модель, фон, имя)
        return True

    async def was_right(self, o) -> bool | None:              # после покупки: False — купили не то, None — не узнали
        return None

    async def on_sale(self, s, cap: int) -> list | None:      # что уже продаётся под заявку, дешёвые первыми (Offer)
        return None                                           # None — сама не ищет: возьмём из Search (strike/shelf.py)

    async def check(self, o) -> bool:                         # лот из Search: ещё продаётся, по этой цене и нам его продадут
        return True

    async def send_back(self, amount: int, to: str) -> str:   # деньги с кассы в казну; Refused — точно не ушли
        raise Refused("не умеет")

    async def buy(self, lot_id: str, price: str) -> Fill: ...
    async def bought(self, lot_id: str, since: float) -> bool: ...   # покупали ли МЫ этот лот после since (unix)
    async def deliver(self, gift_id: str, tg_user_id: int, wallet: str | None = None, gift: str = "") -> Delivery: ...
    async def first(self, tg_user_id: int) -> str:            # что человеку сделать один раз, чтобы подарки доходили; "" — ничего
        return ""

    async def gone(self, gift_id: str) -> bool:               # подарка на нашей кассе уже нет (ответ на отправку потерялся)
        return False

    async def landed(self, ref: str) -> str:                  # итог принятой отправки; "" — ещё в пути
        return ARRIVED

    async def balance(self) -> int: ...                       # свободные деньги на кассе площадки
    async def funds(self) -> int: ...                         # все деньги на кассе, с замороженными (сверка)
    async def refresh_config(self) -> None: ...               # комиссии площадки — при старте и раз в час
    async def deposit_target(self) -> tuple[str, str]: ...    # (адрес, комментарий) — пополнить кассу
