# Server GPU usage limits

NVIDIA compute in this project is allowed on **physical GPUs 6 and 7 only**.
A common restriction is applied to project-managed entry points in `scripts/*.py`, `scripts/*.sh`, and `benchmarks/*.py`.
Processes belonging to other users and server-wide driver settings are not changed.

| Where it runs | Restriction |
| --- | --- |
| Host CUDA | Default `CUDA_VISIBLE_DEVICES=6,7`, `CUDA_DEVICE_ORDER=PCI_BUS_ID` |
| Allowed GPU selection | Only `CAUSALITY_GPU_DEVICES=6`, `7`, or `6,7` are allowed; any other number or a duplicate is an error before launch |
| NVIDIA containers | Check that the exposed `/dev/nvidiaN` devices are a subset of 6 and 7 |
| Vulkan inference | Direct execution on the host is rejected. Use a dedicated container whose Docker `--gpus` list limits the physical devices |

Vulkan is not restricted by `CUDA_VISIBLE_DEVICES`, so device exposure of the inference container is restricted separately.
The current Gemma container uses `DeviceIDs=["7"]` and exposes only `/dev/nvidia7`.
Even if it appears as CUDA ordinal `0` inside the container, it is **physical GPU 7** on the host.

```bash
# Default: one physical GPU 7, run the inference server in the foreground
# Skip this command if it is already resident.
python3 scripts/start-gemma-benchmark.py --gpu 7

# Another terminal: the actual evaluation
python3 scripts/gui-benchmarks.py exec -- python benchmarks/run_gemma_benchmarks.py \
  --output artifacts/gemma-baseline-20261130

# Policy checks: reject invalid requests, map container logical ordinals, and detect missing entry points
python3 -m unittest discover -s tests -p test_gpu_policy.py -v
```

The current inference server resides on GPU 7. To stop it, stop only the dedicated container with `docker stop causality-gemma-benchmark`.
Model, compile, and app snapshot caches remain on the host. If the policy code was modified, restart the inference server as well and use a new evaluation output directory.

Even if the host inherits an external `CUDA_VISIBLE_DEVICES=0`, the common entry point overwrites it with the allowed GPU value.
To select a GPU, use `CAUSALITY_GPU_DEVICES` or `--gpu` on the start command above.
Executables in the existing AOSP, Android SDK, and external library sources are not edited; they are invoked through project wrappers.

- [Actual evaluation results](gemma-benchmark-results.md) · [Benchmark setup](gui-benchmarks.md) · [Document index](../README.md)
