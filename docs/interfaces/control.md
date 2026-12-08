# Controller ↔ AgentService contract v1

Status: not yet implemented. The [common specification](common.md) applies together with this document.

## API

| Method | Input | Acceptance and response | Side effect |
| --- | --- | --- | --- |
| getProtocolInfo | none | major/minor, feature list | none |
| submitTask | TaskRequest, ITaskListener | onAccepted(TaskReceipt), then TaskEvent | Create a task |
| cancelTask | context, task_id, request_id, reason | CancelReceipt | Request stop |
| getTask | context, task_id | TaskSnapshot | none |
| subscribeTask | context, task_id, after_seq, listener | subscription_id, replay and live TaskEvent | Subscribe |
| unsubscribe | subscription_id | completion | Unsubscribe |

A TaskRequest has goal (a string), success_conditions (an array), allowed_packages, timeout_ms, and backend_policy.
The default backend_policy is `CLOUD_ONLY`. `LOCAL_ONLY` and `AUTO` are supported later by capability negotiation.
A TaskReceipt returns task_id, session_id, operation_id, and state. task_id is issued by AgentService at acceptance.
allowed_packages and the user and display scope can only narrow the trusted Controller's limits. The model cannot widen them.

A TaskSnapshot includes state, state_version, last_event_seq, current_observation_id,
current_action_id, outstanding_inference_id, goal_result, and terminal_error.
A large history is not placed in the snapshot. It is provided by artifact or page query.

## State machine

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> OBSERVING
    OBSERVING --> PLANNING
    PLANNING --> EXECUTING
    PLANNING --> WAITING
    PLANNING --> VERIFYING
    WAITING --> OBSERVING
    EXECUTING --> VERIFYING
    VERIFYING --> OBSERVING
    VERIFYING --> SUCCEEDED
    VERIFYING --> COMPLETED_UNVERIFIED
    EXECUTING --> RECONCILING
    RECONCILING --> OBSERVING
    RECONCILING --> FAILED
```

Every non-terminal state can go to CANCELLING and then CANCELLED on cancellation, or to FAILED on an unrecoverable error.
User lock or an inactive screen is WAITING with reason=USER_UNAVAILABLE, and the overall deadline continues to run.
Terminal states are SUCCEEDED, COMPLETED_UNVERIFIED, FAILED, and CANCELLED, and they are immutable.

- SUCCEEDED is used only when every registered goal condition evaluates to TRUE on a new observation.
- If the model proposes finish with no conditions, a new final observation is recorded and the task ends as COMPLETED_UNVERIFIED. A completion proposal is separate from verified success.
- The model's expected_effect is for checking an intermediate action. It does not replace the task success conditions defined by the Controller.
- Unobservable or unsupported is UNKNOWN or UNSUPPORTED. It is not changed to mean that the goal is false.

## Acceptance, cancellation, and reconnection

Retransmission of the same request_id and canonical payload by the same owner returns the original TaskReceipt.
A different payload for the same ID is IDEMPOTENCY_CONFLICT. A dropped connection alone does not cancel the task.
The Controller reconnects with the stored task_id and last_event_seq.

cancelTask accepts the cancellation request and then blocks issuance of new observations, inferences, and actions.
AgentService also requests Bridge.closeSession to stop work that has not yet been dispatched.
A touch that has already been dispatched cannot be undone. The factual state of an in-progress action is left in the [action ledger](automation.md),
and the task ends as CANCELLED with no further action. An inference result that arrives after cancellation is stored as stale and is not executed.
cancelTask on a terminal state returns that state unchanged.

TaskEvent event_type values are TASK_ACCEPTED, STATE_CHANGED, OBSERVATION_READY, INFERENCE_FINISHED,
ACTION_UPDATED, GOAL_EVALUATED, TASK_FINISHED, and GAP. An event is a notification. getTask and the ledger are the path for the final state.
state_version increases on every state commit. A CAS conflict on expected_state_version causes a re-query.

A Binder public endpoint checks the signature permission and the allowed real UID. Task authority is attributed to user_id and the owning caller.
An ordinary app must not be able to submit a task merely because the boot manager is connected.

Example: [TaskRequest](../examples/task-request.json). The execution loop and recovery follow the [lifecycle](lifecycle.md).
