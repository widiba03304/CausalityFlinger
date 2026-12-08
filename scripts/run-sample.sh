#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export ANDROID_SERIAL=emulator-5554
bash "$ROOT/scripts/start-emulator.sh"
cd "$ROOT/sample_app"
flutter pub get
flutter build apk --debug
APK=build/app/outputs/flutter-apk/app-debug.apk
if install_output=$(adb -s "$ANDROID_SERIAL" install -r "$APK" 2>&1); then
  echo "$install_output"
else
  echo "$install_output" >&2
  if [[ "$install_output" == *INSTALL_FAILED_UPDATE_INCOMPATIBLE* ]]; then
    echo 'Debug signing key changed; reinstalling sample app (resets sample data).'
    adb -s "$ANDROID_SERIAL" uninstall com.example.sample_app
    adb -s "$ANDROID_SERIAL" install "$APK"
  else
    exit 1
  fi
fi
adb -s "$ANDROID_SERIAL" shell am force-stop com.example.sample_app
adb -s "$ANDROID_SERIAL" shell am start -W -n com.example.sample_app/.MainActivity
sleep 5
bash "$ROOT/scripts/screenshot.sh" "$ROOT/artifacts/pixel-8-pro-flutter.png"
