#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
# Default is a read-only preflight. Actual flashing requires explicit flags.
set -euo pipefail
usage() { echo "Usage: $0 SERIAL PRODUCT_OUT [--execute --erase-user-data --baseline-reviewed]" >&2; exit 1; }
[[ $# -ge 2 ]] || usage
serial=$1
out=$(realpath "$2")
shift 2
execute=false; erase=false; reviewed=false
for arg in "$@"; do
  case "$arg" in
    --execute) execute=true ;;
    --erase-user-data) erase=true ;;
    --baseline-reviewed) reviewed=true ;;
    *) usage ;;
  esac
done
[[ -n "$serial" && "$serial" != -* && "$serial" != emulator-* ]] || { echo 'Specify a physical device serial.' >&2; exit 1; }
python3 - "$out" <<'PY'
import json, pathlib, sys
out=pathlib.Path(sys.argv[1])
meta=json.loads((out/'causality-build.json').read_text())
if meta.get('product') != 'aosp_husky':
    raise SystemExit('Only aosp_husky build output is accepted; emulator images cannot be flashed.')
for name in ['android-info.txt','boot.img','system.img','vendor.img']:
    if not (out/name).is_file(): raise SystemExit(f'Missing image: {name}')
print(f"Build: {meta['product']} / {meta['build_id']}")
PY
command -v fastboot >/dev/null || { echo 'Install Android platform-tools (fastboot).' >&2; exit 1; }
fastboot devices | awk '{print $1}' | grep -Fxq -- "$serial" || { echo 'Device not found in fastboot mode.' >&2; exit 1; }
getvar() {
  fastboot -s "$serial" getvar "$1" 2>&1 |
    awk -v key="$1:" '$1 == key {print $2} $1 == "(bootloader)" && $2 == key {print $3}' |
    tr -d '\r' | head -1
}
device_product=$(getvar product)
[[ "$device_product" == husky ]] || { echo "Wrong device: $device_product (expected husky)." >&2; exit 1; }
unlocked=$(getvar unlocked)
[[ "$unlocked" == yes ]] || { echo 'Bootloader must already be unlocked. This script does not unlock it.' >&2; exit 1; }
fastboot -s "$serial" getvar version-bootloader 2>&1
fastboot -s "$serial" getvar version-baseband 2>&1
echo 'Plan: ANDROID_PRODUCT_OUT=<verified output> fastboot -s <serial> flashall -w'
echo 'This erases phone data. Firmware/rollback compatibility must be reviewed before execution.'
if ! "$execute"; then
  echo 'Preflight only. No partitions were written.'
  exit 0
fi
"$erase" && "$reviewed" || { echo 'Execution requires --erase-user-data and --baseline-reviewed.' >&2; exit 1; }
export ANDROID_PRODUCT_OUT="$out"
fastboot -s "$serial" flashall -w
