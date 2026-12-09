# AutomationBridge execution implementation 0.2

This is the contract of the current implementation. It is not an API that implements the whole [v1 automation specification](automation.md).
It is distinguished by `getProtocolInfo().protocolVersion="0.2"`. Only the currently supported scope may be used.
The Bridge provides real input, on-screen display, accessibility observation, and element-ID resolution. The model and the network are in the Agent APK, and an always-on AgentService is a later stage.
The detailed contract for the accessibility API and element click follows [Bridge 0.2 accessibility](accessibility.md).

## Placement and source

| Item | Current implementation |
| --- | --- |
| APK / Soong module | `com.causalityflinger.bridge` / `CausalityAutomationBridge` |
| Service | `.AutomationBridgeService`, the `:bridge` process of the same APK |
| Call interface | `com.causalityflinger.bridge.api.IAutomationBridge` typed AIDL |
| Input / ledger / display | A serial worker / CE SQLite under its own UID / the main UI thread of the same process |
| Input implementation | Real MotionEvent and KeyEvent injection through InputManager. The target UID is specified so input is restricted from being redirected to another app |
| Display implementation | A separate ActionVisualizer window, NOT_TOUCHABLE / NOT_FOCUSABLE / TRUSTED_OVERLAY |
| Screen observation | WindowManager screen capture, the display SurfaceControl excluded, a PNG read-only FD |

The source is in `automation_bridge/`.
See the [AIDL](../../automation_bridge/api/com/causalityflinger/bridge/api/IAutomationBridge.aidl),
the [service](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java),
the [visualizer](../../automation_bridge/src/com/causalityflinger/bridge/ActionVisualizer.java),
[input and capture](../../automation_bridge/src/com/causalityflinger/bridge/PlatformAdapter.java),
and the [ledger](../../automation_bridge/src/com/causalityflinger/bridge/ActionLedger.java).

It uses platform APIs of Android 15 AOSP. A platform signature is required, and it does not call the network or an LLM.
Service access is restricted by the `com.causalityflinger.permission.AUTOMATE_UI` signature permission.
Each Binder method also checks the real caller UID and allows only the Agent UID in the same user and its own UID.
When the Agent connects, it must declare that uses-permission. There is no path by which an ordinary app directs input through an intent or a broadcast.

## The real API

| Method | Result / callback | Meaning |
| --- | --- | --- |
| getProtocolInfo | BridgeInfo | 0.2 version, accessibility connection, supported actions, exclusion-capture support, and the service PID |
| getForegroundState | ForegroundState | Current app, UID, task, user, screen size, rotation, and boot count |
| openSession(SessionRequest, listener) | onSession(SessionResult) / onFailed | Durably accept the allowed packages and the session, and prepare the display window |
| submitAction(ActionRequest, listener) | onAccepted, then onCompleted / onFailed | Reserve the action, validate, inject input, and the result of the real input sequence |
| getAction(sessionId, actionId) | ActionResult or null | Ledger query owned by that caller |
| closeSession(sessionId, listener) | onClosed / onFailed | Stop new actions, clean up an in-progress pointer, and remove the display |
| capture(CaptureRequest, listener) | onCapture(CaptureResult) / onFailed | Pass a PNG of the allowed current app as an FD |
| observe(ObservationRequest, listener) | onObservation(UiObservation) / onFailed | Real accessibility elements, window and screen metadata, and a PNG that excludes the cursor |
| getVisualizationState | VisualizationState | Action ID, pressed state, current coordinates, and the times of the input sample, draw, and first frame submission |

Work other than small queries such as getForegroundState and getAction is asynchronous. Input and capture are not performed on the Binder or UI thread.
The types of openSession and submitAction are defined by the `.aidl` files in the same directory.
This 0.2 Binder must not be called with the type and field names of the public v1 JSON Schema.

A SessionRequest has taskId, sessionId, and requestId, allowedPackages, userId and displayId, and timeoutMs.
One active session at a time, the default display 0, and only the same user as the service are supported. The session limit is 300 seconds.
Reconnection of the same session requires a matching policy and does not extend the expiry time.

An ActionRequest has session, action, request, and observation IDs, the expected app, task, screen size, and rotation,
stepIndex, type, coordinates, end coordinates, and hold duration or keyCode, and timeoutMs.
The whole request wait is included in the action budget, and the input wait queue holds at most 32 items.

## Supported scope and what results mean

| Action | Current support |
| --- | --- |
| TAP | A finite logical coordinate inside the screen. Held for 1 to 250 ms |
| LONG_PRESS | Held for 500 to 2,000 ms |
| SWIPE | Start and end coordinates, at most 2,000 ms, with move events and the endpoint delivered |
| KEY / BACK | An Android key on the allowlist. An arbitrary KEY code and HOME are not supported |
| CLICK_ELEMENT | The Bridge revalidates an element ID from the current observation, computes the position, and performs a real tap. Coordinates from the model or the request are ignored |

ActionType → `MotionEvent` / `KeyEvent` sequences are defined in [`InputPlayback`](../../automation_bridge/src/com/causalityflinger/bridge/InputPlayback.java) (`POINTER_HOLD` / `POINTER_SWIPE` / `KEY_STROKE`). Classification is [`ActionKind`](../../automation_bridge/src/com/causalityflinger/bridge/ActionKind.java).
| UI_TREE | Supported on observe. Returns a limited accessibility tree of the active window together with a PNG |
| TYPE_TEXT / PINCH / DRAG / DOUBLE_TAP / a separate SCROLL | Not implemented, UNSUPPORTED |

Existing actions such as a coordinate TAP revalidate the app package, task, UID, and screen geometry.
CLICK_ELEMENT additionally checks the observation lease, the active window, the current element fingerprint, and occlusion.
The observationId of an existing coordinate action is not retroactively interpreted as element-observation validation. This is not an implementation of every observation and action contract in the full v1.

COMPLETED on an ActionResult means the input API accepted the sequence.
It does not mean the app finished handling it, a frame finished being presented, or the user goal was achieved.
Real receipt by the app is confirmed with separate evidence, such as a counter in a test fixture.

The action ID and payload hash are recorded in SQLite before input, and a repeat request for the same action returns the original result.
Reusing an ID with a different payload is IDEMPOTENCY_CONFLICT. An unconfirmed DISPATCHING or DISPATCHED
is left as EXECUTION_UNKNOWN after the service process restarts and is not replayed automatically.
If the process dies during input, it is not claimed that a DOWN which was already delivered can be undone.

## Display and a clean capture

If a previous cursor position exists, a pointer action moves with APPROACHING for 180 to 600 ms. During the move, pressed=false and inputMonotonicNs=0, and real input is not injected.
After arrival, submission of the PREVIEW destination buffer is confirmed, the code waits 240 ms, and then the real DOWN is delivered. The first display has no previous position and fades in at that position.
The wait is included in the timeout, and cancellation, expiry, lock, and deadline overrun are checked. If the move or destination-buffer preparation does not finish within 3 seconds, input is not injected.
After the wait, the target app, task, and geometry are revalidated. KEY and BACK do not go through this stage.
Immediately after the real DOWN is accepted, the pressed state is published before the disk write. The cursor tip is the logical input coordinate.
There is no tooltip, step label, fixed circle, or pre-drawn path. A three-dimensional body settles when pressed and restores when released,
and a wide shadow and a small contact shadow are switched. After the real UP, a ripple is left at the fixed coordinate for about 1.7 seconds. The cursor tip stays fixed, and this transform does not change the input coordinate.
Each SWIPE MOVE is delivered to that coordinate only after it is actually accepted. Choreographer coalesces the latest samples,
moves the pressed cursor, and does not make input wait or replay a virtual drag after the action ends.
The cursor remains for the session after the first pointer action. KEY and BACK do not create a fake screen coordinate or click.
When system animations are turned off, a pressed color is used instead of size and spread effects.

The display window size is fixed at 80 by 80 dp, with a fixed local hotspot, and setCanPlayMoveAnimation(false) is used.
After the first cursor buffer is submitted, fade-in is 240 ms. Closing a session fades out over 160 ms.
Fade is done with SurfaceControl alpha and does not wait for an additional cursor-buffer submission.
Ledger and input completion are handled immediately, and onClosed is delivered after the fade and window removal. If a new session is prepared first, the previous window is removed and that callback is also completed. During HIDING, visible may still be true, but new input is not accepted.
Preparing a new session clears the previous fade and window first. Screen off, a user switch, rotation, and service exit remove it immediately.
During session preparation, the shape is rendered while invisible, cleared with an empty buffer, and then the window opacity is restored.
Closing a session and opening it again immediately removes the previous window on the main thread before the new window is prepared.
The cursor is cleared on rotation, screen off, a user change, cancellation, and exit. During input, drawing is not waited on.
A new action's generation and the move-sample time keep a previous frame, callback, or sample from changing the current cursor.
The cursor window is NOT_TOUCHABLE and NOT_FOCUSABLE, and it is shown the same way on an ordinary app on the default display 0.
Because of the display layer and the input-target UID policy, not every system screen is supported.
A target whose UID differs, such as wallpaper delivered together with the launcher background or an IME window, is distinguished as TARGET_CHANGED.
A failure after the input API call conservatively stays EXECUTION_UNKNOWN and is not replayed automatically.
Differences such as the overlay-hide exception and FLAG_SECURE under the current permissions are in the [cursor guide](../guides/cursor-visualization.md#where-it-operates).

CaptureRequest.includeVisualization=false is the default for the model.
The SurfaceControls of the cursor and of every active ripple window are excluded, so a capture can be taken without hiding the display a person is looking at.
CaptureResult.overlayVisibleDuringCapture indicates whether the same action's visible state held before and after the real readback.
PNG compression, or the display naturally disappearing after transfer, is distinct from exclusion at the capture time.
At capture time, the current foreground package is also checked against the session allowlist, and secure-content capture is not turned on.

Logs with the CausalityBridge tag and schema=bridge0.1 record action and visual events, session_id and action_id,
state, coordinates, and DEVICE_MONOTONIC time. DOWN_ACCEPTED and the ENQUEUED, APPLIED, DRAWN, and COMMITTED stages
distinguish input acceptance, the display request, application on the main thread, CPU drawing, and frame-submission time.
MOVE_ACCEPTED and POINTER_MOVED distinguish a sample that was actually accepted from a sample that was applied to the display.
PREVIEW_REQUESTED, APPROACH_STARTED, APPROACH_POSITION, APPROACH_ARRIVED, PREVIEW_COMMITTED, and RIPPLE_STARTED are also recorded with the same action_id.
VisualizationState.previewCommittedMonotonicNs is the PREVIEW frame-submission time.
rippleCount, rippleX and rippleY, and lastRippleMonotonicNs indicate the active count and the last ripple.
approachStartedMonotonicNs and arrivalMonotonicNs are the logical start and arrival times of the display move. x and y are the current display position during the move.
APPROACHING, PREVIEW, and NOT_INJECTED are before real input acceptance, with pressed=false and inputMonotonicNs=0.
VisualizationState provides pressed, actionType, and inputMonotonicNs, and a snapshot is replaced with a new object.
VisualizationState.firstFrameCommittedMonotonicNs is the time of the first frame-submission callback.
It does not mean the time when the real panel finished being presented. It is separate from the existing CausalityGUI logs.
A complete causal link between action logs and native input IDs and frame IDs is not yet implemented.

Build, on-device validation, and capture examples follow the [cursor execution guide](../guides/cursor-visualization.md).
