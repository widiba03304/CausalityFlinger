#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
: "${ANDROID_AVD_HOME:?}" "${ANDROID_USER_HOME:?}" "${CAUSALITY_WORLD_SLOT:?}"
export TMPDIR="${TMPDIR:-${ANDROID_AVD_HOME%/avd}/tmp}"
exec >"${ANDROID_AVD_HOME%/avd}/emulator.log" 2>&1
mkdir -p "$ANDROID_AVD_HOME" "$ANDROID_USER_HOME" "$TMPDIR"
unset ANDROID_PRODUCT_OUT ANDROID_BUILD_TOP
adb start-server
exec emulator -avd AndroidWorldAvd -port 5554 -grpc 8554 -no-window -no-audio \
    -no-snapshot -no-metrics -no-boot-anim -gpu swiftshader_indirect -accel on
