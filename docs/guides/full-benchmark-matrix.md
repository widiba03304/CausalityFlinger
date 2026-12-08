# Full AndroidWorld / AndroidControl model and quantization comparison

> This document is a record of an earlier in-house protocol run. That run was preserved and stopped at the user's request, and the current evaluation proceeds under the [public reference protocol](reference-benchmark-protocol.md).

The current condition is **screenshot + accessibility tree**. The [progress report](../../artifacts/vision-matrix-v2-20261203/report.md) refreshes every 30 seconds. Scores before the full evaluation finishes are intermediate results. [Settings, model files, and SHA256](../../config/gui-benchmark-matrix.json) · [Run records](../../artifacts/vision-matrix-v2-20261203/)

## Evaluation scope

| Item | Scope |
| --- | --- |
| AndroidWorld | All 116 templates in the official registry, 1 instance each, suite seed 30 |
| AndroidWorld workload | 10 conditions × 116 = 1,160 online episodes |
| AndroidControl | All 1,543 official test episodes, all 20 original shards |
| Instruction level | Both high-level and low-level, 8,444 steps each |
| AndroidControl workload | 16,888 steps per condition, 168,880 predictions in total |
| Limits | No arbitrary sampling of tasks, episodes, or steps. World's official complexity-based action budget is kept |

"All of World" does not mean every possible random-parameter combination. Each of the 116 templates is run once. Control train/validation is not included in the test score. [Official AndroidWorld](https://github.com/google-research/android_world) · [Official AndroidControl](https://github.com/google-research/google-research/tree/master/android_control)

## Models and GPUs

| Model | Quantization | Image processing and execution |
| --- | --- | --- |
| Qwen3.5 0.8B | Q4_K_M / Q6_K / Q8_0 | llama.cpp CUDA, physical GPU 6 |
| Qwen3.5 2B | Q4_K_M / Q6_K / Q8_0 | The same CUDA path |
| Qwen3.5 4B | Q4_K_M / Q6_K / Q8_0 | The same CUDA path |
| Gemma 4 E2B IT | Keep the existing public LiteRT mixed-quantization file | LiteRT-LM language and vision GPU, container dedicated to physical GPU 7 |

There are 10 conditions in total. **Only 8B total parameters or fewer are allowed.** Gemma E2B is 5.1B overall, and Qwen3.5 9B is excluded. Qwen verifies the public Qwen3.5 Unsloth GGUF conversion files and the per-size FP16 multimodal projector at a pinned revision and SHA256. The three quantization conditions of the same size use the same FP16 projector. Q4_K_M/Q6_K are mixed-precision formats. Gemma and Qwen also differ in engine, so the difference is not interpreted as the effect of quantization alone.

On the CUDA run, physical GPU 6 is runtime ordinal 0. Vulkan cannot restrict the GPU by environment variables alone, so the Docker device list exposes only physical GPU 7. Each condition's run metadata records the actual GPU, UUID, remapping, and command. Physical GPUs 0–5 are not used.

## Real screenshot input

World uses the PNG saved at the current step, and Control uses the original screenshot of that step. Both model families receive **real PNG bytes** that have gone through the same transform, plus accessibility elements, state, coordinates, and the 8 most recent actions.

- RGB PNG, aspect ratio preserved, long side at most 1,280 pixels. Small images are not upscaled.
- Coordinate actions are **original screen pixel coordinates**, not coordinates of the resized image. Original and delivered image sizes are stated in the prompt.
- Qwen: PNG data URI of an OpenAI-compatible `image_url` → per-size projector. Image tokens 256–1,024.
- Gemma: LiteRT `Content.ImageBytes` + `Content.Text`, GPU vision encoder.
- Every response records the image count, original and delivered image sizes, and SHA256. Missing, corrupt, or observation-size-mismatched images are rejected. There is no silent fallback to text only.
- Control ground truth is separated from the inference input. This is a teacher-forced next-action evaluation that provides previous ground-truth actions, and it is distinguished from online episode success rate.

In a synthetic check that changes only a four-color image, both Gemma and Qwen3.5 0.8B Q4 matched red/blue/green/yellow, and an input that resized a 1080×2400 screen to 576×1280 also passed. This is a check of real image delivery and recognition, not a benchmark score. In a separate synthetic check that selects the position of a red circle, both models got 0 of the first 2 items correct. Image-input connection is distinguished from GUI position-inference performance. This position check is not used to exclude a weak model from the evaluation set. Each condition preserves its own verification result.

## Actions, completion, and scoring

The model's `status: complete` **ends immediately at that step**. There is no separate LLM completion check, second positive confirmation, or confirmation WAIT. `extra_completion_model_calls=0` is recorded. A new observation before the action and the target check are kept.

World aggregates agent success with the official `task.is_successful(env)` and the official termination-declaration condition. An `infeasible` declaration itself does not mean success. click, long_press, double_tap, input_text, scroll/swipe, back/home, enter, open_app, wait, answer, and status are supported. The execution tool confirms change after the observation and revalidates the input target.

Generation settings are context 8,192 tokens, maximum output 256 tokens, temperature 0, top-k 1, top-p 1, seed 0, thinking off, and a JSON schema constraint. Accessibility text is reduced to a 3,500-token budget by the tokenizer, and the number of omitted elements is recorded. Every condition uses the same action contract.

Control records exact action/arguments and the D.3-inspired bbox and Back/app-launch equivalence scores separately. Because the original has no target-element bbox ID, this is an **in-house scorer** that finds the smallest actionable bbox, and it is not claimed to be identical to the paper or an official external scorer. Unsupported actions and invalid output are included in the full denominator. [The paper's matching definition](https://arxiv.org/html/2406.03679v1#A4.SS3)

## Protocol distinction when reporting in a paper

Compared with the official code and the original paper on 2026-12-03, **evaluating the full data is different from reproducing the original paper's standard evaluation protocol as-is.**

AndroidWorld uses the official 116 tasks, the official episode runner, and the official `is_successful` evaluator at the pinned commit `55ddaf5edc6f6c25673aed343907d5b9dca66f84`. `oracle if episode.done else 0` is also the same rule as that commit's official `suite_utils._run_task`. Suite seed 30, one instance per task, and that version's complexity-based step budget must be stated. The agent, observation synchronization, pre-input validation, checkpoints, and parallel aggregation are in-house implementations, so this is not called a reproduction of the official M3A or the model's standalone official performance. When comparing with existing papers, version, task instances, action budget, and input information must be aligned. The official runner treats execution/evaluation exceptions as NaN, whereas the current aggregation keeps the full denominator of 116 and the error count, so if an evaluator error occurs the difference in exception handling must be reported separately. Evaluator errors in the Q4/Q6 runs completed so far are 0.

[Official agent-extension guide](https://github.com/google-research/android_world#creating-your-own-agent) · [Official success judgment at the pinned commit](https://github.com/google-research/android_world/blob/55ddaf5edc6f6c25673aed343907d5b9dca66f84/android_world/suite_utils.py)

AndroidControl is **an in-house offline next-action evaluation performed on the official raw test split**. It is not a score that implements the protocol of the original paper's C.2/D.1/D.3 identically.

| Item | Original paper's handling | Current run |
| --- | --- | --- |
| Input actions | Prior clicks and `input_text` are merged into a type action that includes the target, and low-level instructions are also merged | Original click and input steps are each kept. The agent's input contract includes optional index/clear_text/Enter |
| Termination evaluation | A successful/infeasible termination step is added on the episode's last screen | Only raw actions are evaluated, and a termination ground-truth step is not added |
| Step filter | click/long_press and similar steps with no target UI element are excluded, and empty LL instructions are excluded | All 8,444 original steps are included on both HL and LL. 16 LL steps with an empty instruction are also included |
| Action matching | The paper's target bbox and explicit equivalent-action criteria | An in-house matcher that estimates the smallest actionable bbox among accessibility elements |
| Denominator and comparison unit | Per-level HL/LL steps after preprocessing, and the test sub-split specified by the paper | The same 8,444 steps of the full raw test. Sub-split auxiliary statistics are separate |

Therefore scores such as the current Control 9.90% and 45.71% must not be compared with the original paper's tables as directly equivalent metrics. A same-protocol comparison requires a consistency check of preprocessing, the action contract, the inference target, and scoring, and rescoring existing predictions alone may not resolve it. Existing results are preserved as in-house protocol results. The history of using some past test data for development checks must also be disclosed in the methods.

[Original paper C.2 actions, D.1 preprocessing, and D.3 matching](https://arxiv.org/html/2406.03679v1#A3.SS2) · [Official raw data and action description](https://github.com/google-research/google-research/tree/master/android_control)

## Execution, resume, and reproduction

```bash
bash scripts/build-benchmark-cuda.sh
python3 scripts/prepare-benchmark-models.py
python3 scripts/gui-benchmarks.py exec -- python benchmarks/prepare_full_benchmarks.py
python3 scripts/run-full-matrix.py
python3 scripts/report-full-matrix.py --watch
```

The model is loaded once when the service starts and kept. The two inference paths, CUDA 6 and LiteRT 7, run in parallel, and AVDs run in 4 independent containers. Three are assigned to the CUDA path and one to the LiteRT path, and each model's 116 tasks are divided dynamically by a per-task lock. Offline Control overlaps the online evaluation. Wall time therefore includes waiting and load, and is not interpreted as an independent inference-latency comparison.

Before execution, the code, settings, and data manifest are pinned, and whether they changed between conditions is checked. A copy of the executed sources is also preserved in `provenance/`. A condition starts only when a verified download receipt for the model and projector exists. Resume continues from the interruption point using saved steps, images, responses, input calls, and the checkpoint, and a completed failure is not redrawn until it succeeds.

At startup, an environment error in which the AVD's Wi-Fi was on but not connected, so the accessibility gRPC path was absent, was recovered. World attempts that never reached a model action are preserved as originals under `infrastructure-interruptions/` and excluded from the score. Control predictions are kept and resumed. [Cause, recovery, and exclusion paths](../../artifacts/vision-matrix-20261203/avd-network-recovery.json)

## Record of the switch to parallel execution

At the user's request, existing results of `vision-matrix-v2-20261203` were kept and only the execution schedule was changed. At the switch, SHA256 of 14 completed World results and 5,920 Control predictions was recorded in the [preservation manifest](../../artifacts/vision-matrix-v2-20261203/parallel-migration/preserved-results.json). Completed failures are not retried. Images and responses of a task that was in progress at interruption are preserved under `interrupted-attempts/`, and only that task is restarted from official initialization.

[Instance configuration](../../config/androidworld-parallel.json) separates AVD userdata, the ADB server, emulator gRPC, and temporary directories. Even if each container uses 5554/8554, the network namespaces differ, so they do not collide. The emulator is not exposed to NVIDIA devices and uses KVM and CPU software rendering. Inference continues to use only physical GPUs 6 and 7.

Only one worker runs each task, and the 116 completed `result.json` files are summed under a single aggregation lock. The model, prompt, screen transform, actions, official oracle, pinned task parameters, and NativeActor are kept. This is recorded in the [sameness check](../../artifacts/vision-matrix-v2-20261203/parallel-migration/unchanged-policy.json). Sequential-run sources, settings, and the progress report are preserved in copies under `parallel-migration/sequential-provenance/` and the same directory. After the switch, sources are pinned as separate provenance. Wall time before and after the schedule change is not used as an independent inference-speed comparison.

## Landscape-screen data fix

The first screenshot run stopped at AndroidControl 18574/008. The original metadata was 1080×2400, while the actual PNG and accessibility elements were 2400×1080. PNG headers of all 8,444 steps were inspected, and only this 1 case mismatched. The decoder was changed to use the PNG's actual size as the coordinate system, and that observation and modal state are reconstructed from the forest in the original TFRecord. Images, elements, and ground truth are not changed. A rotated image is not forcibly stretched to portrait.

[The interrupted run and its cause](../../artifacts/vision-matrix-20261203/report.md) are preserved, and v2 does not reuse predictions after the fix. A manifest that passed a full image-size check before start is required. `failed` is an error of the runner program, and `interrupted` means the run was stopped together because of another error. Both are separate from whether the task's answer was correct.

## Relation to previous results

The [text-only v2 run](../../artifacts/full-matrix-v2-20261202/), which did not deliver images to the model, was stopped at the user's request, and the original results and the settings of that time were preserved. Predictions are not reused in the new run. Only the verified cache of the 116 World parameters and the full Control data and screenshots is reused. That path must not be deleted.

The new run changed more than the added images: Qwen3 → Qwen3.5, context 4,096 → 8,192, and others. The difference from the previous run cannot be claimed as a pure screenshot effect. The history of using 12 past World tasks and 20 Control test episodes for implementation checks is also disclosed. The generator-parameter restoration error of the initial v1 is in the [exclusion record](../../artifacts/full-matrix-20261202/INVALID-RUN.json), and the v2 cache that is reused passed parameter, goal, and image restoration checks for all 116.

[Benchmark setup](gui-benchmarks.md) · [Previous partial evaluation](androidworld-v3-results.md) · [Document index](../README.md)
