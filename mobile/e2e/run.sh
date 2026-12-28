#!/usr/bin/env bash
# Runs on the CI machine with an emulator up, whose camera plays a clip of road photos (road-video.sh).
# A new driver signs up, records online, then offline, closes the app, and reconnects.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out
walk=
finish() {
  [ -z "$walk" ] || kill "$walk" 2> /dev/null || true # left running, it would hold up the CI step
  adb exec-out screencap -p > out/last.png || true
  find "$HOME/.maestro/tests" . -name "[1-9]-*.png" -exec cp -n {} out/ \; 2> /dev/null || true
  adb logcat -d -s ReactNativeJS:V AndroidRuntime:E ActivityManager:E > out/log.txt || true
}
trap finish EXIT
ask() { psql "$PSQL_URL" -Atc "$1"; }
check() { # check "what" "sql that must give t"
  if [ "$(ask "$2")" = t ]; then echo "ok: $1"; else echo "::error::$1"; exit 1; fi
}

# Android's own home screen can stall on a slow machine and cover the app with a dialog.
# If our app crashes or hangs, the steps below still fail, and out/log.txt says why.
adb shell settings put global hide_error_dialogs 1
adb install -r "$RUNNER_TEMP/app.apk"
for _ in $(seq 24); do # wait until the start-up work has calmed down
  load=$(adb shell cat /proc/loadavg | cut -d. -f1)
  [ "$load" -lt 4 ] && break
  sleep 5
done
echo "load after start: $load"

# A drive north through Adyar at 5 m/s, one position a second
(for i in $(seq 0 1800); do
  adb emu geo fix 80.2574 "$(awk "BEGIN { printf \"%.6f\", 13.0067 + $i * 0.000045 }")" > /dev/null 2>&1 || true
  sleep 1
done) > /dev/null 2>&1 &
walk=$!

maestro test -e EMAIL="driver-$RANDOM$RANDOM@example.com" 1-online.yaml
ask "select status, n from (select result ->> 'status' as status, count(*) as n from processed_frames group by 1) x"
check "the camera's pictures became a complaint" "select count(*) >= 1 from complaints"
check "complaints lie on the road that was driven" \
  "select bool_and(abs(longitude - 80.2574) < 0.0001 and latitude between 13.0066 and 13.05 and gps_accuracy <= 30) from complaints"

adb shell cmd connectivity airplane-mode enable
sleep 5
off=$(date -u +%FT%TZ)
maestro test 2-offline.yaml
check "nothing arrived while offline" "select count(*) = 0 from processed_frames where created_at > '$off'"
back=$(date -u +%FT%TZ)

adb shell cmd connectivity airplane-mode disable
maestro test 3-reconnect.yaml
check "the offline pictures arrived" "select count(*) >= 5 from processed_frames where created_at > '$back'"
check "offline detections kept the time and place of the picture" \
  "select count(*) >= 1 and bool_and(detected_at between '$off' and '$back' and gps_fixed_at between '$off' and '$back'
     and abs(longitude - 80.2574) < 0.0001) from detections where created_at > '$back'"
check "the offline drive has its own start and end" \
  "select count(*) = 1 from monitoring_sessions where source_type = 'vehicle' and session_status = 'ended' and started_at > '$off' and ended_at < '$back'"
ask "select complaint_number, severity, round(confidence::numeric, 2), latitude, detection_count from complaints order by 1"

# A photo and a short video from the gallery, sent on purpose
ffmpeg -v error -y -ss 1 -t 5 -i "$RUNNER_TEMP/road.mp4" -c:v libx264 -preset veryfast "$RUNNER_TEMP/clip.mp4"
ffmpeg -v error -y -ss 2 -i "$RUNNER_TEMP/road.mp4" -frames:v 1 "$RUNNER_TEMP/still.jpg"
adb push "$RUNNER_TEMP/still.jpg" /sdcard/Pictures/still.jpg
adb push "$RUNNER_TEMP/clip.mp4" /sdcard/Movies/clip.mp4
adb shell content call --method scan_volume --uri content://media --arg external_primary
maestro test 4-report.yaml
check "the photo and the video arrived, six pictures of the video" \
  "select array_agg(frames_processed order by started_at) = '{1,6}' from monitoring_sessions where device_identifier = 'phone-app'"
check "both belong to a complaint on the road that was driven" \
  "select count(distinct s.id) = 2 and bool_and(d.complaint_id is not null and abs(d.longitude - 80.2574) < 0.0001)
     from detections d join monitoring_sessions s on s.id = d.session_id where s.device_identifier = 'phone-app'"
