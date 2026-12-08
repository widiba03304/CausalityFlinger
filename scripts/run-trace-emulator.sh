#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
# Keep this a named SDK AVD; explicit paths provide the locally built images.
unset ANDROID_PRODUCT_OUT ANDROID_BUILD_TOP
mkdir -p "$ANDROID_AVD_HOME" "$ROOT/aosp-runtime/data"
avd=Pixel_8_Pro_AOSP_Trace
if [[ ! -f "$ANDROID_AVD_HOME/$avd.avd/config.ini" ]]; then
  echo no | avdmanager create avd --force --name "$avd" --device pixel_8_pro \
    --package 'system-images;android-35;google_apis;x86_64'
fi
# This dedicated container runs only one emulator. A previous host-emulator crash
# can leave these advisory lock files behind; the AVD's data files are preserved.
python3 - "$ANDROID_AVD_HOME/$avd.avd" <<'PY'
import pathlib, shutil, sys
for p in pathlib.Path(sys.argv[1]).glob('*.lock'):
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink()
PY
python3 - "$ANDROID_AVD_HOME/$avd.avd/config.ini" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);c=dict(l.split('=',1) for l in p.read_text().splitlines() if '=' in l)
c.update({'image.sysdir.1':'/opt/aosp-images/','hw.lcd.width':'1344','hw.lcd.height':'2992',
          'hw.lcd.density':'480','hw.ramSize':'4096','hw.cpu.ncore':'4',
          'hw.keyboard':'yes','disk.dataPartition.size':'6G','showDeviceFrame':'no'})
p.write_text(''.join(f'{k}={v}\n' for k,v in c.items()))
PY
if [[ ! -f "$ROOT/aosp-runtime/data/userdata-qemu.img" ]]; then
  cp --sparse=always /opt/aosp-images/userdata.img "$ROOT/aosp-runtime/data/userdata-qemu.img"
fi
adb start-server
exec emulator -avd "$avd" -port 5556 -no-window -no-audio -no-snapshot -no-metrics \
  -no-boot-anim -gpu swiftshader_indirect -accel on -sysdir /opt/aosp-images \
  -kernel /opt/aosp-images/kernel-ranchu -ramdisk /opt/aosp-images/ramdisk-qemu.img \
  -system /opt/aosp-images/system-qemu.img -vendor /opt/aosp-images/vendor-qemu.img \
  -initdata /opt/aosp-images/userdata.img -data "$ROOT/aosp-runtime/data/userdata-qemu.img" \
  -cache "$ROOT/aosp-runtime/data/cache.img" \
  >"$ROOT/artifacts/gui-trace/emulator.log" 2>&1
