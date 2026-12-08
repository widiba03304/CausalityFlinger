# Agent click and action visualization contract

Status: a **0.2 implementation and on-device tests exist** for cursor display of tap, long-press, and swipe.
Current behavior follows the [Bridge execution contract](bridge-runtime.md). Reproduction follows the [on-device guide](../guides/cursor-visualization.md).
The implemented scope and the v1 requirements still to be completed are summarized together below. In 0.2, an element-ID click uses the existing real touch and visualization path after accessibility revalidation. Text input is a later stage.
A separate display layer is used above the app screen, and it is distinct from the existing OpenRouter settings screen.
The [execution contract](automation.md), [instrumentation and storage](evidence-and-storage.md), and [Android bindings](android-bindings.md) apply together.

## What the user sees

| Action | On-screen display |
| --- | --- |
| CLICK_ELEMENT / TAP | Cursor press and click feedback at the real input position |
| LONG_PRESS | The pressed cursor is held, then released on UP |
| SWIPE | The cursor moves to the actual MOVE positions while pressed, then releases at the endpoint |
| TYPE_TEXT | Future text input is also shown without a tooltip. The input string is not displayed |
| KEY / BACK | The existing cursor stays. No virtual click position or press is created; the action is recorded in the log |
| Rejected, cancelled, or execution unknown | The press is released and the cursor is cleared when needed. Detailed errors are checked through the status API or the Controller |

Unlike the developer option that shows user touches as they are, a display is attached only to actions the agent executed.
Tooltips and step labels are not shown. The step number and action ID are kept in the log and the status API.
Execution is shown by the cursor's real movement and by its pressed and released appearance.
Display is on by default during automation. Waiting for observation or inference is distinct from a real click.
A click display is not raised merely because the LLM proposed a click.

## Components and internal interface

ActionVisualizer is an internal module of AutomationBridge. An LLM or an external app does not specify display coordinates directly.
The existing public ActionRequest, ActionResult, and event enums are not changed. The Bridge's execution state is converted into a UI display.
The signatures below are the v1 target contract. The current internal Java entry points are prepare, preview, publish, moved, and clear.
Session management and capture requests go through the Bridge 0.2 AIDL. The v1 ActionVisualEvent type is not yet implemented in the JSON Schema.

| Caller → target | Internal call | Meaning |
| --- | --- | --- |
| Bridge → Visualizer | setSession(context, enabled) | Set the user, display, and session scope, and query readiness |
| Bridge → Visualizer | publish(ActionVisualEvent) | Deliver execution state and the real coordinates asynchronously |
| Bridge → Visualizer | clearSession(context, reason) | Clear the session's display and animation |
| Builder → Bridge capture adapter | Query that excludes the display window and layer | Exclude that display from observations used by the model and goal verification |

An ActionVisualEvent has context, action_id, observation_id, step_index, seq,
action_type, phase, a device Timestamp, the display size and rotation at execution time, and the real coordinates or path.
phase distinguishes preparing execution, input start, input end, rejection, cancellation, and unknown whether the action was performed.
A display event does not contain an API key, the input string, or the raw prompt.
Serialization and a machine-readable schema for this internal type will be fixed, together with the existing contract, when the execution service is implemented.

## Link to input execution and the trace

1. The Bridge records action_id in the ledger and revalidates the target.
2. APPROACHING moves from the previous position to the destination. After the PREVIEW destination buffer is submitted, it waits 240 ms. It rechecks cancellation, the deadline, and the target, then starts the real input. Input progress after that does not wait for the display animation.
3. The Visualizer updates the state of the same action_id. An event with an old seq, or an event from another session, is ignored.
4. Display records are linked to the action ledger and the trace by task, session, and action_id. The on-screen display itself is not used as evidence that the app received the input or that the task succeeded.

Coordinates use DISPLAY_LOGICAL_PX. If screen rotation, size, user, or display changes, the stale display is discarded.
The ledger is the source of truth for real input state. Loss of a display event or late rendering does not change the input-execution history.
Creation, update, and cleanup of the display are also traced, but it is not claimed that existing native input and frame IDs are automatically linked to action_id.

## Preventing interference with input and observation

- The display window must not receive touches or take focus from the app. This is validated by real input receipt in the target app, including Android's overlay input restrictions.
- The display layer and window are excluded from screenshots and UI trees intended for the model. The Bridge manages the owner IDs of the excluded windows and layers.
- If exclusion from capture is not possible, the display is hidden, the hide is confirmed to have taken effect, and then the capture runs. If a clean observation cannot be guaranteed, the result is left as INCONSISTENT or an error and a new observation is required.
- A separate recording meant to show a person the execution may include the display. That purpose is distinct from an observation for the model.
- The display itself can produce rendering logs. Those window, Surface, and layer IDs are kept distinct so they are not mistaken for the target app's input effect or a success frame.
- Queues and animations are managed with finite bounds. Only the display move before DOWN, the destination buffer, and the 240 ms wait are waited on. After DOWN, input progress does not wait for the display consumer.
- Ripples at the real UP coordinate use independent windows, at most six, each kept for about 1.7 seconds. They do not follow the cursor when it moves, and they are excluded from model captures together with the cursor.

## Termination and failure

The display is cleared when the task ends or is cancelled, when the user switches or locks, and when the Bridge stops.
If visualization is impossible, the user is notified and AgentService is told to stop issuing new actions.
Cleanup of an input sequence that has already started, and recording of the fact that it was actually performed, must continue. A click is not sent again because display failed.
Even if a setting is added to turn the display feature off, the ledger and trace records of the real action are kept.

Implementation acceptance criteria are defined in [validation and implementation order](../validation-and-rollout.md).
