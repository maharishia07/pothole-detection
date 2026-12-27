#!/usr/bin/env bash
# Runs on the CI machine with an emulator up: a new driver signs up, records online, then offline, then reconnects.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out
finish() {
  adb exec-out screencap -p > out/last.png || true
  adb logcat -d -s ReactNativeJS:V AndroidRuntime:E > out/log.txt || true
}
trap finish EXIT

"$ANDROID_HOME/emulator/emulator" -help-camera-back || true
adb install -r "$RUNNER_TEMP/app.apk"

# A slow walk north through Adyar, one position a second
(for i in $(seq 0 900); do
  adb emu geo fix 80.2574 "$(awk "BEGIN { printf \"%.6f\", 13.0067 + $i * 0.00001 }")" > /dev/null 2>&1 || true
  sleep 1
done) &
walk=$!

EMAIL="driver-$RANDOM$RANDOM@example.com"
frames() { psql "$PSQL_URL" -Atc "select count(*) from processed_frames"; }

maestro test -e EMAIL="$EMAIL" 1-online.yaml
online=$(frames)
echo "pictures processed online: $online"
[ "$online" -ge 3 ]

adb shell cmd connectivity airplane-mode enable
sleep 3
maestro test 2-offline.yaml
[ "$(frames)" -le $((online + 12)) ] # what was on its way may still have arrived
before=$(frames)
back=$(date -u +%FT%TZ)

adb shell cmd connectivity airplane-mode disable
maestro test 3-reconnect.yaml
after=$(frames)
echo "pictures processed after reconnecting: $((after - before))"
[ "$((after - before))" -ge 5 ]
kill $walk || true

# The queue really was offline: these reached the server after the connection came back
psql "$PSQL_URL" -c "select source_type, session_status, started_at, ended_at, frames_processed from monitoring_sessions order by started_at"
echo "reconnected at $back"
[ "$(psql "$PSQL_URL" -Atc "select count(*) from monitoring_sessions where session_status = 'ended' and ended_at < '$back'")" -ge 1 ]
