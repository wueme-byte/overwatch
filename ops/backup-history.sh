#!/bin/sh
# Ежедневная резервная копия истории флора (history.py → data/history.db).
#
# Две копии:
#   1. на сервере: /root/backups/history/history-ГГГГ-ММ-ДД.db.gz, последние KEEP дней —
#      если файл испортился или код записал мусор, можно вернуться на нужный день;
#   2. вне сервера: приватный GitHub wueme-byte/overwatch-backups, файл history.db.gz —
#      на случай потери сервера. Там всегда ОДИН коммит с последней копией (ветка
#      перезаписывается), иначе репозиторий рос бы на полную копию каждый день.
#      Пушит ключ /root/.ssh/overwatch_backup (deploy key только этого репозитория).
#
# Копия снимается через sqlite backup API — целая, даже если API в этот момент пишет.
#
# Запуск: cron /etc/cron.d/overwatch-backup (ops/overwatch-backup.cron), лог /var/log/overwatch-backup.log
#
# Восстановление:
#   cd /root/overwatch && docker compose stop api
#   gunzip -c /root/backups/history/history-ГГГГ-ММ-ДД.db.gz > data/history.db   # или history.db.gz из GitHub
#   chown 1000:1000 data/history.db && docker compose start api
set -eu

SRC=/root/overwatch/data/history.db
DIR=/root/backups/history
REPO_DIR=/root/backups/overwatch-backups
REMOTE=git@github.com:wueme-byte/overwatch-backups.git
KEEP=14

day=$(date -u +%F)
snap="$DIR/history-$day.db"
mkdir -p "$DIR"

# 1. целая копия + сжатие
python3 - "$SRC" "$snap" <<'EOF'
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close()
src.close()
EOF
gzip -f "$snap"
ls -1t "$DIR"/history-*.db.gz | tail -n +$((KEEP + 1)) | xargs -r rm --

# 2. вне сервера: один коммит с последней копией
export GIT_SSH_COMMAND="ssh -i /root/.ssh/overwatch_backup -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
rm -rf "$REPO_DIR" && mkdir -p "$REPO_DIR" && cd "$REPO_DIR"
git init -q -b main
cp "$snap.gz" history.db.gz
printf 'Overwatch: последняя копия истории флора (%s UTC).\nВосстановление — см. ops/backup-history.sh в репозитории overwatch.\n' "$day" > README.md
git add history.db.gz README.md
git -c user.name="overwatch-backup" -c user.email="backup@overwatch.local" commit -q -m "history $day"
git push -q -f "$REMOTE" main

echo "$(date -u '+%F %T') ok $(du -h "$snap.gz" | cut -f1)"
