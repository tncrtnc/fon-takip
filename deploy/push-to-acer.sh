#!/usr/bin/env bash
#
# Mac → Acer: fon-takip projesini rsync ile kopyala (HL/Poly ile aynı akış).
# Kullanım (Mac'te):
#   bash deploy/push-to-acer.sh              # varsayılan 192.168.1.113
#   bash deploy/push-to-acer.sh 192.168.1.50
#
set -euo pipefail

HOST="${1:-192.168.1.113}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REMOTE="tunc@${HOST}:~/fon-takip/"

echo "==> Kaynak : $ROOT"
echo "==> Hedef  : $REMOTE"
echo

rsync -avz --progress \
  --exclude '.venv/' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude '.pytest_cache/' \
  --exclude '.onbellek/' \
  --exclude '.durum.json' \
  --exclude '.env' \
  --exclude '*.log' \
  --exclude '.git/' \
  --exclude '.cursor/' \
  --exclude '*.png' \
  "$ROOT/" "$REMOTE"

echo
echo "==> Kod kopyalandı."
echo "Acer'da ilk kurulum:"
echo "  ssh tunc@${HOST}"
echo "  cd ~/fon-takip && bash deploy/setup-ubuntu.sh"
echo "Panel: http://${HOST}:5052"
