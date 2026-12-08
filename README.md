# CausalityFlinger

CausalityFlinger records how a user uses Android apps as a trace, then, when the user later requests a task in natural language, uses the relevant traces to automate app interaction.

A trace captures the relationships among the user's input, the app's processing, UI state, and screen changes.
During automation, the goal is to find the task flow related to the request in past usage history, choose an action that fits the current screen state, and then check the result.

## Target behavior

1. **Usage recording:** When the user uses apps as usual, the system collects traces related to input, UI changes, app processing, and rendering.
2. **Record organization:** Collected traces are grouped into usage sessions and task flows and stored so they can be queried later.
3. **Natural-language request:** The user enters the desired task in natural language.
4. **Use of relevant traces:** The system finds past usage records related to the request and provides them to the LLM agent together with the current screen information.
5. **Automation and execution display:** While the agent operates the app, a mouse cursor over the app screen presses, moves along the actual swipe coordinates, and then releases. There is no tooltip; step information is left in the logs.
6. **Result verification:** New observations and traces are used to check whether the requested result was achieved.

In this flow, traces are the evidence used to judge past usage and execution results.
The first inference backend is built in the cloud, and the design allows it to be replaced later with an on-device LLM.

## Current implementation status

The project currently has **a trace collection and analysis foundation, a system app for LLM settings, and a 0.2 implementation of the input-execution and display Bridge**.
The full execution loop that searches usage history and automatically carries out natural-language requests is not yet connected.

| Area | Current status |
| --- | --- |
| AOSP development environment | Android 15 source and an x86_64 emulator, plus an Android 16 ARM64 GSI incremental-build environment. Android 16 / API 36 / BP4A.251205.006 is installed on a physical Pixel 8 Pro; normal boot and app testing are complete |
| Input and GUI instrumentation | Structured logs added at 55 boundaries across 20 layers of AOSP, including input delivery, View/UI processing, frame generation, buffer submission, and composition |
| Trace collection and analysis | Host Python/ADB tools collect logs and analyze links among input IDs, frames, transactions, and buffers, plus unobserved intervals |
| Before-and-after action observation | The Bridge collects the accessibility tree, window and screen state, and a PNG that excludes the cursor, and the host collects trace evidence. In a development demo, goal conditions were checked with a new UI observation |
| OpenRouter settings app | Included in the system image. Supports encrypted storage, deletion, and authentication checks for the API key, plus search, selection, and direct entry of the model list |
| Component interfaces | v1 specifications and a JSON Schema for observation, action, inference, storage, task control, cancellation, and recovery |
| User history storage and search | A continuous collection service, organization into usage sessions and task flows, long-term storage, and related-trace search are planned |
| Natural-language automation | A double press of the power button raises a modal over the current app and requests a task of at most eight actions inside that same app. The Gemma compact path supports element clicks and vertical scroll search. The modal is shown as a service window, without a separate Activity screen. A foreground service repeats observation, model decision, and execution on every step. An execution plan that includes a standalone back command and text input, and past-trace search, are later stages |
| Accessibility-based element selection | The Bridge's real AccessibilityService collects elements, state, and positions from the active window. The LLM returns an element ID, and the Bridge revalidates it, computes coordinates, and clicks |
| LLM element-selection demo | From the real Agent UID, an image and the accessibility tree are sent to OpenRouter. In the unmodified Settings app, opening a menu and going back are executed by element ID, and the result is checked against the new UI |
| AutomationBridge | A separate APK and process implement coordinate-based tap, long-press, swipe, and key/back, session policy, an idempotency ledger, cancellation, and recovery. Accessibility observation and tap after element-ID revalidation are supported. Text input and the full v1 surface are later stages |
| Agent action visualization | A rounded paper-airplane cursor with the existing blue-gray body, a pressed teal body, and a thin light outline. Appear and disappear fades and a thin ripple with a contact point are supported. On press the body settles and the shadow shrinks; it moves smoothly from the previous position to the destination, follows the actual DOWN/MOVE/UP, and leaves a ripple afterimage at the click point. Excluded from captures intended for the model. This is the common method for ordinary apps; the scope for system windows, users, and displays is stated in the documentation |
| On-device LLM | **Gemma 4 E2B IT + the official LiteRT-LM GPU** path is connected. A separate screenless inference-app UID, with no internet or input permission, selects buttons from accessibility text. The existing llama.cpp path can also be selected separately. [Install, validation, and scope](docs/guides/on-device-gemma4.md) |
| Earlier partial evaluation record | A separate API 33 AndroidWorld AVD with 116 tasks and 20 AndroidControl shards are prepared. Re-evaluation of 12 tasks with the same Gemma 4 E2B IT on physical GPU 7 is complete. Official agent success was 0/12. Full goal achievement at termination went from 1 to 3/12, and one compound task was partially achieved. Format regeneration went from 108 to 0. Switch-state delivery, input, and real recovery were validated, but policy and completion judgment and budget-boundary problems remain. Existing AndroidControl results are high-level 33/111 and low-level 49/111. [Final comparison and remaining issues](docs/guides/androidworld-v3-results.md) · [Previous comparison](docs/guides/androidworld-v2-results.md) · [Install](docs/guides/gui-benchmarks.md) |
| Full benchmark comparison | **A full re-evaluation against public reference protocols is in progress.** AndroidWorld uses the official runner and aggregation functions. AndroidControl uses the InfiGUI-R1 released data and evaluator. The two completion checks were removed, and 10 conditions are evaluated: Gemma 4 E2B (5.1B total) plus Qwen3.5 0.8B/2B/4B and their quantizations. Only models with 8B total parameters or fewer are allowed. Existing results are kept, and World runs in parallel on four independent emulators. Each condition covers all 116 AndroidWorld tasks and the full high-level and low-level AndroidControl test set of 1,543 items and 8,444 steps. [Current protocol and progress](docs/guides/reference-benchmark-protocol.md) |

Trace logging is **off by default and is collected only when explicitly turned on**.
The system does not yet continuously record every app the user uses.
Screen images and the UI tree are collected by separate observation tools. The framework logs themselves do not store the full screen pixels.
The system distinguishes a case where the log was not observed, a case where the app handled the input, a case where a frame was generated, a case where the frame was actually presented, and a case where the user goal was achieved.
The current emulator does not support a real display present fence.

The settings app is `com.causalityflinger.agent` and is installed at `/system_ext/priv-app/CausalityAgent/`. On a GSI the real path is `/system/system_ext/priv-app/CausalityAgent/`, and `/system_ext` points at that location.
The settings screen provides the model list and key authentication checks. Setting a key and a model does not by itself start an automation task or LLM inference.
A separate development runner can launch the [accessibility-based LLM element-selection demo](docs/guides/accessibility-agent.md).
Records of the system-image build and boot, 36 host tests, and 16 on-device system-app tests are in the
[settings app guide](docs/guides/agent-settings.md).
The Bridge moves the cursor from its previous position and then injects input. It passed 44 on-device tests covering real app receipt, buttons, keys, scrolling, accessibility observation, and element-ID execution.
Thirty Agent settings, inference, and prompt-modal tests and 58 host tests also passed. On the final Android 16 image of the physical Pixel 8 Pro, 30 Agent tests, 44 Bridge tests, instrumented input behavior, and the prompt modal from a double power-button press were validated. That input confirmed traces from 16 layers. Cloud model calls and physical touch-sensor checks were not included in this on-device install validation. Results for keeping the current app, placement above the keyboard, and real request execution are in the [prompt modal guide](docs/guides/power-prompt.md). Video and results of a real LLM selecting an element twice in the unmodified Settings app are in the [accessibility guide](docs/guides/accessibility-agent.md).
Per-action validation scope and demo videos are summarized in the [action validation matrix](docs/guides/action-test-matrix.md).

## Code layout

| Path | Role |
| --- | --- |
| `system_app/` | Source and Android instrumentation tests for the system app that configures the OpenRouter key and model |
| `automation_bridge/` | AutomationBridge 0.2 AIDL, input execution, ledger, ActionVisualizer, and on-device tests |
| `instrumentation/` | The AOSP instrumentation boundary list and per-repository patches |
| `scripts/` | Tools that apply sources, run incremental builds and the emulator, and collect and analyze traces |
| `trace_probe/`, `tests/` | Apps and tools that check the input and GUI path, and host regression tests |
| `aosp/`, `aosp-out/`, `aosp-cache/` | The AOSP checkout, build output, and the preserved build cache (**gitignored**; not in this repo) |
| `docs/` | Architecture, interface specifications, and operational guides |

## AOSP checkout and instrumentation patches

The full AOSP tree is **not** stored in this Git repo. Only the probe list, helper sources, and per-repository diffs live under `instrumentation/`. You sync AOSP locally under `aosp/<tag>/`, then apply the matching patch set. Patches are pinned to a specific tag and Git `base_commit` in each `manifest.json`; a different Android tag will not apply cleanly and must be ported first.

| AOSP tag | Typical use | Patch directory | Probe list | Apply |
| --- | --- | --- | --- | --- |
| `android-15.0.0_r1` | x86_64 emulator | `instrumentation/patches/` (default) | `instrumentation/probes.json` | `python3 scripts/instrument-gui.py` |
| `android-15.0.0_r34` | Pixel / husky AOSP (Android 15) | `instrumentation/patches/android-15.0.0_r34/` | `instrumentation/probes.json` | `--source` / `--patches` as below |
| `android-16.0.0_r4` | ARM64 GSI (physical Pixel) | `instrumentation/patches/android-16.0.0_r4/` | `instrumentation/probes-android16.json` | `--source` / `--patches` as below |

### 1. Sync AOSP for the chosen tag

Initialize a checkout under `aosp/<tag>/` with the official tag (once), then sync. The default helper targets `android-15.0.0_r1` and needs `repo init` already done:

```bash
# Example: emulator source (Android 15 r1). Use the matching tag for r34 / r4.
mkdir -p aosp/android-15.0.0_r1
cd aosp/android-15.0.0_r1
repo init -u https://android.googlesource.com/platform/manifest -b android-15.0.0_r1
cd ../..
python3 scripts/sync-aosp.py   # shallow sync for android-15.0.0_r1; needs ≥120 GiB free
cat artifacts/aosp-sync-status.json   # wait until state: complete
```

For `android-15.0.0_r34` or `android-16.0.0_r4`, `repo init` / `repo sync` into `aosp/<tag>/` the same way (separate trees; do not retarget a tree mid-sync). See [AOSP build](docs/guides/aosp-build.md), [Pixel device](docs/guides/pixel-device.md), and [Android 16 GSI](docs/guides/android16-gsi.md).

### 2. Apply the matching instrumentation patches

```bash
# Dry-run (no edits): checks base_commit, patch SHA-256, and whether git apply would succeed
python3 scripts/instrument-gui.py --check \
  --source aosp/android-15.0.0_r1 \
  --patches instrumentation/patches

# Apply once to a clean tree at the pinned commits
python3 scripts/instrument-gui.py \
  --source aosp/android-15.0.0_r1 \
  --patches instrumentation/patches

# r34 / Android 16 — use the versioned patch dir (do not reuse the r1 default patches)
python3 scripts/instrument-gui.py \
  --source aosp/android-15.0.0_r34 \
  --patches instrumentation/patches/android-15.0.0_r34

python3 scripts/instrument-gui.py \
  --source aosp/android-16.0.0_r4 \
  --patches instrumentation/patches/android-16.0.0_r4
```

`instrument-gui.py` refuses to apply if the AOSP repo HEAD is not the pinned `base_commit`, if the patch checksum differs, if the tree is already instrumented, or if the patch conflicts. After local probe edits, re-export with `python3 scripts/export-gui-patches.py` (and the matching `--source` / destination) so only the diffs are committed back here. Verify with `python3 scripts/instrument-gui.py --verify --source … --patches …`.

Then build with the existing incremental flow (`bash scripts/start-aosp-build.sh emulator` or the husky/GSI variants). Trace details and logcat enablement: [GUI instrumentation](docs/guides/gui-tracing.md).

Installation and validation of an [Android 16 ARM64 GSI](docs/guides/android16-gsi.md) that keeps the existing vendor, kernel, bootloader, and modem are complete on the physical Pixel 8 Pro. Userdata was wiped on the first install. After a normal boot, the last revised image of the same version was applied while keeping data. The incremental build cache is also kept.

The [28-step Settings interaction video on a physical device](docs/guides/pixel-settings-demo.md) is a fixed-scenario demo of accessibility element-ID clicks, swipes, movement across several screens, and settings restoration.

## Detailed documentation

Detailed specifications and run procedures are maintained under `docs/`.

- [Double power-button press and prompt request](docs/guides/power-prompt.md)
- [OpenRouter key and model settings app](docs/guides/agent-settings.md)
- [Full documentation index](docs/README.md)
- [Component layout and communication map](docs/architecture.md)
- [Common interface specification](docs/interfaces/common.md)
- [Task control](docs/interfaces/control.md) · [Observation, action, and goal verification](docs/interfaces/automation.md)
- [Agent click and action visualization](docs/interfaces/action-visualization.md)
- [Bridge current implementation API](docs/interfaces/bridge-runtime.md) · [Cursor, supported scope, and tests](docs/guides/cursor-visualization.md) · [Action validation matrix](docs/guides/action-test-matrix.md)
- [LLM control wiring check and minimum implementation order](docs/guides/llm-agent-readiness.md)
- [Accessibility-based LLM element selection and a demo on the real Settings app](docs/guides/accessibility-agent.md)
- [Accessibility API, permissions, and observation and element validity](docs/interfaces/accessibility.md)
- [Live OpenRouter single-click demo and video](docs/guides/live-llm-demo.md)
- [Android service bindings](docs/interfaces/android-bindings.md)
- [Cloud and local inference interfaces](docs/interfaces/inference.md) · [Gateway HTTP API](docs/interfaces/cloud.md)
- [Instrumentation, events, and storage](docs/interfaces/evidence-and-storage.md) · [Lifecycle and recovery](docs/interfaces/lifecycle.md)
- [JSON Schema](docs/schemas/interface-v1.schema.json) · [Request and response examples](docs/examples/manifest.json)
- [Current implementation, validation, and implementation order](docs/validation-and-rollout.md)
- [Development environment and sample run](docs/guides/development.md) · [AOSP incremental build](docs/guides/aosp-build.md)
- [Physical Pixel device](docs/guides/pixel-device.md) · [GUI instrumentation and test records](docs/guides/gui-tracing.md)

On the physical Pixel 8 Pro, the [raw recording and validation from prompt entry through three real LLM actions](docs/guides/power-prompt.md#real-cloud-request-demonstration-on-pixel-8-pro) is available. It is the validation record of the previous cloud UI version.

- [llama.cpp on-device backend, settings, model install, and validation](docs/guides/on-device-llama.md)

The default backend on the current physical Pixel 8 Pro is **Gemma 4 E2B IT + the official LiteRT-LM OpenCL GPU**. It runs as a separate inference app with no internet or input permission and reads button names and selection state from accessibility. Screenshot and voice input, and NPU execution, are not yet connected.

A request from the Korean prompt window clicked Display → Screen timeout → 2 minutes three times, and the actual settings-value change was confirmed. With shortened responses and by skipping repeated-generation grammar reset, the median decision time on the same synthetic screen fell from **8.14 seconds to 1.48 seconds**. The GPU and the existing stored cache are kept, and MTP is off. The model is now prepared when the service starts and stays in memory after a request ends. The latest scroll-extension build passed 51 on-device checks and 60 host checks. The model's click-selection check after scrolling still has failures. When the resident model was introduced, service-start preparation was about 3.04 seconds, and the three real decisions after preparation were 1.64 seconds, 1.51 seconds, and 1.46 seconds. Scroll instructions and input were added later, and a grammar-constrained retry runs on format errors, so this is not a latency guarantee for the current build. The measurement used the model and GPU disk cache; preparation on a first install can take longer.

The synthetic quality check in the earlier optimization comparison was 6/8 for both the previous and optimized versions. A model error remains: it does not treat an already open page as complete. A general GoalVerifier is also not yet implemented, and the settings change above is a result the test confirmed independently in the UI and in the settings value. An additional compound goal that changes two settings in sequence failed because the agent repeatedly re-entered the menu. See the [compound-goal failure record and raw video](docs/guides/resident-model.md#additional-compound-goal-attempt--failure-record).

- [Gemma 4 configuration, permissions, install, measurements, and current limits](docs/guides/on-device-gemma4.md)
- [Finding off-screen items, scroll instructions, execution, and response-validation retry](docs/guides/scroll-search.md)
- [Load the model when the service starts and keep it in memory between requests](docs/guides/resident-model.md)
- [23-second raw video after the model is resident](artifacts/litert-resident-model/prompt-demo/raw.mp4) · [Resident-model validation](artifacts/litert-resident-model/validation.json)
- [Optimization comparison, per-interval causes, and accuracy limits](docs/guides/litert-performance.md)
- [27-second raw video after optimization](artifacts/litert-optimization/prompt-demo/raw.mp4) · [Final validation](artifacts/litert-optimization/validation.json)
- [54-second raw video before optimization](artifacts/litert-gemma4/prompt-demo/raw.mp4) · [Previous validation](artifacts/litert-gemma4/validation.json)
- [Preserved initial llama.cpp CPU version](docs/guides/on-device-llama.md) · [Custom Mali OpenCL path and its performance limit](docs/guides/opencl-llama.md)

The latest scroll-search extension confirmed real upward and downward swipes. An actual task that turns on mono audio through the accessibility path failed because of a wrong menu selection and repeated scrolling. See [how instructions, execution, passing checks, and model failure are distinguished](docs/guides/scroll-search.md).

- [Current GUI automation failure diagnosis, effect of scroll history, and fix priority](docs/guides/navigation-diagnosis.md)

- [AndroidWorld and AndroidControl applicability, environment check, and required adapters](docs/guides/gui-benchmark-feasibility.md)
- [AndroidWorld and AndroidControl install environment, run commands, and validation results](docs/guides/gui-benchmarks.md)
- [AndroidWorld 0/12 log and screen root-cause analysis and fix priority](docs/guides/androidworld-failure-diagnosis.md)
- [Keep Gemma, observation, action, and loop fixes, and re-evaluation of the same 12 tasks](docs/guides/androidworld-v2-results.md)
- [Single-action contract, modal, real recovery, and completion-evidence validation fixes, and re-evaluation](docs/guides/androidworld-v3-results.md)
- [Server restriction to GPUs 6 and 7, and how to run](docs/guides/gpu-policy.md)

- [Full AndroidWorld and AndroidControl model and quantization comparison — execution scope and progress](docs/guides/full-benchmark-matrix.md)

- [Current evaluation: official AndroidWorld run and aggregation / public AndroidControl InfiGUI-R1 protocol](docs/guides/reference-benchmark-protocol.md)
- [AndroidControl screenshot baseline compared with the accessibility-input condition](docs/guides/androidcontrol-accessibility-comparison.md)
