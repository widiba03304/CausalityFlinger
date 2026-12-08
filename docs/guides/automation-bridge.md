# Earlier circular-marker implementation and verification record

This document is the implementation and latency/jitter measurement record of the circular marker and tooltip before the switch to the cursor UI.
The current build, behavior, and support range follow the [cursor guide](cursor-visualization.md).

This is the APK that implements [current execution contract 0.1](../interfaces/bridge-runtime.md), and the device tests.
It verifies real input injection and on-screen display without an LLM connection. The current verification device is `emulator-5556`
in the dedicated AOSP Android 15 `causality-aosp-trace` container.

## Build

From the repository root, reuse the existing AOSP framework headers and the pinned SDK builder.
AOSP output and caches are not changed or deleted, and fast-build products are stored in `automation_bridge/build/sdk/`.
The Soong APK is placed in `automation_bridge/build/` so the two builds do not overwrite each other even if they run at the same time.

```bash
bash scripts/build-automation-bridge.sh
```

It produces the app, the tests, and an APK for confirming permission denial. The app and tests are signed with the AOSP platform key,
and the denial-check app is signed with the separate debug key of the existing trace probe.
The first time, the fixture APK and debug signing key from the existing `scripts/build-trace-probe.sh` are required.
This fast build is a development build matched to the current Android 15 AOSP headers and does not verify compatibility with other Android versions.

To build as a Soong module:

```bash
bash scripts/build-system-app.sh
```

The settings app and the Bridge app and tests are built with the existing OUT_DIR, pinned image, and build lock.
`sync-system-app.py` copies changes from `system_app/` and `automation_bridge/` into AOSP, and
the product configuration includes CausalityAgent and CausalityAutomationBridge.
To update through the system image, use the existing `start-aosp-build.sh emulator` procedure.
Distinguish verification that installs the module APK with adb from a layout that includes it in the system image in advance and boots.

## Real device tests

```bash
python3 scripts/test-automation-bridge.py --sdk
# Short click and swipe recording, and a screen capture
python3 scripts/test-automation-bridge.py --sdk --demo
# Verify the APK built with Soong
python3 scripts/test-automation-bridge.py
```

The full regression runs 14 tests. --demo shows a click and a swipe in 2 steps with separate recording instrumentation, and
it does not substitute recording success for verification that the model capture excludes the marker. The recording is saved at 672×1496 to reduce emulator load.
The script installs the APKs on the specified dedicated AVD and operates the GUI Trace Probe app.
It does not reset API-key or model data of a normal user app or the settings app.
The fixture counter is reset to 0 by restarting the app in each test.
adb root on the development AVD is used to pull only test captures owned by Bridge.

| Check | Evidence confirmed |
| --- | --- |
| Real tap | Counter of the Probe app with a different UID increases; input API acceptance result |
| Real display position | A circular marker exists at the injected-coordinate pixels of a UiAutomation screen capture |
| Excluded from the model capture | While the marker is on screen, the PNG read back does not contain that marker |
| Swipe | Move events and app reception; real path pixels in the screen capture |
| Long-press and key | Input received after the hold time; counter change from DPAD_DOWN |
| Duplicate and forged payload | The same action does not raise the counter again; a different payload conflicts |
| Invalid coordinates, task, geometry, and unsupported type | Rejected, and the counter does not change |
| External touch | The Probe app receives it, but it does not create an agent marker |
| Cancellation and session expiry | Subsequent input rejected; pointer and marker cleaned up |
| Service process restart | Persistent lookup of a completed action and an action of unknown outcome; no automatic replay |
| Unprivileged app | bindService from an app with a different platform signature is rejected with SecurityException |

Display verification does not treat an onDraw call alone as success; it checks real screen pixels.
The fixture draws extra frames for GPU timeline verification, so capture readback is spaced so it does not interfere with rendering.
This is not interpreted as having instrumented completion of the real display present fence.

Output is `device-tests.log`, `device-validation.json`,
`device-trace.log`, `evidence/*.png`, and an optional `demo.mp4` under `artifacts/automation-bridge/`.
A forced stop of the test service process targets only Bridge's own UID/PID, and test cleanup of an unconfirmed pointer is performed as a separate CANCEL event.
Connecting the full automation runtime or native trace IDs, element-ID clicks, text input, and UI tree collection are later stages.

## Confirmed results

On 2026-11-24, the AOSP Soong build of the Bridge app and test modules, 36 host regression tests,
and 14 device tests on the AOSP emulator with those APKs installed passed.
A click-then-swipe 2-step display was also confirmed in separate recording instrumentation.
This layout is verification that installed a platform-signed APK on the existing AOSP image.
The product-image inclusion rule was registered, and it is distinguished from generating and boot-verifying a new full image.

- [Full verification record](../../artifacts/automation-bridge/legacy-marker/validation.json)
- [Device test record](../../artifacts/automation-bridge/legacy-marker/device-validation.json)
- [Click and swipe demonstration video](../../artifacts/automation-bridge/legacy-marker/demo.mp4)
- [Click marker](../../artifacts/automation-bridge/legacy-marker/demo-1.png)
- [Swipe marker](../../artifacts/automation-bridge/legacy-marker/demo-2.png)
- [Model capture with the marker excluded](../../artifacts/automation-bridge/evidence/tap-clean.png)

## Display-latency improvement

A correct display position and display immediately after input are verified separately.
The current code requests the marker before the disk write that follows DOWN acceptance, and draws only a small window around the marker.
At session start, shape and font rendering are prepared in an invisible window, cleared with an empty buffer, and then used.
The same end marker reuses the buffer, and periodic full-screen redraw was removed.

On 2026-11-24, 8 real taps and 4 swipes were measured on the same AOSP emulator (1344×2992, SwiftShader).
The measurement loop did not capture the screen or record. Units are ms, and the 12-sample result is not a performance guarantee.

| Interval after DOWN acceptance | SDK build before the change | SDK build after the change | Final Soong build |
| --- | ---: | ---: | ---: |
| Display-request median / maximum | 2.12 / 115.40 | 0.12 / 0.17 | 0.13 / 8.17 |
| Main-thread apply median / maximum | 2.59 / 115.61 | 1.51 / 52.54 | 1.57 / 12.54 |
| First-frame submission median / maximum | 107.57 / 1804.69 | 57.87 / 391.24 | 39.38 / 215.62 |

Frame submission is the time until the GPU buffer-submission callback. It does not include the time the real display shows it or
video and remote-screen transfer latency. Latency from the emulator's software GPU and host load remains.
The display hold of about 1.8 seconds is time left so the marker can be read, and it does not make the next action's marker wait.
A regression test was added so that a previous marker's timer does not clear the marker at a new position, and the current device tests are 14.

```bash
# The default is the Soong APK. Do not run it at the same time as a test or recording that uses the same emulator.
python3 scripts/measure-visualizer-latency.py --label after
# Add --sdk for the SDK path. Use --label before only when built from the source before the change.
```

The measurement and device-test scripts use the same lock so they do not interrupt each other's app install and execution.

- [Measurement before the change](../../artifacts/automation-bridge/latency-before/report.json)
- [Measurement of the same SDK build after the change](../../artifacts/automation-bridge/latency-after/sdk/report.json)
- [Final Soong build measurement](../../artifacts/automation-bridge/legacy-marker/latency-report.json)
- [Measurement instrumentation](../../automation_bridge/tests/src/com/causalityflinger/bridge/VisualizationLatency.java)

## Position-jitter fix in the video

After the latency improvement on 2026-11-24, real position shake was confirmed in the recorded video.
The video resolution is half the device, 672×1496. The center of the first click circle moved from x=213 to x=235,
and the swipe marker also moved 22 pixels horizontally. In device coordinates that is 44 pixels.
The click returned to the correct position on the next recorded frame about 11.9 ms later, and the swipe about 24.4 ms later.

The cause was that changing the position and size of the small marker window did not apply the new buffer's local coordinates and the window's real position
in the same frame. The width difference between the click label and the swipe label changes the window's left origin.
The new drawing was shown briefly at the previous window origin, so the full-screen coordinates were offset.
WindowManager.LayoutParams.setCanPlayMoveAnimation(false) was set so the window move and the new buffer
apply in the same draw transaction. The setting is required even when the global animation scale is already 0.
The related Android 15 code is the WindowState.canPlayMoveAnimation and updateSurfacePosition applyWithNextDraw branch.

| Maximum coordinate change in a recorded frame | Before the change | After the change |
| --- | ---: | ---: |
| Click-circle bounds | 22px (21 frames) | 0px (18 frames) |
| Swipe-path bounds | 22px (21 frames) | 0px (18 frames) |

These figures are the spatial stability of frames included in the recording. They do not guarantee every frame submitted to the screen or uniformity of the time interval.
This video uses a variable frame rate that emits a frame when the screen changes, so
a long PTS gap in a still interval alone is not used to judge rendering latency or frame drops.
The swipe marker is currently a static guide that shows the whole path; it is not a pointer that moves along MOVE coordinates.

```bash
python3 scripts/test-automation-bridge.py --demo
python3 scripts/analyze-bridge-demo.py artifacts/automation-bridge/demo.mp4 \
  --output artifacts/automation-bridge/jitter-analysis/after.json --assert-stable
```

The analyzer uses this demo's fixed screen, colors, and coordinate range. It treats bounds variation within 2 pixels as stable so that H.264 color change is allowed, and
it is not used as a general app-video analyzer.

- [Video before the change](../../artifacts/automation-bridge/jitter-analysis/before.mp4)
- [Frame coordinates before the change](../../artifacts/automation-bridge/jitter-analysis/before.json)
- [Video after the change](../../artifacts/automation-bridge/legacy-marker/demo.mp4)
- [Frame coordinates after the change](../../artifacts/automation-bridge/jitter-analysis/after.json)

In the [frame comparison figure](../../artifacts/automation-bridge/jitter-analysis/tap-comparison.png), the top row is before the change and the bottom row is after,
and the left of each row is the first display frame and the right is the settled frame. The same region is enlarged 4×.
