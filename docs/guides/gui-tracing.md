> Commands in this document are run from the repository root. This is an operations guide that carries over the existing environment and run records; it does not mean that a new service interface has been fully implemented.

## Input and output logs of the GUI and input layers

Logs that can be turned on and off with the `CausalityGUI` tag were added to the `android-15.0.0_r1` source.
55 boundaries across 20 layers are instrumented. The full boundary list is in `instrumentation/probes.json`, and
the source changes are in the 5 per-repository patches under `instrumentation/patches/`.
How the layers connect and what each boundary takes in and emits is in [GUI layer graph and I/O](gui-layer-graph.md).

| Layer | Boundaries and connection information recorded |
| --- | --- |
| InputReader | Linux raw event batch (type/code/value), and normalized touch and key event IDs |
| InputDispatcher | Raw and injected input, real target PID, window, package, and coordinates, app response, focus and drop reasons, and parent/child IDs of a split event |
| InputReceiver | Reception and processing completion on the app side, and report of the input's real GPU completion and display time |
| ViewRoot | Input wait, delivery, and completion, app, window, coordinates, and focus, and screen layout/draw traversal |
| View | Touch handling of the real View, click and long-press, and resource/class/instance/position and state |
| InputConnection | Length and cursor arguments and the actual return value of composing, committing, and deleting APIs. Text content is excluded |
| TextView | View ID, length, and change range of a text-change notification. Text content is excluded |
| Choreographer | Frame-callback execution and vsync ID |
| HWUI | Input ID → vsync/Surface frame, reason a draw was skipped, whether a real swap occurred, and asynchronous GPU statistics |
| Skia | Drawing of the RenderNode list |
| Surface | Screen-buffer submission and frame number |
| BufferQueue | Buffer submission and acquire; queue ID and frame number |
| SurfaceControl | Buffer set and transaction submission; buffer, frame, and transaction IDs |
| SurfaceFlinger | Transaction and merge IDs, the buffer actually latched, the composition decision, and the supported, valid, and completed state of the present fence |
| RenderEngine | List of buffers to composite, and the GPU work-submission result and fence |
| WindowManager | Window-size renegotiation and the screen-layout transaction |
| WMShell | Task appearance and information changes |
| SystemUI | Touch delivery of the notification panel and drawing of child screens |
| Launcher | Touch delivery and drawing of the home screen |
| Settings | Touch delivery of the settings home and child Activities |

At each boundary, `phase=IN` and `phase=OUT` are recorded with the same `span`.
Related values are added in `phase=DATA`. Common fields are `schema`, `layer`, `op`,
`mono_ns`, `pid`, `tid`, `id_kind`, `id`, `aux`, `out_known`, `out_id`,
`result_known`, `result`, and `duration_ns`. The meaning of the ID differs by `id_kind`.
`result_known=0` is a path that did not explicitly record a result, and it is not interpreted as success.
A negative input ID in Java and a positive input ID in native can mean the same 32-bit value.
The analyzer normalizes this difference.

The default is logs off. When they are on, raw key codes and touch coordinates are also kept.
The commands to turn the logs on and view them on the separate test emulator are as follows.

```bash
docker exec causality-aosp-trace adb -s emulator-5556 shell setprop log.tag.CausalityGUI D
docker exec causality-aosp-trace adb -s emulator-5556 logcat -v threadtime -s CausalityGUI:I '*:S'
# Turn the logs off
docker exec causality-aosp-trace adb -s emulator-5556 shell setprop log.tag.CausalityGUI S
```

Times while the logs are on include the cost of writing the logs. `RenderEngine OUT` is the boundary of GPU
work submission on the CPU, and it does not mean GPU completion or display-presentation completion.
GPU completion time is `gpu_completed_known=1` of `HWUI.surfaceStats`, and display-completion time is
distinguished by `present_time_known=1` of `SurfaceFlinger.presentFence` or a real
`InputReceiver.reportTimeline` report. Unsupported or pending values are not interpreted as a completion time.
The full screen pixels are not recorded in the framework log.

### Build and reproduction tests

The current source, which is already instrumented, uses the existing incremental build command as-is. `clean` is not run.

```bash
bash scripts/start-aosp-build.sh emulator
# After artifacts/aosp-build-status.json is complete / returncode 0:
bash scripts/start-trace-emulator.sh
# Once, the first time: build the test app
docker run --rm -v "$PWD:/workspaces/CausalityFlinger" -w /workspaces/CausalityFlinger \
  "$(cat aosp-cache/builder-image.txt)" bash scripts/build-trace-probe.sh
# Run on the host. Only emulator-5556 of its own ADB server is used.
python3 scripts/test-gui-trace.py
```

The test emulator `causality-aosp-trace` uses the Pixel 8 Pro screen size and density.
A successful build image is copied to `aosp-runtime/images/` and then mounted read-only, and
the build output is also mounted read-only. User data is separated in `aosp-runtime/data/`.
Start is refused if a build is in progress or the image is older than the source.
It is separate from an existing Google APIs emulator that is already running.
After a code rebuild, stop the test emulator with `docker stop causality-aosp-trace` and
run the start script again to copy the new image. The test compares the source hash with the successful
build record and refuses a run against a previous image.

The test inspects the device's real input-axis range and injects touch and keys into the Linux input device
with `sendevent`. Separately, it also runs `adb shell input tap/swipe` and checks the injection path that bypasses InputReader
and the failure result. The two input paths are distinguished.
It checks the on-screen counter change of the native View app, home, notification panel, and settings operation, the IN/OUT pair of each layer,
app delivery and processing response of the input ID, input → HWUI frame, and transaction and buffer linkage.
To make the composition path run for certain, client composition is forced only on that AVD during the test
and released at the end. Logs are turned off after the test.

Results remain in `artifacts/gui-trace/`.

- `report.json`: pass or fail, IN/OUT pair counts by layer and operation, ID linkage, and boundaries that were not observed
- `metadata.json`: real build fingerprint, input device, screen counter, log toggle, and process state
- `logcat.txt`: original structured log used for analysis
- `layers/*.log`: original logs split into the 20 layers
- `image-provenance.json`: successful build record and instrumentation source SHA-256
- `probe.png`, `launcher.png`, `systemui.png`, `settings.png`: test screens
- `crash-log.txt`, `emulator.log`: material for checking errors
- `surfaceflinger.txt`: feature and settings dump of the real composition service
- `pipeline-report.json`: linkage of the same input's successful swap → transaction → latched buffer → RenderEngine
- `agent-feedback-report.json`: per-action check of input, rendering, UI postconditions, and failure cases
- `actions/ACTION_ID/`: per-action original log, before/after PNG/XML/focus, and `feedback.json`

Incomplete pairs that span the moment capture is turned on or off are reported separately and are not included in the pass count.
The fact that an execution log of one operation exists is not treated as having verified another operation, and
boundaries that were not executed are listed in `operations_not_observed`.

```bash
python3 scripts/analyze-gui-trace.py artifacts/gui-trace/logcat.txt \
  --metadata artifacts/gui-trace/metadata.json --output artifacts/gui-trace/scope-report.json
python3 scripts/analyze-gui-pipeline.py artifacts/gui-trace/logcat.txt \
  --output artifacts/gui-trace/pipeline-report.json
python3 -m unittest discover -s tests -p 'test_gui*.py' -v
python3 scripts/export-gui-patches.py
python3 scripts/instrument-gui.py --verify
```

To apply again to the clean **same tag** from before the modification, apply the per-repository patches or
run `python3 scripts/instrument-gui.py` once. This script uses fixed source paths, and
it first checks the patch checksum, the baseline Git commit, and whether the whole repository can accept the patch.
If it conflicts with an existing modification or the source is already instrumented, application is refused.
A different Android tag or a physical-device build must be ported and reverified against that version's code.

### First GUI verification record

The first instrumented image, which had 38 boundaries, was booted on a separate emulator and then passed the execution test.
The original record of this version was preserved in `artifacts/gui-trace-v1/`.
Settings of the build output and the home cache were kept, and `clean` was not run.

| Check | Result |
| --- | --- |
| IN/OUT observed by layer | 17/17 layers |
| Instrumented boundaries executed | 37 of 38 |
| Logs collected | 15,802 lines, 6,223 IN/OUT pairs |
| Unpaired IN/OUT and invalid time values | 0 in both cases |
| Raw touch and key → app → processing response | Input-ID linkage passed |
| Real screen counter | Start 0 → touch 1 → key input 2 |
| Input ID → HWUI vsync ID | Linkage confirmed |
| SurfaceControl → SurfaceFlinger | 641 transaction IDs linked |
| BufferQueue submit → acquire | 464 queue ID/frame number links |
| Default off / turned off again | 0 new logs in both cases |
| System process restarts / crashes | 0 in both cases |
| Log helper and analyzer tests | 8 passed |

This emulator reports `PresentFences=false`.
Therefore the `InputReceiver.reportTimeline` boundary has no execution log, and **the real on-screen display completion
time is unverified**. That boundary is not treated as having executed, and the CPU work-submission time is not
rewritten and recorded as the display-completion time. This limit can be confirmed in `report.json` and
`surfaceflinger.txt`.

After the instrumented build, size, mtime, and inode of the existing cache sample of 500 native objects and 100 Java JARs
were all kept. The record is in
`artifacts/gui-trace/cache-preservation.json`.
The emulator whose test finished is running, and detailed logs are left off.

### Per-step reinforcement for the agent

`instrumentation/pipeline-audit.json` is an audit table that compares 30 steps, from input generation through result observation, with the source.
It distinguishes source review from real execution verification, and it also states remaining limits at each step, such as kernel/hardware, per-toolkit
virtual elements, and real display completion.

`scripts/gui-agent-feedback.py` assigns an independent `action_id` to each action and compares BEGIN/END markers of the same device
monotonic clock with the input kind, coordinates, and display. It is not a feature that delivers an action ID through all of Android, and external concurrent input cannot be excluded completely.
The collector's own operation is serialized with a per-device lock, and ambiguous or missing candidates are reported.

```bash
python3 scripts/gui-agent-feedback.py tap --x 672 --y 1496 \
  --expected-package com.example.guitraceprobe --expected-content-desc counter=3
```

Feedback provides input arrival, ACK, and whether it was processed, a draw attempt, a real successful swap, before/after screen and accessibility changes,
focus changes, and the stated UI postcondition as separate fields. If text and content-desc are requested together,
both must match on the same element of the same package. Only the default display is
observed, and input sent to another display is not judged successful on the default screen.
The fact that two subsequent accessibility-tree samples are the same does not mean the app's background work has finished.

The test app's Apply button calls the public InputConnection API of the real EditText directly to
check composing, committing, and deleting. It must not be interpreted as having verified IPC of a running soft-keyboard service.
The framework's View log also does not identify every semantic target of a custom View that does not call super,
a Compose virtual element, the WebView DOM, or a Flutter widget.


### Second real verification result: agent feedback

The 2026-11-23 run passed the AOSP build and execution verification.
It collected 43,167 lines and 14,187 IN/OUT pairs from 53 of 55 boundaries, across 20/20 layers.
Unpaired IN/OUT and invalid time values are 0. 27 helper and analyzer checks and
12 per-action checks passed, and system process restarts and crashes are 0.

Fifteen identical inputs were linked from app reception/response → HWUI successful swap → SurfaceControl/SF transaction →
the buffer actually latched → the RenderEngine input of that composition.
These 15 also confirmed app-buffer acquire and GPU-statistics times. Real display completion could not be
confirmed because `PresentFences=false`. The two completion concepts are reported separately.

Whether each boundary in the following table was observed is the execution evidence of that boundary, and it does not mean that every condition, every error branch, or
every boundary ran on the same single touch.
Same-input linkage is in `pipeline-report.json`, per-action results are in `agent-feedback-report.json`, and
the results of the 30 steps below are in `step-by-step-report.json`.

| Order | Step checked | Evidence from this run |
| --- | --- | --- |
| 1 | Agent command and observation interval | Execution confirmed |
| 2 | ADB/API input injection | Log occurrence confirmed |
| 3 | Physical sensor and kernel input, and evdev entry | Virtual evdev boundary confirmed; physical sensor and IRQ not instrumented |
| 4 | InputReader raw batch and normalization | Log occurrence confirmed |
| 5 | Policy handling and drop | Log occurrence confirmed |
| 6 | Pointer split to several targets and ID change | Source and build confirmed; not observed in this run |
| 7 | Real focus of the input-target window | Log occurrence confirmed |
| 8 | Actual publication on the selected channel and target | Log occurrence confirmed |
| 9 | App-channel reception and processing-completion response | Log occurrence confirmed |
| 10 | ViewRoot input wait and delivery | Log occurrence confirmed |
| 11 | Real base View touch target | Log occurrence confirmed |
| 12 | Semantic boundary of click and long-click | Log occurrence confirmed |
| 13 | Text input, composing, and deletion | Direct public-API call confirmed; real IME service IPC not verified |
| 14 | TextView content-change notification | Log occurrence confirmed |
| 15 | UI observation and accessibility semantic state | Execution confirmed |
| 16 | Window, task, and system-app branches | Log occurrence confirmed |
| 17 | Screen-update traversal and frame scheduling | Log occurrence confirmed |
| 18 | HWUI state synchronization and whether drawing is possible | Log occurrence confirmed |
| 19 | HWUI and Skia real drawing | Log occurrence confirmed |
| 20 | swap/queue CPU submission result | Log occurrence confirmed |
| 21 | Surface and BufferQueue production and consumption | Log occurrence confirmed |
| 22 | SurfaceControl buffer set and transaction | Log occurrence confirmed |
| 23 | SurfaceFlinger transaction reception | Log occurrence confirmed |
| 24 | SurfaceFlinger real latch selection | Log occurrence confirmed |
| 25 | SurfaceFlinger commit and CPU composition | Log occurrence confirmed |
| 26 | RenderEngine GPU work submission | Log occurrence confirmed |
| 27 | HWUI SurfaceStats GPU/acquire callback | Asynchronous GPU/acquire statistics time confirmed |
| 28 | Input-latency timeline report | Not observed because the environment does not support it |
| 29 | HWC present-fence observation | Support and fence state confirmed; real display-completion time unsupported |
| 30 | Automation-result verification by screenshot and postcondition | Execution confirmed |

Opening and closing a dialog confirmed the real focus change together with the expected UI state.
Even when input was processed and a buffer was submitted, a wrong UI postcondition was reported as `false`, and input for a display that
does not exist was reported as not reached / failed. Pointer split across several windows
added parent/child ID instrumentation and an analyzer check, but in this single-pointer run
that C++ branch was not called.

The cache sample of 500 native objects and 100 Java JARs kept size, mtime, and inode
after the new build and run, and the build environment settings are the same.
The new image matches the current source hash, and the test emulator's build output is read-only.
Detailed logs are left off after the test.

```bash
python3 scripts/report-gui-audit.py
```
