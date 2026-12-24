"""Подарки на релеере GetGems (24.12.2026): что именно подписывает касса, покупая лот MRKT или выводя подарок.

Подарок вне блокчейна лежит на аккаунте GetGems в Telegram (релеер), а GetGems помнит, чьему кошельку он
принадлежит. И покупка, и вывод в Telegram — перевод на НОВЫЙ контракт, который этим же переводом создаётся
(stateInit); закрывает его только GetGems своей подписью. Поэтому перед отправкой сверяем всё, что можно:
  * адрес получателя — это адрес именно приложенного контракта;
  * код контракта — из тех, что мы видели 24.12.2026 (сменят — откажемся, а не поверим);
  * в данных контракта — наш подарок.
"""
import base64

from pytoniq_core import Address, Cell
from pytoniq_core.tlb.account import StateInit

from fetchers import getgems as api
from vault.chain import same_address
from models.money import NANO

MRKT_CODE = "9785ed5ee1f07c1dedb5850eb6824d706f14769fec9a8a8a8462c3af1e10bd1d"
OWN_CODE = "251d1b369bb490c538e6753c9170631a97376ffb4b4b01647a3ccdfd3da767ff"     # вывод в Telegram
MAX_WITHDRAW = NANO          # вывод стоит 0.6 GRAM (24.12.2026); больше 1 не платим

Transfer = tuple[str, int, Cell, StateInit]      # получатель, сумма, тело, контракт


def _cell(raw: str) -> Cell:
    raw = raw.replace("-", "+").replace("_", "/")
    return Cell.one_from_boc(base64.b64decode(raw + "=" * (-len(raw) % 4)))


def _data(cell: Cell) -> bytes:
    """Байты ячейки и всех вложенных."""
    s = cell.begin_parse()
    return s.load_bytes(s.remaining_bits // 8) + b"|" + b"".join(_data(r) for r in cell.refs)


def _checked(tx: dict, lot_id: str, code: str) -> Transfer:
    msgs = tx.get("list") or []
    if len(msgs) != 1:
        raise ValueError(f"{len(msgs)} переводов вместо одного")
    m = msgs[0]
    if not m.get("stateInit") or not m.get("payload"):
        raise ValueError("неожиданный вид перевода")
    raw = _cell(m["stateInit"])
    if not same_address(m.get("to") or "", Address((0, raw.hash)).to_str()):
        raise ValueError("получатель — не приложенный контракт")
    init = StateInit.deserialize(raw.begin_parse())
    if init.code.hash.hex() != code:
        raise ValueError(f"незнакомый контракт {init.code.hash.hex()}")
    if Address(lot_id).hash_part[-8:] not in _data(init.data):
        raise ValueError("контракт про другой подарок")
    return m["to"], int(m["amount"]), _cell(m["payload"]), init


def purchase(tx: dict, lot_id: str, sale: dict) -> Transfer:
    """Покупка лота MRKT. ValueError — просят не то, что обещало объявление."""
    out = _checked(tx, lot_id, MRKT_CODE)
    if out[1] != int(sale["fullPrice"]):
        raise ValueError(f"сумма {out[1]} при цене {sale['fullPrice']}")
    return out


def withdrawal(tx: dict, lot_id: str) -> Transfer:
    """Вывод подарка с релеера в Telegram."""
    out = _checked(tx, lot_id, OWN_CODE)
    if not 0 < out[1] <= MAX_WITHDRAW:
        raise ValueError(f"за вывод просят {out[1] / NANO}")
    return out


async def owner(lot_id: str) -> str | None:
    """Чей подарок по данным GetGems. Пока он продаётся, это продавец."""
    return (await api.nft(lot_id)).get("ownerAddress")
