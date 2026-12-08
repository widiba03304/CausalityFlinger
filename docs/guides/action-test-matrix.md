# Action and cursor-movement verification matrix

On 2026-11-26, on the Android 15 AOSP `emulator-5556`, all **44** Bridge device tests passed, **24** Agent settings and inference tests passed, and **36** host tests passed.
Eleven real accessibility-observation and element-ID execution checks were added to the existing 33 input and display checks. See the [accessibility API](../interfaces/accessibility.md) and the [real LLM demonstration](accessibility-agent.md).
The current implementation is `cursor-v10-approach`. Verification used an emulator with the Pixel 8 Pro screen profile and does not include physical-device verification.

## Cursor movement and real input

When a previous display position exists, the unpressed cursor moves to the destination. Travel time is
`min(600, 180 + 0.6 × distance(dp))` ms, and interpolation is `t²(3−2t)`.
After the destination buffer submission is confirmed, the runner waits 240 ms, revalidates the target app, task, and screen, and then sends the real DOWN.
During movement, `pressed=false` and `inputMonotonicNs=0`, and no DOWN/MOVE is sent to the app.
SWIPE follows this process to the start point, then tracks the MOVE coordinates that were actually accepted while pressed.
The first display has no previous position, so the cursor fades in at the destination, and consecutive taps at the same point create no movement.
When system animations are disabled, the cursor is shown directly at the destination.

## Check coverage

| Area | Cases actually checked | Basis for success |
| --- | --- | --- |
| Accessibility observation and element click | Real tree, window, and node state; ID range/consumption/eviction; element change, window transition, service interruption, cancellation/deadline, and collection limit | Invalid elements produce 0 inputs; a click on a new ID is actually handled by the app; unmodified Settings menu transition |
| Click after movement | Horizontal movement from the previous position, multiple intermediate positions, click after arrival | Monotonic progress of intermediate coordinates; no input and not pressed during movement; order of arrival, buffer submission, 240 ms, and DOWN; 2 app DOWN/UP events and 0 MOVE events |
| Interruption during movement | Cancellation, 50 ms deadline exceeded, target switch to Settings | 0 new DOWN events; cancellation, deadline exceeded, and TARGET_CHANGED in the result |
| Motion settings | Animations disabled, consecutive taps at the same coordinates | No unnecessary movement; real input received at the destination |
| TAP | 9 on-screen positions/repeat combinations, 1, 80, and 250 ms | DOWN/UP coordinates and counts received by the app, and the counter |
| LONG_PRESS | 500, 1000, and 2000 ms; native button at 900 ms | UP−DOWN time of app events; real long-click listener |
| SWIPE | 8 directions (up, down, left, right, and diagonals) at 400 ms; tiny distance at 1 ms | Real app MOVE reception and final UP coordinates; cursor endpoint |
| Native button and dialog | Tap and long-press the Apply button; open a dialog and BACK | Real button listener; UI state and dialog dismissal |
| KEY | DPAD up/down/left/right and center, TAB, ENTER, DEL, ESCAPE, FORWARD_DEL, HOME/END (text movement) | App DOWN/UP received for each of the 12 codes; 0 pointer touches |
| Editing keys | In the prepared `agent` text, move left/right and to the start/end, and delete forward/backward | Selection position in the native EditText and the final `gen` text |
| BACK | Dismiss a dialog; return to the previous screen from a scrolling Activity | Real UI effect of code 4 injected by the BACK action, and confirmation of the previous Activity |
| Real scrolling | Forward and reverse SWIPE on a vertical ScrollView and a horizontal HorizontalScrollView | Native scroll offset increases and decreases; distinguished from mere event acceptance |
| Display and observation | Real coordinates, press/release, mid-swipe, and a ripple fixed to the previous click | Shown in a normal screenshot; cursor and ripple excluded from the model capture |
| App and system windows | Another-UID app, Settings, Launcher, keyboard, overlay-hide, secure window | Real display/input/capture results distinguished from target-UID restrictions |
| Duplicates and recovery | Duplicate action, payload conflict, cancellation during input, session expiry, process restart | No duplicate injection; completed result recovered; no automatic replay of uncertain input |
| Rejection paths | 6 unsupported actions, 15 invalid requests, and the existing coordinate/target checks | Error code and injectedEvents=0; 0 new touches in the target app |
| Caller permission | A separate APK without the platform signature | Service binding rejected |

The initial string for the editing test is prepared by the test app. It does not mean that Bridge's free-text input API has been implemented.
The accessibility extras in the test fixture are a test-only channel for observing the input the app actually received.

## Evidence and reproduction

- [Full 44-test device results and APK hash](../../artifacts/automation-bridge/device-validation.json)
- [Device test output](../../artifacts/automation-bridge/device-tests.log)
- [36 host results](../../artifacts/automation-bridge/approach/host-tests.log)
- [Combined verification record](../../artifacts/automation-bridge/validation.json)
- [Click and swipe video](../../artifacts/automation-bridge/demo.mp4)
- [10-step action video](../../artifacts/automation-bridge/showcase.mp4)
- [Test source](../../automation_bridge/tests/src/com/causalityflinger/bridge/BridgeTests.java)
- [Display and build guide](cursor-visualization.md), [current API contract](../interfaces/bridge-runtime.md)

Each test's `evidence/actions-<test>.json` records the request, the result, and the number of accepted events.
Some existing asynchronous checks run outside this list, so the JSON row count must not be read as the total number of requests.
A duplicate-action result also returns the original injectedEvents, so those values must not be summed and treated as the number of actual injections.

```bash
python3 scripts/test-automation-bridge.py --sdk --animations
python3 scripts/test-automation-bridge.py --demo --animations
python3 scripts/test-automation-bridge.py --showcase --animations
python3 -m unittest discover -s tests
```

## Current support limits

The supported actions are **TAP, LONG_PRESS, SWIPE, KEY, BACK, and CLICK_ELEMENT**.
Separate actions named TYPE_TEXT, PINCH, SCROLL, DRAG, and DOUBLE_TAP are unimplemented and rejected.
Real scrolling was checked with SWIPE. Multitouch, pinch, semantic interpretation of regions with no accessibility node, free-text input, and compatibility with every Android app are not guaranteed.
Separate UIDs for the keyboard, wallpaper, and SystemUI, secure capture, and screen/user restrictions follow the [display coverage](cursor-visualization.md#where-it-operates).
The current emulator recording and buffer-submission times are not measurements of display latency on a physical panel.
