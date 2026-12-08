# Boot, task execution, and recovery contract v1

Status: not yet implemented. This connects the [control](control.md), [automation](automation.md), [model](inference.md), and [ledger](evidence-and-storage.md) contracts.

## Boot and connection

1. After the system is ready, AgentBootstrap binds AgentService by explicit component. It does not wait for network or model preparation during boot.
2. On connect, protocol and capabilities are negotiated. Binder death of the Bridge and of the inference process is watched.
3. Sensitive observation, upload, and UI actions do not start before the user is unlocked and the target user and display are ready.
4. TaskLedger is read and unterminated tasks are recovered. An unconfirmed action is compared with the Bridge ledger.
5. The service waits idle. When an active task appears, the observation, instrumentation, and inference resources it needs are activated.

Platform signature, `priv-app`, manifest permissions, the permission allowlist, and SELinux are separate configuration items.
The service uses its own UID and does not take sharing the system UID as a default premise.
`android:persistent` is a placement option that can be considered for a system app. It does not replace the Service lifecycle or unconditional model residency.

## One normal loop

```mermaid
sequenceDiagram
    participant C as Controller
    participant A as AgentService
    participant O as ObservationBuilder
    participant B as AutomationBridge
    participant M as InferenceBackend
    participant S as TraceStore
    C->>A: submitTask
    A->>S: durable task + state
    A-->>C: TaskReceipt
    A->>B: openSession(context, policy_hash, scope)
    B-->>A: SessionReceipt
    A->>O: buildObservation
    O->>B: submitCapture
    B-->>O: capture parts + artifacts
    O-->>A: immutable observation
    A->>M: submitInference(observation_id)
    M-->>A: DecisionResponse
    A->>B: submitAction(action_id, observation_id)
    B->>S: reserveAction before input
    Note over B: revalidate target, then dispatch
    B-->>A: ActionResult + evidence
    A->>O: fresh observation
    O-->>A: after observation
    Note over A: GoalVerifier; next loop or termination
```

## Default budgets

The values below are v1 implementation defaults and do not allow an unbounded wait. A caller may set a shorter limit. A longer value is changed by settings or capability negotiation.

| Work | Default limit |
| --- | --- |
| Whole task | 300,000 ms |
| One observation | 10,000 ms |
| One inference | 45,000 ms |
| Local cold model prepare | 120,000 ms |
| Target validation plus input dispatch | 10,000 ms |
| Effect observation after input | 10,000 ms |
| WAIT decision | 1 to 5,000 ms, then a new observation |
| Binder reconnection | 250 ms backoff up to 5 seconds, within the parent deadline |

Every child budget is clamped to the remaining task budget. Two observation samples being the same is not, by itself, a judgment that an app or network task has finished.
When the overall budget is exhausted, new actions stop and the actual execution state is recorded.

## Failure and cancellation matrix

| When it happens | Required handling |
| --- | --- |
| Observation fails before inference | Record UNKNOWN or the error; take a new observation within budget |
| Model response format or version error | Do not execute; a limited re-request within budget |
| Cloud timeout or a lost response | Query and retry with the same inference and request ID; do not automatically repeat input |
| Target changes before execution | STALE_OBSERVATION; replan from a new observation |
| Bridge connection ends while the ledger is VALIDATING | After a ledger query, continue only if it is confirmed that dispatch did not happen |
| Bridge connection ends while the ledger is DISPATCHING or later | EXECUTION_UNKNOWN; reconcile from observation and the ledger; automatic input replay is forbidden |
| AgentService exits | Compare stored state with the action ledger; do not depend on provider conversation history |
| Local inference process OOM | Inference failure and a backend-state update; AgentService stays up |
| device boot_id changes | Discard in-progress native evidence and element handles; end unterminated tasks as FAILED and do not issue new input |
| User lock, switch, or an inactive screen | Stop new UI actions and revalidate the user scope |
| A late result after cancellation | Store it, but do not issue the next action |

A cancel request and the terminal commit are ordered by state_version. If a terminal commit already happened, the original result is returned.
A cancelled task is not run again merely because an action-completion event was seen first.
v1 recovers a process restart on the same boot. If a reboot changes the BOOTTIME base, the old deadline is not extended in order to recover.
If there is an unconfirmed dispatch, the failure cause is recorded as EXECUTION_UNKNOWN; otherwise it is recorded as UNAVAILABLE.
When the Controller submits a new task, it starts from observation in the new boot and session.

References: [Android Service](https://developer.android.com/guide/components/services),
[persistent attribute](https://developer.android.com/guide/topics/manifest/application-element#persistent).
