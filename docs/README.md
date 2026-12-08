# Documentation index

Design for a cloud-first Android GUI agent that can later move on device, together with the existing AOSP development guides.
The v1 documents are the target contract. The [OpenRouter settings app](guides/agent-settings.md) and [Bridge 0.2 execution, display, and accessibility](guides/cursor-visualization.md) are implemented. For differences from the current implementation, see [validation and implementation order](validation-and-rollout.md).

| Document | Contents |
| --- | --- |
| [Architecture](architecture.md) | Component responsibilities, processes, and the communication map |
| [Settings app interface](interfaces/settings.md) | Current implementation of OpenRouter key and model settings |
| [Common specification](interfaces/common.md) | Version, IDs, clocks, errors, serialization, and duplicate requests |
| [Task control](interfaces/control.md) | Submit, query, cancel, and status between the Controller and AgentService |
| [Observation, action, and goals](interfaces/automation.md) | Sessions, UI and image observation, actions, and goal verification |
| [Agent action visualization](interfaces/action-visualization.md) | Click and swipe overlay, execution phases, trace linkage, and observation separation |
| [Bridge current implementation API](interfaces/bridge-runtime.md) | 0.2 AIDL and the supported scope for real input, the ledger, display, capture, and accessibility |
| [Accessibility element observation and click](interfaces/accessibility.md) | The real AccessibilityService, observation leases, element-ID validation, and cursor linkage |
| [Android bindings](interfaces/android-bindings.md) | Service and AIDL names, permissions, FDs, and platform adapters |
| [Inference backend](interfaces/inference.md) | Shared cloud and local input, decisions, and capabilities |
| [Cloud API](interfaces/cloud.md) | Gateway HTTP, authentication, upload, and inference jobs |
| [Instrumentation, events, and storage](interfaces/evidence-and-storage.md) | Evidence meaning, subscriptions, ledger ownership, and retention |
| [Lifecycle and recovery](interfaces/lifecycle.md) | Boot, the normal loop, budgets, failures, and reconnection |
| [Validation and implementation order](validation-and-rollout.md) | Mapping to the current implementation, acceptance criteria, and rollout stages |
| [JSON Schema](schemas/interface-v1.schema.json) / [example index](examples/manifest.json) | Machine-readable DTOs and synthetic request and response examples |

| Operational guide | Contents |
| --- | --- |
| [Power-button prompt](guides/power-prompt.md) | Service modal over the current app, keyboard, double press, single-element control, install, and validation |
| [Agent settings app](guides/agent-settings.md) | OpenRouter key and model selection, and the system-app build |
| [Bridge execution and on-device tests](guides/cursor-visualization.md) | Separate APK build, cursor press and drag, app and system-screen support scope, validation, and recording |
| [Action validation matrix](guides/action-test-matrix.md) | Test scope and evidence for cursor movement, real receipt, buttons, keys, scrolling, and failure and recovery |
| [LLM control wiring check](guides/llm-agent-readiness.md) | What the real Agent execution loop still lacks, permission and observation wiring problems, and the minimum implementation order |
| [LLM that uses accessibility elements](guides/accessibility-agent.md) | Element-ID selection in the unmodified Settings app, real input, a new-tree check, and recording |
| [Live OpenRouter single-click demo](guides/live-llm-demo.md) | From the real Agent UID: image and UI observation, model coordinates, Bridge tap, dialog confirmation, and recording |
| [Development environment](guides/development.md) | Container, emulator, and sample run |
| [AOSP build](guides/aosp-build.md) | Source, incremental build, cache preservation, and existing validation records |
| [Physical Pixel](guides/pixel-device.md) | Device image, drivers, and flash procedure |
| [GUI instrumentation](guides/gui-tracing.md) | Current logs, collection, feedback, and staged validation records |
| [GUI layer graph and I/O](guides/gui-layer-graph.md) | How the 20 layers connect, correlation keys, and per-layer inputs/outputs |
| [Flutter sample](guides/flutter-sample.md) | Sample purpose and Flutter references |

Document bodies are maintained under this docs/ tree. READMEs the project maintains remain guides that link to those documents.
READMEs inside external AOSP, SDK, and benchmark vendor sources, and inside caches and generated output, are outside the scope of this editing policy.

- [Android 16 ARM64 GSI, keeping the existing firmware, instrumentation port, and build and recovery status](guides/android16-gsi.md)

- [Gemma 4 E2B IT, LiteRT-LM, a separate inference app, and install and validation](guides/on-device-gemma4.md)
- [llama.cpp on-device backend, model install, permission boundary, and validation](guides/on-device-llama.md)

- [Pixel Mali OpenCL GPU backend, permission boundary, and validation](guides/opencl-llama.md)

- [Pixel LiteRT performance comparison, per-interval latency, MTP and CPU, and completion-judgment limits](guides/litert-performance.md)

- [Load the model when the service starts, keep it in memory between requests, start at boot, and validation](guides/resident-model.md)

- [Finding off-screen items, scroll instructions, execution, and response-validation retry](guides/scroll-search.md)

- [GUI automation failure diagnosis, a 24-case comparison, and fix priority](guides/navigation-diagnosis.md)

- [AndroidWorld and AndroidControl applicability, environment check, and required adapters](guides/gui-benchmark-feasibility.md)
- [AndroidWorld and AndroidControl install environment, run commands, and validation results](guides/gui-benchmarks.md)
- [Restriction to server GPUs 6 and 7, and how to run](guides/gpu-policy.md)
- [Live Gemma benchmark, fixed sample, failures, and prompt and response records](guides/gemma-benchmark-results.md)
- [AndroidWorld 0/12 root-cause analysis, screen and tree mismatch, action scope, execution loop, and fix priority](guides/androidworld-failure-diagnosis.md)
- [Keep Gemma, AndroidWorld observation, action, and loop fixes, and re-evaluation of the same 12 tasks](guides/androidworld-v2-results.md)
- [Keep Gemma, single-action contract, modal, real recovery, and completion-evidence validation fixes, and re-evaluation](guides/androidworld-v3-results.md)

- [Screenshot plus accessibility, full Gemma and Qwen3.5 benchmark at or below 8B — scope, method, and progress](guides/full-benchmark-matrix.md)

- [Current evaluation: official AndroidWorld run and aggregation / public AndroidControl InfiGUI-R1 protocol](guides/reference-benchmark-protocol.md)
- [AndroidControl screenshot baseline compared with the accessibility-input condition](guides/androidcontrol-accessibility-comparison.md)
- [Android and mobile GUI benchmarks and agents: related work, classification, and information ablation](guides/mobile-gui-related-work.md)
- [57 per-paper reviews and the benchmark and agent classification index](../related_work/README.md)
