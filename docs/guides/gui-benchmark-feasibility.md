# AndroidWorld and AndroidControl applicability · 2026-11-30

This document is a pre-installation investigation record. Subsequent real environment setup and execution and verification status
are managed in the [benchmark setup guide](gui-benchmarks.md).

**Both are applicable.** AndroidControl is used for offline evaluation that scores the next action from a recorded state, and
AndroidWorld is used for online evaluation that performs real app interaction and result verification.
In the current environment, **an AndroidControl adapter plus a separate AndroidWorld reference AVD on the server** is the practical path.
The Pixel 8 Pro keeps its current OS and model, and initially it can be reused as the Gemma GPU inference device.

This document is based on official material, the current code, and a read-only check of the server and device.
Benchmark execution, app/data reset, a full data download, and benchmark score production have not been done yet.

## Role of the two evaluations

| Item | AndroidWorld | AndroidControl |
| --- | --- | --- |
| What is provided | A real Android environment, task generation, initialization, and evaluation logic, and example agents | Goals, step instructions, screenshots, accessibility trees, and ground-truth actions from human-operation demonstrations |
| Evaluation | After the agent actually acts, judge whether the goal was achieved | Predict the next action from a recorded state and compare it with the ground-truth action |
| Question that is valid for this project now | Does it recover from a wrong path, escape repeated scrolling, and finish the task | Does it pick the current item accurately, how does history affect the judgment, and does it match the command and target |
| Current difficulty of adoption | Medium. A separate AVD, an agent/model connection adapter, and expanded action coverage are required | Low to medium. TFRecord/proto input, target, and score conversion are required |
| Reflash of a physical device | Not required if the reference AVD is used | Not required |

The official AndroidWorld README introduces 116 tasks and 20 apps.
The launcher in the current main source states that it was developed and verified on Pixel 6/API 33 and that other configurations are unverified.
That means a reference emulator profile, not that a physical Pixel 6 is required.
Among the official agents, T3A is text-only, so the current accessibility-text model can also be connected as an evaluation target.

The official AndroidControl README explains that it provides more than 15,000 demonstrations, 833 apps, and high-level goals and low-level step instructions.
This data alone does not provide an environment that reruns those 833 apps in their original state.
The original paper also states the limit that offline evaluation cannot adequately evaluate another correct path or the ability to recover after failure.

Sources: [AndroidWorld README](https://github.com/google-research/android_world),
[reference OS statement](https://github.com/google-research/android_world/blob/main/android_world/env/env_launcher.py),
[T3A](https://github.com/google-research/android_world/blob/main/android_world/agents/t3a.py),
[AndroidControl README](https://github.com/google-research/google-research/blob/master/android_control/README.md),
[AndroidControl paper and evaluation limits](https://arxiv.org/html/2406.03679v1#S6).

## Current server and phone check

| Item | Confirmed result | Meaning |
| --- | --- | --- |
| Server CPU / RAM | x86_64 Xeon, 64 logical CPUs / 251GiB; about 212GiB of RAM available at the time of the check | Resources exist for a single reference AVD and the evaluation process |
| Virtualization | /dev/kvm exists. Direct access by a normal user is not possible; an existing Docker image with --user 0:0 + --device confirmed KVM API response 12 | The existing container execution method can be used. Boot of an AVD was not verified |
| SDK / images | The container has the emulator and an API 35 image. There is no API 33 image | An API 33 image and AVD for AndroidWorld must be prepared separately |
| Current AVD | Preserved AOSP Android 15/API 35, x86_64 | The current image cannot be treated as the official reference environment |
| Python | Host 3.10.16. The AndroidWorld pyproject that was checked requires >=3.11 | A separate Python environment or a dedicated container is required |
| Project disk | About 80.8GiB free at the time of the check | Not a level that blocks introducing the reference environment itself, but unlimited retention of the full data and videos should be avoided |
| Pixel | husky / Android 16 / API 36 / arm64-v8a / debuggable=1 | Can be kept as the model device. It differs from the AndroidWorld reference environment |
| Device apps | com.android.deskclock, com.android.documentsui, com.android.contacts | Differs from some Google app packages the official code uses |

The [environment record](../../artifacts/benchmark-feasibility/current-environment.json),
the [container KVM check](../../artifacts/benchmark-feasibility/docker-kvm-root-check.txt),
and the [device app packages](../../artifacts/benchmark-feasibility/device-app-packages.json) were preserved.
Insufficient default KVM permission on the host was confirmed to be solvable through the container path, and it is not used as a basis for calling the benchmark impossible.

## Why AndroidWorld is hard to connect directly to the current physical device

### The official controller creates an emulator connection

The `get_controller()` that was checked builds console_port/adb_port/grpc_port and `EmulatorLauncherConfig` and `EmulatorConfig`.
Accessibility collection also connects to `A11yGrpcWrapper`. The official README instructs starting the emulator with `-grpc 8554`.
A phone being connected to ADB through SSH does not by itself create this emulator API.
To use a physical device as the environment itself, the controller and accessibility transport must be adapted to the physical device.

[Official controller](https://github.com/google-research/android_world/blob/main/android_world/env/android_world_controller.py).

### OS and app versions and the evaluation-target path differ

The official adb mapping specifies the clock as `com.google.android.deskclock`, contacts as `com.google.android.contacts`,
and the files app as `com.google.android.documentsui`. The current device uses the corresponding AOSP packages.
Even if only the package names are changed, compatibility of app screens, resources, database structure, and initialization/evaluation logic must be rechecked.
Porting it to run on Android 16 is possible, but that is different from running it with the default configuration unchanged.
That score must be distinguished from a score on the reference AndroidWorld environment.

[Official app mapping](https://github.com/google-research/android_world/blob/main/android_world/env/adb_utils.py),
[per-task verification example](https://github.com/google-research/android_world/blob/main/android_world/task_evals/single/clock.py).

### Initialization actively changes the development device's state

Tasks fix the date and time and prepare or reset app data. The app snapshot implementation copies and restores the app data directory, and
some evaluators read the DB as root. The current device is debuggable, so the permission is possible, but
the operating mode differs from a test that keeps the current app data and clock of an everyday development device.
Because of this, a layout that keeps the data state of a separate AVD reproducible is appropriate.
This check did not run such a setup on the physical device.

[Task lifetime](https://github.com/google-research/android_world/blob/main/android_world/task_evals/task_eval.py),
[app-state restore](https://github.com/google-research/android_world/blob/main/android_world/utils/app_snapshot.py).

## Adapters and extensions needed on the current agent side

| Connection point | Current state | Work required |
| --- | --- | --- |
| Input | Project UiObservation and temporary element/scroll aliases | Convert AndroidWorld State.forest or the AndroidControl proto into the same observation DTO. Preserve role, hierarchy, coordinates, and omissions |
| Inference call | signature Binder/FD call of the Agent UID. There is no API an external Python process can call directly | Read observation JSON at a signed test entry point, call the current LocalDecisionBackend, and return the decision |
| Action output | CLICK, vertical SCROLL, DONE/STOP | Convert to benchmark JSONAction. Handle missing actions such as text/open_app/back/home/wait/long_press explicitly |
| Operating range | One current foreground app, 8 times / 240 seconds | An evaluation mode that accepts the benchmark's home start, app transitions, and per-task budget. Left at the current limits, many tasks will fail because of the support range |
| Independent scoring | The product's general GoalVerifier is unimplemented | Online evaluation uses the official TaskEval.is_successful(). Do not score from the model's DONE or its own success claim |
| Product controller | The model call, observation, and input loop are coupled inside PromptExecutionService | For a full agent evaluation, separate and reuse the state/decision core. Do not create a new evaluation Python loop and then claim the product runner was also evaluated |

Bridge itself has BACK/KEY/LONG_PRESS/SWIPE, but most of them are not exposed in the current LLM's compact actions.
TYPE_TEXT is also unimplemented in Bridge. Missing features are not solved on the benchmark's behalf.
The official AndroidWorld action space is in [JSONAction](https://github.com/google-research/android_world/blob/main/android_world/env/json_action.py).

The path that puts the production Bridge APK on the reference AVD also needs a separate compatibility check.
Bridge uses platform permissions such as INJECT_EVENTS/INTERNAL_SYSTEM_WINDOW and hidden framework APIs, so
being installed on a default SDK image with a different signature and a different OS does not by itself guarantee the permissions and features.
Initially, using the official environment's observation and input executor can avoid this porting problem, but in that case it is not an evaluation of the full Bridge/visualization stack.

## A layout that keeps the model on the Pixel

```text
AndroidWorld runner on the server + reference Android 13 AVD
    ├─ Official initialization, observation, input, and evaluation
    └─ Deliver the observation/goal through a development test channel over SSH and ADB
           → Agent adapter on the Pixel → current LocalDecisionBackend
           → Gemma 4 / LiteRT-LM / Mali GPU in a separate UID
           ← next action
```

This is a connection design that can be implemented, and it is not a layout that has been implemented or run yet.
The current APK's native libraries also include x86_64, but the product GPU check depends on opening `/dev/mali0`, and
the service prepares the model on the GPU in advance. Copying the APK onto an x86 emulator does not by itself make the current GPU path work.
Keeping the Pixel as the model device reuses the current Mali inference while operating the reference AVD.
The stage that evaluates only the model and prompt and the stage that reuses the full state controller must be reported separately.

Latency of this layout adds host-device transfer. Measure inference time, transfer time, GUI execution time, and total task time separately.
Do not substitute this emulator result for full UI performance of the physical Pixel or for real Bridge latency.
The inference app does not need an internet permission added, and the existing signature boundary can be kept.

## Adoption and limits of AndroidControl

A look at the public repository metadata shows 20 data shards, and the compressed total is **49,930,232,975 bytes = about 46.50GiB**.
One shard is about 2.18–2.49GiB. Split files are also public. The train/validation/test files and the IDD/category_unseen/app_unseen/task_unseen distinction files were actually read, and the first shard's HTTP HEAD response 200 was confirmed. The shard body was not downloaded.
It is possible not to extract every PNG after downloading the whole set, and instead to process shards/episodes sequentially or use a fixed initial sample.
Space to keep the full download, the decompressed copy, intermediate conversions, and videos at the same time must be planned separately.

[Object metadata that was queried](../../artifacts/benchmark-feasibility/androidcontrol-object-metadata.json),
[size calculation](../../artifacts/benchmark-feasibility/androidcontrol-storage-summary.json),
[official storage location](https://console.cloud.google.com/storage/browser/gresearch/android_control).

The required processing is reading TFRecord (GZIP), interpreting the AndroidAccessibilityForest proto,
converting screen size and click coordinates, and mapping our element aliases back to the original bounding boxes.
The original paper compares action kind and arguments, and for element actions applies equivalence rules such as coordinates inside the ground-truth target bounding box.
Using only simple string equality as the score can mis-score a different alias or an equivalent Back action.

A high-level goal evaluation is not given the ground-truth `step_instructions`.
Low-level instruction evaluation and high-level goal evaluation are recorded separately, and it is stated whether the evaluation is teacher-forced with past ground-truth actions.
The state after actually performing an action the model chose wrongly is not in the data, so this cannot be treated as an online recovery test.

Current text-only input, unsupported actions, and ground-truth targets that are not represented in the tree are each recorded as coverage/failure.
A scene set that keeps only supported click scenes is not called the full benchmark score.
Keep the prescribed split, and also avoid the leak of continually fitting a prompt tuned on train/dev to the same test sample.

[Official data format](https://github.com/google-research/google-research/blob/master/android_control/README.md),
[action equivalence and limits of offline evaluation](https://arxiv.org/html/2406.03679v1#A4.SS3).

## Adoption order

1. **AndroidControl offline baseline:** Connect input conversion and a real Pixel model call, and on a fixed test sample measure action-kind, target, and scroll-direction accuracy and the support range of the current policy.
2. **AndroidWorld reference AVD:** Configure an API 33 image and a Python 3.11+ environment separately, and confirm that official task initialization and evaluation work.
3. **Agent connection and action-coverage expansion:** Connect the official step(goal) entry and our policy/control core. Keep the original home start and step budget, and state unsupported actions.
4. **Official online goal-achievement rate:** Compare before and after a change on the same tasks and seed. Distinguish misjudgment, repetition, and environment failure, and do not put the official evaluator's DB or ground-truth state into the agent input.
5. **Physical-device verification:** Verify the policy improved in the reference environment on the current Pixel/Bridge. A score from porting AndroidWorld to the physical device is managed separately from the reference-environment score.

This path does not require a full AOSP rebuild or downgrading the phone to Android 13.
The AndroidWorld main commit at the time of this investigation is `55ddaf5edc6f6c25673aed343907d5b9dca66f84`.
When actually building, Python dependencies, APK versions, the data split, task seed, input modality, supported actions, and budget must be pinned together.

- [Check summary JSON](../../artifacts/benchmark-feasibility/feasibility.json)
- [Immediately preceding error diagnosis](navigation-diagnosis.md) · [Current scroll support](scroll-search.md) · [Document index](../README.md)
