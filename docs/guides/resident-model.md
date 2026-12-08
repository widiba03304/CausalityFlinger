# Preparing the Gemma model at service start and keeping it resident in memory

The current Gemma 4/LiteRT path **loads the model when the service starts and keeps the Engine after a request ends**.
The first user prompt is not used as the start of model loading.
Previously the Engine was reused across several clicks in one request, but when the request ended and the Binder connection was released, the Engine was closed too.

## Startup and lifetime

| Point in time | Behavior |
| --- | --- |
| Settings app opened, a selection made, or import finished while a LiteRT model is selected and installed | Start the inference foreground service |
| Boot completed, or the Agent APK updated | Start the service if a LiteRT model is selected |
| Inference service start | A worker prepares the model. `PREPARING → READY`; no user inference request is required |
| A request arrives during preparation | The Agent waits for READY. Initialization is not run twice |
| First user request | Reuse the GPU Engine that is already initialized |
| End of each decision | Close the Conversation to clear that decision’s state |
| End of the whole request, or Agent Binder disconnect | Keep the Engine and GPU resources. No automatic release based on idle time |
| Next request | Reuse the same Engine with a new Conversation and the current screen input |
| Model removed | The settings app stops the inference service, which releases memory. The existing disk cache is preserved |
| OS process exit, explicit force-stop, reboot, or inference APK update | The existing memory is gone. When the service starts again, the model is loaded again |

`START_STICKY` and a `specialUse` foreground service separate the service lifetime from task binding.
Foreground status raises the priority of staying resident in memory, but it is not a guarantee against Android memory reclaim or a user force-stop.
A restart includes a fresh model preparation and does not automatically rerun a GUI task that had ended.
This change applies to the currently selected LiteRT path. The lifetime of the preserved llama.cpp path was not changed.

## Model delivery and permissions

At service start, a read-only FD is opened from the Agent’s `content://com.causalityflinger.agent.localmodel/gemma4`.
The provider checks both the signature permission and **the caller’s real inference-app UID**.
It serves only the currently imported pinned Gemma model, and does not support arbitrary paths, writes, or query/insert/update/delete.
The first time, the file is copied into the inference app while size and SHA-256 are verified. A file already verified and stored, and the GPU compile cache, are reused.

The inference app has a separate UID and continues to have neither internet nor input permission.
The newly used permissions are about keeping a foreground service and accessing the read-only model provider.
The Agent gains a boot-completed receiver. Model prompts and responses are not added to ordinary logs.

The Engine is prepared at service start, and the Agent sends `infer` only after `capabilities()` shows
`resident_service_started`, `model_loaded`, and `preparation_state=READY`.
`infer` with no model is rejected with `MODEL_NOT_READY`. The default model’s first initialization is not performed inside `infer`.
An instrumentation path that changes the settings of an already prepared Engine, for CPU and MTP comparison, is kept separately.

Metadata for status checks is `pid`, `service_instance_id`, `model_load_count`, `startup_prepare_ms`,
`preparation_state`, `preparation_error`, and `gpu_device_open`. Together with the per-request statistic
`runtime.model_cache_hit`, this distinguishes service restart, model reload, and reuse.
What is kept is the model weights; this is not a feature that carries the previous request’s conversation or KV state into the next request.

## Validation on a physical Pixel 8 Pro

| Check | Result |
| --- | --- |
| Model prepared before any inference call | READY, GPU device open, load count 1, inference statistics an empty object |
| Model preparation at service start | 3,044 ms. Existing model and GPU disk cache used |
| Agent force-stop | Inference PID 19800 kept |
| First request from a new Agent process | Same service instance, load count 1, cache hit |
| Decisions from different requests | 1,537 / 1,507 ms, with a disconnect and a 2-second wait between them, and no reload |
| Cancellation, then a new request | Cancelled at 133 ms, then CLICK/DONE passed on the same Engine |
| Inference process idle memory | Android-reported PSS about 2.25 GiB / RSS about 2.38 GiB |
| Real GUI control | Prompt input → Display → Screen timeout → 2 minutes, 3 clicks and 6 events |
| Real decision times | 1,643 / 1,508 / 1,459 ms. All three decisions were cache hits; initialization intervals 10 / 3 / 3 ms |
| Independent goal check | UI and `screen_off_timeout=120000` confirmed, then the previous `600000` restored |
| Device / host checks | 46 / 60 passed |
| Original video | 22.93 seconds. Delivered to PC Downloads as `Pixel8Pro-Gemma4-resident-demo.mp4` |

Android was confirmed to report `isForeground=true` and `startRequested=true` even in the idle state when the app is not bound.
This validation performed a cold start of the inference service without a reboot. The boot and package-update receiver is registered; this is not a claim that a real reboot test was performed.

The existing response-shortening and generation-grammar settings, and the parser and Bridge revalidation, are unchanged.
The known model error of failing to judge an already-open page as complete, and the unimplemented general GoalVerifier, also remain.
This change is about model lifetime; it is not a claim that model decision accuracy improved.

```bash
bash scripts/build-agent-sdk.sh
python3 scripts/test-litert-gemma4-pixel.py --install-apks \
  --output-dir artifacts/litert-resident-model
python3 scripts/pixel-prompt-demo.py --resident
python3 -m unittest discover -s tests
```

The `startup` check confirms that the Engine is loaded before the first inference.
It then force-stops the Agent and confirms that the inference PID remains, and that the next process’s first request uses the prepared model.
`resident` checks that the same Engine is reused across independent backend instances even after the connection is dropped.
Cancellation requests at the 100 ms mark so that an in-progress request is reliably cancelled even on a warm model, and recovery is then validated with a new request.

- [Final validation](../../artifacts/litert-resident-model/validation.json)
- [Preparation state before the first inference](../../artifacts/litert-resident-model/startup.json)
- [Service kept after the Agent exits](../../artifacts/litert-resident-model/lifetime.json)
- [Model reuse across different requests](../../artifacts/litert-resident-model/resident.json)
- [Real GUI task](../../artifacts/litert-resident-model/prompt-demo/validation.json)
- [Original video](../../artifacts/litert-resident-model/prompt-demo/raw.mp4)
- [Model, installation, and permissions](on-device-gemma4.md) · [Earlier performance comparison](litert-performance.md) · [Inference contract](../interfaces/inference.md) · [Document index](../README.md)

## Additional compound-goal attempt · failure record

At the user’s request, a more complex task was tried: “change screen timeout to 2 minutes → return to the Settings home → turn on battery-percentage display.”
A Korean request, an English request, and an English request that stated the steps and the termination condition were each run, and all three failed with `STEP_LIMIT`.
The real LLM chose the next click from the current accessibility observation every time. The recording host did not execute the operation sequence in its place.

On the Korean request, the 2-minute item was selected repeatedly; on the two English requests, after selecting 2 minutes the run repeated Navigate up and re-entry into Screen timeout.
It did not reach the battery-percentage setting. The parent-screen button exists in the real accessibility information, so this failure is not explained by the button not being exposed.
The current runner does not track completed subgoals separately; it passes the original full goal and the click history to every decision.
This result shows that the model’s performance on compound goals is not yet stable, and it must be kept distinct from the successful single-goal demonstration.

The videos were not edited. After each attempt, screen timeout was restored to 600000 ms and the previous battery-percentage setting to its unspecified state.
The failure video was delivered to the user PC as `Downloads/Pixel8Pro-Gemma4-complex-attempt-failed.mp4`.

- [Three attempts, failure causes, and restore confirmation](../../artifacts/litert-complex-demo/validation.json)
- [Original video of the English compound-goal attempt](../../artifacts/litert-complex-demo/attempt-2/raw.mp4)
- [Korean-request result](../../artifacts/litert-complex-demo/attempt-1/validation.json)
- [Result of the request that stated the steps](../../artifacts/litert-complex-demo/attempt-3/validation.json)
