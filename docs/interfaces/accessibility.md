# Bridge 0.2 accessibility observation and element click

This is the contract for the current implementation. It is distinct from the full v1 specification. An observation API and element click were added to the existing coordinate and key API.
The accessibility connection is handled by `BridgeAccessibilityService` in the Bridge APK. Collection, the observation registry, and input execution are handled by `AutomationBridgeService`.
Both services run in the same `:bridge` process. Network and model calls are performed by the Agent APK.

## Service connection and permissions

- The OS binds the accessibility service with `BIND_ACCESSIBILITY_SERVICE`. The service declares `canRetrieveWindowContent`, view-ID reporting, and interactive-window queries.
- In a normal deployment the user must enable the accessibility service in Settings. Platform signature alone is not assumed to have connected it automatically.
- On a development AVD, use the [connection tool](../../scripts/enable-bridge-accessibility.py). It preserves the existing list of enabled services and only adds or reconnects this Bridge entry.
- External observation and input calls go through the existing AUTOMATE_UI signature permission, the real Agent or Bridge UID, and checks for the same user, the default display, the allowed package, and the session.
- An AccessibilityNodeInfo or the service Binder is not handed to an LLM or to an ordinary app. The model receives only the data and element IDs of an allowed observation.

`getProtocolInfo()` returns protocolVersion=0.2, supportsUiTree=true, and accessibilityConnected.
Whether a feature is implemented is distinct from whether the service is currently connected. TYPE_TEXT, PINCH, and separate SCROLL, DRAG, and DOUBLE_TAP actions are still unsupported.

## Observation API

`IAutomationBridge.observe(ObservationRequest, IObservationListener)` was added after the existing AIDL methods.
Success is onObservation(UiObservation). Failure is onFailed(BridgeError). Capture and tree traversal do not run on the Binder or UI thread.

| Request field | Meaning |
| --- | --- |
| requestId / sessionId / observationId | A valid request ID, a caller-owned session, and a new observation ID |
| maxNodes | 1 to 128, default 128 |
| timeoutMs | 1 to 10000 ms, including queue wait, collection, and PNG generation |

UiObservation returns the following.

| Field | Meaning |
| --- | --- |
| foreground | Package, UID, task, user, boot, display, the real logical size, and rotation |
| windowId | The real active accessibility window. A Dialog of the same Activity is distinguished when it is a separate window |
| elements | The node array observed in the current active window, and parent relationships |
| png / overlayExcluded | A read-only FD for a PNG that excludes the cursor and ripples. The receiver closes it after use |
| captureStart/EndMonotonicNs | The observation interval. This is not the time when the real panel finished being presented |
| expiresAtElapsedMs | Observation-lease expiry. Whichever comes first of 30 seconds or session expiry |
| consistency | Currently, success is COHERENT only when the before-and-after app, task, and geometry, the window, and the observed accessibility revision match |
| truncated / visitedNodes | Whether nodes or strings were truncated, and how many nodes were visited |

Each UiElement has an opaque elementId, parentId, packageName, className, text, contentDescription, resourceId,
screen bounds (left/top/right/bottom), visible/enabled/clickable/longClickable/editable/scrollable/selected/checked/password,
and normalized accessibility actions. A resourceId may be absent or repeated, and it is not a substitute for the element ID.
The current traversal visits at most 512 nodes and returns at most 128 visible nodes from the allowed app.
Each string is limited to 128 characters, and text and description of a password node are cleared.
The full raw UI contents are not copied into the system log.

Bounds are display logical pixels, and the PNG is the same display size. The Agent performs any image downscale for the model.
The model does not return coordinates, so a point on a downscaled image is not interpreted as an execution coordinate.
The Bridge currently keeps at most four observations in memory. After expiry, eviction, a service-connection change, or recreation of the Bridge runner, the client must observe again.
COHERENT means the checked observation interval met the consistency conditions. It does not guarantee an atomic snapshot of the whole app, renderer, and display.

## Element click

ActionRequest.type is `CLICK_ELEMENT`, and observationId and elementId are set.
Existing validation fields such as expectedPackage, expectedTaskId, and screen geometry are also required. durationMs is 1 to 250 ms, the same as TAP.
**x, y, x2, and y2 on the request are not used.** Those fields are not allowed in a model response.

1. Check the observation's owner, session, and lease, the connected accessibility service, and the current app, task, boot, and screen.
2. Check the current active windowId and refresh the stored node.
3. The fingerprint of source node ID, window, class, resource, text, description, bounds, and the relevant state and actions must match.
4. The node must be visible, enabled, and support the CLICK action. Check that the center point is inside the current window and is not covered by a higher accessibility window. The agent's own cursor and ripple windows are excluded.
5. The device computes the center of the element bounds and runs the existing cursor move and destination wait.
6. The same element is validated again immediately before the real DOWN. If it changed, no input is injected.
7. The existing UID-targeted MotionEvent DOWN/UP, the ledger, and ActionVisualizer are used. This is not a direct call to AccessibilityNodeInfo.performAction.

Once input DOWN is accepted, existing element observations for that session are invalidated. The next action must use a new observation.
A repeat request with the same action ID returns the existing ledger result without reusing the observation. The existing payload hash for coordinate and key actions was not changed.
observationId, elementId, elementResolved, resolvedX, and resolvedY were added to ActionResult, and they are also kept when a completed result is queried.
COMPLETED means the input sequence was accepted. A change on the result screen and goal achievement are checked separately with a new observation.

| Error | Meaning |
| --- | --- |
| ACCESSIBILITY_UNAVAILABLE | The service is not connected, or the active tree cannot be read |
| STALE_OBSERVATION | A missing, consumed, expired, or evicted observation, a different owning session, or a window, app, screen, or connection change |
| STALE_ELEMENT | An ID that is not in the observation, a refresh failure, a fingerprint change, or an occluded center point |
| INVALID_ARGUMENT | An invalid limit, ID, or hold duration, or a node that cannot be clicked |
| TARGET_CHANGED / PERMISSION_DENIED | Does not match the existing target UID or package policy |
| UNAVAILABLE | For example, a new display Surface is not ready yet, so a clean capture cannot be produced |

Observation failure may be retried within limits. It is not a reason to send the input again.
If a Canvas, a game, or similar content that draws text does not provide virtual accessibility nodes, the meaning of internal buttons cannot be collected.
Compose and WebView provide only the accessibility information that the app exposes. Occlusion checks and bounds do not prove a pixel-level hit test for every app.

Implementation: [accessibility service](../../automation_bridge/src/com/causalityflinger/bridge/BridgeAccessibilityService.java),
[observation registry](../../automation_bridge/src/com/causalityflinger/bridge/ElementRegistry.java),
[service API](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java).
Validation and the model connection follow the [operations guide](../guides/accessibility-agent.md).
