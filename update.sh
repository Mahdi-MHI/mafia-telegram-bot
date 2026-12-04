#!/bin/bash
# به‌روزرسانی خودکار: اگر نسخه‌ی جدیدی در گیت‌هاب باشد، آن را می‌گیرد و ربات را ری‌استارت می‌کند.
# سرور این را هر ۵ دقیقه اجرا می‌کند (سرویس mafia-bot-update.timer).
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
G="git -c safe.directory=$DIR -C $DIR"
$G fetch -q origin main
[ "$($G rev-parse HEAD)" = "$($G rev-parse origin/main)" ] && exit 0
$G reset -q --hard origin/main
"$DIR/.venv/bin/pip" install -q --disable-pip-version-check -r "$DIR/requirements.txt"
chown -R "${BOT_USER:-mafiabot}" "$DIR"
systemctl restart mafia-bot
echo "updated to $($G rev-parse --short HEAD)"
