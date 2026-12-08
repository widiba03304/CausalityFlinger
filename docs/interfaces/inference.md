# AgentService ↔ InferenceBackend contract v1

Status: the full v1 ledger and API are not yet implemented. The current product runner selects OpenRouter, Gemma 4 and LiteRT-LM, or llama.cpp through an internal DecisionBackend adapter. See [Gemma 4 implementation and validation](../guides/on-device-gemma4.md). It uses the [common DTOs](common.md). Cloud and Local follow the same decision meaning and error rules.

## Interface

| Method | Response | Rule |
| --- | --- | --- |
| capabilities() | BackendCapabilities | backend_id, CLOUD or LOCAL, protocol, image support, input limits, and the supported action list |
| submitInference(DecisionRequest, listener) | Asynchronous Receipt, then DecisionResponse or Error | No permission to execute input |
| getInference(inference_id) | PENDING, RUNNING, COMPLETED, CANCELLED, FAILED, or UNKNOWN | Query used to recover from cancellation or a lost response |
| cancelInference(inference_id, request_id) | Cancellation accepted | Actual model interruption is best effort; a late response is not executed |

AgentService to the adapter is a suspend or asynchronous in-process call. When LocalBackend connects to a separate process,
the same meaning is passed with `IInferenceService` and a callback. A large image uses a read-only FD.
A large DecisionRequest itself is also passed as a JSON artifact plus FD under the [Binder binding rules](android-bindings.md).
getInference's InferenceStatus is inference_id, state, response, and error. response is present only for COMPLETED,
error is present only for FAILED, and UNKNOWN is null/null. The correspondence between the Receipt's operation_id and inference_id is also stored in the ledger.

BackendCapabilities includes supported_action_types, supports_images, max_context_tokens,
max_input_bytes, max_image_count, and max_image_width and height. v1 allows at most one image at a time
and one decision per response. Each limit applies the smaller of the backend limit and the device policy.
An image is not silently dropped and omitted when sending to a text-only model. The input is rebuilt to fit the capability, or CAPABILITY_MISMATCH is returned.

## Request

A DecisionRequest has protocol_version, request_id, context, timeout_ms, inference_id, observation_id,
goal, success_conditions, allowed_action_types, and model_input.

model_input is the current window and display, the selected UI elements, an optional image ref, and a summary of recent actions.
History is owned by AgentService. A provider conversation ID is only an internal implementation optimization and is not a basis for recovery.
Whether nodes or history were abbreviated, and whether the image was downscaled, is stated as omission information.
Logs, UI text, and model responses cannot widen allowed_action_types or the permission scope.

The model prompt template, model revision, and generation settings are left as versions in the inference metadata.
The raw prompt and image are not copied into the default trace event.

## Response

A DecisionResponse includes inference_id, observation_id, backend_id, and decision.

| decision.kind | Fields | Who executes |
| --- | --- | --- |
| ACT | action, and an expected_effect array | AgentService validates it, creates a new action_id, and calls the Bridge |
| WAIT | wait_ms, reason | AgentService takes a new observation after a timer |
| NEED_OBSERVATION | reason | Recollect a supported observation; permission cannot be widened |
| FINISH | reason | A new final observation and a GoalVerifier run |

An ACT element_id must be inside the request observation. TAP coordinates are also attributed to that observation's display.
An unsupported tool, a free-form shell, or a mixed multi-command is rejected with INVALID_ARGUMENT.
The reason string is for logging and display. Whether to execute is not extracted from natural language.

AgentService compares the response's inference_id and observation_id with the task and session stored in the ledger.
A response after cancellation, termination, or a session change is retained as stale and is not executed as an action.
It is not discarded solely because time passed or because of an unrelated pixel change, but target validation immediately before execution is always performed.
The action a response points at is accepted only once in the runtime ledger.

## LocalBackend lifetime

prepareModel(model_id, revision, resource_budget) to READY is a separate asynchronous initialization and shares the task deadline.
Process exit or OOM during load or inference is UNAVAILABLE or RESOURCE_EXHAUSTED. It is not a reason to re-execute active input.
Automatic cloud fallback is possible only when the Controller's backend_policy is AUTO and the transmission scope is allowed.
LOCAL_ONLY does not send to the cloud in order to replace a network failure.

Model weights, tokenizer, vision encoder, KV cache, and the runtime version are internal backend details.
The model's actual image and tool support, and its memory limit, are reflected in capabilities after measurement.
The current AOSP build does not assume that GMS or AICore is present. The current model is Gemma 4 E2B IT and uses the official LiteRT-LM Android GPU runtime. A separate screenless app UID is not given internet or input permission, and only the Agent connects to the Binder service through a signature permission. The previous llama.cpp OpenCL path can also be selected separately. Both local paths are currently accessibility-text only, and they share the runner AIDL below.

Examples: [request](../examples/decision-request.json), [response](../examples/decision-response.json),
[capability](../examples/backend-capabilities.json). Cloud transport mapping is the [Gateway contract](cloud.md).

## Current runner AIDL (distinct from the full v1 contract)

`ILocalLlama.infer(requestId, modelIdentity, modelFd, requestFd, timeoutMs, listener)` accepts one request.
modelIdentity is the SHA-256 computed when the model is obtained, and both FDs are read-only. The JSON in requestFd is system, user, grammar, schema, regex, and runtime_options, at most 64000 bytes.
The callback is onResult(requestId, decisionJson, elapsedMs) or onError(requestId, errorCode). A string result is at most 4096 bytes.
The verbose comparison path of llama.cpp and LiteRT checks the length of the reason used for internal state comparison and removes it. The current default LiteRT path converts the compact array below into a common action and element_id decision. The raw response and the comparison text are not recorded in the product log.
`cancel(requestId)` stops only the matching active request. `capabilities()` provides whether the model is text-only, the isolated UID, the actual network and input permissions, and execution statistics.
DONE and STOP require an empty element_id. CLICK_ELEMENT requires an alias from the current observation, and the adapter converts it to the real element ID.
Native code does not have coordinates, the Bridge, or permission to execute input. A request is not automatically re-executed after the client or service exits.
getInference, a durable ledger, and process-restart recovery are not implemented on this API.

GPU, cache, permission separation, and measurement fields for Gemma 4 are in the [LiteRT-LM guide](../guides/on-device-gemma4.md).

The existing llama.cpp OpenCL implementation, operation split, and measurement fields are in the [GPU backend guide](../guides/opencl-llama.md).

## Current LiteRT internal protocol: compact_v1

The product default `runtime_options` are `compact=true`, `backend=GPU`, `speculative=false`,
`constrained=false`, and `thinking_budget=0`. CPU, MTP, grammar constraints, and thinking tokens are changed only in comparison instrumentation.
These fields are internal signature-Binder settings. A model response or an app screen cannot change them.

| Model response | The adapter's common decision |
| --- | --- |
| `["CLICK","t1"]` | `CLICK_ELEMENT` and the real element_id that corresponds to t1 in this observation |
| `["SCROLL_DOWN","s0"]` / `["SCROLL_UP","s0"]` | The scroll-region ID and direction in this observation. Supported in the current Gemma compact path |
| `["DONE"]` | `DONE`, empty element_id |
| `["STOP"]` | `STOP`, empty element_id |

Only one array is allowed. Trailing data, a wrong length, type, or command, or an ID that is not a current alias is rejected.
Even if a regex is not enforced at generation time, validation before execution is not skipped. The result is not converted into arbitrary coordinates or a shell.
The Bridge's checks for a new observation, the session, and target validity still apply. A malformed response has no automatic cloud fallback.
DONE is the model's judgment that it is finished. It does not mean a general GoalVerifier implementation or a guarantee that the real goal was achieved.

The input includes `current_page_title_candidates` (a heuristic that these are title resource texts outside the click targets),
`screen_text`, `current_selected_values`, per-target `already_selected`, and history and omission information.
A title candidate is not a verified page ID and is not used for automatic completion judgment.

The millisecond fields of `usage.runtime.timing` are `queue_wait_ms`, `payload_read_ms`, `engine_init_ms`,
`conversation_create_ms`, `send_message_ms`, `benchmark_read_ms`, `conversation_close_ms`, and `other_worker_ms`.
`send_message_ms` includes both prefill and decode. The SDK's prefill and decode token counts, speed, and TTFT are kept separately.
`client_elapsed_ms` is the client time including binding and transfer, and it is not assumed to equal the sum of the worker intervals.
`generation_constrained`, `speculative_decoding`, `thinking_token_budget`, `decision_format`,
and `output_characters` are also kept. Each run creates a new Conversation, and the Engine and disk GPU cache of the same task are reused.

Performance comparison, reproduction commands, and failure cases are in [Pixel LiteRT performance validation](../guides/litert-performance.md).

## Current LiteRT resident-model lifetime

`LiteRtService` is kept as a started foreground service, and `onStartCommand` schedules model preparation on a worker.
The Engine is prepared without a first user `infer`. The Agent's boot and package-update receiver, and the settings app, start the service for the selected model.
The client checks READY and then sends infer. An infer before preparation is `MODEL_NOT_READY` and does not perform the model's first load in its place.
When a task ends, the Binder connection is released, but the Engine is not closed. The Conversation is closed after each decision.

The read-only model provider used at start is `content://com.causalityflinger.agent.localmodel/gemma4`.
Both the LOCAL_INFERENCE signature permission and the real inference UID are checked. Agent data other than the model is not provided.
SHA-256 is verified on the first copy, and an existing verification file and the GPU disk cache are kept.

capabilities adds `pid`, `service_instance_id`, `resident_service_started`, `model_loaded`,
`model_load_count`, `preparation_state`, `preparation_error`, `startup_prepare_ms`, and `gpu_device_open`.
`startup_prepare_ms` is the model-preparation time at service start and is distinct from user inference time.
READY means model preparation is complete. It does not mean a GUI task achieved its goal.
If the OS kills the process, the next service start prepares again. GUI input is not automatically recovered or re-executed.
See the [full lifetime and validation](../guides/resident-model.md).

## Current Gemma scroll-search extension

`scroll_containers` and `allowed_scroll_decisions` list the region aliases and directions allowed in the current observation.
`recent_actions.visible_content_changed` is information about the screen change from the previous scroll.
The adapter validates SCROLL_DOWN or SCROLL_UP and the current s alias. The runner revalidates the observation and then converts it to a SWIPE inside the region.
The existing common click parser and another provider's action list are not quietly widened. Arbitrary coordinates from the model are not allowed.

A LiteRT compact response-validation error turns grammar constraints on and retries once. The same decision is requested again without new GUI input and without a new observation,
and the original deadline and cancellation state are kept. `format_retries` of 0 or 1, `runtime.generation_constrained` of the final attempt,
and `client_elapsed_ms` including the whole retry are recorded. This is not a cloud fallback and not an automatic correction of a semantically wrong click.
See [instructions, execution limits, and validation](../guides/scroll-search.md).
