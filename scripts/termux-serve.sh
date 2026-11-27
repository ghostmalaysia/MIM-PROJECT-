#!/data/data/com.termux/files/usr/bin/bash
set -eu

APP_DIR="${MIM_DIR:-$HOME/MIM-PROJECT-}"
REPO_URL="https://github.com/ghostmalaysia/MIM-PROJECT-.git"
PORT="${MIM_PORT:-5000}"
TUNNEL="${MIM_TUNNEL:-0}"
APP_PID=""

cleanup() {
  if [ -n "$APP_PID" ]; then
    kill "$APP_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

pkg update -y
pkg install -y python git net-tools

termux-setup-storage >/dev/null 2>&1 || true
termux-wake-lock >/dev/null 2>&1 || true

if [ ! -d "$APP_DIR/.git" ]; then
  git clone "$REPO_URL" "$APP_DIR"
else
  git -C "$APP_DIR" pull --ff-only
fi

cd "$APP_DIR"

if [ ! -d .venv ]; then
  python -m venv .venv
fi
. .venv/bin/activate

if ! python -m pip install -r requirements.txt; then
  pkg install -y clang make libffi openssl
  python -m pip install -r requirements.txt
fi

python scripts/make-icons.py >/dev/null 2>&1 || true

if [ "$TUNNEL" = "1" ]; then
  HOST=127.0.0.1
  if ! command -v cloudflared >/dev/null 2>&1; then
    pkg install -y cloudflared
  fi
else
  HOST=0.0.0.0
fi

MIM_HOST="$HOST" MIM_PORT="$PORT" python app.py &
APP_PID=$!

if [ "$TUNNEL" = "1" ]; then
  cloudflared tunnel --url "http://127.0.0.1:$PORT"
else
  echo "Buka: http://<IP-HP>:$PORT"
  ifconfig || true
  wait "$APP_PID"
fi
