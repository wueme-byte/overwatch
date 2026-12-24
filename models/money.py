"""Цена лота вместе с валютой (аудит, шаг 11, 09.12.2026).

У лотов в USDT поле NFTListing.price_ton хранит сумму в USDT — так сложилось, и так
лежит кэш в Redis. Читать его напрямую как TON нельзя: на этом уже ошибались (флор по фонам
считал 50 USDT за 50 TON). Поэтому код читает цену через NFTListing.price / .ton:
сумма всегда идёт вместе с валютой, а перевод — только явно, по курсу.
"""
from dataclasses import dataclass
from decimal import Decimal

NANO = 10**9                          # в одном GRAM столько нано (так суммы лежат в блокчейне)


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: str                     # "TON" или "USDT"

    @property
    def ton(self) -> Decimal | None:
        """Сумма в TON, если цена в TON; у USDT — None (курса здесь нет)."""
        return self.amount if self.currency == "TON" else None

    def usd(self, ton_usd: Decimal) -> Decimal:
        """В долларах: USDT как есть, TON — по курсу."""
        return self.amount if self.currency == "USDT" else self.amount * ton_usd

    def in_ton(self, ton_usd: Decimal | None) -> Decimal | None:
        """В TON: TON как есть, USDT — по курсу; курса нет — None."""
        if self.currency == "TON":
            return self.amount
        return self.amount / ton_usd if ton_usd else None
