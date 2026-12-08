# Interface validation and implementation order

Written: 2026-11-24. This document is the acceptance criteria for the design. It does not mean that the services and APIs below are already implemented.

## Mapping from the current implementation to the planned layout

| What exists now | Component it will correspond to | What is missing now |
| --- | --- | --- |
| `scripts/gui-agent-feedback.py` | Behavioral reference for ObservationBuilder, GoalVerifier, and the Bridge client | Android service, Binder, and a persistent task loop |
| `scripts/analyze-gui-trace.py`, `scripts/analyze-gui-pipeline.py` | Reference for the TraceCollector parser and ID linkage | In-Android collection adapter and subscription API |
| `trace_probe/native/trace-marker.c` | Reference for device monotonic time and action intervals | Propagation of the native action ID to every layer |
| CausalityGUI instrumentation in AOSP and the `instrumentation/` patches | Instrumentation input | AIDL, permissions, and storage for the new services |
| `scripts/test-gui-trace.py`, `scripts/report-gui-audit.py`, `tests/` | Regression checks for the host tools | Android integration tests for the new contracts below |
| `system_app/` | The Controller's OpenRouter settings screen | Connection to task control and the automation execution service |
| `automation_bridge/` | AutomationBridge / ActionVisualizer 0.2, accessibility observation, and element-ID tap | Text input, the full v1 API, and connection to an always-on AgentService |
| `OpenRouterTapClient` and the `CloudTapDemo` development instrumentation | InferenceBackend/CloudGateway/LocalBackend | A shared backend, Gateway, and on-device runtime beyond the direct single-tap cloud demo |

The confirmed scope and unobserved intervals of the current instrumentation are preserved in the [GUI operations guide](guides/gui-tracing.md).
Existing unit and on-device test results in that document are not reused as conformance records for the new services.

## Specification-file validation

The [JSON Schema](schemas/interface-v1.schema.json) is Draft 2020-12 and validates the named DTOs in `$defs`.
The schema root itself is not an API payload type. For example, ActionRequest is validated
together with the schema's `$defs`, as in `$ref="#/$defs/ActionRequest"`.
The [example manifest](examples/manifest.json) connects each file to the type to validate.
IDs, hashes, timestamps, screens, and evidence in the examples are all **synthetic data for the design**. They are not records of real service calls.

The schema checks fields, types, enumerations, basic numeric limits, a single decision type, and the response combination for each state.
The items below are checked separately as semantic validation in the receiving component.

| Check | Required expected result |
| --- | --- |
| Duplicate JSON keys or non-finite numbers, unknown major/action/decision | Parse or validation failure, no input execution |
| 64-bit timestamps and IDs, uint32 native event IDs | Precision preserved as strings; actual signed and unsigned ranges are also checked |
| Caller UID, user, display, boot, and session policy | Permissions claimed in a forged body are ignored; out-of-scope requests are rejected |
| IDs across element, window, observation, inference, and action | Same task and session membership is checked; stale responses are not executed |
| Bounds, affine transform, rotation, coordinates, and occlusion | Matches the current display; out of range or an ambiguous target is rejected before execution |
| Artifact length, hash, owning store, and FD | Mismatch, expiry, or a different principal is rejected; a large DTO does not exceed the Binder transaction limit |
| CLOUD_ONLY/LOCAL_ONLY/AUTO | No external transmission of images or text under LOCAL_ONLY; only AUTO may use an allowed fallback |
| Screenshot on a Cloud request | Only an owned ref whose upload to the GATEWAY has completed is accepted |
| Goal conditions | AND on the same node, AND across the condition array; ABSENT on an ambiguous or truncated tree is UNKNOWN |
| Processing, frame, GPU, present, and goal | Evaluated independently of one another; an unsupported present is UNSUPPORTED |

## Required failure tests at implementation time

| Situation | Pass condition |
| --- | --- |
| The same task, action, or inference request is submitted several times | The same acceptance and result, with no duplicate physical input |
| A different semantic payload for the same ID | IDEMPOTENCY_CONFLICT |
| The Bridge is killed before and after reserve, and before and after dispatch | Reconcile from the ledger and a fresh observation; unconditional replay after DISPATCHING is forbidden |
| Agent or Controller connection drops and then reconnects | State and event replay; a gap is GAP; terminal state is kept |
| A late ACT arrives after cancellation or termination during inference | Only the result is retained; the Bridge is not called |
| User lock or switch, or an inactive screen | New actions stop; observe within budget after the user scope is revalidated |
| Device reboot | The previous task's failure cause is retained; input and deadlines from the previous boot are not resumed automatically |
| A slow trace subscriber or a queue overflow | Input and rendering are not blocked; GAP and the drop count are reported |
| Low disk, an FD leak, or model OOM | A store failure before dispatch is rejected, the ledger is retained, and the Agent can recover |
| Agent click and swipe display | Matches the real execution coordinates and phase, is distinct from a user touch, and the display window does not intercept input or focus |
| Screen observation while the display is on | The display window and layer are excluded from the model image and UI tree; the agent does not click its own display or mistake it for goal achievement |
| Screen rotation, cancellation, user switch, or display failure | A misaligned display is stopped and cleaned up, the fact of real execution is retained, and the user is told that display is unavailable |
| Lost cloud response, 429, or 5xx | Query or retry the same request within budget; the action is not re-executed |
| Swap CloudBackend for a fake LocalBackend | The same DTO meaning, permissions, goal verification, and input-ledger rules are kept |

## Rollout stages

1. **Freeze the contract:** Using this document and the schema, write typed parcelables and AIDL, a fake Bridge and backend, and a contract validator.
2. **On-device execution loop:** Implement the Agent and Bridge APKs, permissions, the Accessibility connection, a durable ledger, capture, single input, cancellation, restart recovery, and [action visualization](interfaces/action-visualization.md). With no model, use a fixed Decision to validate click display, app input receipt, and observation separation together.
3. **Cloud inference:** Connect Gateway authentication, upload, deduplication, poll and cancel, and CloudBackend. On the existing probe, confirm observation, action, a new observation, and goal verification.
4. **Instrumentation integration:** Move the existing meaning of ID linkage, ambiguity, and loss into the Android TraceCollector. Compare samples with the host analysis results.
5. **On device:** Attach a LocalBackend whose capabilities were measured, and test memory, cold start, cancellation, OOM, and backend replacement.
6. **Physical Pixel:** Apply the same contract to the ARM64 product, but renegotiate the supported capture, input, and present features. Do not copy the emulator's real-presentation limit as a fact about the physical device.

Build and cache preservation, and preparation of the physical image, follow the [AOSP build](guides/aosp-build.md) and [Pixel device](guides/pixel-device.md) guides.
The original specification draft covered documents, the schema, and examples. The settings app and the build and validation procedure added later are
recorded in the [settings app guide](guides/agent-settings.md). The automation execution service is still a later stage.
