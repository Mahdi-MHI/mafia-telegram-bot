#!/bin/bash
# نصب ربات روی سرور لینوکس (Ubuntu/Debian) به‌صورت سرویس دائمی.
# اجرا با root:  bash setup-server.sh
# برای به‌روزرسانی هم همین را دوباره اجرا کنید (آخرین نسخه را از گیت‌هاب می‌گیرد).
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
SERVICE=mafia-bot
BOT_USER=mafiabot

if [ "$(id -u)" -ne 0 ]; then echo "با root اجرا کنید: sudo bash setup-server.sh"; exit 1; fi

echo "== نصب پایتون =="
apt-get update -y -qq
apt-get install -y -qq python3 python3-venv git

if [ -d "$DIR/.git" ]; then
  echo "== گرفتن آخرین نسخه از گیت‌هاب =="
  git -c safe.directory="$DIR" -C "$DIR" pull --ff-only
fi

echo "== نصب کتابخانه‌ها =="
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install -q --disable-pip-version-check -r "$DIR/requirements.txt"

if [ ! -f "$DIR/.env" ]; then
  read -r -p "توکن ربات (از BotFather) را وارد کنید: " token
  echo "BOT_TOKEN=$token" > "$DIR/.env"
fi

id "$BOT_USER" >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin "$BOT_USER"
chown -R "$BOT_USER" "$DIR"
chmod 600 "$DIR/.env"

echo "== ساخت سرویس دائمی =="
cat > /etc/systemd/system/$SERVICE.service <<UNIT
[Unit]
Description=Mafia Telegram bot
After=network-online.target
Wants=network-online.target

[Service]
User=$BOT_USER
WorkingDirectory=$DIR
ExecStart=$DIR/.venv/bin/python $DIR/bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

echo "== به‌روزرسانی خودکار (هر ۵ دقیقه از گیت‌هاب) =="
cat > /etc/systemd/system/$SERVICE-update.service <<UNIT
[Unit]
Description=Update Mafia Telegram bot from GitHub

[Service]
Type=oneshot
Environment=BOT_USER=$BOT_USER
ExecStart=/bin/bash $DIR/update.sh
UNIT

cat > /etc/systemd/system/$SERVICE-update.timer <<UNIT
[Unit]
Description=Check GitHub for bot updates every 5 minutes

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable $SERVICE >/dev/null
if [ -d "$DIR/.git" ]; then systemctl enable --now $SERVICE-update.timer >/dev/null; fi
systemctl restart $SERVICE
sleep 3
systemctl --no-pager --lines=5 status $SERVICE || true
echo
echo "✅ ربات به‌صورت دائمی روشن شد (با ری‌استارت سرور هم خودش بالا می‌آید)."
echo "دیدن لاگ:   journalctl -u $SERVICE -f"
echo "ری‌استارت:  systemctl restart $SERVICE"
echo "لاگ آپدیت:  journalctl -u $SERVICE-update"
