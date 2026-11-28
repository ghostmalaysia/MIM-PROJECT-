#!/usr/bin/env bash
# Smoke test untuk server MIM di Termux. Guna data sementara; tak sentuh data sebenar.
set -u

DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
PORT="${MIM_TEST_PORT:-5055}"
BASE="http://127.0.0.1:$PORT"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/mim-server-test.XXXXXX")
SERVER_PID=""
FAIL=0

cleanup() {
  if [ -n "$SERVER_PID" ]; then kill "$SERVER_PID" 2>/dev/null || true; fi
  rm -rf "$TMP"
}
trap cleanup EXIT INT TERM

if [ -x "$DIR/.venv/bin/python" ]; then
  PY="$DIR/.venv/bin/python"
elif command -v python >/dev/null 2>&1; then
  PY=python
else
  PY=python3
fi

if ! "$PY" -c 'import flask, webauthn' >/dev/null 2>&1; then
  echo "FAIL: flask/webauthn belum ada. Jalankan: python -m pip install -r requirements.txt"
  exit 1
fi
if ! command -v curl >/dev/null 2>&1; then
  echo "FAIL: curl belum ada. Jalankan: pkg install curl"
  exit 1
fi

cd "$DIR"
MIM_HOST=127.0.0.1 MIM_PORT="$PORT" MIM_DEBUG=0 MIM_ATTENDENCE_DATA="$TMP/data" \
  "$PY" app.py >"$TMP/server.log" 2>&1 &
SERVER_PID=$!

ready=0
for _ in $(seq 1 40); do
  if curl -fs -o /dev/null --max-time 2 "$BASE/login"; then ready=1; break; fi
  sleep 0.5
done
if [ "$ready" -ne 1 ]; then
  echo "FAIL: server tidak startup. Log:"
  cat "$TMP/server.log"
  exit 1
fi

check() {
  desc=$1 expected=$2 url=$3
  shift 3
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$@" "$url")
  if [ "$code" = "$expected" ]; then
    echo "PASS  $desc ($code)"
  else
    echo "FAIL  $desc (expected $expected, got $code)"
    FAIL=1
  fi
}

ADMIN_JAR="$TMP/admin.cookies"
WORKER_JAR="$TMP/worker.cookies"

check "root tanpa login -> redirect" 302 "$BASE/"
check "halaman login" 200 "$BASE/login"
check "aset CSS" 200 "$BASE/static/app.css"
check "admin tanpa login -> redirect" 302 "$BASE/admin/console"
check "halaman bootstrap admin" 200 "$BASE/admin/bootstrap"
check "cipta admin pertama" 302 "$BASE/admin/bootstrap" \
  -c "$ADMIN_JAR" -X POST \
  --data-urlencode 'username=smoketest' \
  --data-urlencode 'password=TestPass123'
check "admin console selepas login" 200 "$BASE/admin/console" -b "$ADMIN_JAR"
check "tambah akaun pekerja" 200 "$BASE/admin/accounts" \
  -b "$ADMIN_JAR" -X POST \
  --data-urlencode 'action=add' \
  --data-urlencode 'username=workertest' \
  --data-urlencode 'password=TestPass123' \
  --data-urlencode 'role=worker' \
  --data-urlencode 'name=Worker Test'
check "login pekerja" 302 "$BASE/login" \
  -c "$WORKER_JAR" -X POST \
  --data-urlencode 'username=workertest' \
  --data-urlencode 'password=TestPass123'
check "halaman worker" 200 "$BASE/worker" -b "$WORKER_JAR"
check "pekerja tak boleh masuk admin" 403 "$BASE/admin/console" -b "$WORKER_JAR"
check "laporan harian admin" 200 "$BASE/report" -b "$ADMIN_JAR"
check "eksport CSV admin" 200 "$BASE/export.csv" -b "$ADMIN_JAR"

if [ "$FAIL" -eq 0 ]; then
  echo "SEMUA PASS — server OK di Termux."
else
  echo "ADA FAIL — semak $TMP/server.log"
  cat "$TMP/server.log"
fi
exit "$FAIL"
