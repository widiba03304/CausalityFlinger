#!/usr/bin/env bash
# Sourced before any project command; fail before launching a forbidden GPU.
_causality_gpu_policy_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if ! _causality_gpu_exports=$(python3 "$_causality_gpu_policy_dir/gpu_policy.py" --shell); then
    return 1 2>/dev/null || exit 1
fi
eval "$_causality_gpu_exports"
unset _causality_gpu_policy_dir _causality_gpu_exports
