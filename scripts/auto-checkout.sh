#!/bin/sh
# MIM ATTENDENCE - auto checkout 17:30; jalankan sekali/hari via cron/systemd/task scheduler.
# NOT auto-production; OT hanya suggested; admin approve ot.csv; no secrets.
set -eu
BASE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
DATA_DIR=${MIM_ATTENDENCE_DATA:-$BASE_DIR/data}
DAY=${1:-$(date +%F)}
AT=${2:-17:30}
if [ -x "$BASE_DIR/.venv/bin/python" ]; then PY=$BASE_DIR/.venv/bin/python; else PY=python3; fi
MIM_ATTENDENCE_DATA="$DATA_DIR" "$PY" - "$DATA_DIR" "$DAY" "$AT" <<'PY'
import json, sys
import tracking
data_dir, day, at = sys.argv[1], sys.argv[2], sys.argv[3]
print(json.dumps(tracking.apply_auto_checkout(data_dir, day, at)))
PY
