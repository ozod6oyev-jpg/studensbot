#!/usr/bin/env bash
# Daftar botni serverga o'rnatish yoki yangilash (root sifatida):
#
#   sudo deploy/install.sh            # manba — shu repozitoriya (main branch)
#   sudo deploy/install.sh <git-url>  # boshqa manba
#
# Joylar:
#   /opt/daftar          kod (git checkout) + .venv + .uv (Python va kesh)
#   /opt/daftar/.env     maxfiy kalitlar (qo'lda yaratiladi, chmod 600)
#   /var/lib/daftar      ma'lumotlar (SQLite) va backup/
#
# Skript takroran ishga tushirilsa — kodni yangilaydi, bog'liqliklarni moslaydi va botni qayta ishga tushiradi.
set -euo pipefail

SRC="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
APP=/opt/daftar
DATA=/var/lib/daftar
USER_NAME=daftar
UV=/usr/local/bin/uv

say() { printf '[daftar] %s\n' "$1"; }

[ "$(id -u)" -eq 0 ] || { echo "root sifatida ishga tushiring: sudo $0"; exit 1; }
[ -x "$UV" ] || { echo "$UV topilmadi — uv ni o'rnating: https://docs.astral.sh/uv/ (binarni $UV ga nusxalang)"; exit 1; }
dpkg -s libegl1 >/dev/null 2>&1 || { say "libegl1 o'rnatilmoqda (Skia uchun)"; apt-get install -y -q libegl1; }

id -u "$USER_NAME" >/dev/null 2>&1 || useradd --system --home-dir "$DATA" --shell /usr/sbin/nologin "$USER_NAME"
install -d -o "$USER_NAME" -g "$USER_NAME" -m 700 "$DATA" "$DATA/backup" "$DATA/cache"

if [ -d "$APP/.git" ]; then
  say "kod yangilanmoqda"
  git -c safe.directory="$APP" -C "$APP" pull --ff-only
else
  say "kod yuklanmoqda: $SRC"
  git clone --branch main "$SRC" "$APP"
fi
chown -R "$USER_NAME:$USER_NAME" "$APP"

say "Python muhiti (uv sync)"
runuser -u "$USER_NAME" -- env \
  UV_PYTHON_INSTALL_DIR="$APP/.uv/python" UV_CACHE_DIR="$APP/.uv/cache" \
  "$UV" sync --frozen --no-dev --project "$APP"

[ -f "$APP/.env" ] || { echo "$APP/.env yo'q — TELEGRAM_BOT_TOKEN va ALLOWED_CHAT_IDS bilan yarating (chmod 600)"; exit 1; }
chown "$USER_NAME:$USER_NAME" "$APP/.env"
chmod 600 "$APP/.env"

install -m 644 "$APP/deploy/daftar-bot.service" /etc/systemd/system/daftar-bot.service
systemctl daemon-reload
systemctl enable daftar-bot.service >/dev/null
systemctl restart daftar-bot.service
say "tayyor: systemctl status daftar-bot  •  journalctl -u daftar-bot -f"
