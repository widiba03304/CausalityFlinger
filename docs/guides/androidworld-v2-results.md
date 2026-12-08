# Keeping Gemma · AndroidWorld observation, action, and loop changes and re-evaluation

Based on the [0/12 diagnosis](androidworld-failure-diagnosis.md) of 2026-11-30, the **host AndroidWorld evaluation adapter** was modified. The same Gemma file and inference settings, the 12 task instances, seed, official step budget, and home-start condition are kept. The product Bridge/PromptExecutionService and the physical APK are not the execution path of this evaluation.

This comparison is a development comparison that improved the controller after seeing known failures. It is not a new hold-out performance number or a full AndroidWorld score, and it is not an ablation that separates the effect of each change by changing observation, actions, the prompt contract, and the loop together. AndroidControl is not included in this re-evaluation.

## Conditions kept

| Item | Condition |
| --- | --- |
| Model | Gemma 4 E2B IT, the same `.litertlm`, SHA-256 `ab7838cdfc8f77e54d8ca45eadceb20452d9f01e4bfade03e5dce27911b27e42` |
| Inference | LiteRT-LM 0.18.1, NVIDIA WebGPU/Vulkan, only physical GPU 7 exposed to the container |
| Generation | context 2048 / output 48 tokens, top-k 1, top-p 1, temperature 0, seed 0, thinking/MTP off |
| Grammar constraint | Off for the first generation; one LLGuidance regex retry if the decision is invalid |
| Input modality | Accessibility text. Screen PNGs are collected for verification and are not provided to the model |
| Evaluation | Exact-match check of the original 12 instances, goals, params, seed, and official budget against the existing selection. The official oracle is not provided to the model |

## What changed

| Area | Implementation |
| --- | --- |
| New observation | Do not reuse the cumulative gRPC cache; collect two forests that arrive after a barrier. Check element geometry and pixel stability of small actionable elements and static text regions. Do not unconditionally reject a normal UI because of video, a map, or changing dynamic numbers. Minimum wait after input ends, and bounded re-collection |
| Validation immediately before execution | Observe again after the model response. Revalidate the target by app, window kind, class, resource ID, label, and bbox. If the target moved, is duplicated, or the app changed, hold execution and observe again |
| Observation context | Preserve app/IME windows and the owner package. Individual keyboard keys and the settings button are excluded from app targets. The checked state is provided only for checkable elements |
| Action contract | `OPEN_APP`, `CLICK`, `LONG_PRESS`, `TYPE_TEXT`, `SET_PROGRESS`, `SCROLL` in 4 directions, arbitrary `SWIPE`, `BACK`, `HOME`, `ENTER`, `WAIT`, `DONE`, `STOP` |
| App launch | Use the official helper's installed-app list and launch-activity mapping. Do not inject a per-task correct app or oracle separately |
| Text | Specify an editable target and select and replace the existing content. Submission is a separate ENTER. Reuse official text escaping and check each input ACK |
| Slider | A real value mismatch in dragging was found, and the code was changed to tap the track position at the requested ratio. A separate fixture confirmed whether 50% was reached using the system's media-volume value |
| Progress/recovery | Record UI change before and after clicks as well. Block execution and give feedback on the third repeat of the same state and decision. Do not treat observation or format errors as immediate successful termination; use limited retries |
| Completion | After the first DONE, collect a new observation and require the same model to reconfirm the full goal. Final scoring uses the independent official oracle |
| Prompt | A separate `androidworld-v2` host policy for the expanded contract. Distinguished from the existing product Java compact policy. The real model tokenizer keeps the input budget at or below 1850 tokens, and history, ordinary text, and targets are reduced in a fixed order |

## Verification and records

- [Host tests](../../artifacts/gemma-world-v2-20261130/host-tests.log)
- [Observation and input checks actually executed without a model](../../artifacts/gemma-world-v2-validation/verified-range/validation.json)
- [Observation check over a live camera](../../artifacts/gemma-world-v2-validation/dynamic/validation.json) · [Execution-environment tests that distinguish video change from button change](../../artifacts/gemma-world-v2-20261130/runtime-tests.log)
- [New run settings](../../artifacts/gemma-world-v2-20261130/evaluation-config.json)
- [Run log](../../artifacts/gemma-world-v2-20261130/androidworld-run.log) · [Official judgments](../../artifacts/gemma-world-v2-20261130/androidworld/summary.json)
- [Machine-readable comparison with the previous run](../../artifacts/gemma-world-v2-20261130/comparison.json)

Each step keeps a before-action PNG, observation JSON, and original forest JSON. Executed steps also preserve `*.preflight.png`, `*.preflight.forest.json`, the revalidation observation, and the input ACK, command, and timestamp. Model input/output, format retries, inference time, GPU, and model hash can be checked in the step JSON.

The final host check passed 92 of 93 with 1 dependency skip, and all 11 policy/observation tests of the execution environment, including that pixel check, passed. The real input fixture and the camera fixture also passed. The [final verification summary](../../artifacts/gemma-world-v2-20261130/validation-summary.json) records 140 step evidence pairs, code match, document links, and the same-model/settings check. The original run session's exit code could not be recovered on a later turn and was not assumed to be 0; the 12 judgments, the completed summary, and success of the comparison command were confirmed separately.

The first start attempt was stopped before the official judgment because of a value mismatch found during slider verification. The reason is recorded in the [invalid-attempt marker](../../artifacts/gemma-world-v2-20261130/diagnostic-slider-validation-trial/INVALID-RUN.json) and excluded from the comparison. The final run pins the corrected code as separate provenance.

A later problem was found: the full-screen pixel-stability check also rejected the camera's normal preview video. [That diagnostic run was also excluded entirely](../../artifacts/gemma-world-v2-20261130/diagnostic-dynamic-content-trial/INVALID-RUN.json), and the check was changed to inspect small UI anchor regions. It is verified on a general video-change fixture and a real camera, and the model, goals, action prompt, and inference settings were not changed during this fix.

## Results

The final saved results were reviewed on 2026-12-01. **Official agent success did not improve: 0/12 → 0/12.** One task, the stopwatch, reached the actual goal state, but the model did not declare DONE and exhausted the budget, so the official success score is 0. The other 11 are also 0 on the official goal oracle.

| Metric | Previous baseline | After the change |
| --- | --- | --- |
| Official agent success | 0/12 | 0/12 |
| Official goal state satisfied at termination | 0/12 | 1/12: stopwatch |
| Official evaluation completed / evaluation exceptions | 12/12 / 0 | 12/12 / 0 |
| Selected empty observations / CAPABILITY_MISMATCH | 5 / 5 | 0 / 0 |
| Final parse failure of a policy decision | 5: compile failure of an empty observation | 0 |
| Format retries / actual model generation requests | 31/84 (36.9%) | 108/140 (77.1%) |
| Tasks that exhausted the budget | 4 | 12 |
| Decision steps | 89 | 140 |
| Actions actually executed | 81 | 71 |
| Repeated-decision execution blocks | unimplemented | 68 |
| Pre-execution target revalidation rejections | unimplemented | 1 |
| Median actual model request round trip | 646.03 ms | 5065.42 ms |
| Sum of task execution time | 436.80 seconds (about 7.3 minutes) | 1321.93 seconds (about 22.0 minutes) |

The increase in time comes from every task using the budget to the end, the cost of observation and pre-execution validation, and the increased format retries acting together. It is not a comparison of model decode speed alone. Model hash, inference settings, and selection of the two runs were checked for a match by the [comparison tool](../../scripts/compare-androidworld.py).

Inside the new observation path, 31 capture retries and 3 empty-tree samples were recorded in total. Empty observations that left as final policy input: 0. One UI move or ambiguous target held execution as `STALE_OR_AMBIGUOUS_TARGET`. That is evidence that collection and execution validation actually intervened; it is not proof that every coordinate mismatch was removed.

Decision kinds across the final 140 steps were `OPEN_APP` 49 times, `CLICK` 90 times, and `BACK` 1 time. No other supported action, and no DONE/STOP, was ever selected. **The figure of 2 wrong DONE → 0 is not evidence that completion discrimination improved. Completion declarations themselves disappeared, and the completion-reconfirmation branch was not executed in the evaluation.**

There was no budget omission of observation nodes or targets in this final run. Native prefill was 868–1741 tokens, and every response record was physical GPU 7 with model load count 1. The current files of the 4 executed sources also match the saved provenance hashes ([check record](../../artifacts/gemma-world-v2-20261130/trace-validation.json)).

### Comparison by task

The official agent score of every task is 0 in both runs. The table below distinguishes how far each task actually got. Step PNGs are screens before the action, and the final goal judgment is a separate official oracle.

| Task | Previous → after-change steps | Path and failure after the change |
| --- | --- | --- |
| AudioRecorderRecordAudio | 2 → 12 | Entered the correct Audio Recorder. After Get started, on the settings screen, repeated Reset instead of Apply. Execution blocked from the 3rd time |
| CameraTakePhoto | 5 → 10 | Entered Camera. Operated Options, grid, and the mode list instead of Shutter. No photo was created |
| ClockStopWatchRunning | 10 → 10 | Clock → Stopwatch → Start succeeded. Then left for More options and Screen saver and did not declare completion. **goal oracle 1, agent score 0** |
| ClockTimerEntry | 10 → 10 | Entered Clock → Timer, but left for menus, settings, and feedback instead of entering the time. Execution held for 1 Navigate up target that had moved |
| ContactsAddContact | 3 → 12 | Contacts opened, but OPEN_APP repeated on the notification-permission window. The allow button was not selected |
| MarkorCreateNote | 3 → 16 | Reached Markor → the new-file dialog. An editable name/extension target was present, but a single TYPE_TEXT was not selected and OPEN_APP repeated |
| MarkorDeleteNote | 3 → 10 | Found and opened the target file, but repeatedly clicked a large parent target that merged the whole toolbar instead of the delete menu |
| OpenAppTaskEval | 7 → 10 | OPEN_APP repeated on the Contacts notification-permission window. The permission popup remained, so the goal oracle is also 0 |
| SystemBluetoothTurnOff | 8 → 10 | Left for Phone from the first step; repeated the dial pad and Call |
| SystemBrightnessMax | 10 → 10 | Entered the correct Settings. With Display below the viewport, did not scroll and repeated Battery ↔ moving up |
| SystemWifiTurnOn | 10 → 10 | Entered as far as the Settings search field. An editable search field was present, but Back repeated instead of TYPE_TEXT |
| TurnOffWifiAndTurnOnBluetooth | 18 → 20 | Repeated Settings ↔ search. Afterward, even with repeat-block feedback, continued to emit Search/Back decisions |

Directly launching the correct target app on the first step happened for 11/12. The entry range, which previously stalled mostly on home or an unrelated app, widened, but in-app planning and recovery did not follow.

### Cause separation and where to change next

**Input support and empty-observation failure handling improved, but planning, completion judgment, and policy/loop problems remain.** This result does not establish a limit of Gemma's capability alone, and it does not conclude that only the model needs to change.

| Remaining problem | Saved evidence | Next change location and direction |
| --- | --- | --- |
| Conflict between modals and the app-launch rule | [Contacts 001 JSON](../../artifacts/gemma-world-v2-20261130/androidworld/ContactsAddContact/001.json) and [screen](../../artifacts/gemma-world-v2-20261130/androidworld/ContactsAddContact/001.png). `current_app=permissioncontroller`, Allow/Don’t allow are visible, and OPEN_APP repeats | Window context and the OPEN_APP rule in `androidworld_policy.py`. Keep the last-opened app and modal-owner context separately, and do not reopen an app only because the foreground package differs |
| No recovery after a block | 68 repeated inputs were blocked, but the same decision kept being generated and all 12 exhausted the budget | `androidworld_runtime.py:Progress`, runner. After a block, an explicit recovery step such as bounded BACK/HOME and replanning is needed. The current implementation blocks repeated input; it is not a successful recovery loop |
| Worse format compliance under the new contract | 88 first responses were objects or arrays of objects; 16 were unparseable or truncated JSON. 108 in total were constrained regenerations | `androidworld_policy.py` and the inference server. On dev, compare applying the constraint on the first generation, simplifying to a single-action schema, and a verified single-object conversion that preserves meaning. Multiple actions must not be executed without verification |
| Parse regeneration changes action meaning | [Markor create 003](../../artifacts/gemma-world-v2-20261130/androidworld/MarkorCreateNote/003.json) and [screen](../../artifacts/gemma-world-v2-20261130/androidworld/MarkorCreateNote/003.png). The first response wrote a multi-action sequence that included entering the file name, then was truncated at 48 tokens, and the format-constraint retry became OPEN_APP | The model's compliance with the single-action contract and the format-recovery policy must be improved together. This case is not classified as an unsupported text-input executor |
| Large parent targets mixed with real buttons | t0 in [Markor delete 002](../../artifacts/gemma-world-v2-20261130/androidworld/MarkorDeleteNote/002.json) concatenates the whole toolbar label | In actionable-target extraction of the observation, distinguish a large parent that has child buttons from a real leaf control, and adjust priority |
| Continues acting even when the goal is already achieved | [Stopwatch 003 screen](../../artifacts/gemma-world-v2-20261130/androidworld/ClockStopWatchRunning/003.png) shows time passing and a Pause button, and the final official goal score is also 1. The model kept operating menus | The runner's completion check currently starts only after the model emits DONE first. A general goal-evidence check must be designed to run after actions as well. The task oracle continues to be used only for independent scoring |

The next change must be decided on a separate dev fixture and compared under a new run ID. Do not overwrite the existing logs, settings, and scores the way this result improved on them.

## Remaining limits

- The **receipt time** of a new forest and pixel stability are checked. This is not a method that guarantees a screen/tree pair acquired atomically on the device, or the original generation time of every node. The race from after preflight until input also cannot be removed completely.
- DONE reconfirmation is a judgment of the same model. It is not an independent goal verifier that always blocks a semantically wrong completion declaration. The official oracle is used only for scoring.
- Part of the targets may be omitted because of the model input budget. The original observation is preserved in full, but the generation step is not given unlimited information about the whole screen.
- The installed-app helper's list, based on the upstream mapping, does not fully enumerate the launchable activity of every installed package. Text input also follows the support range of the official ADB text path.

## Rerun

Do not overwrite an existing results folder with different settings or code. The runner checks settings, source provenance, and a match against the existing selection. Replace the new output path in the example below with the actual experiment name, and skip the start command if the same server is already resident.

```bash
python3 scripts/start-gemma-benchmark.py --gpu 7 --output artifacts/gemma-world-v2-new-run
python3 scripts/gui-benchmarks.py start
python3 scripts/gui-benchmarks.py exec -- python benchmarks/run_androidworld_v2.py --output artifacts/gemma-world-v2-new-run
python3 scripts/compare-androidworld.py --candidate artifacts/gemma-world-v2-new-run
```

[Policy contract](../../benchmarks/androidworld_policy.py) · [Observation and execution](../../benchmarks/androidworld_runtime.py) · [Loop](../../benchmarks/run_androidworld_v2.py) · [Document index](../README.md)
