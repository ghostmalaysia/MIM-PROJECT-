#!/bin/sh
set -eu
BASE_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$BASE_DIR"
npm install
if [ ! -d android ]; then
  npx cap add android
fi
npx cap sync android
printf '%s\n' "Android project ready: open android/ in Android Studio and run assembleDebug."
