"""Команды владельца для кассира (26.12.2026). На сервере:
    docker compose exec cashier python -m vault.admin                    — состояние
    docker compose exec cashier python -m vault.admin halt | go          — остановить / снова пустить выводы и Autobuy
    docker compose exec cashier python -m vault.admin pin portals АДРЕС  — новый адрес пополнения площадки
    docker compose exec cashier python -m vault.admin mrkt on | off      — покупать ли на MRKT (действует после перезапуска кассира)
После восстановления из копии кассир стоит (halt): сначала сверить выводы с переводами казны, потом go.
"""
import os
import sys

from models.money import NANO
from vault.chain import friendly
from vault.ledger import Ledger


def run(led: Ledger, *args: str) -> str:
    match args:
        case ("halt",) | ("go",):
            led.set_state("halt", "1" if args[0] == "halt" else "0")
        case ("pin", desk, address):
            led.set_state(f"pin:{desk}", friendly(address))
        case ("mrkt", "on" | "off"):
            led.set_state("mrkt", "1" if args[1] == "on" else "0")
        case ():
            pass
        case _:
            return __doc__
    pins = [f"{d}: {led.get_state(f'pin:{d}') or '—'}" for d in ("portals", "getgems")]
    return (f"{'СТОИТ' if led.get_state('halt') == '1' else 'работает'} · должны людям {led.total() / NANO:.2f} GRAM, "
            f"из них дома {sum(led.at_home().values()) / NANO:.2f} · ждут вывода {led.unpaid() / NANO:.2f}\n" + "\n".join(pins))


if __name__ == "__main__":
    print(run(Ledger(os.getenv("VAULT_DB", "/vault/vault.db")), *sys.argv[1:]))
