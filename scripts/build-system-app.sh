#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
# Incremental app/test modules only; use start-aosp-build.sh for updated system images.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ ${1:-} != --inside ]]; then
  image=$(cat "$ROOT/aosp-cache/builder-image.txt")
  docker run --rm --name causality-agent-build --hostname causality-aosp-builder \
    --cpus=24 --memory=160g --memory-swap=160g --pids-limit=32768 --shm-size=8g \
    -v "$ROOT:/workspaces/CausalityFlinger" -v "$ROOT/aosp-cache/home:/home/aosp" \
    -e AOSP_BUILDER_IMAGE_ID="$image" -e GOMAXPROCS=16 \
    -w /workspaces/CausalityFlinger "$image" bash scripts/build-system-app.sh --inside
  exit
fi
export OUT_DIR="$ROOT/aosp-out/sdk_phone64_x86_64"
export BUILD_USERNAME=aosp BUILD_HOSTNAME=causality-aosp-builder
source_dir="$ROOT/aosp/android-15.0.0_r1"
exec 9>"$ROOT/aosp-out/.build.lock"
flock -n 9 || { echo 'Another build is using the cache. Wait for it to finish.' >&2; exit 1; }
python3 - "$OUT_DIR/.causality-config.json" "$source_dir" <<'PY'
import json, os, pathlib, subprocess, sys
cached=json.loads(pathlib.Path(sys.argv[1]).read_text())
expected=dict(source=sys.argv[2], product='sdk_phone64_x86_64', release='trunk_staging', variant='userdebug',
              uid=os.getuid(), build_username='aosp', builder_image=os.environ['AOSP_BUILDER_IMAGE_ID'])
expected['manifest_commit']=subprocess.check_output(['git','-C',str(pathlib.Path(sys.argv[2])/'.repo/manifests'),'rev-parse','HEAD'],text=True).strip()
assert all(cached.get(k)==v for k,v in expected.items()), 'Use the original builder/configuration; no cache was deleted.'
PY
python3 "$ROOT/scripts/sync-system-app.py" "$source_dir" --product emulator
cd "$source_dir"
# AOSP's envsetup is not compatible with nounset.
set +u
source build/envsetup.sh
lunch sdk_phone64_x86_64-trunk_staging-userdebug
m -j16 CausalityAgent CausalityAgentTests CausalityAgentPowerShortcut CausalityAgentPowerEntry CausalityAutomationBridge CausalityAutomationBridgeTests
mkdir -p "$ROOT/system_app/build"
cp "$ANDROID_PRODUCT_OUT/system_ext/priv-app/CausalityAgent/CausalityAgent.apk" "$ROOT/system_app/build/"
cp "$ANDROID_PRODUCT_OUT/testcases/CausalityAgentTests/x86_64/CausalityAgentTests.apk" "$ROOT/system_app/build/"
mkdir -p "$ROOT/automation_bridge/build"
cp "$ANDROID_PRODUCT_OUT/system_ext/priv-app/CausalityAutomationBridge/CausalityAutomationBridge.apk" "$ROOT/automation_bridge/build/"
cp "$ANDROID_PRODUCT_OUT/testcases/CausalityAutomationBridgeTests/x86_64/CausalityAutomationBridgeTests.apk" "$ROOT/automation_bridge/build/"
echo 'App/test APKs: system_app/build/. System images were not rebuilt by this command.'
