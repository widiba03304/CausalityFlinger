#!/usr/bin/env bash
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/gpu-policy.sh" || exit 1
# Run on the Docker host; reuse a pinned image, stable paths and durable outputs.
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
kind=${1:-emulator}
[[ "$kind" == emulator || "$kind" == husky || "$kind" == gsi ]] || { echo 'Choose emulator, husky or gsi.' >&2; exit 1; }
source_relative=${2:-aosp/android-15.0.0_r1}
[[ "$source_relative" != /* && "$source_relative" != *..* ]] || { echo 'Use a source path relative to the workspace.' >&2; exit 1; }
source_host=$(realpath "$ROOT/$source_relative")
git_cache_host=$(realpath "$source_host/.repo/project-objects")
git_cache_mount=()
if [[ "$git_cache_host" != "$source_host/.repo/project-objects" ]]; then
  git_cache_mount=(-v "$git_cache_host:$git_cache_host")
fi
name=causality-aosp-builder
if [[ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null || true)" == true ]]; then
  echo 'An AOSP build is already running. Inspect artifacts/aosp-build-status.json.' >&2
  exit 1
fi
mkdir -p "$ROOT/aosp-cache/home" "$ROOT/aosp-out" "$ROOT/artifacts"
output_host=$(realpath -m "${AOSP_OUTPUT_HOST_DIR:-$ROOT/aosp-out}")
mkdir -p "$output_host"
pin="$ROOT/aosp-cache/builder-image.txt"
if [[ ! -f "$pin" ]]; then
  docker build -t causality-aosp-builder:android15 \
    --build-arg "AOSP_UID=$(id -u)" --build-arg "AOSP_GID=$(id -g)" \
    -f "$ROOT/.devcontainer/Dockerfile.aosp-builder" "$ROOT"
  docker image inspect --format '{{.Id}}' causality-aosp-builder:android15 > "$pin"
fi
image=$(cat "$pin")
docker image inspect "$image" >/dev/null
if docker inspect "$name" >/dev/null 2>&1; then
  docker rm "$name" >/dev/null
fi
docker run -d --name "$name" --hostname causality-aosp-builder \
  --cpus=24 --memory=160g --memory-swap=160g --pids-limit=32768 --shm-size=8g \
  -v "$ROOT:/workspaces/CausalityFlinger" \
  -v "$ROOT:$ROOT:ro" \
  -v "$source_host:$source_host" \
  "${git_cache_mount[@]}" \
  -v "$output_host:/workspaces/CausalityFlinger/aosp-out" \
  -v "$ROOT/aosp-cache/home:/home/aosp" \
  -e "AOSP_JOBS=${AOSP_JOBS:-16}" -e GOMAXPROCS=16 \
  -e "AOSP_RELEASE=${AOSP_RELEASE:-}" \
  -e "AOSP_BUILDER_IMAGE_ID=$image" \
  -w /workspaces/CausalityFlinger "$image" \
  python3 scripts/aosp-build-driver.py "$kind" "/workspaces/CausalityFlinger/$source_relative"
echo 'Started. See artifacts/aosp-build-status.json and artifacts/aosp-build-latest.log.'
echo "Host output directory: $output_host"
