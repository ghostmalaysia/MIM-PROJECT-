#!/bin/sh
# MIM ATTENDENCE - jalankan app local.
set -eu
BASE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$BASE_DIR"
if [ -x "$BASE_DIR/.venv/bin/python" ]; then
    exec "$BASE_DIR/.venv/bin/python" app.py
else
    exec python3 app.py
fi
