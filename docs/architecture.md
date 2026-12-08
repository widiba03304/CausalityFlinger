# Android GUI Agent architecture v1

Status: **pre-implementation contract specification**. Written: 2026-11-24. Scope: the current Android 15 AOSP and a later cloud-to-on-device transition.

The MUST and prohibition rules in this specification are requirements for services that will be implemented. What currently runs is
the host Python/ADB collector, AOSP instrumentation, the [OpenRouter settings app](guides/agent-settings.md), and
the [Bridge 0.2 service, AIDL, input, display, and accessibility](interfaces/bridge-runtime.md).
AgentService, the Android TraceCollector, the Gateway, the local model, and the full v1 execution loop are not yet implemented.
A double power-button press opens PromptOverlayService for the [prompt modal](guides/power-prompt.md). Input is taken in a service-owned window while the current app's task is kept. After submit, the window is removed and PromptExecutionService performs a single-element click. This runner is distinct from the full v1 AgentService.
On 2026-11-26 a [direct OpenRouter single-tap demo](guides/live-llm-demo.md) was added. It is a development instrumentation path that connects inference, the Bridge, and result checks under the Agent UID. It is distinct from an always-on AgentService or a full v1 backend implementation.
On 2026-11-26 an [accessibility element-ID model connection](guides/accessibility-agent.md) was added. The real Bridge AccessibilityService collects the tree, and the model selects an element ID instead of coordinates.
Current evidence is in the [GUI instrumentation guide](guides/gui-tracing.md). The implementation order is in the [validation and rollout plan](validation-and-rollout.md).

## Responsibilities and placement

| Component | Recommended placement | State it owns | Allowed role |
| --- | --- | --- | --- |
| Controller | Trusted settings and control app | User requests, result display | Submit, query, and cancel tasks |
| AgentBootstrap | Thin system boot and connection manager | Connection and reconnection state | Bind AgentService according to user readiness |
| AgentService | Independent process and its own UID in the `CausalityAgent` system app | Task state machine, recent history, execution order | Orchestrate observe, infer, execute, and verify |
| ObservationBuilder | Work module inside AgentService | Per-observation element handles, before-and-after comparison | Reduce UI, image, focus, and trace evidence into model input |
| GoalVerifier | Work module inside AgentService | Evaluation of user-defined goal conditions | Separate action handling from task success |
| AutomationBridge | Separate `CausalityAutomationBridge` system-app process and its own UID | Input serialization, action ledger, observation handles | Privileged capture, UI query, action validation, and input execution |
| ActionVisualizer | On-screen display module inside the Bridge | Display state of the in-progress action, overlay window and layer IDs | Show the user the agent's real clicks, swipes, and execution phases |
| TraceCollector | Asynchronous work module in the Bridge | Trace subscription, order, and drop count | Read existing instrumentation and provide related evidence |
| InferenceBackend | Shared abstraction inside AgentService | In-flight inference requests | Forward requests of the same meaning to CloudBackend and LocalBackend |
| CloudBackend | Asynchronous client of AgentService | HTTP connection and inference-cancel state | Talk to the Gateway and convert model output into canonical DTOs |
| CloudGateway | Server | Authentication, inference-request deduplication, temporary upload | Manage provider API keys and model calls |
| LocalBackend | Adapter plus a future `:inference` process in the Agent APK | Model, KV cache, and inference work | On-device inference and returning results |
| TraceStore | Android storage module | Task and action ledgers, observation and artifact metadata | Store, query, retain, and recover |

A separate process alone does not create a different UID or a permission boundary. The Bridge is placed in a separate APK and UID.
`:inference` is a failure and memory isolation boundary that shares the Agent APK and UID. It is not claimed to be a security isolation boundary.
Bridge handles are not given to the model backend.

```mermaid
flowchart LR
    C[Controller] -->|IAgentControl| A[AgentService]
    B[AgentBootstrap] -->|bind/reconnect| A
    A --> O[ObservationBuilder]
    O -->|IAutomationBridge| X[AutomationBridge]
    A -->|IAutomationBridge| X
    X <-->|Android API| UI[App and system UI]
    X --> T[TraceCollector]
    X -->|actual action state| AV[ActionVisualizer]
    AV -->|display that does not receive input| UI
    A --> V[GoalVerifier]
    A --> M[InferenceBackend]
    M --> CB[CloudBackend]
    CB -->|HTTPS JSON| G[CloudGateway]
    G --> P[Cloud model]
    M --> LB[LocalBackend]
    LB -->|IInferenceService| L[On-device inference process]
    A --> S[TraceStore]
    X --> S
```

## Communication map

| Caller → callee | Interface | Transport | Contract document |
| --- | --- | --- | --- |
| Controller → AgentService | IAgentControl / ITaskListener | Permission-restricted Binder/AIDL | [Task control](interfaces/control.md) |
| Bootstrap → AgentService | Android explicit bind, death/reconnect | Binder connection management | [Lifecycle](interfaces/lifecycle.md) |
| AgentService → ObservationBuilder | buildObservation | In-process asynchronous call | [Observation and action](interfaces/automation.md) |
| Builder/AgentService → Bridge | IAutomationBridge / IOperationListener | Binder/AIDL + FD artifacts | [Observation and action](interfaces/automation.md) |
| Bridge → TraceCollector | subscribeEvidence / queryEvidence | Asynchronous queue, collection adapter | [Instrumentation and storage](interfaces/evidence-and-storage.md) |
| Bridge → ActionVisualizer | setSession / publish / clearSession | Internal asynchronous queue → on-screen display | [Action visualization](interfaces/action-visualization.md) |
| AgentService → GoalVerifier | evaluate | In-process asynchronous call | [Observation and action](interfaces/automation.md) |
| AgentService → InferenceBackend | capabilities / infer / cancel | Shared asynchronous interface | [Model](interfaces/inference.md) |
| CloudBackend → Gateway | /v1/* | HTTPS JSON + binary upload | [Cloud](interfaces/cloud.md) |
| LocalBackend → inference process | IInferenceService | Binder/AIDL + FD | [Model](interfaces/inference.md) |
| AgentService/Bridge → TraceStore | Ledger and artifact API | Internal call, single writer per ledger | [Instrumentation and storage](interfaces/evidence-and-storage.md) |

Modules inside the same APK do not get an unnecessary Binder boundary. Across processes the mapping uses typed parcelables,
and to the cloud it uses JSON DTOs of the same meaning. If an independently updatable module boundary appears later, the Stable AIDL version policy applies.
Signatures in the documents are contract notation. They are not compilable `.aidl` files.
Service names, permissions, platform adapters, and FD mapping for large DTOs are defined in [Android bindings](interfaces/android-bindings.md).

## Boundaries to preserve

1. The InputDispatcher, SurfaceFlinger, and UI threads do not wait for the model, the network, synchronous IPC, or trace consumers.
2. Services may stay running, but observation, upload, and keeping a model resident happen according to the active task and the resource policy.
3. Final authority over task, action, and goal success stays on the device. The Gateway does not push remote execution commands directly.
4. Replacing cloud with local is an inference-backend change. Input execution, goal verification, and ledger meaning do not change.
5. An unobserved log, a processing acknowledgement, a successful swap, GPU statistics, and actual presentation completion are each kept distinct.
6. The agent's real actions are shown on screen. That display must not intercept touches or contaminate the evidence used for model observation and goal verification.

References: [AIDL](https://source.android.com/docs/core/architecture/aidl),
[Stable AIDL](https://source.android.com/docs/core/architecture/aidl/stable-aidl),
[privileged permission configuration](https://source.android.com/docs/core/permissions/perms-allowlist).

The full document list follows the [document index](README.md).
