#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
: "${AVD_NAME:=Pixel_8_Pro_API_35}"
: "${ANDROID_AVD_HOME:=$HOME/.android/avd}"
export ANDROID_AVD_HOME
mkdir -p "$ANDROID_AVD_HOME"
if [[ ! -f "$ANDROID_AVD_HOME/$AVD_NAME.avd/config.ini" ]]; then
  echo no | avdmanager create avd --force --name "$AVD_NAME" \
    --package 'system-images;android-35;google_apis;x86_64' --device pixel_8_pro
fi
python3 - "$ANDROID_AVD_HOME/$AVD_NAME.avd/config.ini" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
config = dict(line.split('=', 1) for line in path.read_text().splitlines() if '=' in line)
config.update({'hw.ramSize': '4096', 'hw.cpu.ncore': '4',
               'hw.keyboard': 'yes', 'disk.dataPartition.size': '6G',
               'hw.lcd.width': '1344', 'hw.lcd.height': '2992',
               'hw.lcd.density': '480', 'showDeviceFrame': 'no'})
path.write_text(''.join(f'{k}={v}\n' for k, v in config.items()))
PY
