#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
: "${AVD_NAME:=Pixel_8_Pro_API_35}"
export ANDROID_SERIAL=emulator-5554
mkdir -p "$ROOT/artifacts"
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
  echo 'KVM 접근 불가: Linux 호스트에서 컨테이너에 --device=/dev/kvm을 전달하세요.' >&2
  exit 1
fi
bash "$ROOT/scripts/create-avd.sh"
adb start-server
if ! adb devices | awk '{print $1}' | grep -qx "$ANDROID_SERIAL"; then
  nohup emulator -avd "$AVD_NAME" -port 5554 -no-window -no-audio \
    -no-boot-anim -no-snapshot -gpu swiftshader_indirect -accel on \
    >"$ROOT/artifacts/emulator.log" 2>&1 </dev/null &
  echo $! > /tmp/causality-emulator.pid
fi
deadline=$((SECONDS + 300))
until [[ "$(adb -s "$ANDROID_SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]]; do
  if (( SECONDS >= deadline )); then
    tail -80 "$ROOT/artifacts/emulator.log"
    echo 'Emulator boot timed out' >&2
    exit 1
  fi
  sleep 2
done
actual_avd=$(adb -s "$ANDROID_SERIAL" emu avd name | head -1 | tr -d '\r')
[[ "$actual_avd" == "$AVD_NAME" ]] || { echo "Unexpected AVD: $actual_avd" >&2; exit 1; }
adb -s "$ANDROID_SERIAL" shell input keyevent 82
for setting in window_animation_scale transition_animation_scale animator_duration_scale; do
  adb -s "$ANDROID_SERIAL" shell settings put global "$setting" 0
done
echo "Ready: $AVD_NAME ($ANDROID_SERIAL)"
