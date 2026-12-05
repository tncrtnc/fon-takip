#!/usr/bin/env bash
#
# One-shot setup for fon-takip on Ubuntu (Acer).
# Run ON the Acer:
#   cd ~/fon-takip && bash deploy/setup-ubuntu.sh
#
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
SERVICE_USER="$(id -un)"
cd "$DIR"

echo "==> fon-takip : $DIR"
echo "==> User      : $SERVICE_USER"

echo "==> Installing system packages…"
if ! python3 -m venv --help >/dev/null 2>&1; then
  echo "python3-venv yok. Acer'da bir kez: sudo apt-get install -y python3-venv python3-pip"
  exit 1
fi
echo "    python3-venv hazır, apt atlandı (sudo yok)."

echo "==> Creating virtualenv (.venv)…"
if [[ ! -x "$DIR/.venv/bin/python3" ]]; then
  python3 -m venv "$DIR/.venv"
fi
"$DIR/.venv/bin/pip" install -q --upgrade pip
"$DIR/.venv/bin/pip" install -q -r "$DIR/requirements.txt"

if [[ ! -f "$DIR/.env" ]]; then
  cp "$DIR/.env.example" "$DIR/.env"
  # HL botunun Telegram'ını varsa sessizce kopyala (değerleri ekrana basma)
    HL_ENV="/home/${SERVICE_USER}/HL/.env"
    if [[ -f "$HL_ENV" ]]; then
      tok="$(grep -E '^(TELEGRAM_BOT_TOKEN|TELEGRAM_TOKEN)=' "$HL_ENV" | head -1 | cut -d= -f2- || true)"
      chat="$(grep -E '^TELEGRAM_CHAT_ID=' "$HL_ENV" | head -1 | cut -d= -f2- || true)"
      if [[ -n "${tok}" ]]; then
        printf 'TELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=%s\n' "$tok" "$chat" > "$DIR/.env"
        echo "    Telegram bilgisi HL .env'den alındı."
    else
      echo "    .env boş bırakıldı — token yoksa alarmlar log'a yazılır."
    fi
  else
    echo "    .env oluşturuldu. Token yoksa alarmlar log'a yazılır."
  fi
  chmod 600 "$DIR/.env"
fi

if ! grep -q '^PANEL_PORT=' "$DIR/.env" 2>/dev/null; then
  printf '\nPANEL_HOST=0.0.0.0\nPANEL_PORT=5052\n' >> "$DIR/.env"
fi
if ! grep -q '^PANEL_API_KEY=.\+' "$DIR/.env" 2>/dev/null; then
  KEY="$(openssl rand -hex 24)"
  printf '\nPANEL_API_KEY=%s\n' "$KEY" >> "$DIR/.env"
  echo "    PANEL_API_KEY üretildi — iPhone Ayar’a yazın:"
  echo "    $KEY"
fi

echo "==> Installing scheduler (user systemd veya cron)…"
mkdir -p "$HOME/.config/systemd/user"
sed -e "s#/home/tunc/fon-takip#${DIR}#g" \
    -e "s#^User=.*#User=${SERVICE_USER}#" \
    "$DIR/deploy/fon-takip.service" > "$HOME/.config/systemd/user/fon-takip.service"
# User unit'te User= satırı gerekmez; kaldır.
sed -i '/^User=/d' "$HOME/.config/systemd/user/fon-takip.service"
cp "$DIR/deploy/fon-takip.timer" "$HOME/.config/systemd/user/fon-takip.timer"

if loginctl enable-linger "$SERVICE_USER" 2>/dev/null; then
  echo "    linger açıldı — oturum kapalıyken de timer çalışır."
fi

if systemctl --user daemon-reload 2>/dev/null \
   && systemctl --user enable --now fon-takip.timer 2>/dev/null; then
  echo "    systemd --user timer kuruldu."
  sed -e "s#/home/tunc/fon-takip#${DIR}#g" \
    "$DIR/deploy/fon-yorum.service" > "$HOME/.config/systemd/user/fon-yorum.service"
  sed -i '/^User=/d' "$HOME/.config/systemd/user/fon-yorum.service"
  cp "$DIR/deploy/fon-yorum.timer" "$HOME/.config/systemd/user/fon-yorum.timer"
  systemctl --user daemon-reload 2>/dev/null || true
  systemctl --user enable --now fon-yorum.timer 2>/dev/null || true
  systemctl --user list-timers fon-takip.timer fon-yorum.timer || true
else
  echo "    user systemd olmadı — crontab'a yazılıyor (07:00 ve 17:00 UTC = 10:00 ve 20:00 TSİ, her gün)."
  tmpcron="$(mktemp)"
  crontab -l 2>/dev/null | grep -v 'fon_takip.py' > "$tmpcron" || true
  echo "0 7 * * * cd ${DIR} && ${DIR}/.venv/bin/python3 ${DIR}/fon_takip.py kontrol >> ${DIR}/fon_takip.log 2>&1" >> "$tmpcron"
  echo "0 17 * * * cd ${DIR} && ${DIR}/.venv/bin/python3 ${DIR}/fon_takip.py kontrol >> ${DIR}/fon_takip.log 2>&1" >> "$tmpcron"
  crontab "$tmpcron"
  rm -f "$tmpcron"
  echo "    crontab:"
  crontab -l | grep fon_takip || true
fi

echo "==> Installing panel service…"
sed -e "s#/home/tunc/fon-takip#${DIR}#g" \
    "$DIR/deploy/fon-panel.service" > "$HOME/.config/systemd/user/fon-panel.service"
if systemctl --user daemon-reload 2>/dev/null \
   && systemctl --user enable --now fon-panel.service 2>/dev/null; then
  echo "    panel servisi açıldı."
else
  echo "    panel servisi kurulamadı — elle: $DIR/.venv/bin/python3 $DIR/panel.py"
fi

echo "==> Installing daily backup timer…"
chmod +x "$DIR/deploy/yedekle.sh"
sed -e "s#/home/tunc/fon-takip#${DIR}#g" \
    "$DIR/deploy/fon-yedek.service" > "$HOME/.config/systemd/user/fon-yedek.service"
sed -i '/^User=/d' "$HOME/.config/systemd/user/fon-yedek.service"
cp "$DIR/deploy/fon-yedek.timer" "$HOME/.config/systemd/user/fon-yedek.timer"
if systemctl --user daemon-reload 2>/dev/null \
   && systemctl --user enable --now fon-yedek.timer 2>/dev/null; then
  echo "    günlük yedek timer kuruldu (21:00 UTC = 00:00 TSİ)."
  systemctl --user list-timers fon-yedek.timer || true
else
  echo "    user systemd olmadı — crontab'a yazılıyor (21:00 UTC = 00:00 TSİ)."
  tmpcron="$(mktemp)"
  crontab -l 2>/dev/null | grep -v 'yedekle.sh' > "$tmpcron" || true
  echo "0 21 * * * /bin/bash ${DIR}/deploy/yedekle.sh" >> "$tmpcron"
  crontab "$tmpcron"
  rm -f "$tmpcron"
fi


echo
echo "==> Tests…"
"$DIR/.venv/bin/python3" -m pytest tests/ -q

echo
echo "==> Done."
systemctl --no-pager list-timers fon-takip.timer || true
echo
echo "Elle çalıştır:  $DIR/.venv/bin/python3 $DIR/fon_takip.py rapor"
echo "Panel:          http://<acer-ip>:5052"
echo "Log:            tail -f $DIR/fon_takip.log $DIR/panel.log"
echo "Zamanlama:      her gün 07:00 ve 17:00 UTC = 10:00 ve 20:00 TSİ"
