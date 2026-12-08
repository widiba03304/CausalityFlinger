# llama.cpp on-device backend

[Document index](../README.md) · [Inference contract](../interfaces/inference.md) · [Prompt entry](power-prompt.md)

The current OpenCL implementation is documented in the [Mali GPU backend](opencl-llama.md). The CPU initial-validation record below is history from an earlier version.

## Execution path

Double-press power → prompt modal → PromptExecutionService → DecisionBackend → LocalDecisionBackend →
Binder and a read-only FD → LocalLlamaService in an isolated UID → JNI/llama.cpp OpenCL GPU matrix compute and CPU auxiliary ops → StepDecision →
element-ID check against the current observation → AutomationBridge → ActionVisualizer and real input → repeat with a new observation.

In Agent settings, select **On-device · llama.cpp** or **Cloud · OpenRouter**.
Local mode needs no API key or internet, and on failure it is not sent to the cloud automatically. The existing cloud key and model selection are preserved separately.
The current product runner keeps the existing scope: up to 8 clicks in the same app, 240 seconds overall, and a single decision per observation.

## Model and observation scope

The initial profile is `Qwen3-1.7B-Q8_0.gguf` from the official `Qwen/Qwen3-1.7B-GGUF`.
The exact model, source revision, SHA-256, and size are pinned in the [lock file](../../config/llama-cpp.json).
The model is not placed in the APK or the system image; it is kept in the app’s no-backup private storage.
GGUF import in settings uses the Android document picker. After copying to a temporary file and checking the hash and GGUF header, the selection is changed;
on failure the previous selection is preserved. Compatibility of the real tensors and the chat template is checked on the first model load.
Other GGUF files can be imported, but execution quality is not guaranteed for every architecture, template, and size.
The file maximum is 4 GiB, 64 MiB of free space is left during copy, and import and deletion are blocked while a task is running.

This version uses **text-only accessibility input**. It is not a vision backend that understands screenshots.
The controller reports supportsImages=false and builds a new request without an image; if an image reaches the local adapter it is
rejected with CAPABILITY_MISMATCH. A PNG FD that accompanies a Bridge consistency observation is closed without being read or passed to the local model.
Screens with no accessibility elements, such as Canvas or games, cannot be operated with this model. Connecting a vision model and mmproj/mtmd is follow-up scope.

LocalPrompt assigns aliases such as t0 and t1 only to currently enabled, visible, CLICK elements,
and gathers each element’s child text, description, and selected or checked state. The model returns an alias instead of a long internal UUID.
An alias is valid only for that observation; after it is converted to the real element ID, the Bridge checks it again.
Input truncation of the original tree, the number of omitted targets, the label-length limit, and that no image was requested are stated in the input.
Label text alone does not replace general user-goal verification.

Local inference can take longer than the Bridge element lease of 30 seconds, so a new observation is collected after the result arrives.
The decision is rebound to the new element ID only when the original observation and the current one match on the **full restricted tree, parent relationships, names, state, button bounds, window, app, task, user, and display/rotation**.
If any of those differ, the step fails with STALE_OBSERVATION and does not click.
The existing lease and the Bridge’s checks are not loosened. The execution receipt records both the observation used for the model decision and the observation ID immediately before execution.

## Inference and resources

- Pinned llama.cpp revision, Android NDK 27.0.12077973, ARM64, CPU 4 threads, context 4096, batch 256, ubatch 128.
- The GGUF chat template is used. Qwen3 uses a non-thinking assistant prefix.
- GBNF constrained decoding that allows only the current target aliases, and greedy sampling. Results are at most 160 tokens / 4096 bytes.
  Internally the model compares state within 180 characters and then selects an action; the adapter strips the comparison text and converts the result to the shared decision DTO. The original comparison text is not preserved in logs or the execution receipt.
- The native model and context are reused for the duration of one task’s service binding. The KV cache is cleared at each step.
  This is not a claim that a persistent KV or prefix cache across reruns is implemented.
- When the task ends, the binding is closed and the service releases the model and context. APK, native, and AOSP build caches are preserved.
- Inference statistics are model-load count, cache reuse, input and output tokens, and elapsed time; the raw prompt, image, and token stream are not written to the log.
- cancel sets an atomic flag from a separate Binder call and checks it in the model-loading progress callback and the CPU decode abort callback.
  The controller also does not inject input from a result that arrives after cancellation or the deadline. Service death, OOM, and invalid output are task failures and are not grounds for retrying input.

## Process boundary

The service is exported=false and isolatedProcess=true. It has a UID different from the app and has no INTERNET or AUTOMATE_UI permission.
Instead of an arbitrary model path, an already-open read-only GGUF FD is passed. The model cannot open app files or keys directly.
The request JSON is also sent on a read-only FD, and the temporary file is deleted immediately after the call. Large observations are not passed as Binder strings.
The service accepts calls only from the original app UID and handles only one request at a time. It does not open an HTTP port or llama-server to the outside.
This is currently an internal adapter for the runner, not the full asynchronous v1 ledger or API.

The real AIDL is in [ILocalLlama](../../system_app/aidl/com/causalityflinger/agent/local/ILocalLlama.aidl) and the
[callback](../../system_app/aidl/com/causalityflinger/agent/local/ILocalLlamaListener.aidl).

## Build and installation

```bash
# Download and check the pinned source, incremental NDK build, and a platform-signed APK that includes JNI
bash scripts/build-agent-sdk.sh
# Install the APK and official GGUF on the Pixel attached to the verified USB SSH host minjaekim, and select local
python3 scripts/install-local-llama-pixel.py --skip-build
```

The NDK build can also be run separately with `bash scripts/build-local-llama.sh`. Upstream source is downloaded only the first time, and the Ninja cache is kept afterward.
Refreshing the development APK does not wipe userdata or the entire AOSP output. The system image does not need to be flashed again.
In an AOSP ARM64 build, sync-system-app.py stages only the JNI output under native-prebuilt/, and Soong includes it as an APK dependency.
The x86 emulator does not use this ARM64 library. The current on-device validation target is a physical Pixel 8 Pro.
If the existing unrestricted-ABI APK for x86 cloud development is needed, build without JNI using `CAUSALITY_AGENT_NATIVE=none bash scripts/build-agent-sdk.sh`. Local inference cannot be used in that APK.

## Validation

Unit and device checks cover rejection of alias misuse, nested checked state, rejection of extra output, rebinding a slow response to the same observation and rejection of state, coordinate, or task changes, image rejection, invalid model import, persistence of backend selection,
and the real absence of INTERNET and input permissions on the isolated UID. Real GGUF inference and cancellation run in a separate instrumentation tool.
`python3 scripts/test-local-llama-pixel.py --install-apks --prompt` runs real inference, cancellation, and device tests on a prepared device, then records from prompt input.

- [Device tests](../../artifacts/local-llama/install-and-tests.log)
- [Real model inference](../../artifacts/local-llama/probe.json)
- [Cancellation check](../../artifacts/local-llama/cancel.json)
- [Full validation report](../../artifacts/local-llama/validation.json)

## Upstream evidence

- [llama.cpp official Android build document](https://github.com/ggml-org/llama.cpp/blob/15fcfc7357f8de73671d39e7d8c594e1beb3052d/docs/android.md)
- [C API of the pinned revision](https://github.com/ggml-org/llama.cpp/blob/15fcfc7357f8de73671d39e7d8c594e1beb3052d/include/llama.h)
- [Official Qwen3-1.7B GGUF model card](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/tree/90862c4b9d2787eaed51d12237eafdfe7c5f6077)

### On-device results of the initial CPU version (earlier record)

On a Pixel 8 Pro, 40 device checks and 60 host checks passed.
The real GGUF selected the correct element for a Korean request, returned DONE for an already-selected value, and cancellation during inference was confirmed (about 1.67 seconds).
For the real prompt “Open display settings and change the screen timeout to 2 minutes,” the model chose three element clicks and DONE.
The Settings app and its source were not modified; the final screen_off_timeout=120000 ms was checked independently and then restored to the original 600000 ms.
The isolated UID was 99010, and it had neither INTERNET nor input permission. Four local model decisions were used, with no cloud call and no automatic fallback.
The model was loaded once and reused on later steps. The click decisions took about 30.7 seconds, 32.3 seconds, and 24.0 seconds.
An earlier problem, in which the small initial model’s direct action generation chose a re-click instead of completion, was addressed by generating an internal state comparison and then selecting the action.
Passing this one scenario does not guarantee accuracy for arbitrary apps or goals.

- [Original recording from prompt input through the end, 129.078 seconds](../../artifacts/local-llama/prompt-demo/raw.mp4)
- [Receipts by action, inference, and new observation ID](../../artifacts/local-llama/prompt-demo/validation.json)
- [Settings screen with on-device selected](../../artifacts/local-llama/settings.png)

The original was also copied to `Downloads/Pixel8Pro-on-device-demo.mp4` on the USB PC, and the file size was checked.
