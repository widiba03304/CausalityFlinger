#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -eo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
kind=${1:-}
source_dir=${2:-$ROOT/aosp/android-15.0.0_r1}
case "$kind" in
  emulator) product=sdk_phone64_x86_64 ;;
  husky) product=aosp_husky ;;
  gsi) product=aosp_arm64 ;;
  *) echo "Usage: $0 emulator|husky|gsi [AOSP_SOURCE_DIR]" >&2; exit 1 ;;
esac
release=${AOSP_RELEASE:-trunk_staging}
if [[ "$kind" == gsi ]]; then
  release=${AOSP_RELEASE:-bp4a}
fi
source_dir=$(realpath "$source_dir")
[[ -f "$source_dir/build/envsetup.sh" ]] || { echo 'Complete repo sync first.' >&2; exit 1; }
build_id=$(sed -n 's/^BUILD_ID[[:space:]]*=[[:space:]]*//p' "$source_dir/build/make/core/build_id.mk" | head -1)
if [[ "$kind" == husky ]]; then
  python3 - "$ROOT" "$source_dir" "$build_id" <<'PY'
import json, pathlib, sys
root, source = map(pathlib.Path, sys.argv[1:3]); build = sys.argv[3]
profiles = json.loads((root / 'config/husky-builds.json').read_text())
if build not in profiles:
    raise SystemExit(f'No verified Pixel 8 Pro driver pair for {build}. Select a matching source tag first.')
marker = source / 'vendor/google_devices/husky/.causality-build.json'
if not marker.exists() or json.loads(marker.read_text()).get('build_id') != build:
    raise SystemExit('Install matching binaries with scripts/husky-drivers.py SOURCE_DIR first.')
PY
fi
export OUT_DIR="${AOSP_OUT_ROOT:-$ROOT/aosp-out}/$product"
mkdir -p "$OUT_DIR"
exec 9>"$(dirname "$OUT_DIR")/.build.lock"
flock -n 9 || { echo 'Another AOSP build is using this workspace.' >&2; exit 1; }
python3 "$ROOT/scripts/sync-system-app.py" "$source_dir" --product "$kind"
export BUILD_USERNAME=aosp
export BUILD_HOSTNAME=causality-aosp-builder
python3 - "$OUT_DIR" "$source_dir" "$product" "$release" <<'PY'
import json, os, pathlib, subprocess, sys
out, source = map(pathlib.Path, sys.argv[1:3])
manifest = subprocess.check_output(['git', '-C', str(source/'.repo/manifests'), 'rev-parse', 'HEAD'], text=True).strip()
config = dict(source=str(source), product=sys.argv[3], release=sys.argv[4],
              variant='userdebug', manifest_commit=manifest, uid=os.getuid(),
              build_username=os.environ['BUILD_USERNAME'],
              builder_image=os.environ.get('AOSP_BUILDER_IMAGE_ID', 'unmanaged'))
path = out/'.causality-config.json'
if path.exists() and json.loads(path.read_text()) != config:
    raise SystemExit('Build configuration differs from the cached output. Use the same builder/source or a separate AOSP_OUT_ROOT; no files were deleted.')
path.write_text(json.dumps(config, indent=2)+'\n')
PY
# Both successful and interrupted builds retain reusable compilation outputs.
minimum_gib=180
if [[ -f "$OUT_DIR/.causality-success.json" || -f "$OUT_DIR/soong/build.$product.ninja" ]]; then
  minimum_gib=50
fi
available=$(df -PB1 "$OUT_DIR" | awk 'NR==2 {print $4}')
(( available >= minimum_gib * 1024 * 1024 * 1024 )) || { echo "Need at least $minimum_gib GiB free before building." >&2; exit 1; }
cd "$source_dir"
source build/envsetup.sh
lunch "$product-$release-userdebug"
if [[ "$kind" == gsi ]]; then
  [[ "$(get_build_var PLATFORM_VERSION)" == 16 && "$(get_build_var TARGET_ARCH)" == arm64 ]] || {
    echo 'GSI target must resolve to Android 16 / ARM64; refusing a different platform.' >&2; exit 1;
  }
fi
targets=()
if [[ "$kind" == gsi ]]; then
  # The Soong image includes its runtime dependencies. The broader droid target
  # also builds unrelated ART tests and host tools that are not installed here.
  targets=(aosp_system_image CausalityAgentTests CausalityAutomationBridgeTests
           checkvintf deapexer debugfs fsck.erofs simg2img secilc)
fi
m -j"${AOSP_JOBS:-16}" "${targets[@]}"
if [[ "$kind" == gsi ]]; then
  image="$OUT_DIR/soong/.intermediates/build/make/target/product/gsi/aosp_system_image/android_common/system.img"
  [[ -s "$image" ]] || { echo 'The GSI target did not produce system.img.' >&2; exit 1; }
  mkdir -p "$ANDROID_PRODUCT_OUT"
  cp --reflink=auto "$image" "$ANDROID_PRODUCT_OUT/system.img.tmp"
  mv "$ANDROID_PRODUCT_OUT/system.img.tmp" "$ANDROID_PRODUCT_OUT/system.img"
fi
python3 - "$OUT_DIR" <<'PY'
import datetime, json, pathlib, sys
(pathlib.Path(sys.argv[1])/'.causality-success.json').write_text(json.dumps(
    dict(completed_at=datetime.datetime.now(datetime.timezone.utc).isoformat()))+'\n')
PY
python3 - "$ANDROID_PRODUCT_OUT" "$product" "$build_id" "$release" \
    "$(get_build_var PLATFORM_VERSION)" "$(get_build_var PLATFORM_SDK_VERSION)" \
    "$(get_build_var TARGET_ARCH)" <<'PY'
import json, pathlib, sys
out = pathlib.Path(sys.argv[1])
(out / 'causality-build.json').write_text(json.dumps(dict(
    product=sys.argv[2], build_id=sys.argv[3], release=sys.argv[4],
    android_version=sys.argv[5], sdk=int(sys.argv[6]), architecture=sys.argv[7]), indent=2)+'\n')
print(f'Product images: {out}')
PY
