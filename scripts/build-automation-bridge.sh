#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
# Fast platform-API APK build against the existing matching AOSP framework headers.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ ${1:-} != --inside ]]; then
    image=$(cat "$ROOT/aosp-cache/builder-image.txt")
    exec docker run --rm --name causality-bridge-sdk-build --user "$(id -u):$(id -g)" \
        -e HOME=/tmp -v "$ROOT:/workspaces/CausalityFlinger" -w /workspaces/CausalityFlinger \
        "$image" bash scripts/build-automation-bridge.sh --inside "$@"
fi
cd "$ROOT"
app=automation_bridge
out="$app/build/sdk"
sdk=/opt/android-sdk
bt="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
header=aosp-out/sdk_phone64_x86_64/target/common/obj/JAVA_LIBRARIES/framework-minus-apex_intermediates/classes-header.jar
if [[ ! -f "$header" ]]; then
    header=aosp-cache/platform-headers/android-15.0.0_r1-framework-minus-apex.jar
fi
[[ -f "$header" ]] || { echo "Missing AOSP framework headers; build AOSP or restore the preserved platform header cache." >&2; exit 1; }
keys=aosp/android-15.0.0_r1/build/make/target/product/security
[[ -f "$header" ]] || { echo 'Build the matching AOSP framework first.' >&2; exit 1; }
mkdir -p "$out/gen" "$out/classes" "$out/dex"
if [[ ${2:-} != --tests-only ]]; then
for source_file in "$app"/api/com/causalityflinger/bridge/api/*.aidl; do
    "$bt/aidl" -I"$app/api" -p"$sdk/platforms/android-35/framework.aidl" -o"$out/gen" "$source_file"
done
"$bt/aapt2" compile --dir "$app/res" -o "$out/resources.zip"
"$bt/aapt2" link --manifest "$app/AndroidManifest.xml" -I "$platform" --java "$out/gen" -o "$out/resources.apk" "$out/resources.zip"
find "$app/src" "$out/gen" -name '*.java' -print > "$out/sources.txt"
javac -source 8 -target 8 -bootclasspath "$header:$platform:$bt/core-lambda-stubs.jar" -d "$out/classes" @"$out/sources.txt"
find "$out/classes" -name '*.class' -print > "$out/classfiles.txt"
"$bt/d8" --min-api 31 --lib "$platform" --classpath "$header" --output "$out/dex" @"$out/classfiles.txt"
cp "$out/resources.apk" "$out/unsigned.apk"
zip -q -j "$out/unsigned.apk" "$out/dex/classes.dex"
"$bt/zipalign" -f 4 "$out/unsigned.apk" "$out/aligned.apk"
"$bt/apksigner" sign --key "$keys/platform.pk8" --cert "$keys/platform.x509.pem" --out "$out/CausalityAutomationBridge.apk" "$out/aligned.apk"
"$bt/apksigner" verify "$out/CausalityAutomationBridge.apk"
echo 'Built automation_bridge/build/sdk/CausalityAutomationBridge.apk; AOSP outputs and caches preserved.'
else
    [[ -f "$out/CausalityAutomationBridge.apk" && -f "$out/classes/com/causalityflinger/bridge/AutomationBridgeService.class" ]] || { echo 'Build Bridge first before a test-only rebuild.' >&2; exit 1; }
fi
mkdir -p "$out/test-classes" "$out/test-dex" "$out/denied-classes" "$out/denied-dex"
test_libs="$ROOT/aosp/android-15.0.0_r1/prebuilts/sdk/current/public"
"$bt/aapt2" link -I "$platform" --manifest "$app/tests/AndroidManifest.xml" -o "$out/test-res.apk"
find "$app/tests/src" -name '*.java' -print > "$out/test-sources.txt"
javac -source 8 -target 8 -bootclasspath "$header:$platform:$bt/core-lambda-stubs.jar" -cp "$out/classes:$test_libs/android.test.base.jar:$test_libs/android.test.runner.jar" -d "$out/test-classes" @"$out/test-sources.txt"
find "$out/test-classes" -name '*.class' -print > "$out/test-classfiles.txt"
"$bt/d8" --min-api 31 --lib "$platform" --classpath "$out/classes" --classpath "$test_libs/android.test.base.jar" --classpath "$test_libs/android.test.runner.jar" --output "$out/test-dex" @"$out/test-classfiles.txt"
cp "$out/test-res.apk" "$out/test-unsigned.apk"
zip -q -j "$out/test-unsigned.apk" "$out/test-dex/classes.dex"
"$bt/zipalign" -f 4 "$out/test-unsigned.apk" "$out/test-aligned.apk"
"$bt/apksigner" sign --key "$keys/platform.pk8" --cert "$keys/platform.x509.pem" --out "$out/CausalityAutomationBridgeTests.apk" "$out/test-aligned.apk"
# A deliberately non-platform-signed client proves the service permission boundary.
"$bt/aapt2" link -I "$platform" --manifest "$app/untrusted/AndroidManifest.xml" -o "$out/denied-res.apk"
find "$app/untrusted/src" -name '*.java' -print > "$out/denied-sources.txt"
javac -source 8 -target 8 -bootclasspath "$platform:$bt/core-lambda-stubs.jar" -d "$out/denied-classes" @"$out/denied-sources.txt"
find "$out/denied-classes" -name '*.class' -print > "$out/denied-classfiles.txt"
"$bt/d8" --min-api 31 --lib "$platform" --output "$out/denied-dex" @"$out/denied-classfiles.txt"
cp "$out/denied-res.apk" "$out/denied-unsigned.apk"
zip -q -j "$out/denied-unsigned.apk" "$out/denied-dex/classes.dex"
"$bt/zipalign" -f 4 "$out/denied-unsigned.apk" "$out/denied-aligned.apk"
probe_key="$ROOT/aosp-cache/probe-signing/debug.jks"
[[ -f "$probe_key" ]] || { echo 'Run build-trace-probe.sh first for the non-platform test signing key.' >&2; exit 1; }
"$bt/apksigner" sign --ks "$probe_key" --ks-key-alias androiddebugkey --ks-pass pass:android --key-pass pass:android --out "$out/BridgeUntrustedProbe.apk" "$out/denied-aligned.apk"
echo 'Built Bridge instrumentation and non-platform permission-probe APKs.'
