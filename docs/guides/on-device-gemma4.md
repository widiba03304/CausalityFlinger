# Gemma 4 E2B IT · LiteRT-LM

The user-specified **Gemma 4 E2B IT** runs on the same official Android runtime as Google AI Edge Gallery.
The existing llama.cpp/Mali custom accelerator is preserved and can be selected separately in settings.

## Model and runtime

| Item | Pinned value |
| --- | --- |
| Model | `litert-community/gemma-4-E2B-it-litert-lm` |
| revision | `7fa1d78473894f7e736a21d920c3aa80f950c0db` |
| File | `gemma-4-E2B-it.litertlm`, 2,583,085,056 bytes |
| SHA-256 | `ab7838cdfc8f77e54d8ca45eadceb20452d9f01e4bfade03e5dce27911b27e42` |
| Android SDK | `com.google.ai.edge.litertlm:litertlm-android:0.18.1` |
| Inference settings | GPU, context 2048, compact output up to 48 tokens, greedy, thinking/MTP/generation grammar constraints off |
| Input | Accessibility text, button and scroll-region aliases, selection state, direction, and execution history |

The Gemma 4 E2B entry in Gallery `model_allowlists/1_0_23.json` and its update revision were used as reference.
The older `model_allowlist.json` is a Gemma 3n list, so it was not used as the basis for selecting the current model.
The model also supports image and audio, but **the project’s current local adapter is text only**.
There is no NPU, AICore, or GMS dependency. Official performance numbers from other devices are not treated as Pixel 8 Pro measurements.

## Components and permissions

`PromptExecutionService → LocalDecisionBackend(liteRt=true) → ILocalLlama → LiteRtService → official Engine/Conversation`

The name `ILocalLlama` reuses the existing Binder transport. The LiteRT service does not call llama.cpp JNI.
The request FD is JSON `system/user/grammar/schema/regex/runtime_options`; the model FD is read-only.
The current default LiteRT response is `["CLICK","t1"]`, `["DONE"]`, or `["STOP"]`. Generation-grammar initialization is skipped,
and the parser checks response length, type, command, and the target alias in the current observation, then converts the result into the shared decision.
If structure or allowed target and direction checks fail, regex constraints are turned on for one retry on the same observation and deadline. See [scroll search and validation](scroll-search.md).
The previous verbose+regex path is preserved for comparison instrumentation. See [performance measurements and quality limits](litert-performance.md).

The official Android Engine API takes a model file path. An AOSP isolated UID can read a received FD, but
reopening an app-data file by path is forbidden. That constraint is not bypassed and SELinux is not relaxed;
the official runtime runs under **a separate headless app UID, `com.causalityflinger.inference`**.
This app’s manifest has no INTERNET or AUTOMATE_UI permission and no launcher activity.
The exported service requires both a signature permission and an Agent UID check. It does not share a UID with the Agent app.

On first load, the model is copied to the inference app’s no-backup path, the SHA-256 is checked again, and the copy is selected atomically.
Because the Agent and the inference app each hold one model copy, device storage needs about 5.2 GB for the model.
The GPU compile cache is kept in a runtime-version and model-hash directory under the inference app’s no-backup/runtime-cache. The code-cache, which is deleted on APK update, is not used.
The GPU Engine is prepared when the service starts and **kept in memory across tasks**.
The first user request also uses the prepared Engine; the model is not unloaded when a task ends or the Binder connection drops.
Each decision’s Conversation is closed, and the next decision creates a new one. Raw prompts, responses, and reasons are not placed in ordinary logs.
Startup conditions at boot, settings, and model import, the read-only provider, permissions, and measurements are in the [resident-model guide](resident-model.md).
Removing the model in Agent settings leaves the inference app’s verified model copy and compile cache. Complete deletion is done by clearing the inference app’s data.

Cancellation is delivered with `Conversation.cancelProcess()`. If a native operation such as initialization does not finish, the inference app
terminates its own process after 5 seconds. The Agent does not execute input from a result that arrives after cancellation or the deadline.
There is no automatic cloud or CPU fallback. The existing Bridge checks of session, app, screen, and observation validity remain.

## Build, installation, and validation

Dependencies and the model address and hash are pinned in [`config/litert-lm.json`](../../config/litert-lm.json).
The preserved AOSP JDK 21 and pinned R8 9.5.34 are used to match Kotlin 2.4 metadata and Java 21 classes.
Download, AOSP, and llama.cpp build caches are not deleted.

```bash
python3 scripts/prepare-litert-lm.py
bash scripts/build-agent-sdk.sh
# The downloaded pinned .litertlm must be in downloads/models/.
python3 scripts/install-litert-gemma4-pixel.py
python3 scripts/test-litert-gemma4-pixel.py --install-apks
python3 scripts/pixel-prompt-demo.py --litert
```

In settings, select `On-device · Gemma 4 E2B IT`. Import allows only the pinned model.
The real inference test confirms correct-button selection, DONE for an already-checked goal, Engine reuse, distinct UIDs,
INTERNET and AUTOMATE_UI not granted, and cancellation. The test itself does not inject clicks.
The prompt demo validates from real modal input through Bridge clicks and the final settings observation, and saves the original video.

Measurements are recorded under `artifacts/litert-gemma4/`. OpenCL execution is not asserted from the GPU setting alone;
the runtime’s OpenCL creation log and the GPU device FD are checked together. An unfinished or failed demonstration is not reported as success.
Even on the GPU backend, some auxiliary work such as embedding, tokenizer, and sampler uses the CPU. That does not mean the entire computation is on the GPU.
This change is validated by building and installing the SDK APK; the full AOSP image is not rebuilt.

## Pixel 8 Pro validation results before optimization · 2026-11-28

| Check | Result |
| --- | --- |
| Real model decision | Display element selected / already-selected 2 minutes returned DONE; both cases passed |
| GPU API | Official runtime loaded the OpenCL library and logged OpenCL device creation |
| Permission separation | UID 10125, `platform_app`, INTERNET and AUTOMATE_UI both not granted, UID separate from the Agent |
| Engine reuse | Second decision in the same task had `model_cache_hit=true`, load count 1 |
| First GPU preparation | About 47.7 seconds. A first run that includes the initial model copy and preparation can be longer |
| Restart from the stored cache | Initialization 2,919 ms |
| Real button decision | First decision 11,576 ms, next decisions 9,257 / 8,134 ms |
| DONE for an already-selected state | 7,704 ms |
| Generation speed | About 6.5–7.2 tokens/s in this test (SDK-reported) |
| Cancellation | 1,535 ms, no input injection |
| Device checks / host checks | 43 / 60 passed |
| Real GUI task | Korean prompt → Display → Screen timeout → 2 minutes, 3 clicks / 6 input events |
| Independent goal check | Both the screen and `screen_off_timeout=120000` confirmed. Restored to the original 600000 after the check |
| Video | Unedited original of 53.86 seconds, starting from prompt-window input |

A sequencing bug that produced BUSY when the next request arrived before the previous response was cleared was fixed.
There was also a problem where passing selection state as only the CHECKED/UNCHECKED strings made the model press an already-selected value again.
The input now also includes the `current_selected_values` list obtained from Accessibility and an `already_selected` boolean for each target.
Both the synthetic-screen test and the real-device task were validated with this input. The synthetic fixture’s input and reasons exist only in the test report;
product runs do not record the raw prompt or reasons.

The runner’s own general GoalVerifier is still unimplemented. The specific settings goal above was checked separately by the test.
Current optimization results and the remaining completion-judgment error are tracked separately in the [performance validation document](litert-performance.md).

- [Full result](../../artifacts/litert-gemma4/validation.json)
- [Real model decision, permissions, and cache](../../artifacts/litert-gemma4/probe.json)
- [OpenCL runtime log](../../artifacts/litert-gemma4/opencl-runtime.log)
- [Real GUI task result](../../artifacts/litert-gemma4/prompt-demo/validation.json)
- [Original video filmed from the prompt](../../artifacts/litert-gemma4/prompt-demo/raw.mp4)

It was also delivered to the user PC as `/home/minjaekim/Downloads/Pixel8Pro-Gemma4-demo.mp4`.

## Official sources

- [Gallery repository](https://github.com/google-ai-edge/gallery)
- [Current Gallery model list](https://github.com/google-ai-edge/gallery/blob/main/model_allowlists/1_0_23.json)
- [Model card](https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm)
- [LiteRT-LM Android/Kotlin API](https://github.com/google-ai-edge/LiteRT-LM/blob/v0.18.1/docs/api/kotlin/getting_started.md)
- [Shared inference contract](../interfaces/inference.md), [Existing llama.cpp](on-device-llama.md), [Document index](../README.md)
