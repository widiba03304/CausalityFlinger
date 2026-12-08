# Instrumentation, events, and TraceStore contract v1

Status: not yet implemented. The actual meaning of the current logs and host tools is in the [GUI guide](../guides/gui-tracing.md).

## TraceCollector

| API | Request | Result |
| --- | --- | --- |
| subscribeEvidence | context, filter, after_seq, listener | subscription_id, EvidenceBatch or GAP |
| queryEvidence | context, action_id, evidence_window | Evidence list, coverage, lineage, and ambiguity |
| unsubscribe | subscription_id | Collection released |

The initial adapter reads `CausalityGUI schema=1` and `CausalityAction schema=agent1` from logcat.
A production service may use a bounded queue or ring, but a synchronous collector is not attached to the input or rendering hot path.
schema=1 originals are not confused with the new interface protocol_version=1.0.

An EvidenceFact has kind, state, source, correlation, native_ids, observed_at, and artifact_ref.
kind is INPUT_INJECTED, INPUT_DELIVERED, INPUT_ACK, APP_HANDLED, VIEW_DISPATCH, VIEW_CLICK, TEXT_CHANGED,
RENDER_ATTEMPT, FRAME_SUBMITTED, BUFFER_LATCHED, GPU_COMPLETED, DISPLAY_PRESENTED, WINDOW_FOCUS, or DROP.
state is TRUE, FALSE, UNKNOWN, or UNSUPPORTED. correlation is EXACT_ID_CHAIN, CANDIDATE, AMBIGUOUS, or UNAVAILABLE.
The original scope key is `(boot_id,pid,tid,layer,op,span)`. An ID from a restarted PID or a different boot is not combined.

native_ids may contain event_id (normalized uint32), dispatch_seq, pid and window, vsync_id,
surface and frame, queue and frame, transaction and merged IDs, layer and buffer, and split parent and child.
IDs of different kinds are not interpreted as one global id.

| Observation | Interpretation that is allowed |
| --- | --- |
| publish plus app receipt or ACK of the same seq and event | Delivery on the target app's channel, and a processing acknowledgement |
| input_id of HWUI.drawFrame | A link between a rendering attempt and the input |
| HWUI.render did_draw, did_swap, and error, with out_id | The submitted frame of an actually successful swap |
| SF.latch with new_buffer_latched=1, plus layer, frame, and buffer | The new buffer that was actually selected |
| HWUI.surfaceStats with gpu_completed_known=1 | The GPU or acquire time of that callback |
| SF.presentFence with present_time_known=1 | A real fence time that is supported and trustworthy |
| CausalityAction start and end, with coordinates and kind | A candidate link for a serialized command interval; not propagation of a native action ID |

If PresentFences is currently false, DISPLAY_PRESENTED is UNSUPPORTED. It is not replaced by native OUT, an app ACK, a dirty region, or tree stabilization.
Inflow during capture, loss, and a partial scope are marked in coverage and excluded from evidence of a complete ID chain.
It is not assumed that every synthetic lineage of drops, key repeats, cancellations, and fallbacks is complete.

## Event delivery

An EventEnvelope has protocol_version, context, stream_id, seq, event_type, emitted_at, and payload_ref.
seq increases within a stream. Redelivery is allowed, so deduplicate by `(stream_id,seq)`.
Order across global streams is not guaranteed. Reconnection replays with after_seq.
If the request is outside the retained range, a GAP (first_available_seq, dropped_count) is sent and a snapshot or query is required.
If the loss count is unknown, it is recorded as null.

Initial limits are a batch of at most 64, a callback batch of at most 64 KiB, and a per-subscription queue of 256.
A slow consumer can lose telemetry and receives a GAP. Durable task and action ledger updates are separate from telemetry loss.
Inference, capture, and reconnection are not performed directly on the main or Binder callback thread.

## TraceStore ownership

AgentService is the single writer of TaskLedger, InferenceLedger, and ObservationIndex.
The Bridge is the single writer of SessionLedger and ActionLedger. The two APKs do not share the same DB file directly.
For whether input was executed, Bridge.getAction takes precedence over AgentService's copy of action state.
An atomic DB transaction across components is not guaranteed. Recovery uses [reconciliation](lifecycle.md).

| API | Behavior |
| --- | --- |
| commitTaskTransition(task_id, expected_version, transition) | Store state and the event together with CAS |
| reserveAction(action_id, payload_hash, context) | A durable idempotency reservation before input |
| updateAction(action_id, expected_version, evidence) | Commit the factual execution state |
| putObservation(observation) | Store immutable metadata |
| beginArtifact(metadata) / commitArtifact(hash,length) | Issue a ref after the write completes and is validated |
| openArtifact(context, artifact_id) | After a permission check, a read-only FD and metadata |
| replayEvents(stream_id,after_seq,limit) | An ordered ledger or event query |
| enforceRetention(budget) | Reclaim while keeping pinned active items |

An ArtifactRef is `{location,store_id,artifact_id,mime_type,sha256,byte_length}`.
location is DEVICE or GATEWAY. A device-local path or an arbitrary URL is not included.
store_id routes to the corresponding Agent or Bridge store Binder. A ref from another APK is not opened directly from one's own DB.
LocalBackend's IInferenceService is given a read-only FD attachment that corresponds to the same ref and ID.
The receiver of a read-only FD closes it after use. The sender closes the duplicated FD used for transfer.
artifact_id is not reused after expiry. A byte object is immutable, and hash and length are checked.
Images, UI trees, and long logs are passed by ref. Short state and key elements are passed in the DTO.

## Retention and multiple users

Every record is attributed to an owning UID, user_id, and task or session. Another user's unlocked state is not inferred.
Task contents and observations are used from credential-encrypted storage after the user unlocks.
Storage available before unlock holds only non-sensitive state needed for binding.

Initial operational defaults: terminated tasks for 7 days, and capture and trace bytes for 24 hours or a 256 MiB budget, whichever is reached first.
Artifacts of an active task or an in-progress upload, and an unconfirmed action ledger, are not reclaimed.
An action idempotency tombstone is kept for at least 24 hours after the task ends. An expired ID on query is EXPIRED.
If there is not enough space to retain the ledger, a new action is rejected with RESOURCE_EXHAUSTED and input is not performed first.
Model weights and the KV cache are a separate resource budget and are not included in the trace reclamation policy.

Deletion and retention policy applies separately to device data and to Gateway uploads. Raw UI and images are access-controlled artifacts and are not copied into the default log.
