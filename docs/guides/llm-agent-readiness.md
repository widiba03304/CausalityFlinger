# LLM phone-control connectivity review

Review date: 2026-11-25. The original source, the current contracts, and existing validation records were compared, and the requested and granted permissions of the Agent app installed on the emulator were queried.
This review did not add execution features and did not rerun the existing 33 device tests.

Follow-up change (2026-11-26): the Agent’s Bridge permission and AIDL dependency were added, and a [development demonstration](live-llm-demo.md) that connects real cloud inference to a single tap under the Agent UID was implemented.
Further follow-up: [Bridge accessibility observation and element-ID execution](accessibility-agent.md) was implemented. It is distinct from a product resident AgentService.
The table below is the state at the 25 November review. A general AgentService, an observation registry, multi-step execution, and trace search are not implemented.

## Assessment

The input-execution and display foundation is ready. There is still no Android execution service that orchestrates **user request → observation → LLM decision → Bridge execution → new observation → goal check**.
Therefore the current app, with an API key and model configured, cannot start natural-language automation by itself.
The existing structure can be kept while connecting AgentService to inference and observation adapters. Input and cursor display do not need to be rewritten.

## What is implemented and what is missing

P0 items are what is required to establish the first LLM control inside a restricted app. P1 items widen the scope to ordinary phone tasks.

| Priority | Area | Fact in the current code | Work required |
| --- | --- | --- | --- |
| P0 | Execution service and control | The Agent app has only a settings and model-selection Activity | Natural-language task submission, status, and stop; a state machine in AgentService that executes one step at a time |
| P0 | Agent → Bridge connection | The Bridge allows the Agent UID, but the Agent manifest does not request AUTOMATE_UI. The installed app also requests and is granted only INTERNET | Permission declaration, AIDL dependency, explicit binding, disconnect and reconnect, and a positive integration test under the Agent UID |
| P0 | Model inference | OpenRouterClient implements only GET /models and GET /key | An InferenceBackend that sends image, goal, and recent results; strict decision parsing, action-limit checks, cancellation, and deadline handling |
| P0 | Observation consistency and coordinates | A cursor-free PNG FD exists. Foreground lookup and PNG capture are separate APIs | Bind capture time, app/task/window, rotation, and image↔screen transform to the observation ID, and check consistency before and after capture and validity before execution |
| P0 | Rejecting stale observations | observationId is used for string format and duplicate hashes, but is not validated against the real capture | A session-owned observation registry and a check of the current window and screen state. A new popup or screen change in the same app is also treated as requiring re-observation |
| P0 | Results and termination | COMPLETED means the input sequence was accepted. There is no general app-goal verifier | A new observation after input, bounded waiting and re-observation, and evaluation of the expected effect and goal conditions. Model FINISH also ends only after verification |
| P0/P1 | Stop, budget, and recovery | The Bridge has duplicate prevention, cancellation, and process-restart recovery. There is no task or inference ledger | Linking task, inference, and action IDs; maximum steps, time, and repetition count; discarding a late response after stop; re-observing uncertain input |
| P1 | Practical actions | Only TAP, LONG_PRESS, SWIPE, KEY, and BACK exist | Text input and replacement, opening an app, HOME and required system navigation, an explicit target scope, and tests on real apps |
| P1 | UI semantic observation | UI_TREE and CLICK_ELEMENT are unimplemented | Accessibility-based nodes, text, bounds, and state, plus observation-scoped element handles. Unobserved regions such as Canvas stay on image observation |
| Required for the project goal | Reusing usage history and traces | AOSP instrumentation and host collection and analysis tools exist. Resident recording, long-term storage, and task-flow search do not | Android TraceCollector, a usage-session and task-flow index, related-history search and a model-input summary, and retention and deletion policy |
| Physical deployment stage | Pixel support | Validation is the x86_64 AOSP emulator | A compatible ARM64 product build and physical validation of permissions, capture, input, IME, rotation, reboot, and sleep |

A UI tree and element-ID clicks are not required for the first start. Restricting to a model that accepts image input makes it possible to build the first loop with a PNG and coordinate actions.
Even then, observation ownership, freshness, coordinate transforms, and re-observation are required. Rather than invalidating every observation because of elapsed time or a small pixel change across the whole screen, distinguish window transitions, geometry, changes in the goal region, and observation uncertainty.

## Easy-to-miss real connection problems

### The test tool and the product execution path differ

The [Bridge tests](../../automation_bridge/tests/src/com/causalityflinger/bridge/BridgeTests.java) are instrumentation that uses the Bridge itself as targetPackage.
The test’s getTargetContext().bindService uses the Bridge’s own permission path. Passing the existing 33 tests is therefore not evidence that a call from the settings-app UID reached the Bridge.
In this install’s package query, the requested and granted permissions of `com.causalityflinger.agent` were INTERNET only.

The [host feedback collector](../../scripts/gui-agent-feedback.py) injects input directly with `adb input` and reads the tree with `uiautomator dump`.
Attaching an LLM to this path does not automatically pass through the current Bridge ledger, target checks, and ActionVisualizer.
Gathering the product’s real actions in the Bridge, and reusing only the host tool’s parser, before-and-after observations, and goal-condition handling, matches the current design.
UiAutomation in instrumentation tests is also not treated as a UI-tree collection feature that a general service already owns.

### An observation ID is not yet proof of an observation

Even if the observationId in [ActionRequest](../../automation_bridge/api/com/causalityflinger/bridge/api/ActionRequest.aidl) is an arbitrary well-formed string,
current execution checks do not look up that ID’s capture existence, owning session, or captured screen.
Package, task, screen size, and rotation are checked, but a semantic change in the same Activity—a button changing or a popup appearing—is not.
Such a change can occur during cloud inference wait and also while the cursor is moving or waiting to arrive.

The [capture implementation](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java) checks, before capture, that the foreground package is allowed.
[PNG generation](../../automation_bridge/src/com/causalityflinger/bridge/PlatformAdapter.java) checks cursor state before and after, but does not check that app, task, and geometry match before and after.
The current CaptureResult also has no rotation, window ID, image transform, or partial-observation state. A verifiable Observation that binds foreground information to the image is required.
If a scaled image is sent to the model, that image’s coordinates must be converted explicitly to real display logical px.

### App control and system control have different scopes

The current target-UID input restriction is worth keeping. When IME, SystemUI, and wallpaper have different UIDs, cases that are not handled as input targeted at an ordinary app are already validated.
Text input and system navigation must be designed as tools, permissions, and target policies with a separate meaning. Making the app scope unlimited coordinate injection is not the default remedy.
The detailed scope follows the [current display and input support table](cursor-visualization.md#where-it-operates).

## First implementation scope

Matching the current key-storage method, place `DirectOpenRouterBackend` inside the Agent APK and use it behind the [shared InferenceBackend contract](../interfaces/inference.md).
This is an implementation proposal from this review, not a class that is currently implemented. A separate Gateway server does not need to be prepared from the start.
A future LocalBackend implements the same decision contract and does not hand execution authority to the Bridge or to a model-specific prompt.
The existing [Gateway contract](../interfaces/cloud.md) is the server-mediated mode. Request, cancellation, and error mapping for direct-connect mode must be specified separately before implementation.

The first scope can be limited to **one allowed app the user already has open + image observation + the existing 5 action types + re-observation at every step + a stop button**.

1. Pass Bridge binding, session creation, and cursor-free capture under the Agent UID.
2. With a backend that returns a fixed Decision and no LLM, check the full path from observation through execution, result check, and termination.
3. Confirm the selected model’s image-input capability and connect the cloud backend. Do not silently omit the image for an unconfirmed or text-only model.
4. Accept only one action from a response, check the supported type, coordinates, deadline, observation ID, and task/session, then call the Bridge.
5. After the action, confirm the expected effect on the new screen and decide the next step or termination. If nothing changes, do not loop forever.
6. Widen the scope to text input, opening apps, and the accessibility tree.
7. Connect usage-history collection and task-flow search, and extend to the original goal of automation based on past traces.

The first model connection itself does not require resident collection of the full low-level trace to come first. Completing the project goal of using past usage records does require step 7.
Model input should prioritize the goal, the current screen, app/window/coordinate system, available UI elements, recent actions and effects, and related past task flows.
Raw input, GPU, and buffer logs in full are used as failure-diagnosis and summary evidence rather than placed in the default prompt.

## Integration tests to add

| Test | Pass condition |
| --- | --- |
| Real Agent UID → Bridge | An Agent that has permission performs capture and actions; other apps are rejected |
| Full loop with a fixed backend | A real app button’s state change is confirmed, then success termination |
| Full cloud loop | Only one valid decision for the current observation is executed, and the result is re-observed |
| Invalid model response | Zero inputs for an unsupported tool, a mixed command, bad coordinates, or an expired observation |
| Screen or window change | If it changes during inference or cursor movement, revalidate or re-observe; refuse to execute a stale goal |
| Cancellation and a late response | Zero new inputs after cancellation, and in-progress touches are cleaned up |
| Duplicates, communication retry, and restart | Receiving an inference result again does not lead to re-executing input |
| Unchanged screen | Terminate at the step, time, or repetition limit, or return status to the user |
| Direct user intervention | Stop or pause according to policy, and do not continue the next action without a new observation |
| Instruction injection from on-screen or in-app text | Observation data cannot change the allowed tools, packages, or permissions |
| Model or network swap | Replacing with a fake LocalBackend keeps the same execution, validation, and cancellation rules |

This review does not claim that these integration tests passed. The [33 Bridge device tests](action-test-matrix.md) confirmed so far are evidence for the input, display, and ledger scope.

## Principal code reviewed

- [Settings app manifest](../../system_app/AndroidManifest.xml): no service or Bridge permission declaration
- [OpenRouterClient](../../system_app/src/com/causalityflinger/agent/OpenRouterClient.java): settings-only GET implemented
- [SettingsRepository](../../system_app/src/com/causalityflinger/agent/SettingsRepository.java): key and selected-model storage
- [Bridge service](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java): scope of caller, session, action, and observation-ID checks
- [Platform adapter](../../automation_bridge/src/com/causalityflinger/bridge/PlatformAdapter.java): target-UID input and PNG capture
- [Action ledger](../../automation_bridge/src/com/causalityflinger/bridge/ActionLedger.java): session and action persistence, and replay prevention
- [Existing architecture](../architecture.md), [rollout plan](../validation-and-rollout.md): pre-implementation components and contracts
