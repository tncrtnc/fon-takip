#!/usr/bin/env bash
#
# Acer'da günlük Fon Takip yedeği.
# Canlı kopya ~/fon-takip → ~/yedek/fon/{current, daily/YYYY-MM-DD}
# Mac'te yedek tutulmaz. .env (token) yedeğe alınmaz.
#
set -euo pipefail

SRC="${FON_SRC:-$HOME/fon-takip}"
ROOT="${FON_YEDEK_ROOT:-$HOME/yedek/fon}"
RETENTION_DAYS="${FON_YEDEK_RETENTION_DAYS:-14}"
TODAY="$(date +%Y-%m-%d)"
CURRENT="${ROOT}/current"
DAILY="${ROOT}/daily/${TODAY}"
LOG="${ROOT}/yedek.log"

if [[ ! -d "$SRC" ]]; then
  echo "Kaynak yok: $SRC" >&2
  exit 1
fi

mkdir -p "$ROOT/daily" "$CURRENT"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG"
}

EXCLUDES=(
  --exclude='.venv/'
  --exclude='venv/'
  --exclude='__pycache__/'
  --exclude='.pytest_cache/'
  --exclude='.env'
  --exclude='*.log'
  --exclude='Users/'
)

log "Yedek başlıyor: ${SRC} → current"

rsync -a --delete "${EXCLUDES[@]}" "$SRC/" "$CURRENT/"

PREV=""
if [[ -d "${ROOT}/daily" ]]; then
  PREV="$(ls -1 "${ROOT}/daily" 2>/dev/null | sort | grep -v "^${TODAY}$" | tail -1 || true)"
fi

mkdir -p "$DAILY"
if [[ -n "$PREV" && -d "${ROOT}/daily/${PREV}" ]]; then
  log "Günlük kopya: daily/${TODAY} (önceki: ${PREV}, hardlink)"
  rsync -a --link-dest="${ROOT}/daily/${PREV}" "$CURRENT/" "$DAILY/"
else
  log "Günlük kopya: daily/${TODAY} (ilk)"
  rsync -a "$CURRENT/" "$DAILY/"
fi

CUTOFF="$(date -d "-${RETENTION_DAYS} days" +%Y-%m-%d 2>/dev/null || date -v-"${RETENTION_DAYS}"d +%Y-%m-%d)"
for dir in "${ROOT}/daily"/*; do
  [[ -d "$dir" ]] || continue
  name="$(basename "$dir")"
  [[ "$name" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || continue
  if [[ "$name" < "$CUTOFF" ]]; then
    log "Eski silindi: daily/${name}"
    rm -rf "$dir"
  fi
done

cat > "${ROOT}/GERI-YUKLE.txt" <<EOF
Fon Takip — Acer günlük yedek
=============================
Canlı kopya:  ~/fon-takip     (her push üzerine yazılır, yedek DEĞİL)
Yedek kökü:   ~/yedek/fon/

current/              En son yedek (bugünün hali).
daily/YYYY-MM-DD/     O güne ait anlık görüntü. ${RETENTION_DAYS} gün saklanır.
depo.git              Mac Desktop/fon git geçmişi (ayrı kanal).
fon-*.bundle          Eski tek dosyalık git kopyası.

Geri almak
----------
  rsync -a ~/yedek/fon/current/ ~/fon-takip/
  cd ~/fon-takip && bash deploy/setup-ubuntu.sh

Belirli bir güne dönmek
-----------------------
  rsync -a --delete ~/yedek/fon/daily/YYYY-MM-DD/ ~/fon-takip/
  (.venv ve .env current'ta yoktur; setup-ubuntu.sh yeniden üretir / HL'den alır.)

Yedekte OLMAYANLAR
------------------
.env (Telegram / panel anahtarı)  → Acer'da ~/fon-takip/.env ve ~/HL/.env
.venv/                            → setup-ubuntu.sh kurar
*.log                             → yeniden yazılır

Timer: her gün 21:00 UTC = 00:00 TSİ (fon-yedek.timer)
Elle:  bash ~/fon-takip/deploy/yedekle.sh
EOF

log "Bitti. current + daily/${TODAY}, saklama ${RETENTION_DAYS} gün"
ls -ld "$CURRENT" "$DAILY" | tee -a "$LOG"
