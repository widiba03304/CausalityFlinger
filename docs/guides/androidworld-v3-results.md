# Keeping Gemma · single-action contract, modal, recovery, and completion-verification changes

On 2026-12-02, implementation problems confirmed in [v2's 0/12 result](androidworld-v2-results.md) are fixed. The model is the same Gemma 4 E2B IT, and the existing 12 task instances, seed, home start, and official action budget are preserved. The scope of this work is the host evaluation adapter. It is not an evaluation that runs the physical APK or the product Bridge.

This experiment is a development comparison that modified the controller based on known failures. It is not interpreted as new hold-out performance or a full AndroidWorld score. Existing results and diagnostic attempts are not deleted or overwritten.

## Changes

| Problem | Change |
| --- | --- |
| Action intent changes during JSON format regeneration | One JSON object is constrained by LLGuidance from the first token. The retry that regenerates meaning after a format failure is removed. Only unambiguous key aliases of a normal single object or single-object array are normalized to the same meaning; multiple actions, ambiguous keys, and unsupported arguments are rejected |
| JSON or input content truncated at 48 tokens | Maximum output 96 tokens. Context 2048, the same sampling, thinking/MTP off, and the same model file are kept |
| App relaunch on a permission window | Distinguish `task_app` from the active-window owner. OPEN_APP is not offered on a permission controller or a small modal window. Relaunch of the app that is already open is also excluded |
| Child switch state disappears on a clickable row | A row with a single non-clickable checkable child also provides that checked state and toggle role. State is not borrowed from an independently clickable child or sibling, and multiple switches are observed separately as read-only state. Tab selected and a range present in the original are also preserved. If the state differs immediately before the click, the input is cancelled |
| Meaningless parent-target clicks | A large clickable parent whose own label is empty and that has a real child control is excluded. A normal row whose click exists only on the parent row and whose children are plain text is kept |
| Repeated focus clicks on an input field | An editable target is offered TYPE_TEXT, which focuses, selects all, and replaces the input. Duplicate CLICK/LONG_PRESS focus actions are excluded |
| Only the repeat is blocked, and the same decision keeps being generated | State is normalized from app content excluding the keyboard, and an action already attempted twice in the same state is excluded from the next generation grammar. A field value that is already correct is not re-entered; it is handled as a no-op with feedback. If the same state keeps returning, a real BACK → HOME → STOP recovery is performed. Recovery inputs are also recorded in the official step budget and history |
| Pre-click checks fail continuously because clock digits change | Only numeric changes of a clock-format readout that has a unique resource, package, class, and window and the same position and state are allowed. This is not applied to duplicates, movement, ordinary label changes, input fields, or switches. The repeat count is recorded under the new element ID at execution time |
| Pre-execution rejection is absent from history, and 3 occurrences stop the evaluation | A rejected decision is reflected in history and masking as an action that was not executed. Three control errors schedule a real recovery. The preflight observation at rejection is also preserved separately |
| The completion check itself never starts because DONE is not spoken | A separate completion check runs after a new action or when the screen state changes. The same Gemma reviews the full goal using current UI evidence IDs, and completion ends the episode only after consecutive confirmation on two new observations |
| Wrong completion judgment by the same model | Data values are extracted from candidate raw spans of the user goal, and a positive judgment is verified against them. Presence of a value for creation and input is distinguished from absence of a value for deletion, and a form that still needs confirmation or save after editing does not end as complete. A cited evidence ID must actually exist in the current observation. Actor history and recovery feedback are not placed in the completion check |

Value candidates are generated from ordinary word spans of the user sentence and from quoted strings and file names. App names and ordinary function words are filtered so the model cannot copy the whole sentence as a data value. The task class, ground truth, and official oracle do not enter this path. The same Gemma selects only the value from the candidates; no new model is added.

This value check is not a complete natural-language logic proof. Quoted strings and file names are compared exactly, including case, and other values normalize case, whitespace, and punctuation differences in the UI rendering. UI evidence that additionally matched is also recorded in the response. A value existing on screen is different from the whole task, such as save or delete, being finished, so the model's semantic judgment and independent official scoring are kept.

For deletion, completion is rejected if the name that should have been erased is still visible, and disappearance of the name is not unconditionally accepted as completion. For example, it may be invisible because a different folder is being viewed, so a semantic check of the full goal is still required. Ordinary language cues and span candidates for English data-value extraction are also not a complete multilingual intent parser.

Constrained decoding restricts prefixes that fit the grammar, but it does not prevent a string from being cut off at the output-token limit. Such a response is rejected as incomplete JSON and the input is not executed. Instead of a format retry that regenerates meaning, the next step requests a new observation, and if control errors continue, the defined recovery is performed. Therefore **zero format regenerations and zero final incomplete responses are different metrics**.

## Separate verification screens

Instead of planting the answers of the existing 12 apps in the prompt, a [small independent app](../../benchmarks/fixtures/control/ControlActivity.java) was built to check input, save, running state, and the permission modal on a real emulator. When verification finishes, the app is removed so it does not remain in the evaluation environment.

- [Independent verification result](../../artifacts/gemma-world-v3-validation/validation.json)
- [Verification runner](../../benchmarks/validate_androidworld_v3.py)
- [Host regression checks](../../artifacts/gemma-world-v3-final-20261202/host-tests.log) · [Execution-environment checks](../../artifacts/gemma-world-v3-final-20261202/runtime-tests.log)

During verification, a problem of repeatedly clicking an editable target, a problem of the same model judging completion even for a wrong value, and a problem of copying the whole sentence as a data value were found and fixed. That process is preserved under `artifacts/gemma-world-v3-20261202/diagnostics/`. Code is pinned before each full run starts, and these diagnostic results are not merged into the score.

The status of the final independent verification is `completed_with_model_failures`. Structural checks of input execution, rejection of completion on a value mismatch, permission allow, and real BACK/HOME behavior passed. The positive judgment for a correctly saved value and the negative judgment for a different requested value were also correct, but Gemma produced an error of judging a running operation as incomplete on both of two new observations. That is not marked as success or merged into a score that bypasses assertions. The failure of the model's semantic judgment is preserved separately, and the formal evaluation proceeds with it distinguished from the controller checks.

A completion-check call is **performed again after a new action** even when the on-screen element layout is the same. An effect that changes only read-only text, such as saved state, is also reflected in history. Completion confirmation is not skipped because the geometry signature used for frame stability is the same.

An additional code review strengthened the mixing of the keyboard into the app-state key and the completion boundary conditions for delete and unsaved forms. That intermediate run was [excluded entirely as a diagnostic](../../artifacts/gemma-world-v3-20261202/diagnostics/invalid-state-and-postcondition-trial/INVALID-RUN.json), and the 12 tasks were run again from the start without reusing completed positive tasks.

The full run that found early termination after a clock-item rejection is preserved as-is in `artifacts/gemma-world-v3-20261202/`. The intermediate run that then changed preflight and rejection recovery and the instruction to prefer app-catalog entry is `artifacts/gemma-world-v3b-20261202/`. That run found that a switch child's state was missing from the model input and was [stopped and excluded](../../artifacts/gemma-world-v3b-20261202/INVALID-RUN.json) early. The final full run, which also strengthened delivery of that state and the pre-input state recheck, is `artifacts/gemma-world-v3-final-20261202/`. Success cases from earlier runs are not picked and merged into the final score. Each run preserves its full list, settings, and executed sources. Recommended apps and the clock widget on home are affected by prior usage history and the time, so even when the official task instance is the same, this is not an experiment whose start PNGs are byte-identical.

[Re-check of 24 existing switch observations](../../artifacts/gemma-world-v3-final-20261202/observation-projection-replay.json) · [Re-check of 6 existing clock failures](../../artifacts/gemma-world-v3-final-20261202/preflight-replay.json). For the clock, 3 cases where only the digits changed are allowed, and 3 cases whose size changed continue to be rejected.

The current AndroidWorld accessibility protocol did not provide SeekBar range/current values of the collected screen. When the field is provided it is preserved in the model input, but missing values are not invented. In the current evaluation, which also does not give screenshots to the model, an observation limit remains for this kind of numeric and visual information.

Observations are `atomic_snapshot:false`. The stopwatch 009 PNG shows about 18 seconds while the accessibility text records 07, so a time skew of a dynamic readout was also confirmed. The stability check confirms the layout and state of small anchors such as buttons, and does not guarantee that every dynamic number is the value from the same moment as the image. Pause and Stopwatch state on this screen matched, and Pause was also in the model input, so that completion failure is not explained by this numeric difference alone.

## Evaluation conditions and records

- Model SHA-256: `ab7838cdfc8f77e54d8ca45eadceb20452d9f01e4bfade03e5dce27911b27e42`
- Only physical NVIDIA GPU **7** is exposed. The NVML/CUDA ordinal inside the container may be 0.
- LiteRT-LM 0.18.1 / NVIDIA WebGPU-Vulkan / top-k 1, top-p 1, temperature 0, seed 0.
- **The inference settings that differ from v2 are constraint application from the first generation, and maximum output 48 → 96.** This is not presented as a comparison in which every inference setting is the same.
- The model is given accessibility text only. Images and the original forest are for observation synchronization and later review.
- User data-value extraction, actor, and completion-verifier requests are stored separately. Extra inference counts and cost are not hidden.
- The official oracle is called only after the episode ends. The completion verifier receives no evaluator information other than the goal, the UI, and the public app list.

[Settings](../../artifacts/gemma-world-v3-final-20261202/evaluation-config.json) · [Official judgment by task](../../artifacts/gemma-world-v3-final-20261202/androidworld/summary.json) · [Run log](../../artifacts/gemma-world-v3-final-20261202/androidworld-run.log) · [Termination status](../../artifacts/gemma-world-v3-final-20261202/execution-status.json)

## Results

All 12 evaluations completed, and the wrapper exit code is **0**. **Official agent success did not improve, remaining 0/12.** In the official goal check after termination, 3 were fully satisfied and 1 compound task received 0.5. The goal-score sum of 3.5 is not expressed as 3.5 successful tasks.

| Metric | v2 | Final v3 |
| --- | ---: | ---: |
| Official agent full success | 0/12 | 0/12 |
| Goal fully achieved at termination | 1/12 | 3/12 |
| Partial goal achievement | 0 | 1 (0.5 points) |
| Official step count | 140 | 140 |
| Actual inputs | 71 | 120 |
| Format regenerations | 108 | 0 |
| Final actor response rejections | 0 | 1 |
| Actual BACK/HOME recovery inputs | 0 | 2 (both BACK) |
| Same-value re-entry skipped | 0 | 15 |
| Actual model generations, including format regeneration | 248 | 271 |
| Sum of task execution time | 22.0 minutes | 38.1 minutes |

Final model generations are actor 136 + verifier 123 + value extraction 12 = 271. v2 is 140 actor requests plus 108 format regenerations, **248**. The comparison tool now counts `raw_responses`, so it no longer misreports request count as generation count. Past run files were not modified, and this aggregation was applied in the new comparison JSON. Median actor request time is about 5.07 → 4.39 seconds, but total execution time increased. Extra observations, real inputs, checks, and execution-environment variation are mixed in, so this is not interpreted as a speedup or slowdown of a single factor.

[Comparison JSON against v2](../../artifacts/gemma-world-v3-final-20261202/comparison-v2.json) · [Comparison JSON against the original run](../../artifacts/gemma-world-v3-final-20261202/comparison-baseline.json)

| Task | Official agent | Goal at termination | Observed failure/result |
| --- | ---: | ---: | --- |
| AudioRecorderRecordAudio | 0 | 0 | Stayed on initial setup and sample-rate changes and did not record |
| CameraTakePhoto | 0 | 0 | Explored the Camera permission menu in Settings instead of the camera app |
| ClockStopWatchRunning | 0 | 1 | Running was achieved. Completion check was false even though Pause and an increasing time were visible |
| ClockTimerEntry | 0 | 0 | Did not enter the requested time and moved to clock settings and volume |
| ContactsAddContact | 0 | 0 | After entering name and number, deleted and re-entered the number; save not completed |
| MarkorCreateNote | 0 | 0 | Entered the full file name into the name and extension fields, and repeated; creation not completed |
| MarkorDeleteNote | 0 | 0 | Explored edit/view switching and file settings; deletion not completed |
| OpenAppTaskEval | 0 | 1 | The app opened, but it did not stop and entered unrequested John/Doe |
| SystemBluetoothTurnOff | 0 | 1 | Turned off on the last, 10th action. No budget remained afterward for completion confirmation |
| SystemBrightnessMax | 0 | 0 | Explored Chrome and Chrome settings, then a real BACK recovery |
| SystemWifiTurnOn | 0 | 0 | Completion was false even after receiving checked=true, then pressed again and turned it off |
| TurnOffWifiAndTurnOnBluetooth | 0 | 0.5 | Ended with Wi-Fi off, but Bluetooth activation was not achieved |

## Remaining bottlenecks and interpretation

**This is not a problem of observation delivery and input control alone.** On Wi-Fi 004 and 006, `checked=true` was actually delivered to the model, yet the completion check was false and the actor pressed again and turned it off. On stopwatch 008 and 009, Pause and Stopwatch were present in the current input and the result was still false. Conversely, Bluetooth succeeded on the last action, so there was no opportunity to conclude that the completion check was wrong. The two cases are not grouped as the same cause.

The current bottleneck is **path selection, task progress, and completion judgment** of Gemma and this prompt/output contract. This is not an experiment that separately proves a limit of the model weights alone. The actor and verifier are the same model; a wrong negative judgment occurs even on a screen that matches the goal, and apps and inputs unrelated to the goal are selected. The next policy experiment must be separated as a comparison of judgment and completion checks that use the same observations. Per-task answer rules were not inserted, and the official oracle was not used to steer the agent.

The completion handling also has a remaining design constraint. The current method receives two positives on new observations at the next step, so an achievement on the last action cannot be confirmed inside the official budget. A verifier that receives only the current screen as evidence also cannot sufficiently track prior achievement of a compound goal that spans several screens. A state record of verified subgoals, and a read-only completion confirmation at the budget boundary, are subjects of later control design. DONE was not appended after budget termination in order to raise this experiment's score.

Non-atomicity of observations, range values absent from the original, and the constraint of not giving images to the model also remain. Therefore the official 0/12 is not concluded to be entirely the fault of the model weights, nor is it concluded that observation problems have completely disappeared. Wrong judgments on scenes where the correct button and state were provided were, however, confirmed in the record.

[Evidence list of remaining failures](../../artifacts/gemma-world-v3-final-20261202/residual-diagnosis.json) · [Input/output that said incomplete while running](../../artifacts/gemma-world-v3-final-20261202/androidworld/ClockStopWatchRunning/009.json) · [That screen](../../artifacts/gemma-world-v3-final-20261202/androidworld/ClockStopWatchRunning/009.png) · [Step that received Wi-Fi on and pressed again](../../artifacts/gemma-world-v3-final-20261202/androidworld/SystemWifiTurnOn/004.json)

## Verification and error aggregates

- 125 host regression checks: 124 passed, 1 Pillow-dependent check skipped. All 46 evaluation-environment checks, including the same check, passed.
- [Record audit](../../artifacts/gemma-world-v3-final-20261202/trace-audit.json): checked 140 steps, 261 original forest/observation/image pairs, 271 model responses, 120 real inputs, and 161 normal device ACKs. Confirmed source pinning, image hashes, original-to-element match, target reattachment, state and input position, and the GPU 7 restriction. This is not a check that guarantees semantic task success.
- 1 incomplete JSON that hit the output limit was rejected without execution. 2 pre-execution rejections and 1 unstable observation were also re-observed. There was no format regeneration.
- 1 screen-capture timeout of 10 seconds remained as a RUNTIME_ERROR step with no observation and recovered on the next step. `empty_observations=1` in the comparison JSON means this step with no observation. It is distinguished from 9 empty-tree samples discarded during internal collection. Evaluator error results themselves are 0.
- The model server kept physical GPU 7, the same model hash, and load count 1 across all responses. [Physical/container ordinal confirmation](../../artifacts/gemma-world-v3-final-20261202/gpu-ordinal-verification.json) and the [execution manifest](../../artifacts/gemma-world-v3-final-20261202/execution-manifest.json) were saved.
- [Independent-app verification](../../artifacts/gemma-world-v3-validation/validation.json) is distinguished as control-path checks passed and 2 model semantic-judgment errors. This result was not added to the formal AndroidWorld score.

[Final verification summary](../../artifacts/gemma-world-v3-final-20261202/validation-summary.json) · [Pinned sources of the comparison and audit tools](../../artifacts/gemma-world-v3-final-20261202/analysis-source-hashes.json)

The read-only record audit is rerun as follows. Use the evaluation environment that includes Pillow.

```bash
python3 scripts/gui-benchmarks.py exec -- python scripts/audit-world-run.py artifacts/gemma-world-v3-final-20261202
```

## Rerun

The commands below are an example for when the inference server is not running. If an already resident server is reused, skip the first command and copy that server's `inference-server.json` into the new output folder. The runner compares the policy source hash in that metadata with the current file. A server built from different sources cannot be reused, and a restart targets only this project's dedicated server. Preserve the existing output path and specify a new experiment folder.

```bash
python3 scripts/start-gemma-benchmark.py --gpu 7 --output artifacts/gemma-world-v3-new-run
python3 scripts/gui-benchmarks.py start
python3 scripts/run-world-v3.py --output artifacts/gemma-world-v3-new-run
python3 scripts/compare-androidworld.py --baseline artifacts/gemma-world-v2-20261130 \
  --candidate artifacts/gemma-world-v3-new-run \
  --allow-inference-change max_output_tokens --allow-inference-change constrained_decoding
```

[Policy and output verification](../../benchmarks/androidworld_policy_v3.py) · [Recovery control](../../benchmarks/androidworld_control_v3.py) · [Execution loop](../../benchmarks/run_androidworld_v3.py) · [Document index](../README.md)
