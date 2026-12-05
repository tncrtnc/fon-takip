#!/usr/bin/env bash
#
# Cloudflare Tunnel — Acer'da bir kez:
#   bash deploy/setup-tunnel.sh
#
# Önce Cloudflare Zero Trust'ta tünel oluşturup token'ı .env'ye yazın.
# Adımlar script sonunda tekrarlanır.
#
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
BIN="${HOME}/bin/cloudflared"
mkdir -p "${HOME}/bin"

echo "==> cloudflared"
if [[ ! -x "$BIN" ]]; then
  ARCH="$(uname -m)"
  case "$ARCH" in
    x86_64) CF_ARCH=amd64 ;;
    aarch64|arm64) CF_ARCH=arm64 ;;
    *) echo "Desteklenmeyen mimari: $ARCH"; exit 1 ;;
  esac
  URL="https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${CF_ARCH}"
  echo "    indiriliyor: $URL"
  curl -fsSL "$URL" -o "$BIN"
  chmod +x "$BIN"
fi
"$BIN" --version | head -1

if [[ ! -f "$DIR/.env" ]]; then
  echo "Önce panel kurulumu: bash deploy/setup-ubuntu.sh"
  exit 1
fi

if ! grep -q '^PANEL_API_KEY=.\+' "$DIR/.env"; then
  KEY="$(openssl rand -hex 24)"
  printf '\nPANEL_API_KEY=%s\n' "$KEY" >> "$DIR/.env"
  echo "==> PANEL_API_KEY üretildi (iPhone Ayar’a yazın):"
  echo "    $KEY"
else
  echo "==> PANEL_API_KEY .env'de mevcut."
fi

TOKEN="$(grep -E '^CLOUDFLARE_TUNNEL_TOKEN=' "$DIR/.env" | tail -1 | cut -d= -f2- || true)"
UNIT="${HOME}/.config/systemd/user/fon-tunnel.service"
mkdir -p "${HOME}/.config/systemd/user"
sed -e "s#/home/tunc/fon-takip#${DIR}#g" \
    -e "s#/home/tunc/bin/cloudflared#${BIN}#g" \
    "$DIR/deploy/fon-tunnel.service" > "$UNIT"

if [[ -z "$TOKEN" ]]; then
  echo
  echo "Tünel token'ı henüz yok. Cloudflare’da:"
  echo "  1. https://one.dash.cloudflare.com  → Networks → Tunnels → Create"
  echo "  2. Cloudflared seç, tünel adı: fon-takip"
  echo "  3. Install token'ı kopyala (eyJ ile başlar)"
  echo "  4. $DIR/.env içine ekle:"
  echo "       CLOUDFLARE_TUNNEL_TOKEN=eyJ..."
  echo "  5. Public hostname:  https://fon.ALANADINIZ.com  → http://127.0.0.1:5052"
  echo "  6. Bu scripti tekrar çalıştır: bash deploy/setup-tunnel.sh"
  echo
  echo "Kalıcı adres için Cloudflare’a bağlı bir alan adı gerekir (ücretsiz hesap yeter)."
  exit 0
fi

systemctl --user daemon-reload
systemctl --user enable --now fon-tunnel.service
systemctl --user restart fon-panel.service 2>/dev/null || true
echo
echo "==> Tünel servisi açıldı."
systemctl --user --no-pager --full status fon-tunnel.service | head -20 || true
echo
echo "Log: tail -f $DIR/tunnel.log"
echo "iPhone Ayar: tünel HTTPS adresi + PANEL_API_KEY"
