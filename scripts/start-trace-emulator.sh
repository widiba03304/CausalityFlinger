#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
# Run on the Docker host after a successful instrumented AOSP build.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
name=causality-aosp-trace
if [[ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null || true)" == true ]]; then
  echo 'Trace emulator is already running.'
  exit 0
fi
exec 9>"$ROOT/aosp-out/.build.lock"
flock -n 9 || { echo 'Wait for the AOSP build to finish before copying images.' >&2; exit 1; }
mkdir -p "$ROOT/aosp-runtime/images" "$ROOT/aosp-runtime/data" "$ROOT/artifacts/gui-trace"
python3 - "$ROOT" <<'PY'
import datetime, hashlib, json, pathlib, shutil, subprocess, sys
root=pathlib.Path(sys.argv[1]); source=root/'aosp/android-15.0.0_r1'
status=json.loads((root/'artifacts/aosp-build-status.json').read_text())
assert status['state']=='complete' and status['returncode']==0, 'AOSP build has not succeeded.'
out=root/'aosp-out/sdk_phone64_x86_64/target/product/emu64x'
manifest=json.loads((root/'instrumentation/probes.json').read_text())
paths={p['path'] for p in manifest}
paths.update(['system/logging/liblog/include/log/CausalityGuiTrace.h',
              'system/logging/liblog/include_vndk/log/CausalityGuiTrace.h',
              'frameworks/base/core/java/android/util/CausalityGuiTrace.java',
              'packages/apps/Launcher3/src/com/android/launcher3/util/CausalityGuiTrace.java'])
assert (out/'system-qemu.img').stat().st_mtime >= max((source/p).stat().st_mtime for p in paths), 'Build images are older than the probes.'
dest=root/'aosp-runtime/images'
names=['kernel-ranchu','system-qemu.img','vendor-qemu.img','ramdisk-qemu.img','userdata.img',
       'advancedFeatures.ini','VerifiedBootParams.textproto','encryptionkey.img']
for name in names:
    subprocess.run(['cp','--reflink=auto','--sparse=always','-p',str(out/name),str(dest/name)], check=True)
for part in ['system','vendor','product']:
    prop=out/part/'build.prop'
    if prop.exists():
        (dest/part).mkdir(exist_ok=True)
        shutil.copy2(prop,dest/part/'build.prop')
# SDK-mode discovery still looks up these conventional names even with -system/-ramdisk.
# Without system.img its 37.3 launcher dereferences a null image path before QEMU boots.
shutil.copy2(out/'system/build.prop',dest/'build.prop')
for alias, target in [('system.img','system-qemu.img'),('vendor.img','vendor-qemu.img'),
                      ('ramdisk.img','ramdisk-qemu.img')]:
    link=dest/alias
    if not link.is_symlink():
        assert not link.exists(), f'Refusing to replace {link}'
        link.symlink_to(target)
(dest/'source.properties').write_text('Pkg.Desc=AOSP GUI tracing\nPkg.Revision=1\nAndroidVersion.ApiLevel=35\nSystemImage.Abi=x86_64\nSystemImage.TagId=default\nSystemImage.TagDisplay=AOSP\nSystemImage.GpuSupport=true\n')
record=dict(build=status,source_hashes={p:hashlib.sha256((source/p).read_bytes()).hexdigest() for p in sorted(paths)},images=names)
(root/'artifacts/gui-trace/image-provenance.json').write_text(json.dumps(record,indent=2)+'\n')
print('Copied immutable test images; build cache is untouched.')
PY
if docker inspect "$name" >/dev/null 2>&1; then docker rm "$name" >/dev/null; fi
image=$(cat "$ROOT/aosp-cache/builder-image.txt")
docker run -d --name "$name" --hostname causality-aosp-trace \
  --user 0:0 --device=/dev/kvm --shm-size=2g --cpus=8 --memory=12g \
  -v "$ROOT:/workspaces/CausalityFlinger" \
  -v "$ROOT/aosp-out:/workspaces/CausalityFlinger/aosp-out:ro" \
  -v "$ROOT/aosp-runtime/images:/opt/aosp-images:ro" \
  -e HOME=/root \
  -e ANDROID_AVD_HOME=/workspaces/CausalityFlinger/aosp-runtime/avd \
  -w /workspaces/CausalityFlinger "$image" bash scripts/run-trace-emulator.sh
echo 'Started isolated Pixel 8 Pro AOSP emulator on emulator-5556.'
