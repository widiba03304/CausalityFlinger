#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
out="$ROOT/trace_probe/build"
sdk=${ANDROID_HOME:-/opt/android-sdk}
tools="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
mkdir -p "$out/classes" "$out/dex" "$ROOT/aosp-cache/probe-signing"
javac -source 8 -target 8 -bootclasspath "$platform" -d "$out/classes" \
  "$ROOT/trace_probe/src/com/example/guitraceprobe/ProbeActivity.java"
"$tools/d8" --min-api 23 --lib "$platform" --output "$out/dex" \
  "$out/classes/com/example/guitraceprobe/"*.class
"$tools/aapt2" link --manifest "$ROOT/trace_probe/AndroidManifest.xml" \
  -I "$platform" -o "$out/unsigned.apk"
zip -q -j "$out/unsigned.apk" "$out/dex/classes.dex"
"$tools/zipalign" -f 4 "$out/unsigned.apk" "$out/aligned.apk"
keystore="$ROOT/aosp-cache/probe-signing/debug.jks"
if [[ ! -f "$keystore" ]]; then
  keytool -genkeypair -keystore "$keystore" -alias androiddebugkey \
    -storepass android -keypass android -keyalg RSA -keysize 2048 \
    -validity 10000 -dname 'CN=Android Debug,O=Android,C=US'
fi
"$tools/apksigner" sign --ks "$keystore" --ks-key-alias androiddebugkey \
  --ks-pass pass:android --key-pass pass:android --out "$out/probe.apk" "$out/aligned.apk"
"$tools/apksigner" verify "$out/probe.apk"
ndk="$sdk/ndk/27.0.12077973/toolchains/llvm/prebuilt/linux-x86_64/bin"
"$ndk/x86_64-linux-android23-clang" -O2 -Wall -Werror \
  "$ROOT/trace_probe/native/trace-marker.c" -llog -o "$out/trace-marker-x86_64"
"$ndk/aarch64-linux-android23-clang" -O2 -Wall -Werror \
  "$ROOT/trace_probe/native/trace-marker.c" -llog -o "$out/trace-marker-arm64-v8a"
echo "$out/probe.apk"
