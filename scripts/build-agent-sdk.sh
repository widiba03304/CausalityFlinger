#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
# Platform-signed Agent APK/test build using the existing SDK and AOSP headers.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ ${1:-} != --inside ]]; then
    python3 "$ROOT/scripts/prepare-litert-lm.py"
    if [[ ${CAUSALITY_AGENT_NATIVE:-arm64} != none ]]; then bash "$ROOT/scripts/build-local-llama.sh"; fi
    task_image=$(cat "$ROOT/aosp-cache/builder-image.txt")
    exec docker run --rm --name causality-agent-sdk-build --user "$(id -u):$(id -g)" -e HOME=/tmp -e CAUSALITY_AGENT_NATIVE="${CAUSALITY_AGENT_NATIVE:-arm64}" \
      -v "$ROOT:/workspaces/CausalityFlinger" -w /workspaces/CausalityFlinger "$task_image" bash scripts/build-agent-sdk.sh --inside
fi
cd "$ROOT"
export JAVA_HOME="$ROOT/aosp/android-15.0.0_r1/prebuilts/jdk/jdk21/linux-x86"
export PATH="$JAVA_HOME/bin:$PATH"
app=system_app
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
test_libs="$ROOT/aosp/android-15.0.0_r1/prebuilts/sdk/current/public"
mkdir -p "$out/gen" "$out/classes" "$out/dex" "$out/test-classes" "$out/test-dex"
for source_file in automation_bridge/api/com/causalityflinger/bridge/api/*.aidl; do
    "$bt/aidl" -Iautomation_bridge/api -p"$sdk/platforms/android-35/framework.aidl" -o"$out/gen" "$source_file"
done
for source_file in system_app/aidl/com/causalityflinger/agent/local/*.aidl; do
    "$bt/aidl" -Isystem_app/aidl -p"$sdk/platforms/android-35/framework.aidl" -o"$out/gen" "$source_file"
done
"$bt/aapt2" compile --dir "$app/res" -o "$out/resources.zip"
"$bt/aapt2" link --manifest "$app/AndroidManifest.xml" -I "$platform" --java "$out/gen" -o "$out/resources.apk" "$out/resources.zip"
find "$app/src" "$out/gen" -name '*.java' -print > "$out/sources.txt"
litert_cp=$(find "$app/build/litertlm" -maxdepth 1 -name '*.jar' -printf '%p:' | sed 's/:$//')
javac -source 8 -target 8 -bootclasspath "$header:$platform:$bt/core-lambda-stubs.jar" -cp "$litert_cp" -d "$out/classes" @"$out/sources.txt"
find "$out/classes" -name '*.class' -print > "$out/classfiles.txt"
java -cp "$app/deps/litertlm/r8-9.5.34.jar" com.android.tools.r8.D8 --min-api 31 --lib "$platform" --classpath "$header" --output "$out/dex" @"$out/classfiles.txt" "$app/build/litertlm/"*.jar
cp "$out/resources.apk" "$out/unsigned.apk"
zip -q -j "$out/unsigned.apk" "$out/dex/"classes*.dex
mkdir -p "$out/litert-stage/lib/arm64-v8a" "$out/litert-stage/lib/x86_64"
cp "$app/build/litertlm/jni/arm64-v8a/liblitertlm_jni.so" "$out/litert-stage/lib/arm64-v8a/"
cp "$app/build/litertlm/jni/x86_64/liblitertlm_jni.so" "$out/litert-stage/lib/x86_64/"
(cd "$out/litert-stage" && zip -q ../../sdk/unsigned.apk lib/arm64-v8a/liblitertlm_jni.so lib/x86_64/liblitertlm_jni.so)
mkdir -p "$out/litert-stage/assets/litertlm"
cp "$app/build/litertlm/LICENSE" "$app/build/litertlm/THIRD_PARTY_NOTICE.txt" "$out/litert-stage/assets/litertlm/"
(cd "$out/litert-stage" && zip -q ../../sdk/unsigned.apk assets/litertlm/LICENSE assets/litertlm/THIRD_PARTY_NOTICE.txt)
if [[ ${CAUSALITY_AGENT_NATIVE:-arm64} != none && -f "$app/build/native/arm64-v8a/libcausality_llama.so" ]]; then
    mkdir -p "$out/native-stage/lib/arm64-v8a"
    cp "$app/build/native/arm64-v8a/libcausality_llama.so" "$out/native-stage/lib/arm64-v8a/"
    (cd "$out/native-stage" && zip -q ../../sdk/unsigned.apk lib/arm64-v8a/libcausality_llama.so)
fi
"$bt/zipalign" -f 4 "$out/unsigned.apk" "$out/aligned.apk"
"$bt/apksigner" sign --key "$keys/platform.pk8" --cert "$keys/platform.x509.pem" --out "$out/CausalityAgent.apk" "$out/aligned.apk"
"$bt/aapt2" link -I "$platform" --manifest "$app/tests/AndroidManifest.xml" -o "$out/test-res.apk"
find "$app/tests/src" -name '*.java' -print > "$out/test-sources.txt"
javac -source 8 -target 8 -bootclasspath "$header:$platform:$bt/core-lambda-stubs.jar" -cp "$out/classes:$litert_cp:$test_libs/android.test.base.jar:$test_libs/android.test.runner.jar" -d "$out/test-classes" @"$out/test-sources.txt"
find "$out/test-classes" -name '*.class' -print > "$out/test-classfiles.txt"
"$bt/d8" --min-api 31 --lib "$platform" --classpath "$out/classes" --classpath "$test_libs/android.test.base.jar" --classpath "$test_libs/android.test.runner.jar" --output "$out/test-dex" @"$out/test-classfiles.txt"
cp "$out/test-res.apk" "$out/test-unsigned.apk"
zip -q -j "$out/test-unsigned.apk" "$out/test-dex/classes.dex"
"$bt/zipalign" -f 4 "$out/test-unsigned.apk" "$out/test-aligned.apk"
"$bt/apksigner" sign --key "$keys/platform.pk8" --cert "$keys/platform.x509.pem" --out "$out/CausalityAgentTests.apk" "$out/test-aligned.apk"
"$bt/apksigner" verify "$out/CausalityAgent.apk"
"$bt/apksigner" verify "$out/CausalityAgentTests.apk"
echo 'Built Agent SDK APKs; AOSP output and build caches preserved.'

# Separate UID: the inference manifest requests no network or UI-control permission.
"$bt/aapt2" link -I "$platform" --manifest "$app/inference/AndroidManifest.xml" -o "$out/inference-unsigned.apk"
zip -q -j "$out/inference-unsigned.apk" "$out/dex/"classes*.dex
(cd "$out/litert-stage" && zip -q ../../sdk/inference-unsigned.apk lib/arm64-v8a/liblitertlm_jni.so lib/x86_64/liblitertlm_jni.so assets/litertlm/LICENSE assets/litertlm/THIRD_PARTY_NOTICE.txt)
"$bt/zipalign" -f 4 "$out/inference-unsigned.apk" "$out/inference-aligned.apk"
"$bt/apksigner" sign --key "$keys/platform.pk8" --cert "$keys/platform.x509.pem" --out "$out/CausalityInference.apk" "$out/inference-aligned.apk"
"$bt/apksigner" verify "$out/CausalityInference.apk"

# Platform overlay: SystemUI gesture routing, preserving emergency detection.
"$bt/aapt2" compile --dir "$app/power_shortcut/res" -o "$out/power-resources.zip"
python3 - "$app/power_shortcut/AndroidManifest.xml" "$out/power-manifest.xml" <<'PYCODE'
from pathlib import Path
import sys
Path(sys.argv[2]).write_text(Path(sys.argv[1]).read_text().replace('android:isStatic="true"','android:isStatic="false"'))
PYCODE
"$bt/aapt2" link --manifest "$out/power-manifest.xml" -I "$platform" --auto-add-overlay -o "$out/power-unsigned.apk" "$out/power-resources.zip"
"$bt/zipalign" -f 4 "$out/power-unsigned.apk" "$out/power-aligned.apk"
"$bt/apksigner" sign --key "$keys/platform.pk8" --cert "$keys/platform.x509.pem" --out "$out/CausalityAgentPowerShortcut.apk" "$out/power-aligned.apk"
"$bt/apksigner" verify "$out/CausalityAgentPowerShortcut.apk"
echo 'Built power shortcut overlay.'

mkdir -p "$out/power-entry-classes" "$out/power-entry-dex"
find "$app/power_entry/src" -name '*.java' -print > "$out/power-entry-sources.txt"
javac -source 8 -target 8 -bootclasspath "$header:$platform:$bt/core-lambda-stubs.jar" -d "$out/power-entry-classes" @"$out/power-entry-sources.txt"
find "$out/power-entry-classes" -name '*.class' -print > "$out/power-entry-classfiles.txt"
"$bt/d8" --min-api 31 --lib "$platform" --output "$out/power-entry-dex" @"$out/power-entry-classfiles.txt"
"$bt/aapt2" link -I "$platform" --manifest "$app/power_entry/AndroidManifest.xml" -o "$out/power-entry-unsigned.apk"
zip -q -j "$out/power-entry-unsigned.apk" "$out/power-entry-dex/classes.dex"
"$bt/zipalign" -f 4 "$out/power-entry-unsigned.apk" "$out/power-entry-aligned.apk"
"$bt/apksigner" sign --key "$keys/platform.pk8" --cert "$keys/platform.x509.pem" --out "$out/CausalityAgentPowerEntry.apk" "$out/power-entry-aligned.apk"
"$bt/apksigner" verify "$out/CausalityAgentPowerEntry.apk"
echo 'Built signed SystemUI gesture router.'
