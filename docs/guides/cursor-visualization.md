# Paper-airplane-shaped ActionVisualizer

This is the current on-screen display of AutomationBridge 0.2. It shows a small paper-airplane-shaped marker above ordinary apps on the default screen.
The [latency and jitter verification of the previous circular marker and tooltip](automation-bridge.md) is a record of the previous UI.
API and execution meaning follow the [Bridge contract](../interfaces/bridge-runtime.md).

## Representation and input connection

The current behavior is cursor-v10-approach. It keeps a rounded paper-airplane shape with no tail and no center line,
restores the blue-gray body the user preferred and the cyan palette when pressed, and uses a 0.65 dp bright outline.
Later shape and effect improvements keep this palette. The thickness rendering that drew a dark underside separately was removed,
and height is expressed with a soft contact shadow and a pale blue ambient glow. When actually pressed, it turns cyan and lowers.
The origin of angle and size transforms is fixed to the real input coordinates.

| Stage | Representation and timing |
| --- | --- |
| First display | If there is no previous position, fade in over 240 ms at the click position |
| APPROACHING | Move smoothly from the previous display position to the destination over 180–600 ms. No real touch is injected |
| PREVIEW | After the buffer submitted on arrival at the destination, wait 240 ms, revalidate the target app, then deliver the real DOWN |
| DOWN | Press together with the accepted touch over 90 ms, and the shadow narrows |
| UP | The body restores over 180 ms. A ripple starts at those coordinates with a 70 ms fade in |
| Ripple | A single 1.5 dp mint ring spreads from 6 to 28 dp over about 600 ms. It stays distinct for the first 300 ms, then disappears together with a small contact point over 1.7 seconds in total |
| Session close | The cursor and any remaining ripple fade out over 160 ms, then the windows are removed |

The ripple overlaps a dark contrast line of the same radius at 3.2 dp and a bright center line at 1.5 dp so it remains readable on a bright background, and it does not draw a separate double circle.
The previous thick white border, black underside, strong mint glow, and inner auxiliary ring are not used.
There is no idle repetition or bobbing animation. Only color, opacity, and radius change briefly.
The [current device verification](../../artifacts/automation-bridge/validation.json) links the APK and the evidence files.

The leading display is not a real input. PREVIEW has pressed=false and inputMonotonicNs=0, and
the wait and frame-submission time are included in the action timeout. Cancellation, lock, and deadline expiry during the wait are checked, and
the target app/task/geometry is inspected again immediately before input. If the movement or destination buffer is not ready within 3 seconds, no input is sent.
A rejected input does not create a new press or ripple. KEY/BACK do not create a fake pointer click.

Travel time is min(600, 180 + 0.6×distance) ms according to distance (dp), and smoothstep decelerates the start and the end.
APPROACHING coordinates for display and real input coordinates are distinguished. x/y are the current display position during movement, and arrivalMonotonicNs is the logical time of arrival at the destination.
approachStartedMonotonicNs is the movement start time, and previewCommittedMonotonicNs is the time the destination buffer was submitted.
Key input does not create a cursor position, and the next pointer action starts from the last display position. Repeated input at the same point does not create unnecessary movement.
Cancellation, deadline expiry, and target change during movement end without a real DOWN. When animations are disabled, the cursor switches to the destination immediately.

LONG_PRESS keeps the pressed state for the real DOWN–UP interval. SWIPE merges only accepted MOVE coordinates per frame for display, and
releases at the UP endpoint. After DOWN, the input worker does not wait for drawing.
It does not predict future coordinates or play a virtual drag after input ends, and it does not inject a separate input in order to move the cursor.

The cursor remains for the session after the first pointer action. It keeps a fixed 80×80 dp window and local hotspot, and
setCanPlayMoveAnimation(false) prevents window-move interpolation. Fade changes only the opacity of the SurfaceControl layer and does not change the window's position or size.
Appearance starts after the first cursor buffer is submitted, and the same buffer is reused during the fade so it does not wait for an HWUI redraw.
The ripple is an independent non-touchable 96×96 dp window at the fixed click coordinates, and at most 6 are kept.
Even if a new action moves the cursor, the previous ripple stays at its original coordinates.

Shadow and glow are created once each with a software Canvas when the session is prepared, and only texture opacity is blended afterward.
Blur is not recomputed every frame. If a session is closed and opened immediately, the previous fade and windows are cleaned up on the main thread before the new session is prepared.
closeSession's onClosed is delivered after the fade and window removal finish, so the exit effect is not cut off even if the client disconnects immediately.
On screen off, user switch, rotation, and service shutdown, it is removed immediately without waiting for the fade.

When the system animation-disable setting is on, appearance and exit fades and time-based body deformation are replaced by an immediate state change.
The ripple is confirmed by a fade of a fixed-size ring and a contact point. Input coordinates, pressed state, and capture-exclusion rules are the same.

## Where it operates

It does not depend on a particular app SDK or app code. An ordinary app included in the session's allowedPackages can be switched in and used. The cursor display itself remains the same separate window after an app switch.
However, **the range where the cursor is visible and the range where Bridge allows input are separate**.

| Screen/condition | Cursor display | Current input or observation limit |
| --- | --- | --- |
| Activity of an ordinary app or Settings | The same overlay method | The session's allowed package and the current app, task, UID, and screen geometry must match |
| AOSP launcher | A cursor left from another app is also shown above the launcher | A touch on empty background coordinates is also delivered to a separate wallpaper UID, reproducing a case the current targeted input rejects |
| An ordinary app's own Dialog, WebView, or SurfaceView | Can be shown above the app region | Success of input that entered the app needs a separate check. Element observation and ID clicks are supported within the accessibility nodes the app exposes |
| Soft keyboard | NOT_FOCUSABLE, laid out independently of the IME. Can be shown above it in an ordinary single window | The IME is a different UID. Coordinate input targeted at the app UID cannot click the keyboard |
| Status bar, notification shade, navigation, and other SystemUI | May be covered by a higher system window | The foreground Activity and the real input-target UID differ, so input targeted at the current app may be rejected |
| An app with setHideOverlayWindows(true) | The current AOSP Bridge can show it by the INTERNAL_SYSTEM_WINDOW permission exception | Behavior differs from an ordinary overlay app. OEM changes or other permission layouts are not guaranteed |
| FLAG_SECURE / protected content | This flag alone does not hide the separate cursor | Pixels of a protected app may be blacked out and excluded from the model capture. That does not mean the content can be seen and automated |
| Lock screen and screen off | Session cancelled and removed, or input rejected | readyUser's interactive/keyguard check |
| Another user, work profile, secondary display, or virtual display | Not currently supported | Only the same user and displayId=0 are supported |
| Before boot, service stopped, or rotation/configuration change | The window is absent or removed | The service and session must be prepared again. recovery/bootloader are outside Android services |

The cursor window is TYPE_APPLICATION_OVERLAY, and it is not a topmost hardware cursor that appears above every system window.
NOT_TOUCHABLE / NOT_FOCUSABLE means it does not intercept touches or take app focus.
TRUSTED_OVERLAY and INTERNAL_SYSTEM_WINDOW are permissions of the current platform-signed layout.
They are not a basis for claiming support of every manufacturer's secure screens.

The evidence is the current AOSP [window layer policy](../../aosp/android-15.0.0_r1/frameworks/base/services/core/java/com/android/server/policy/WindowManagerPolicy.java),
[overlay-hide exception](../../aosp/android-15.0.0_r1/frameworks/base/services/core/java/com/android/server/wm/WindowState.java),
[IME rules for window flags](../../aosp/android-15.0.0_r1/frameworks/base/core/java/android/view/WindowManager.java),
[target-UID input adapter](../../automation_bridge/src/com/causalityflinger/bridge/PlatformAdapter.java),
and [session validation](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java).

## Capture, state, and logs

The model-capture default includeVisualization=false excludes the SurfaceControl of both the cursor and the active ripple windows.
An image without the cursor is obtained even while the cursor remains on screen. Secure-content capture is not enabled.

VisualizationState.x/y are the latest applied display coordinates, and pressed is the input's pressed state.
actionType and inputMonotonicNs were added. A snapshot is not mutated after publication; it is replaced with a new object.
previewCommittedMonotonicNs is the first-frame submission time of PREVIEW. firstFrameCommittedMonotonicNs is separate: the submission time of the first frame after the real input.
rippleCount and rippleX/Y, and lastRippleMonotonicNs, are the active count and the coordinates and creation time of the last ripple.
visible is the logical state of having requested that the cursor be shown; it is not evidence that another window did not cover it.
lastDrawMonotonicNs and firstFrameCommittedMonotonicNs are also not the time the real panel finished displaying.

CausalityBridge's action/MOVE_ACCEPTED is the coordinates whose injection was accepted, and
visual/POINTER_MOVED is the latest coordinates applied to a display frame. The two can be joined by action_id.
Input is accepted independently of disk writes and rendering inside the service, and a duplicate action is not injected again.

## Build and verification

```bash
# Fast development build: use existing framework headers, and keep existing AOSP output and caches
bash scripts/build-automation-bridge.sh
python3 scripts/test-automation-bridge.py --sdk

# When only the appearance changed: confirm a real tap and a clean capture, a long-press, and mid-drag coordinates
python3 scripts/test-automation-bridge.py --visual-only

# Build and verify the Soong module included in the product
bash scripts/build-system-app.sh
python3 scripts/test-automation-bridge.py

# System animations are turned on only during recording and restored to the previous setting
python3 scripts/test-automation-bridge.py --demo --animations
# 10 steps: tap after movement, long-press, multi-direction swipe, keys, and a native dialog/BACK
python3 scripts/test-automation-bridge.py --showcase --animations
```

Device tests are 44: the existing 33 plus 11 accessibility checks. They include the time order of the leading display and the real input, no input when cancelled during PREVIEW,
a ripple fixed at the previous click position, and capture exclusion. They also check real native buttons, dialogs, text-editing keys, and horizontal and vertical scrolling. They check input reception by a real app with a different UID, cursor coordinates, mid-drag samples, press/release,
model-capture exclusion, duplicates, cancellation, restart, launcher/settings switches, overlay-hide/secure windows, IME display, and the target-UID limit.
The Bridge app and instrumentation-test APK are platform-signed, and the external test fixture APK is an ordinary debug signature.
The existing verification that an unsigned app cannot call Bridge is also kept.
Tests, recording, and latency measurement select the newest Bridge APK bundle among SDK and Soong by default.
--sdk explicitly selects the SDK bundle.

Tests, recording, and latency measurement on the same emulator use the same lock.
The existing analyze-cursor-demo.py is for the fixed fixture of cursor-v6, from before the ripple was introduced.
It does not distinguish the bright ring of an independent ripple from the cursor tip, so it is not used for numeric verification of the current video.
The current order and coordinates are verified by the device tests' commit/input times, real input reception, ripple pixels at the previous position, and capture exclusion.
It is not mixed with analyze-bridge-demo.py, which is for the circular marker.

A target-UID mismatch of the launcher/IME is distinguished as TARGET_CHANGED, and if the input API was already called,
EXECUTION_UNKNOWN is kept conservatively. In that case a new click feedback for the cursor is not created and the input is not automatically resent.
AOSP InputDispatcher also checks the UID of windows that are delivered together, such as wallpaper. An arbitrary-UID input is not used to bypass the restriction.

- [Final verification record](../../artifacts/automation-bridge/validation.json)
- [Current full 44 device-test results](../../artifacts/automation-bridge/device-validation.json)
- [Per-action verification matrix and real-reception evidence](action-test-matrix.md)
- [Cursor demonstration video](../../artifacts/automation-bridge/demo.mp4)

## Final confirmation

On 2026-11-26, all 44 device tests of Bridge 0.2 passed. The cursor appearance of the product APK keeps cursor-v10-approach.
Element-ID-based input also uses the existing cursor movement, press, and ripple. The [LLM demonstration on the unmodified Settings app](accessibility-agent.md) confirmed two steps of element selection, real input, and a new accessibility observation.
The 33-test / 10-step record of November 25 below is the verification history of the previous APK.

On 2026-11-25, cursor-v10-approach was installed on the Android 15 AOSP emulator.
It moves unpressed from the previous position and performs a real click after arrival. The existing blue-gray body and cyan when pressed,
rounded shape, shadow, glow, fixed ripple, and appearance/exit fade were kept.

Device tests were expanded from 19 to 33. They passed in full, including 8-direction swipes, tiny swipes, long-press time boundaries,
12 non-BACK keys, a real native button, text-editing keys, a dialog/BACK, real horizontal and vertical scrolling, and
cancellation, deadline expiry, and target change during movement, plus the animation-disable setting.
36 host tests, a 2-step click/swipe recording, and a 10-step recording of several action kinds also passed.
Checks used the receiving app's coordinates, DOWN/MOVE/UP, keys, scroll offset, and the real screen.
Recording-frame analysis separately confirms several intermediate positions of the unpressed cursor between the previous point and the destination.
Detailed verification items and limits are in the [action verification matrix](action-test-matrix.md).

Verification used a platform-signed APK development build that uses the existing AOSP framework headers, and the original source was synced into AOSP.
A full system-image rebuild and physical-handset verification are not included, and the existing build output and caches were kept.

- [Click-after-movement and swipe video](../../artifacts/automation-bridge/demo.mp4)
- [10-step action video](../../artifacts/automation-bridge/showcase.mp4)
- [Intermediate-movement analysis of recorded frames](../../artifacts/automation-bridge/approach/motion-analysis.json)
- [Current verification record](../../artifacts/automation-bridge/validation.json)
