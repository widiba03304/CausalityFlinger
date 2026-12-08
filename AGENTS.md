# NVIDIA GPU policy

- Use only physical host NVIDIA GPUs **6 and 7**. Never run compute on GPUs 0–5.
- Project Python entry scripts must call `scripts/gpu_policy.py`; shell entry scripts must source `scripts/gpu-policy.sh` before launching work.
- Select an allowed subset with `CAUSALITY_GPU_DEVICES=6`, `7`, or `6,7`.
- Vulkan inference must run in a dedicated container whose Docker GPU device list exposes only 6/7. CUDA environment variables alone do not restrict Vulkan.
- Container CUDA ordinal 0 can mean physical GPU 7. Record both physical devices and remapped ordinals.
- Keep `tests/test_gpu_policy.py` passing when adding execution scripts. Do not modify external vendor launchers; invoke them through project wrappers.
