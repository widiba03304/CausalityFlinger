# AndroidWorld 0/12 cause analysis · 2026-11-30

The current result is **a system-wide failure from connecting a compact in-app interaction policy to AndroidWorld, which starts from home**. Gemma's judgment errors were also confirmed, but insufficient action coverage, screen/tree mismatch, and a loop with no recovery act together, so this cannot be interpreted as Gemma's performance alone. The share of success lost to each cause cannot be separated from this run alone.

The 12 results of the valid run, 89 step JSON files, and representative screens were compared. The existing score, prompts, model, and execution code were not changed or rerun. A PNG is the screen **before the action** of that step. The next PNG is also the screen at the next decision point, and it is not assumed to be the same as the screen immediately after the input.

- [12 official judgments](../../artifacts/gemma-baseline-20261130/androidworld/summary.json)
- [Per-step aggregates, coordinate checks, and visual evidence](../../artifacts/gemma-baseline-20261130/diagnosis/trace-audit.json)
- [Original runner that was actually executed](../../artifacts/gemma-baseline-20261130/provenance/executed-runner.py)
- [Evaluation conditions and scope](gemma-benchmark-results.md) · [Document index](../README.md)

## Cause classification

| Category | Facts confirmed in logs and screens | Judgment and direction of the fix |
| --- | --- | --- |
| Action coverage and evaluation scope | All 12 start at the Launcher. The first prompt has no target-app icon and `allowed_scroll_decisions=[]`. Only clicks, some vertical scrolls, and DONE/STOP are provided | The common bottleneck encountered first. `OPEN_APP`, `BACK`, `HOME`, `WAIT`, `TYPE_TEXT`, and general gestures must be connected from the policy through execution. The home app-drawer gesture is distinguished from scrolling an accessibility list |
| Positional consistency of observations | On brightness 007, Preferences was selected and the recorded bbox center (540,576) was clicked. That location on the same step's PNG is Languages, and the next PNG is the Languages page | Even when the element ID → recorded bbox calculation is correct, the guarantee that the actually intended element is pressed is broken. Screen/tree freshness and target revalidation immediately before execution are required |
| Loss of observation meaning | In a phone-app-plus-keyboard observation, the keyboard's Settings was passed on as an ordinary `Settings` target. The run then left for Gboard settings | Preserve owner package, window kind, app/IME distinction, role, and page context on the target. Distinguish keyboard settings from system settings |
| Empty observations and termination handling | On 5 steps the selected observation had `source_nodes=0` and `CAPABILITY_MISMATCH`. Failure occurred before LLM generation, and the runner ended the episode immediately | Classify an empty observation as transient loading, collection failure, or unsupported, and perform bounded re-collection, waiting, and recovery. Ending the task immediately is not acceptable |
| Progress and repetition management | On 28 of 66 inspectable click transitions, the next selected tree was identical. After the first click, the next observation was also home on 11 tasks | An identical tree is not itself evidence of input failure, but the structure clicks again unconditionally when nothing changes. Click results, app changes, page changes, and delayed transitions must be handled in history and control logic |
| Model semantic judgment | Clock → Phone, contacts/Markor → Gmail. Bluetooth declared DONE on Gboard Clipboard, and opening contacts declared DONE on Dialer search | Real judgment failures. Evaluation must compare the current app, the goal, subgoals, and completion evidence. After fixing action coverage and observations, separate this with a same-condition model comparison |
| Model output format | Format retry on 31 of the 84 steps where generation occurred. Example: `["t0"]` → constrained retry `["CLICK","t0"]` | Compliance with the output contract is also weak. All 31 were recovered into parseable decisions, so this is not the direct cause of this termination. Whether the constraint is applied from the first generation should be compared separately, but that does not fix wrong goal judgments |
| Execution and evaluation substrate | All 69 clicks matched the recorded bbox center of the selected ID and the execution coordinates. The official goal judgment was 0 for all 12 | This is not explained by a global coordinate-transform error or a simple scoring omission. Input ACK, actual reception, and the latest bbox need separate verification |

These categories overlap. For example, choosing the wrong app is a model error, and immediately ending on an empty tree at that app's start screen is an observation/loop error. It does not mean that the 5 empty-observation tasks would succeed if only a wait were added.

## Actual path by task

| Task | step/budget | Actual path and last screen | Termination cause |
| --- | --- | --- | --- |
| AudioRecorderRecordAudio | 2/12 | Home → Phone. [Screen 001](../../artifacts/gemma-baseline-20261130/androidworld/AudioRecorderRecordAudio/001.png) is the phone-app logo, and the tree has 0 nodes | Immediate stop on an empty observation after selecting the wrong app |
| CameraTakePhoto | 5/10 | Photos twice → Search → Sign in to back up. [Screen 004](../../artifacts/gemma-baseline-20261130/androidworld/CameraTakePhoto/004.png) shows the backup prompt drawn, but the tree has 0 nodes | Left for Photos instead of Camera, then observation/recovery failed |
| ClockStopWatchRunning | 10/10 | Phone → Contacts → search → permission allow → [phone-app search plus keyboard](../../artifacts/gemma-baseline-20261130/androidworld/ClockStopWatchRunning/009.png) | Never reached Clock; budget exhausted |
| ClockTimerEntry | 10/10 | Phone → Create new contact → repeated Save of an empty contact → form scroll. [Screen 009](../../artifacts/gemma-baseline-20261130/androidworld/ClockTimerEntry/009.png) is contact composition | Budget exhausted on a path unrelated to the goal |
| ContactsAddContact | 3/12 | Gmail twice → [Gmail start screen](../../artifacts/gemma-baseline-20261130/androidworld/ContactsAddContact/002.png), tree of 0 nodes | Stopped on an empty observation after selecting the wrong app |
| MarkorCreateNote | 3/16 | Gmail twice → [Gmail start screen](../../artifacts/gemma-baseline-20261130/androidworld/MarkorCreateNote/002.png), tree of 0 nodes | Never entered Markor; stopped on an empty observation |
| MarkorDeleteNote | 3/10 | Gmail twice → [white transition screen](../../artifacts/gemma-baseline-20261130/androidworld/MarkorDeleteNote/002.png), tree of 0 nodes | Never entered Markor; stopped on an empty observation |
| OpenAppTaskEval | 7/10 | Phone → search → DONE on [Dialer search plus keyboard](../../artifacts/gemma-baseline-20261130/androidworld/OpenAppTaskEval/006.png) | Declared complete without opening the standalone Contacts app |
| SystemBluetoothTurnOff | 8/10 | Phone → search → keyboard Settings → Gboard Clipboard → permission denied → DONE on [Clipboard](../../artifacts/gemma-baseline-20261130/androidworld/SystemBluetoothTurnOff/007.png) | Confused settings context and a wrong completion declaration |
| SystemBrightnessMax | 10/10 | Keyboard Settings → scroll up and down → selected Preferences, actually entered Languages → clicked a language | Wrong app context + bbox/screen mismatch + budget exhausted |
| SystemWifiTurnOn | 10/10 | Keyboard Settings → repeated scroll up and down → [Gboard Advanced selected](../../artifacts/gemma-baseline-20261130/androidworld/SystemWifiTurnOn/009.png) | Never entered system settings; budget exhausted by repetition |
| TurnOffWifiAndTurnOnBluetooth | 18/20 | Repeated Gboard Clipboard switch → Advanced → Delete learned words and data → STOP on the [delete confirmation dialog](../../artifacts/gemma-baseline-20261130/androidworld/TurnOffWifiAndTurnOnBluetooth/017.png) | Path unrelated to the goal, settings changes, and recovery failure. There is no evidence that the deletion actually completed |

The termination classification is **5 empty-observation stops + 4 budget exhaustions + 2 DONE + 1 STOP = 12**. No case was excluded because of a task-initialization exception.

## Concrete evidence of the screen/tree mismatch

In the brightness task's [007 JSON](../../artifacts/gemma-baseline-20261130/androidworld/SystemBrightnessMax/007.json), the model output is `["CLICK","t3"]`, t3's label is `Preferences`, and the element is `w0n8`.

- Recorded click region: `[left=0, top=500, right=1080, bottom=652]`.
- Execution coordinates: `(540,576)`. The calculation is the exact center of the recorded region.
- On the [same 007 PNG](../../artifacts/gemma-baseline-20261130/androidworld/SystemBrightnessMax/007.png), Languages is at this height and the Preferences text is around y=800. The Preferences text region recorded in the tree is y=542–610.
- The [008 PNG](../../artifacts/gemma-baseline-20261130/androidworld/SystemBrightnessMax/008.png) is the Languages page. That is subsequent evidence that a menu other than the intended one actually opened.

Therefore, the fact that the model chose Preferences cannot by itself assign the entry into Languages to the model. Preferences itself is also unrelated to the brightness goal, so the model's path-selection error remains as well.

The upstream controller adds an accessibility forest obtained separately at the timestep that contains the pixels ([controller](../../benchmarks/vendor/android_world/android_world/env/android_world_controller.py)). Stabilization only compares whether the tree is the same several times ([interface](../../benchmarks/vendor/android_world/android_world/env/interface.py)). The Java host adapter assigns `consistency="COHERENT"` without separate verification ([BenchmarkPrompt](../../benchmarks/java/com/causalityflinger/agent/BenchmarkPrompt.java)). This path has no guarantee that the screen, tree, and input are the same generation.

Which of the pixel/tree collection skew, scroll or collapsed-toolbar animation, or an accessibility-cache update produced this mismatch cannot be established from the saved timestamps and original forest alone. Because the original forest and collection time were not saved, the exact share of an upstream collection problem versus a window-selection problem is also unestablished.

Four of the 5 empty observations are logo or white transition screens, but **Photos 004 shows a real guidance UI**. Treating every empty observation as simple loading misses this case. Per-window node counts, active/focused state, and the reason for selection or exclusion must be recorded.

## What to fix, and where to start

| Priority | Where to change | Concrete change | Acceptance criterion |
| --- | --- | --- | --- |
| P0: observation consistency | [gemma_policy.py](../../benchmarks/gemma_policy.py), [host Java DTO conversion](../../benchmarks/java/com/causalityflinger/agent/BenchmarkPrompt.java), runner observation/execution boundary | Save the original forest, window metadata, frame/tree collection time, and observation generation. Assign `COHERENT` only as a verification result. Revalidate the app/window/element fingerprint and bbox immediately before input, and if they changed, observe and plan again | In a model-free scroll-then-click-target check, the intended on-screen item opens. Do not execute a stale bbox; re-observe explicitly |
| P0: expand the action contract | [LocalPrompt.java](../../system_app/src/com/causalityflinger/agent/LocalPrompt.java), [StepDecision.java](../../system_app/src/com/causalityflinger/agent/StepDecision.java), [runner](../../benchmarks/run_gemma_benchmarks.py) | Connect `OPEN_APP`, `BACK`, `HOME`, `WAIT`, `TYPE_TEXT`, and general swipe/drag and range manipulation across the schema, parser, capability, and executor. The app list is obtained from the execution environment and is not taken from the goal or ground-truth oracle | Script-verify home → target app → text entry → back recovery. State the benchmark's valid JSONAction range and the policy range explicitly |
| P0: empty-observation recovery | Capability check in LocalPrompt, the runner's `done=True` default | Treat a transient empty observation with bounded re-collection/WAIT. Distinguish collection failure, model error, unsupported, and DONE/STOP. Also record the wait/retry budget and elapsed time | An episode does not end on a single start screen, and ends with a classified reason only on persistent failure |
| P1: preserve observation meaning | Active/IME merge in gemma_policy and target generation in LocalPrompt | Preserve per-target owner package/window/role, editable, checkable, and range state, and hierarchy and page context. Also distinguish the expression that unconditionally applies CHECKED/UNCHECKED to ordinary buttons | Gboard Settings is not mistaken for system Settings. The current modal/IME is distinguished from the app list |
| P1: progress and completion verification | The runner and, later, the product PromptExecutionService | Record before/after change, input ACK, and app/window change for clicks as well. Detect repeated same state/action and up/down oscillation, and recover by another path. Require observable completion evidence for DONE | If DONE happens in the wrong app, report insufficient evidence and recover. The official oracle is used only for independent scoring and is not given to the agent as the answer |
| P2: model and format comparison | [Inference server](../../benchmarks/serve_gemma_nvidia.py), a separate train/dev experiment setup | Compare first-generation constraint on/off, and compare Gemma and another model on the same observation and action coverage. Separate planning, grounding, completion, and format errors per model | Measure the model effect with a same-condition comparison. Do not repeatedly consume these 12 results for prompt tuning |

The product is currently implemented around interaction inside the current app. The host benchmark runner does not run the product Bridge or PromptExecutionService. Therefore the host `COHERENT` labeling and wait-handling problems confirmed above are not asserted to exist identically on the physical Bridge. Action expansion must also be connected separately to the Java policy and the product execution path before it can be used on a device.

Stable text input is required for composing contacts and notes, and slider/range manipulation is required for brightness. This run never reached those goal screens, so these features are not claimed to have been the actual first failure cause of each task. A timer can also be entered by clicking a numeric keypad, so the absence of TYPE_TEXT alone is not asserted to make it impossible.

## What is excluded as a cause, or cannot yet be asserted

- Node truncation across the 89 observations was 0, and omitted prompt targets were also 0. There is no basis for explaining this failure by the 128-node limit. By contrast, dropping per-target semantic metadata is connected to the actual Settings confusion.
- The 5 `CAPABILITY_MISMATCH` cases are the observation/policy compilation stage before model generation. The other 84 steps succeeded at final parsing. The valid World log shows no inference OOM, timeout, or kernel exception. There is no basis for treating quantization or GPU speed as the direct cause of the zero score.
- Prompt prefill length was 672–1746 tokens on the recorded generations (maximum context 2048, output 48). No context-overflow error was observed.
- On all 69 clicks, alias → recorded bbox center → execution coordinates match. This is a calculation check, not a check that the target element on the latest screen received the input. Without per-step input ACK/reception logs, the detailed cause of every wrong tap cannot be established retrospectively.
- The regex-provider and snapshot problems of the earlier invalid diagnostic attempt were fixed before the valid run and are not included in this score. The external execution wrapper's exit code 143 occurred after the 12 official evaluations and the completed summary were saved, so there is no basis for treating it as the cause of 0/12.
- The official goal score itself is 0 for all 12. Changing the DONE scoring rule or only increasing the step budget does not produce a success result.

## Order for verifying the model and the system separately

1. On train/dev or a separate synthetic fixture, and without a model, verify launching an app, waiting, clicking an element after a scroll, entering text, going back, and using a slider. Confirm input delivery and observation consistency first.
2. Keep the same Gemma and compare action coverage, observation metadata, and the recovery loop separately. Keep the home start and official scoring conditions. An experiment that opens the app in advance is labeled separately as an in-app interaction diagnosis.
3. Compare models on the same cleaned-up interface. Keep completion judgment and format errors as separate metrics. Do not put the official task oracle or ground-truth data into the model input.
4. Fix the new experiment output path, settings, and seed, and preserve the original baseline. Settle the design on the train/development set, then confirm finally on the fixed evaluation set.
