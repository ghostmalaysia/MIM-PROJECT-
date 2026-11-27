#!/bin/sh
# MIM ATTENDENCE - backup CSV data (tidak ada secrets; jangan commit data peribadi).
set -eu
BASE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DATA_DIR=${MIM_ATTENDENCE_DATA:-$BASE_DIR/data}
BACKUP_DIR=${MIM_ATTENDENCE_BACKUPS:-$BASE_DIR/backups}
TS=$(date +%Y%m%d-%H%M%S)
mkdir -p "$BACKUP_DIR"
if [ -d "$DATA_DIR" ]; then
    OUT="$BACKUP_DIR/mim-attendence-$TS"
    mkdir -p "$OUT"
    cp -p "$DATA_DIR"/*.csv "$OUT"/ 2>/dev/null || true
    echo "backup -> $OUT"
else
    echo "no data dir: $DATA_DIR" >&2
fi
