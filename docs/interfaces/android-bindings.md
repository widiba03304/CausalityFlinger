# Android service and platform bindings v1

Status: the table below is the v1 target placement. A [settings Activity](settings.md) and a
[0.1 implementation](bridge-runtime.md) of the Bridge service and AIDL exist. AgentService and LocalInferenceService do not yet exist.
The logical contracts in the [architecture](../architecture.md) and the [common specification](common.md) are mapped onto Android.

## Service connections

| Provider | Explicit service component | Interface | Who may connect |
| --- | --- | --- | --- |
| Agent APK | `com.causalityflinger.agent/.AgentService` | `com.causalityflinger.agent.api.IAgentControl` | Approved Controller UIDs, Bootstrap |
| Bridge APK | `com.causalityflinger.bridge/.AutomationBridgeService` | `com.causalityflinger.bridge.api.IAutomationBridge` | Agent UID |
| Agent APK `:inference` | `com.causalityflinger.agent/.LocalInferenceService` | `com.causalityflinger.agent.api.IInferenceService` | Same UID, exported=false |

Agent control declares the `com.causalityflinger.permission.CONTROL_AGENT` signature permission. The Bridge declares
`com.causalityflinger.permission.AUTOMATE_UI`.
Sharing the platform signature does not by itself allow every system app. Each endpoint also checks a separate UID and package allowlist.
A shared system UID is not used. The service connection target is fixed by ComponentName, not by intent-action lookup.
Bootstrap is not automatically granted task or input-execution permission. Only keeping the connection and querying readiness are allowed.

Immediately after connect, `getProtocolInfo()` returns `{major,minor,service_kind,capabilities}`.
readiness returns `READY/USER_LOCKED/DEPENDENCY_UNAVAILABLE/STOPPING` and either a common Error or null.
An unready service can be bound, but task and action acceptance is rejected. Control methods implement the [control contract](control.md),
Bridge methods implement the [automation contract](automation.md), and inference methods implement the [model contract](inference.md) as written.

## Callbacks and large data

`submitTask/openSession/submitCapture/submitAction/submitInference` are oneway submissions handed to a worker.
Each API's typed listener provides `onAccepted(the corresponding Receipt)`, `onCompleted(the corresponding Result)`, and `onFailed(Error)`.
Task progress is delivered as separate ITaskListener events. The Binder thread does not wait for the model or for capture to finish.
operation_id is kept even when an error occurs after the Receipt. A lost acceptance response is recovered by querying or resubmitting the same request_id.

Read-only FD transfer uses `ArtifactAttachment={ref:ArtifactRef,fd:ParcelFileDescriptor}`.
The ref's `(location,store_id,artifact_id)` and the attached bytes' sha256 and byte_length must all match.
Images are sent as an image ref plus attachment. A large UI tree, DecisionRequest, or Observation is sent as an `application/json` ref plus attachment.
That JSON is validated against the [named types in the schema](../schemas/interface-v1.schema.json).
A control DTO of 64 KiB or less may contain only `payload_type`, `payload_ref`, and a separate list of image attachments.
This is the serialization method of the logical DTO. The same content is not placed both inline and in an FD in a way that conflicts.
If the completion listener dies, the ledger and artifact are kept, so recovery uses getTask, getAction, or getInference.

## Bridge → Android platform

Being a separate priv-app does not by itself grant access to another app's UI tree, input, and capture.
The v1 implementation uses the adapters below, and SessionReceipt advertises only features whose real connection and permission have been confirmed.

| Feature | v1 connection method | Meaning of absence or failure |
| --- | --- | --- |
| UI tree and element state | AccessibilityService in the Bridge APK, enabled and connected per user, with canRetrieveWindowContent and window-query settings | UNAVAILABLE before connection; a node that is not exposed is a coverage limit |
| Screen image | Asynchronous ScreenCapture adapter of the platform API, allowed display=0 | Insufficient permission is PERMISSION_DENIED; secure or protected regions are not bypassed and are marked as omitted |
| TAP/SWIPE/LONG_PRESS/CLICK_ELEMENT | Validated logical coordinates are converted to a MotionEvent and injected through InputManager | INJECT_EVENTS permission is required; the return value is not app handling or display success |
| KEY/BACK | An allowed KeyEvent path | A code outside the Android keycode allowlist is rejected |
| TYPE_TEXT | ACTION_SET_TEXT on the connected accessibility node; APPEND validates the current text and then combines it | Confirm editable and node support; otherwise UNSUPPORTED |
| Window focus, size, and rotation | A window and display state adapter, plus capture metadata | If the time differs from the UI tree, BEST_EFFORT or INCONSISTENT |
| Pipeline evidence | Asynchronous TraceCollector over the existing CausalityGUI instrumentation | Log loss is GAP or UNKNOWN |
| Agent action display | A separate window and layer owned by the Bridge's ActionVisualizer | Used only after on-device validation that it does not receive touches, does not take focus, and is excluded from observation |

In v1, CLICK_ELEMENT is a tap on a validated touch region. It is not arbitrarily changed to the accessibility ACTION_CLICK.
If a touchable point on the element cannot be confirmed, TARGET_AMBIGUOUS or UNSUPPORTED is returned.
TYPE_TEXT does not claim to have passed through the full touch and IME path. ActionResult's `execution_route` records
`MOTION_EVENT/KEY_EVENT/ACCESSIBILITY_SET_TEXT/NOT_DISPATCHED/UNKNOWN`.
The accessibility connection must be enabled explicitly in user settings. The initial-setup policy for a product image is a separate release task.
This document does not implement automatic permission grants or automatic accessibility enablement.

Sources for checking connection points in the Android 15 checkout:
`frameworks/base/core/java/android/accessibilityservice/AccessibilityService.java`,
`frameworks/base/core/java/android/window/ScreenCapture.java`,
`frameworks/base/services/core/java/com/android/server/input/InputManagerService.java`.
The base for every path is `aosp/android-15.0.0_r1/`.

When real AIDL is written, these DTO names and fields must be mapped to typed parcelables, and the major and minor negotiation test must pass first.
Before an independent distribution or update boundary exists, the documents do not claim that Stable AIDL or VINTF stability is already guaranteed.

The concrete window type, permission, and layer-capture exclusion method for the overlay are chosen and validated when the platform implementation is done.
Platform signature or a touchable=false setting alone is not assumed to deliver input to another app.
The required display behavior and internal interface follow the [action visualization contract](action-visualization.md).
