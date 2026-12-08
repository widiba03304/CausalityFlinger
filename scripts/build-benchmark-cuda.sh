#!/usr/bin/env bash
set -euo pipefail
task_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
source "$task_root/scripts/gpu-policy.sh"
task_build=/var/tmp/causalityflinger-benchmarks-1024/llama-cuda
cmake -S "$task_root/third_party/llama.cpp" -B "$task_build" \
  -DGGML_CUDA=ON -DGGML_OPENCL=OFF -DGGML_NATIVE=OFF \
  -DCMAKE_CUDA_COMPILER=/usr/local/cuda/bin/nvcc -DCMAKE_CUDA_ARCHITECTURES=75 \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TOOLS=ON \
  -DLLAMA_CURL=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build "$task_build" --target llama-server llama-quantize -j 12
