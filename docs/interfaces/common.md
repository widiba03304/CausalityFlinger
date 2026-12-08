# Common data and transport specification v1

Status: pre-implementation contract. The higher-level layout is the [architecture](../architecture.md).
Machine-readable types are in the [JSON Schema](../schemas/interface-v1.schema.json). The list of valid examples is in the [example manifest](../examples/manifest.json).

## Version and serialization

- An in-device asynchronous work request has `protocol_version="1.0"`, `request_id`, `context`, and `timeout_ms`. Method tables may omit this common envelope. Lightweight queries, connection negotiation, and HTTP uploads follow the separate rules in each document.
- Binder uses typed parcelables. The cloud uses UTF-8 JSON. The contract does not pass a Kotlin object as an arbitrary JSON string or Bundle.
- On Binder connect, major, minor, and capabilities are exchanged. A major mismatch is `INCOMPATIBLE_VERSION`.
- A minor extension is only an optional field or a negotiated capability. An unknown action or decision enum is rejected.
- JSON Schema v1 allows only known fields. A new field is not sent until the schema for the new minor has been negotiated.
- JSON that contains duplicate keys, NaN, or Infinity is rejected at parse time. Payload, policy, and target hashes apply SHA-256 to the UTF-8 bytes of [RFC 8785 JCS](https://www.rfc-editor.org/rfc/rfc8785) canonical JSON. The remaining timeout_ms, which changes on a transport retry, is excluded from the hash input, and every semantic field of each API is included. Idempotency keys are separated by owner, method, and version.
- Every JSON ID is a string. **64-bit integers, byte counts, and nanoseconds are also decimal strings.** 32-bit counts, milliseconds, and pixel sizes are JSON integers. Coordinates are finite JSON numbers.
- AIDL int64 timestamps and sizes map to `long`. A uint64 native identifier preserves the original bit pattern or a decimal string and is not narrowed to int32.
- `null` means no value. True, false, and unknown for evidence are distinguished as `TRUE/FALSE/UNKNOWN/UNSUPPORTED`. UNKNOWN is not converted to false.

## Common IDs and owners

| Field | Creation and lifetime | Rule |
| --- | --- | --- |
| request_id | Caller, one logical request | Kept on retransmission; must not be reused with a different payload |
| task_id | AgentService, the whole task | The model or the Gateway does not issue or replace it |
| session_id | AgentService, the task's execution session | Recoverable after a process restart; a boot change is handled separately |
| operation_id | Receiving component, one asynchronous operation | Used for query and cancel after the receipt is received |
| action_id | AgentService, one real action | Recorded in the durable ledger before input execution; kept across request retries |
| observation_id | ObservationBuilder, one observation | Immutable; before and after observations have different IDs |
| element_id | Builder, inside one observation | Scoped to the observation and window. Not a permanent resource ID or a global View ID |
| inference_id | AgentService, one logical inference | Issued before submission to the backend; the result is attributed to the original task, session, and observation |
| artifact_id | Store, one byte object | Referenced together with hash, scope, and access permission |
| boot_id | One Android device boot | Native IDs and timestamps from a different boot are not combined |

`context = {task_id, session_id, user_id, display_id, boot_id}`. Before a task is created,
`task_id` and `session_id` are null. v1 execution and observation support only `display_id=0`.
A request to access another user or display is rejected unless a separate permission and capability exist.
Binder UID and PID are not trusted from the request body. The real caller identity is captured as soon as the Binder call enters and is passed to the work queue.

## Clocks and deadlines

| Use | clock_domain | Meaning |
| --- | --- | --- |
| Current framework trace | DEVICE_MONOTONIC | CLOCK_MONOTONIC / System.nanoTime, excluding suspend time |
| Device work expiry | DEVICE_BOOTTIME | elapsedRealtimeNanos family, including suspend |
| Existing host observation | HOST_MONOTONIC | Comparable only on the host |
| Records a person reads | UTC | RFC3339; not used to judge latency or order |

Use `Timestamp={clock_domain,boot_id,ns}`. Values from different clock_domain or boot_id values are not subtracted directly.
UTC is a separate RFC3339 field such as created_at and is not encoded as Timestamp.ns.
A deadline is converted, at receipt, to the remaining budget of `timeout_ms`. A child work budget does not exceed the remaining parent budget.
The expiry time of the original acceptance is stored, and a retry of the same ID cannot extend the deadline. A shorter budget on retransmission is allowed.
The Gateway is not sent the device's absolute nanosecond deadline. It is sent the remaining budget in milliseconds.
A timeout does not guarantee that the work did not run. Input execution in particular requires a ledger query and a fresh observation.

## Asynchronous calls and errors

The contract's `submitX(req, listener)` maps to an AIDL oneway submission. Binder transport success is not acceptance success.
The worker checks permission, payload, and duplicates, and after durable acceptance sends `onAccepted(Receipt)`.
Completion is reported with `onCompleted(OperationResult)`, and an error with `onFailed(Error)`.
Here Receipt and OperationResult are the concrete types of each API. An acceptance that has no separate type uses
`Receipt={request_id,operation_id,state=ACCEPTED}`. Cancellation uses
`CancelReceipt={request_id,operation_id,outcome=REQUESTED|ALREADY_TERMINAL,final_state|null}`.
Only small status queries and version or capability queries may be synchronous calls. Network, model, capture, and large IO are not placed in a synchronous Binder call.

`Error={code,message,retryable,request_id,operation_id,details}`. message is for debugging and is not branched on as a string.

| code | Meaning and caller handling |
| --- | --- |
| INVALID_ARGUMENT / INCOMPATIBLE_VERSION | Fix the request; do not retry the same payload |
| PERMISSION_DENIED / USER_UNAVAILABLE | Check permission and user state; do not widen permission automatically |
| UNSUPPORTED / CAPABILITY_MISMATCH | Renegotiate supported features; changing the model does not change execution meaning |
| NOT_FOUND / EXPIRED | Do not reuse the handle; take a new observation if needed |
| STALE_OBSERVATION / TARGET_CHANGED | Input was not executed; observe the current screen again |
| TARGET_AMBIGUOUS / BUSY | Do not guess-click a different target; serialize or take a new observation |
| IDEMPOTENCY_CONFLICT | A different payload for the same ID; a caller bug |
| DEADLINE_EXCEEDED / CANCELLED | Check the ledger for whether it actually ran |
| UNAVAILABLE / RESOURCE_EXHAUSTED | Back off or reselect the backend; do not replay an action that already ran |
| EXECUTION_UNKNOWN / INTERNAL | Whether it ran, and its effect, are unclear; observe again and record |

`retryable=true` means inference, query, or transport may be retried. It is not permission to re-execute an action that has a side effect.

## Bytes and event size

Screenshots, raw trees, and long traces are passed as an [ArtifactRef](evidence-and-storage.md).
A Binder control DTO is limited to 64 KiB, and large bytes use a read-only ParcelFileDescriptor.
If a logical DTO such as a full Observation or DecisionRequest exceeds this limit, it is not truncated and sent. It is passed as a JSON artifact and an FD.
Field and range validation still apply. Real service names, FD mapping, and platform connections follow [Android bindings](android-bindings.md).
An event has an increasing `seq` within its owning stream, and a callback is not assumed to run on the main thread.
Order recovery and loss handling are defined in the [event contract](evidence-and-storage.md). Default deadlines are defined in the [lifecycle](lifecycle.md).
