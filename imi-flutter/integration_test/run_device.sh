#!/usr/bin/env bash
# Runs integration_test/app_test.dart on the connected tablet and plays the host's part (HOME for the auto-lock check, the wifi
# switch-off for the offline check, scheduled ON THE DEVICE so it always comes back), then pulls the screenshots.
#   bash integration_test/run_device.sh full landscape
#   bash integration_test/run_device.sh sizes portrait
#   bash integration_test/run_device.sh offline landscape
set -u
MODE="${1:-full}"
SIZE="${2:-landscape}"
S="${SERIAL:-adb-HA2D3SQY-TtGkW4._adb-tls-connect._tcp}"
PKG=za.co.fsapty.imi_inspector
FLUTTER="${FLUTTER:-/c/Users/Ethan/flutter/bin/flutter}"
OUT="${OUT:-$(pwd)/build/it}"
mkdir -p "$OUT"
LOG="$OUT/${SIZE}_${MODE}.log"
cd "$(dirname "$0")/.."

export IMI_QA_SCREENSHOTS=1
"$FLUTTER" test integration_test/app_test.dart -d "$S" --dart-define=IT_MODE="$MODE" --dart-define=IT_SIZE="$SIZE" >"$LOG" 2>&1 &
FT=$!
home=0; off=0
while kill -0 "$FT" 2>/dev/null; do
  if [ $home = 0 ] && grep -q "IT_MARKER HOME_NOW" "$LOG"; then
    home=1
    echo "[host] HOME, wait 65 s, reopen"
    ( adb -s "$S" shell input keyevent KEYCODE_HOME; sleep 65; adb -s "$S" shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null ) &
  fi
  if [ $off = 0 ] && grep -q "IT_MARKER OFFLINE_NOW" "$LOG"; then
    off=1
    echo "[host] wifi off for 40 s (scheduled on the device; a second enable at 150 s as a safety net)"
    adb -s "$S" shell "setsid nohup sh -c 'sleep 2; svc wifi disable; sleep 40; svc wifi enable' >/dev/null 2>&1 </dev/null & setsid nohup sh -c 'sleep 150; svc wifi enable' >/dev/null 2>&1 </dev/null &"
  fi
  # The app is uninstalled when flutter test ends: pull each screenshot as soon as it is announced.
  for f in $(grep -o "SHOT [A-Za-z0-9_.-]*png" "$LOG" | awk '{print $2}'); do
    [ -s "$OUT/$f" ] || adb -s "$S" exec-out run-as "$PKG" cat "app_flutter/it/$f" >"$OUT/$f" 2>/dev/null
  done
  sleep 1
done
wait "$FT"; RC=$?
echo "[host] flutter test exit $RC"
grep -E "IT_RESULT|IT_FLUTTER_ERROR" "$LOG" | sed 's/^I\/flutter ([ 0-9]*): //' | sort -u | head -200
adb -s "$S" exec-out run-as "$PKG" cat "app_flutter/it/${SIZE}_result.txt" >"$OUT/${SIZE}_${MODE}_result.txt" 2>/dev/null
echo "[host] screenshots in $OUT: $(ls "$OUT" | grep -c "^${SIZE}_.*png")"
exit $RC
