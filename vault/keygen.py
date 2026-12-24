"""Создать кошелёк казны (20.12.2026). Запускать ОДИН раз, на сервере:

    docker compose run --rm cashier python -m vault.keygen

Секретная фраза пишется в VAULT_KEY_FILE (chmod 600) и НЕ печатается — чтобы не попала
в логи и чат. Резервную копию владелец переписывает сам, в своём терминале:
    cat /root/overwatch-vault/treasury.key
Касса GetGems для Autobuy (24.12.2026) — такой же кошелёк в своём файле:
    docker compose run --rm -e VAULT_KEY_FILE=/vault/getgems.key cashier python -m vault.keygen
Если файл уже есть — ничего не делает (перезаписать казну случайно нельзя).
"""
import os
import sys

from pytoniq_core.crypto.keys import mnemonic_new

from vault.chain import Chain


def main() -> None:
    path = os.getenv("VAULT_KEY_FILE", "/vault/treasury.key")
    if os.path.exists(path):
        with open(path) as f:
            print(f"уже есть: {path} — кошелёк {Chain(f.read().strip()).address}")
        sys.exit(0)
    words = " ".join(mnemonic_new(24))
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(words + "\n")
    print(f"создано: {path}\nкошелёк: {Chain(words).address}")


if __name__ == "__main__":
    main()
