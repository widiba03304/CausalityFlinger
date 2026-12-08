# Pixel Mali OpenCL backend

Status: arithmetic validation passed, but a model decision took about 73–77 seconds and the full GUI task did not finish in time. By user choice, the current default path is [Gemma 4 E2B IT / official LiteRT-LM](on-device-gemma4.md). This document is the record of the preserved custom llama.cpp implementation.

[Document index](../README.md) · [On-device model installation](on-device-llama.md) · [Inference contract](../interfaces/inference.md)

## Implementation scope

Upstream OpenCL code in the pinned llama.cpp revision targets Adreno and Intel GPUs.
On the Pixel 8 Pro’s Mali-G715, the project’s `CausalityMaliOpenCL` ggml accelerator is attached.
The GPU API is the real device’s public `libOpenCL.so`; a CPU OpenCL device is not selected.
Real kernels run on the Mali device obtained with `CL_DEVICE_TYPE_GPU`, and their results are used.

- GPU: static model matrix multiplies for Q8_0, F16, and F32. Q/K/V projection, attention output projection, FFN gate/up/down, and the final logits projection.
- CPU: dynamic attention and KV ops, normalization, RoPE, activation, tokenization and sampling, and JSON validation.
- On GPU initialization or compute failure, the whole inference is not switched to CPU. If the current request has no real GPU matrix compute, it fails with OPENCL_NOT_USED.
- This is an accessibility text model; screenshot, VLM, and NPU features are not included.

This implementation is not a fused backend that keeps every op resident on the GPU. Activation transfer and synchronization between CPU and GPU have a cost,
and using OpenCL is not by itself a claim that the path is faster than the existing CPU path. Measurements are recorded in the reports below.

## ggml integration

The [native implementation](../../system_app/native/mali_opencl.cpp) registers as an ACCEL device in ggml backend API v3.
llama.cpp initializes this device before the CPU and places supported matrix ops on it.
The model’s original GGUF keeps mmap and the standard host layout. `n_gpu_layers=0` is the setting for that original memory placement;
actual matrix execution is performed with OpenCL in the registered accelerator’s graph_compute. Whether the GPU ran is checked with kernel counters and time, not with the layer setting.
A CPU repack buffer is not used, so the standard layout of a GGUF Q8_0 block (half scale + 32 int8 values) is preserved.

GPU weights are uploaded once per tensor and cached for later tokens and requests in the same task.
Input and output scratch buffers are reused when they are large enough. Large matrices use 16×16 tiles, and Q8 matvec uses work groups of 8 rows.
Dynamic KV views are placed on the CPU to avoid uploading the full stride range on every call.
Empty graph nodes and nodes without the COMPUTE flag are not executed.
Native, NDK, and AOSP caches are not deleted. The model file does not need to be downloaded again.

## Permissions and process

An ordinary `isolated_app` is forbidden from GPU access by AOSP policy. The current AOSP 16 image’s
`OnDeviceSandboxedInferenceService` binding action is placed on the app-private explicit service Intent so the service
runs in the `isolated_compute_app` domain. The AIDL is the project’s ILocalLlama; this is not a claim that the service implements the platform ODIS Binder contract.
OnDeviceIntelligenceManager’s system service and default provider settings are not changed.

On the device, the check covers the isolated UID, the `u:r:isolated_compute_app:…` domain, and the absence of INTERNET and AUTOMATE_UI permissions.
The service is exported=false and accepts only the original app UID. The GPU model process does not hold key or GUI input permissions.
No SELinux allow rule is added, permissive mode is not enabled, inference is not run as root, and vendor drivers are not copied.
`libOpenCL.so`, which is already on the vendor public library list, is declared in the manifest’s uses-native-library and loaded from there.

## Interface and measurements

ILocalLlama.capabilities() includes `compute_engine=OpenCL`, `opencl_required=true`, `cpu_auxiliary_ops=true`,
and the real UID, permissions, and SELinux domain.
The development openclProbe() opens the GPU device in the same isolated service and checks matrix accuracy, the cache, and the empty-graph case.
If another request is already active, it returns BUSY.

The real model-response receipt records the following values. The prompt, the model’s internal comparison text, and raw tokens are not recorded.

| Field | Meaning |
| --- | --- |
| runtime.gpu_matmul_calls_this_inference | Number of GPU matrix multiplies executed for the current model decision; 0 means execution failed |
| runtime.compute.gpu_matmul_calls | Cumulative count of real OpenCL kernel executions in the task |
| gpu_q8_matmul_calls | Number of real Q8 model matrix multiplies |
| gpu_kernel_time_ns | Cumulative GPU execution time measured from OpenCL profiling event START/END |
| gpu_uploaded_bytes | Cumulative size of weight and activation transfers |
| gpu_weight_cache_hits | Number of reuses of weights already uploaded |
| gpu_cached_weight_bytes | Size of GPU weights cached for the current task |

The `CausalityOpenCL` diagnostic log records only compute counts, GPU time, cache size, and error codes.
Time limits and cancellation are checked at the runner and at CPU/GPU work boundaries. Immediate cancellation of a single OpenCL kernel that has already been submitted is not guaranteed.

## Build and reproduction

```bash
bash scripts/build-agent-sdk.sh
python3 scripts/test-opencl-llama-pixel.py --install-apks --mode all
```

The existing Qwen3-1.7B-Q8_0 GGUF is used. For a first install, use the [on-device install tool](../../scripts/install-local-llama-pixel.py) first.
Khronos OpenCL-Headers are also pinned, with revision and license, in the [lock file](../../config/llama-cpp.json).
Standard vendor OpenCL is loaded with dlopen, so a separate ICD loader or vendor binary is not copied into the APK.
The Soong dependency for ARM64 AOSP includes libdl, and JNI output staging uses the existing sync tool.

- [GPU accuracy and isolation checks](../../artifacts/opencl-llama/opencl.json)
- [Real-model GPU dispatch check](../../artifacts/opencl-llama/probe.json)
- [Cancellation check](../../artifacts/opencl-llama/cancel.json)
- [Device checks](../../artifacts/opencl-llama/device-tests.log)
- [Full validation report](../../artifacts/opencl-llama/validation.json)

## Evidence

- [Pinned llama.cpp upstream OpenCL document](https://github.com/ggml-org/llama.cpp/blob/15fcfc7357f8de73671d39e7d8c594e1beb3052d/docs/backend/OPENCL.md)
- [Pinned Khronos OpenCL Headers](https://github.com/KhronosGroup/OpenCL-Headers/tree/82f60316cc142e7b21dc1d8983b26de18858fbd9)
- [AOSP service domain selection](../../aosp/android-16.0.0_r4/frameworks/base/services/core/java/com/android/server/am/ActiveServices.java)
- [AOSP compute-isolation GPU allow policy](../../aosp/android-16.0.0_r4/system/sepolicy/private/isolated_compute_app.te)
