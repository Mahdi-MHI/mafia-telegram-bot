#!/bin/bash
# اجرای ربات روی مک: بار اول همه‌چیز نصب می‌شود و توکن یک‌بار پرسیده می‌شود.
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null; then
  echo "پایتون نصب نیست. از python.org نصبش کنید و دوباره اجرا کنید."; exit 1
fi
if [ ! -d .venv ]; then
  echo "نصب بار اول (یک دقیقه طول می‌کشد)..."
  python3 -m venv .venv || exit 1
fi
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt || exit 1

if [ ! -f .env ]; then
  read -r -p "توکن ربات (از BotFather) را وارد کنید: " token
  echo "BOT_TOKEN=$token" > .env
  chmod 600 .env
fi

echo "ربات در حال اجراست. برای خاموش کردن: Control+C"
# caffeinate نمی‌گذارد مک تا وقتی ربات روشن است به خواب برود
caffeinate -i .venv/bin/python bot.py
