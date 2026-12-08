#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export ANDROID_AVD_HOME="$ROOT/benchmarks/runtime/avd"
export ANDROID_USER_HOME="$ROOT/benchmarks/runtime/android-user"
export TMPDIR="$ROOT/benchmarks/runtime/tmp"
mkdir -p "$ANDROID_AVD_HOME" "$ANDROID_USER_HOME" "$TMPDIR" "$ROOT/artifacts/gui-benchmarks"
exec 9>"$ROOT/benchmarks/runtime/emulator-start.lock"
flock -n 9 || exit 0
unset ANDROID_PRODUCT_OUT ANDROID_BUILD_TOP
if [[ ! -f "$ANDROID_AVD_HOME/AndroidWorldAvd.avd/config.ini" ]]; then
    echo no | avdmanager create avd --name AndroidWorldAvd --device pixel_6 \
        --package 'system-images;android-33;google_apis;x86_64'
fi
python3 - "$ANDROID_AVD_HOME/AndroidWorldAvd.avd/config.ini" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);c=dict(line.split('=',1) for line in p.read_text().splitlines() if '=' in line)
c.update({'hw.ramSize':'4096','hw.cpu.ncore':'4','hw.keyboard':'yes','disk.dataPartition.size':'12G','showDeviceFrame':'no'})
p.write_text(''.join(f'{key}={value}\n' for key,value in c.items()))
PY
adb start-server
exec emulator -avd AndroidWorldAvd -port 5554 -grpc 8554 -no-window -no-audio \
    -no-snapshot -no-metrics -no-boot-anim -gpu swiftshader_indirect -accel on \
    >"$ROOT/artifacts/gui-benchmarks/emulator.log" 2>&1
