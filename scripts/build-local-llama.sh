#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
if [[ ${1:-} != --inside ]]; then
    revision=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["revision"])' "$ROOT/config/llama-cpp.json")
    if [[ ! -d "$ROOT/third_party/llama.cpp/.git" ]]; then
        git init "$ROOT/third_party/llama.cpp"
        git -C "$ROOT/third_party/llama.cpp" remote add origin https://github.com/ggml-org/llama.cpp.git
        git -C "$ROOT/third_party/llama.cpp" fetch --depth 1 origin "$revision"
        git -C "$ROOT/third_party/llama.cpp" checkout --detach FETCH_HEAD
    fi
    [[ $(git -C "$ROOT/third_party/llama.cpp" rev-parse HEAD) == "$revision" ]] || { echo 'llama.cpp revision differs from lock file' >&2; exit 1; }
    cl_revision=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["opencl_headers_revision"])' "$ROOT/config/llama-cpp.json")
    if [[ ! -d "$ROOT/third_party/OpenCL-Headers/.git" ]]; then
        git init "$ROOT/third_party/OpenCL-Headers"
        git -C "$ROOT/third_party/OpenCL-Headers" remote add origin https://github.com/KhronosGroup/OpenCL-Headers.git
        git -C "$ROOT/third_party/OpenCL-Headers" fetch --depth 1 origin "$cl_revision"
        git -C "$ROOT/third_party/OpenCL-Headers" checkout --detach FETCH_HEAD
    fi
    [[ $(git -C "$ROOT/third_party/OpenCL-Headers" rev-parse HEAD) == "$cl_revision" ]] || { echo 'OpenCL header revision differs from lock file' >&2; exit 1; }
    task_image=$(cat "$ROOT/aosp-cache/builder-image.txt")
    exec docker run --rm --name causality-llama-native-build --user "$(id -u):$(id -g)" -e HOME=/tmp \
        -v "$ROOT:/workspaces/CausalityFlinger" -w /workspaces/CausalityFlinger "$task_image" bash scripts/build-local-llama.sh --inside
fi
cd "$ROOT"
cmake=/opt/android-sdk/cmake/3.22.1/bin/cmake
if [[ ! -x $cmake ]]; then cmake=$(find /opt/android-sdk/cmake -path '*/bin/cmake' -type f | head -n1); fi
ndk=/opt/android-sdk/ndk/27.0.12077973
"$cmake" -S system_app/native -B system_app/build/llama-arm64 -G Ninja \
    -DCMAKE_MAKE_PROGRAM="$(dirname "$cmake")/ninja" -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-31 -DANDROID_STL=c++_static -DCMAKE_BUILD_TYPE=Release
"$cmake" --build system_app/build/llama-arm64 --target causality_llama -j 12
mkdir -p system_app/build/native/arm64-v8a
cp system_app/build/llama-arm64/libcausality_llama.so system_app/build/native/arm64-v8a/
"$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip" --strip-unneeded system_app/build/native/arm64-v8a/libcausality_llama.so
echo 'Built pinned llama.cpp JNI for Android arm64; incremental native/AOSP caches retained.'
