# Gemma real GUI benchmarks · 2026-11-30

Gemma 4 E2B IT was run with LiteRT-LM 0.18.1 WebGPU/Vulkan on the server's **physical GPU 7 (TITAN RTX 24GB)**. The Pixel was not used for inference or interaction.
The SHA-256 of the same 2.58GB model file was verified, and the product's `LocalPrompt`, `StepDecision`, and `ScrollAction` Java sources and the AOSP JSON implementation were reused unmodified on the JVM. Only field DTOs are built for the host, in place of Android parcels.

| Evaluation | Scope | Result |
| --- | --- | --- |
| AndroidWorld | Fixed 12 tasks × 1 instance, seed 30 | Overall goal success 0/12 (0.0%), evaluation completed 12/12 |
| AndroidControl high-level | test 20 episodes, 111 steps | 33/111 (29.7%) |
| AndroidControl low-level | the same test 20 episodes, 111 steps | 49/111 (44.1%) |

**These are not official scores for all 116 tasks or the full test split.** AndroidControl is a separate scoring implementation that follows the action kinds and arguments, click bbox, and explicit Back and app-launch equivalence in [paper section D.3](https://arxiv.org/html/2406.03679v1#A4.SS3). It uses the smallest visible actionable bbox that contains the ground-truth coordinates, and it is not compared directly with the paper's numbers because of differences in target annotation and equivalence.

## Evaluation conditions

- Before evaluation, the task list, seed, method of selecting 20 episodes, and generation settings were fixed. Prompts and the sample were not adjusted after seeing test results.
- Maximum context 2048, output 48 tokens, top-k 1, temperature 0, seed 0, thinking/MTP off. If the format is invalid, one LLGuidance regex retry with the same instruction. The model is loaded once when the service starts and kept for the whole evaluation.
- The actual collection order was AndroidControl high → low → AndroidWorld. Each request creates a new conversation, and KV history is not reused. The model and compile caches are kept.
- The input is accessibility text. Saved PNGs are for verification and are not provided to the model. The limit of 128 nodes and the product label limit are kept.
- Only the clicks, vertical scrolls, and DONE/STOP of the current product policy are provided. Unsupported ground-truth actions such as launching an app, going back, entering text, and waiting were not excluded from the evaluation.
- AndroidWorld uses official task initialization, the step budget (10×complexity), a home start, and TaskEval. Success is not awarded from the model's DONE alone. If the loop is stopped by an error, that is not accepted as a completion declaration.
- AndroidControl uses every action of the first 20 test episodes in original shard order. High receives the full goal; low receives the current step instruction. The last 8 past ground-truth actions are teacher-forced history, and the current ground truth is not included in the inference request.
- This is not an evaluation of product PromptExecutionService, Bridge, cursor, or Pixel execution latency. It evaluates the model policy and the host evaluation loop.

## Observations

- [Re-evaluation that kept the same Gemma and 12 tasks and changed observation, actions, and the loop](androidworld-v2-results.md). The original baseline in this document is preserved.
- [Detailed diagnosis of the AndroidWorld 0/12: model, action coverage, screen/tree mismatch, and execution loop](androidworld-failure-diagnosis.md)
- The model was called on 84 of 89 AndroidWorld steps, and 31 steps were recovered by a format-constraint retry. Five empty-observation steps were stopped before generation. Click IDs matched the recorded bbox centers, but on the brightness 007 screen a case was confirmed where the bbox position differed from the actual menu position.
- The median step time for AndroidControl high-level instructions was 321.60 ms, and for low-level it was 306.48 ms. These are server request round trips with a resident model and compile/file caches, not Pixel latency.
- On the 79 steps whose action kind is natively supported, high-level was 31/79 and low-level was 46/79. Some open_app/back cases can become separate correct answers through click equivalence, so this is not interpreted as an absolute performance ceiling.
- High-level format retries: 0. Low-level: 2. One inference error at each level was also included in the denominator.
- The online evaluation recorded 5 steps with an empty accessibility observation and 2 tasks that declared DONE but missed the goal.
- The logs can distinguish a wrong app selection, repetition of the same target, and a wrong completion declaration. For example, in ContactsAddContact the model actually selected Gmail twice, then ended on the Gmail start screen because the tree was empty.

## AndroidWorld results by task

| Task | step/budget | Official goal score | Scored success | Last decision/state |
| --- | --- | --- | --- | --- |
| AudioRecorderRecordAudio | 2/12 | 0.0 | 0.0 | error |
| CameraTakePhoto | 5/10 | 0.0 | 0.0 | error |
| ClockStopWatchRunning | 10/10 | 0.0 | 0.0 | CLICK_ELEMENT |
| ClockTimerEntry | 10/10 | 0.0 | 0.0 | SCROLL_DOWN |
| ContactsAddContact | 3/12 | 0.0 | 0.0 | error |
| MarkorCreateNote | 3/16 | 0.0 | 0.0 | error |
| MarkorDeleteNote | 3/10 | 0.0 | 0.0 | error |
| OpenAppTaskEval | 7/10 | 0.0 | 0.0 | DONE |
| SystemBluetoothTurnOff | 8/10 | 0.0 | 0.0 | DONE |
| SystemBrightnessMax | 10/10 | 0.0 | 0.0 | CLICK_ELEMENT |
| SystemWifiTurnOn | 10/10 | 0.0 | 0.0 | CLICK_ELEMENT |
| TurnOffWifiAndTurnOnBluetooth | 18/20 | 0.0 | 0.0 | STOP |

## Records and reruns

- [Full results JSON](../../artifacts/gemma-baseline-20261130/results.json) · [Fixed evaluation settings](../../artifacts/gemma-baseline-20261130/evaluation-config.json)
- [AndroidWorld original run](../../artifacts/gemma-baseline-20261130/androidworld-run.log) · [Tasks/seed/goals](../../artifacts/gemma-baseline-20261130/androidworld/selection.json)
- [AndroidControl summary](../../artifacts/gemma-baseline-20261130/androidcontrol/summary.json) · [Fixed episode IDs](../../artifacts/gemma-baseline-20261130/androidcontrol/selection.json)
- Each `androidworld/<task>/<step>.json` and `androidcontrol/steps/<high|low>/<episode>/<step>.json` stores the observation, the actual system/user prompts, raw output, the validated decision, and retry, timing, and GPU information. The PNG of the same name is the screen at that time.
- A missing regex provider and a lost snapshot found during the initial connection diagnosis were fixed. That attempt is marked invalid as `diagnostic-invalid-adapter-trial/INVALID-RUN.json` and excluded from the score. Prompts, tasks, and episodes were not changed.
- Online collection saved all 12 official judgments and the completed summary, but the external execution wrapper's exit code was 143. The cause of that exit was not established. Full verification of the saved material and the command that reuses completed results exited 0, and no cases were missing. The distinction is recorded in `execution-status.json`.
- Twenty-four app snapshots were preserved on the host as tar/checksums and restored through the official path when the AVD starts. The post-reboot restore check passed. Extra initialization warnings for SMS/VLC remain in the environment log and were not used by these 12 tasks.
- [GPU limits](gpu-policy.md) · [Environment setup](gui-benchmarks.md) · [Document index](../README.md)

```bash
# Terminal 1: inference server that exposes only GPU 7 (skip if it is already resident)
python3 scripts/start-gemma-benchmark.py --gpu 7
# Terminal 2: the same settings reuse completed cases; a changed experiment uses a new output directory
python3 scripts/gui-benchmarks.py start
python3 scripts/gui-benchmarks.py exec -- python benchmarks/run_gemma_benchmarks.py --output artifacts/gemma-baseline-20261130
python3 scripts/report-gemma-benchmarks.py
```

[AndroidControl action-equivalence source](https://arxiv.org/html/2406.03679v1#A4.SS3) · [LiteRT Linux GPU path](https://developers.google.com/edge/litert/next/gpu)
