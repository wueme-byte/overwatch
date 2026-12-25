#!/bin/sh
# Ежедневная резервная копия данных на диске: история флора (history.py → data/history.db),
# статистика посетителей (stats.py → data/stats.db, с 10.12.2026) и слежки людей с их памятью
# и историей срабатываний (watches.py → data/watches.db, с 14.12.2026 — раньше её не копировали);
# деньги людей (vault/ledger.py → /root/overwatch-vault/vault.db, с 23.12.2026). Секретная фраза
# казны и ключ Portals лежат в той же папке и НЕ копируются — только vault.db.
#
# Две копии:
#   1. на сервере: /root/backups/history/<имя>-ГГГГ-ММ-ДД.db.gz, последние KEEP дней —
#      если файл испортился или код записал мусор, можно вернуться на нужный день;
#   2. вне сервера: приватный GitHub wueme-byte/overwatch-backups, файлы history.db.gz,
#      stats.db.gz, watches.db.gz и vault.db.gz — на случай потери сервера. Там всегда ОДИН коммит с последними копиями
#      (ветка перезаписывается), иначе репозиторий рос бы на полную копию каждый день.
#      Файлы там ЗАШИФРОВАНЫ (<имя>.db.gz.gpg, с 26.12.2026): открытый ключ — ops/backup-key.pub.asc,
#      закрытого на сервере нет, он только у владельца. Без него копии с GitHub не открыть.
#      Пушит ключ /root/.ssh/overwatch_backup (deploy key только этого репозитория).
#
# Копия снимается через sqlite backup API — целая, даже если API в этот момент пишет.
#
# Запуск: cron /etc/cron.d/overwatch-backup (ops/overwatch-backup.cron), лог /var/log/overwatch-backup.log
#
# Восстановление:
#   cd /root/overwatch && docker compose stop api bot
#   (копия с GitHub — сначала на компьютере владельца: gpg -d history.db.gz.gpg > history.db.gz)
#   gunzip -c /root/backups/history/history-ГГГГ-ММ-ДД.db.gz > data/history.db   # или history.db.gz из GitHub
#   chown 1000:1000 data/history.db && docker compose start api bot
#   (stats.db — так же: stats-ГГГГ-ММ-ДД.db.gz → data/stats.db)
#   (watches.db — так же, но остановить и watcher: docker compose stop api bot watcher)
#   (vault.db — в /root/overwatch-vault/vault.db, остановить cashier. ОСТОРОЖНО: выводов и покупок
#    после копии в ней нет, балансы будут завышены — поэтому кассир
#    запустится остановленным. Сверить с переводами казны, потом: docker compose exec cashier python -m vault.admin go)
set -eu

DATA=/root/overwatch/data
VAULT=/root/overwatch-vault
DIR=/root/backups/history
REPO_DIR=/root/backups/overwatch-backups
REMOTE=git@github.com:wueme-byte/overwatch-backups.git
KEEP=14

day=$(date -u +%F)
mkdir -p "$DIR"

# 1. целая копия каждой базы + сжатие; базы ещё нет (stats.db до первого запуска) — пропускаем
saved=""
for name in history stats watches number_sniper vault; do
  src="$DATA/$name.db"
  [ "$name" = vault ] && src="$VAULT/vault.db"
  [ -f "$src" ] || continue
  snap="$DIR/$name-$day.db"
  python3 - "$src" "$snap" <<'PY'
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
if sys.argv[1].endswith("vault.db"):      # восстановленный кассир сначала СТОИТ: в копии нет последних выводов
    dst.execute("INSERT INTO state VALUES ('halt','1') ON CONFLICT(key) DO UPDATE SET value='1'")
    dst.commit()
dst.close()
src.close()
PY
  gzip -f "$snap"
  ls -1t "$DIR"/"$name"-*.db.gz | tail -n +$((KEEP + 1)) | xargs -r rm --
  saved="$saved $name"
done

# 2. вне сервера: один коммит с последними копиями
export GIT_SSH_COMMAND="ssh -i /root/.ssh/overwatch_backup -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
rm -rf "$REPO_DIR" && mkdir -p "$REPO_DIR" && cd "$REPO_DIR"
git init -q -b main
for name in $saved; do
  gpg --batch --yes --trust-model always --recipient-file /root/overwatch/ops/backup-key.pub.asc \
      -o "$name.db.gz.gpg" -e "$DIR/$name-$day.db.gz"
  git add "$name.db.gz.gpg"
done
printf 'Overwatch: последние копии истории флора, статистики, слежек и Vault (%s UTC).\nВосстановление — см. ops/backup-history.sh в репозитории overwatch.\n' "$day" > README.md
git add README.md
git -c user.name="overwatch-backup" -c user.email="backup@overwatch.local" commit -q -m "backup $day"
git push -q -f "$REMOTE" main

echo "$(date -u '+%F %T') ok:$saved"
