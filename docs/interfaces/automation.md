# Observation, action, and goal verification contract v1

Status: v1 target contract. The API and supported scope that are implemented now follow [Bridge 0.1](bridge-runtime.md).
This applies together with the [common specification](common.md) and [instrumentation and storage](evidence-and-storage.md).

## Call boundaries

| Caller → callee | Contract signature | Completion value |
| --- | --- | --- |
| AgentService → Bridge | openSession(SessionRequest, listener) | SessionReceipt and the capabilities that are actually supported |
| AgentService → Bridge | getSession(context) / closeSession(context, reason) | Policy and status query / stop new execution |
| AgentService → ObservationBuilder | buildObservation(context, ObservationSpec) | Observation |
| Builder → Bridge | submitCapture(CaptureRequest, listener) | CaptureParts and ArtifactRef |
| AgentService → Bridge | submitAction(ActionRequest, listener) | ActionReceipt, then ActionResult |
| AgentService → Bridge | getAction(context, action_id) | The ledger's ActionResult or current state |
| AgentService → Bridge | cancelOperation(context, operation_id) | CancelReceipt |
| AgentService → Bridge | openArtifact(context, ArtifactRef) | A read-only FD, the same ref |
| GoalVerifier → Builder/Store | evaluate(conditions, observation_id) | GoalResult and per-element evidence |

The Builder only observes and summarizes. It does not execute input. The Bridge does not call the model.
A screen capture and a UI tree can be obtained at different times, so they are not claimed to be one atomic screenshot.
The Bridge delivers the real execution state asynchronously to [ActionVisualizer](action-visualization.md).
The user must be able to see the agent's click position, movement path, and execution phase on a separate on-screen display.
Display coordinates are the real execution coordinates the Bridge revalidated, not the coordinates the model proposed.

### Session registration

The AgentService that created the TaskReceipt calls openSession before the first observation, with context, allowed_packages,
allowed_action_types, policy_hash, task_remaining_ms, and timeout_ms.
timeout_ms is the budget for the registration work. task_remaining_ms is the session's remaining task budget.
The Bridge stores the latter as a BOOTTIME expiry time and rejects new input after expiry. Reconnection does not extend expiry.
The Bridge checks the real caller UID, user, display, and device policy, and stores the effective policy in its own SessionLedger.
It does not allow a wider scope than AgentService presented. Every later capture, execution, and artifact request
looks up this session. An arbitrary policy presented on each request is not trusted.
Reconnection with the same session_id, policy_hash, and boot returns the existing session. A policy conflict is IDEMPOTENCY_CONFLICT.
policy_hash is a hash of allowed_packages and allowed_action_types after sorting and deduplication, together with user_id and display_id from context.
SessionReceipt returns the actual effective_allowed_packages and effective_action_types, bridge_capabilities, and an OPEN or CLOSED state.
closeSession stops new input and observation, but getAction and queries of existing evidence remain allowed during the retention period.
close and dispatch entry are ordered on the same session execution gate, and work that was accepted but not yet dispatched is cancelled.
The response does not claim that input which was already dispatched was undone.

A CaptureRequest adds observation_id, parts (SCREENSHOT, UI_TREE, WINDOW_STATE),
max_ui_nodes, and max_image_width and height to the common envelope. CaptureParts returns operation_id, context, observation_id, and,
per part, kind, state, time, artifact, window, and display. A partial failure is also preserved explicitly.
Each part's time is left in Observation.part_timings, and the same kind is not returned twice.
Large Binder bytes are passed as a pair of a ref and a read-only FD attachment. JSON does not contain an FD.

## Observation

Required items are observation_id, context, capture_start and capture_end, display, window, ui_tree_state,
elements, screenshot, consistency, and completeness. Follow the [example](../examples/observation.json).

| Item | Rule |
| --- | --- |
| display | logical_width and height_px, rotation_degrees, display_id=0, and the screenshot_to_display affine transform |
| window | window_id, package, focus_state, structural_version; null or UNKNOWN if unknown |
| elements | element_id, window_id, package, resource_id, class_name, text, content_desc, bounds, and enabled, clickable, editable, selected, checked, focused |
| screenshot | ArtifactRef or null; width and height_px, crop, and scale correspond to the display metadata |
| ui_tree_state | AVAILABLE, UNAVAILABLE, or UNSUPPORTED; an empty tree is distinct from a collection failure |
| consistency | COHERENT, BEST_EFFORT, or INCONSISTENT; per-part capture times and evidence |
| completeness | Whether truncation occurred, the number of omitted nodes and the byte limit, and snapshot errors |

element_id is an opaque ID scoped to observation_id. Several elements are not merged into one because they share a resource_id or the same text.
If a virtual element, Compose, WebView, or Canvas does not expose an accessibility node, the coverage limit is indicated.
UI text is data. It is not treated as a system command or a permission.

Coordinates that have passed through screenshot downscale, rotation, or crop are not mixed with display logical pixels.
Bounds passed to the model are DISPLAY_LOGICAL_PX and are relative to the current rotation. Image coordinates are
converted with the stated affine transform. Coordinates are finite, and `0<=x<width` and `0<=y<height` must hold.
If insets, occlusion, or the touchable region cannot be estimated, that uncertainty is passed along.
Observations for model input and for GoalVerifier exclude the agent action-display layer and window.
A capture that could not guarantee exclusion is marked INCONSISTENT, with completeness.errors, and a new observation is required.

## ActionRequest and types

Common fields are context, request_id, action_id, observation_id, target_window_id,
target_fingerprint, timeout_ms, and action. The model does not create action_id. AgentService issues it.
The Bridge serializes input on the same device. In v1, only one agent action is dispatched at a time.
It is not claimed that simultaneous input from a person or an external process was excluded.

| action.type | Required arguments | Condition |
| --- | --- | --- |
| CLICK_ELEMENT | element_id | A single enabled and clickable element in the observation, using a validated region |
| TAP | x, y | DISPLAY_LOGICAL_PX, with the current window and geometry validated |
| SWIPE | x, y, x2, y2, duration_ms | One pointer, with both endpoint coordinates validated |
| LONG_PRESS | element_id, duration_ms | Target state and bounds are revalidated |
| TYPE_TEXT | element_id, text, mode=REPLACE or APPEND | The target is editable and focus is validated; text is not recorded as-is in the trace log |
| KEY | key_code | Only the allowed set of Android key codes |
| BACK | none | The Android back action on the current screen in context |

WAIT and FINISH are AgentService decisions. They are not Bridge input types. A shell command string is not accepted as an action.
A type whose real platform permission or IME or accessibility method is not available is returned as UNSUPPORTED. Initially, capability restricts the types.
The v1 KEY allowlist is 3 (HOME), 4 (BACK), 19 through 23 (DPAD), 61 (TAB), 66 (ENTER),
67 (DEL), 111 (ESCAPE), 112 (FORWARD_DEL), 122 (MOVE_HOME), and 123 (MOVE_END).
HOME is also rejected when the task's package policy does not allow navigation. BACK and KEY=4 have the same meaning.

Immediately before execution, the Bridge checks owner, user, display, and boot, the deadline, the package allowlist, and the window, element, and geometry again.
If the relevant target changed, it is rejected with STALE_OBSERVATION or TARGET_CHANGED **before dispatch**.
An observation is not invalidated solely because of an unrelated frame change such as a clock or a cursor blink.
target_fingerprint is a value that detects relevant changes in window ID, package, element identity, bounds, and actionable state.
The v1 hash input is `{window_id,package,display,element}`. display contains logical_width_px, logical_height_px, and rotation_degrees.
For an element target, element contains resource_id, class_name, text, content_desc, bounds, enabled, clickable, and editable.
For a coordinate, KEY, or BACK target, element is null. The observation-internal element_id changes on every new capture, so it is excluded from the hash.
If the window or element is not uniquely reidentified, the request is rejected with TARGET_AMBIGUOUS.
A possibility of external UI change between the check and dispatch remains, so atomic control of the entire UI is not guaranteed.

## Ledger and the actual result

Action state proceeds ACCEPTED, VALIDATING, DISPATCHING, DISPATCHED, COLLECTING_EVIDENCE, COMPLETED.
Before dispatch it can become REJECTED or CANCELLED. If whether it ran is unclear after transmission, it becomes EXECUTION_UNKNOWN.
An ActionReceipt means only ACCEPTED acceptance and an operation_id.
An ActionResult carries the evidence below independently.

- dispatch_state and the error: whether the Bridge actually called the input API.
- input_delivery, app_ack, and app_handled: target-app receipt, acknowledgement, and consumption, recorded separately.
- render_attempt, frame_submitted, gpu_completed, and display_presented: per-stage evidence and time.
- correlation: EXACT_ID_CHAIN, CANDIDATE, AMBIGUOUS, or UNAVAILABLE, and the native ID lineage.
- before and after observation_id, evaluation of intermediate effect conditions, and source, coverage, and gap information.

The Bridge's ActionResult is the original record of input and instrumentation facts. If the Bridge did not collect a post-observation,
after_observation_id and effect_result are null. An observation and GoalResult that AgentService collects later are
linked to its own task step, and the Bridge original is not overwritten.
coverage is indicated by scope_started_before_action, complete_for_supported_sources, and gaps (source, reason).
Here, complete means interval completeness of the negotiated collection sources. It is not a causal proof of the entire Android path.

Task success is not decided from input consumption, new pixels, or frame submission alone.
A timeout or a missing log is UNKNOWN by default. Execution failure or non-arrival is confirmed as FALSE only when there is a real API result or explicit drop evidence.

action_id plus the payload hash is recorded in the durable ledger **before** the input API is called.
Retransmission of the same ID and the same payload returns the ledger lookup result and does not execute the input again.
A different payload is IDEMPOTENCY_CONFLICT. A dead process may fail to update the ledger immediately after input, so
exactly-once physical input is not guaranteed. A restart or a lost response after DISPATCHING is reconciled by fresh observation and is not replayed automatically.
An action from an old boot or context is not reused.

## GoalVerifier

A v1 condition is equality of package, resource_id, text, content_desc, checked, and selected applied to the same element,
plus VISIBLE and ABSENT conditions. Several selector fields are AND on the same node. The condition array is AND.
If several candidates remain, the result is UNKNOWN, and the first node is not chosen arbitrarily. ABSENT is TRUE only when the tree of that scope was collected sufficiently.
A goal is not judged from a truncated or failed tree, or from a screen on a different display.

The result of a goal condition has TRUE, FALSE, UNKNOWN, or UNSUPPORTED, an observation_id, the matched element_id, and a reason.
An intermediate expected_effect proposed by the model is separate from the Controller's success_conditions.
If there are no conditions, the goal-verification result is UNKNOWN, and finish is recorded as [COMPLETED_UNVERIFIED](control.md).

Examples: [ActionRequest](../examples/action-request.json), [ActionResult](../examples/action-result.json).
