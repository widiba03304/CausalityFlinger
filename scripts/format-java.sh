#!/usr/bin/env bash
# Format CausalityFlinger-owned Java with google-java-format.
# Does not touch AOSP or other vendor trees.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="1.25.2"
JAR_NAME="google-java-format-${VERSION}-all-deps.jar"
CACHE_DIR="${ROOT}/.tools/google-java-format"
JAR="${CACHE_DIR}/${JAR_NAME}"
URL="https://github.com/google/google-java-format/releases/download/v${VERSION}/${JAR_NAME}"

OWNED_PREFIXES=(
  automation_bridge/
  system_app/
  benchmarks/
  instrumentation/java/
  trace_probe/
)

is_owned() {
  local rel="$1"
  case "$rel" in
    */build/*|*/gen/*) return 1 ;;
  esac
  local prefix
  for prefix in "${OWNED_PREFIXES[@]}"; do
    case "$rel" in
      "$prefix"*) return 0 ;;
    esac
  done
  return 1
}

ensure_jar() {
  if [[ -f "$JAR" ]]; then
    return 0
  fi
  mkdir -p "$CACHE_DIR"
  if [[ -f "/tmp/gjf/${JAR_NAME}" ]]; then
    cp "/tmp/gjf/${JAR_NAME}" "$JAR"
    return 0
  fi
  curl -fsSL -o "${JAR}.tmp" "$URL"
  mv "${JAR}.tmp" "$JAR"
}

collect_all() {
  local dir
  for dir in "${OWNED_PREFIXES[@]}"; do
    local abs="${ROOT}/${dir%/}"
    [[ -d "$abs" ]] || continue
    find "$abs" -name '*.java' ! -path '*/build/*' ! -path '*/gen/*' -print
  done
}

main() {
  ensure_jar
  local -a files=()
  if [[ "$#" -eq 0 ]]; then
    mapfile -t files < <(collect_all)
  else
    local arg rel
    for arg in "$@"; do
      if [[ "$arg" = /* ]]; then
        rel="${arg#"$ROOT"/}"
      else
        rel="$arg"
      fi
      [[ "$rel" == *.java ]] || continue
      if is_owned "$rel"; then
        if [[ "$arg" = /* ]]; then
          files+=("$arg")
        else
          files+=("${ROOT}/${rel}")
        fi
      fi
    done
  fi
  if [[ "${#files[@]}" -eq 0 ]]; then
    exit 0
  fi
  java -jar "$JAR" -i "${files[@]}"
}

main "$@"
