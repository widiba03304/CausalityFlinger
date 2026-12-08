# GUI benchmark execution environment

AndroidWorld and AndroidControl are prepared as a data and emulator environment separated from the current project.
The physical Pixel/AOSP image and the existing build cache are not reinstalled.

In the later [Gemma real benchmark results](gemma-benchmark-results.md), the model was connected on server GPU 7 and a fixed subset was evaluated.
The setup-verification results below in this document are the environment-check record from before the model was connected.

## Layout

| Component | Location and settings |
| --- | --- |
| AndroidWorld upstream | `benchmarks/vendor/android_world`, commit `55ddaf5edc6f6c25673aed343907d5b9dca66f84` |
| Python | `benchmarks/.venv`, CPython 3.11.14 |
| Pinned dependencies | `benchmarks/requirements.lock` |
| Pinned official data objects | `config/androidcontrol-objects.json` — GCS generation, size, MD5, and CRC32C |
| Execution container | `causality-androidworld`, KVM device, 8 CPUs, 12GiB memory, no host ports published |
| Reference AVD | `AndroidWorldAvd`, Pixel 6 / Android 13 API 33 / Google APIs x86_64 / image revision 17 |
| AVD, SDK image, and app cache | `benchmarks/runtime/` |
| AndroidControl | `benchmarks/data/androidcontrol` → dataset_cache in `config/gui-benchmarks.json` |
| Current data cache | `/var/tmp/causalityflinger-benchmarks-1024/androidcontrol` |
| Results | `artifacts/gui-benchmarks/` |

The setup tool assumes Docker, KVM, and the local SDK builder image of the current server specified in `config/gui-benchmarks.json`.
On a new server, this image and `/dev/kvm` must be prepared first.
Python is project-specific and does not replace the host's default Python.
Besides the top-level dependency list, Pillow and Matplotlib that are needed, and the container's OpenCV and media libraries, are included in setup.
AndroidControl's large files are stored in a cache on a separate filesystem that has room.
This location is a re-downloadable cache, so it can be changed in config to match the retention policy.
Code and reproduction settings are distinguished from the cache, virtual environment, and external vendor by `benchmarks/.gitignore`.

## Setup and reproduction

```bash
# From the project root: container, dependencies, SDK, AVD, official app initialization, and a behavior check
python3 scripts/setup-gui-benchmarks.py

# All 20 official data shards. If interrupted, resume with the same command.
python3 scripts/gui-benchmarks.py exec -- python scripts/download-androidcontrol.py --workers 8 --engine aria2

# Or receive the data while configuring a new environment
python3 scripts/setup-gui-benchmarks.py --download-shards 20
```

If an existing healthy setup result is present, app initialization is not repeated.
Use `--reset-apps` only when the benchmark apps must be initialized again.
This applies to app data of the dedicated emulator and does not target the physical phone.
The container name is used after confirming the project label, and other containers are not replaced.

A later evaluation confirmed that the official app snapshot path `/data/data/android_world/snapshots` disappears after a reboot.
Setup now keeps snapshots of 24 apps on the host as `benchmarks/runtime/app-snapshots.tar` and a SHA-256 manifest.
`gui-benchmarks.py start` confirms API 33 and then restores the required snapshots to the official path.
The real evaluator stops before scoring begins if a snapshot is missing.
If there is no existing cache and snapshots are missing, initialize once with `--reset-apps` to create the cache.

The downloader saves the official object generation, size, MD5, and split files, and checks the integrity of each completed file.
It requests the generation pinned in the settings, so a later object of the same name that changes is not automatically mixed with a different version.
It resumes `.part` files, and a cache lock prevents two downloads from writing the same file at the same time.
aria2 in the dedicated container keeps the received portion with at most 4 connections per file and receives the remaining ranges in parallel.
The `.part.aria2` control file of a split download must be preserved. The logical size of an incomplete file is not the progress.
It can also be run on the host with `python3 scripts/download-androidcontrol.py --workers 12`, but
an incomplete file started with aria2 must be resumed with the same aria2 method.
Besides the space required for the full cache, 10GiB of free space is checked. If only part is needed, it can be specified as `--shards 1`.
An unverified `.part` file is not used as evaluation input.

## Start, status, and stop

```bash
python3 scripts/gui-benchmarks.py start
python3 scripts/gui-benchmarks.py status
python3 scripts/gui-benchmarks.py stop
```

Every AndroidWorld command runs inside this container.
It uses `emulator-5554` and gRPC 8554 inside the container, so it is separated from the existing server ADB and the Pixel reached through SSH.
The initialization tool runs after confirming API 33. Host ports are not published, and a personal SSH key is not placed in the container.

```bash
python3 scripts/gui-benchmarks.py exec -- adb devices -l
python3 scripts/gui-benchmarks.py exec -- python -c \
  'from android_world import registry; print(len(registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)))'
```

## AndroidWorld behavior check

```bash
python3 scripts/gui-benchmarks.py exec -- python benchmarks/androidworld_smoke.py
```

This check is **environment verification that uses a fixed scenario**, and it is not an LLM/agent performance score.
It reads the official accessibility and screenshot path and initializes `ClockStopWatchRunning`.
It confirms that the official evaluator judges failure (0) before start, and success (1) after Stopwatch/Start is actually pressed.
After input, it rereads the same official evaluator for up to 12 seconds until the accessibility observation is reflected. It does not change the result with an extra click or modify the evaluator itself.
After the check it calls task teardown. No external paid model API is called.

On the first environment setup, `--setup-apps` installs and initializes the 24 apps that are official setup targets.
On the current image revision 17, Contacts' `Don’t allow` button uses a curved apostrophe, which differs from upstream's search for a straight apostrophe.
Without changing upstream source, `benchmarks/androidworld_app_checks.py` finishes this permission window with the official ADB tool and a synchronous UI dump.
It confirms the Contacts search/add screen, the OpenTracks recording screen, and location, Bluetooth, and notification permissions, and updates the official app snapshot.
During the initialization UI dump, the official accessibility forwarder app is stopped briefly, then re-enabled and reconnected, and agent I/O is checked.
This order avoids a crash in which upstream forwarder's polling thread exits with a null service context when UIAutomation temporarily unbinds the accessibility service.
Ordinary benchmark observation uses the official accessibility forwarder path.
This extra check can be run again with `--check-bootstrap` without reinstalling all apps.
App-data snapshots and the fixed date are behavior of the official code. This setup is not run on the current Pixel.
Whether apps are installed, and a smoke pass of a particular task, do not mean compatibility of every task or an agent success rate.

The agent provided by the existing `run.py` is an external-model example. An agent adapter that connects the current Pixel Gemma, and
expansion of the product action range such as text input and app launch, are separate work summarized in the [applicability document](gui-benchmark-feasibility.md).
The environment-verification result from before the model was connected is not reported as our Gemma's AndroidWorld score.

## AndroidControl reading and export

```bash
# Parse 5 official test-split episodes from a shard whose verification has finished
benchmarks/.venv/bin/python benchmarks/androidcontrol_tools.py inspect \
  --split test --episodes 5

# The same dedicated environment and cache can also be used from the container
python3 scripts/gui-benchmarks.py exec -- python benchmarks/androidcontrol_tools.py inspect \
  --split validation --episodes 5

# Export high-level instruction evaluation input
benchmarks/.venv/bin/python benchmarks/androidcontrol_tools.py export \
  --split test --episodes 5 --instruction-level high \
  --output artifacts/gui-benchmarks/androidcontrol/test-inputs.jsonl
```

`high` provides only the full goal as the current instruction, and `low` uses the official step instruction.
Low-level ground-truth instructions are not mixed into a high-level evaluation.
Past actions are the data's ground-truth history and are marked `ground_truth_teacher_forced`.
Screenshot, tree, action, and step-instruction counts and image sizes are verified.

The exported input JSONL does not include the current ground-truth action. Ground truth is stored in a separate `*.labels.jsonl`.
The current screenshot is stored in the adjacent `*.screenshots/<episode>/<step>.png`, and the input's `screenshot_path` is a path relative to the JSONL directory.
Evaluation code must be written so that it distinguishes past ground-truth actions from the current ground-truth label.
Coordinate and element equivalence rules must be connected separately, following the [original paper](https://arxiv.org/html/2406.03679v1#A4.SS3).
A pass of simple input parsing is not interpreted as the model's next-action accuracy or a real task success rate.
The official split is kept, and the leak of repeatedly adjusting the prompt after seeing the test sample is avoided.

## Setup verification results

Verification completed on 2026-11-30. A setup rerun that reuses the existing install, and a full restart of the dedicated container and AVD, were confirmed.

| Check | Result |
| --- | --- |
| AndroidWorld | 116 official tasks of the pinned upstream loaded; 24 setup-target apps confirmed installed |
| Real I/O | Accessibility elements and a 1080×2400 PNG observed; `ClockStopWatchRunning` official evaluator 0→1 passed |
| Initialization and restart | Contacts/OpenTracks initial screens, permissions, and snapshot confirmed; the same smoke passed after restart |
| AndroidControl full set | 20 official shards, 49,930,232,975 bytes (about 46.50GiB), MD5 verified at download |
| Official split | train 13,603 / validation 137 / test 1,543 episodes, with no overlap |
| Parsing sample | test 5 episodes/25 steps, validation 5/13, and train low-level 2/7 passed |
| Export | High-level test 25 steps and low-level train 7 steps; PNG linkage and separation of the current ground-truth file confirmed |
| Dependencies | Compatibility check of 121 Python packages passed; requirements lock preserved |

During installation, the Contacts button spelling and a UIAutomation/forwarder collision were found and the setup order was adjusted, and after the fix the setup rerun and the restart check passed.
The physical Pixel and the existing AOSP build cache were kept. No external model API was called.
**Gemma performance evaluation was not run at the time of this setup verification.** The later subset evaluation is in the [measured results](gemma-benchmark-results.md), and the full 116-task suite has not been run.

To reconfirm the final setup evidence, use the following command when setup, restart, and sample parsing/export results are present.

```bash
python3 scripts/validate-gui-benchmarks.py
```

This command checks the data's pinned version, size, and download MD5 receipt, split overlap, input/ground-truth separation, installed apps and the official smoke record,
the current API, task registry, and dependencies, and writes the full setup record. It does not rehash the 20 data files every time or compute a model score.

- [Full setup and verification record](../../artifacts/gui-benchmarks/validation.json)
- [AndroidWorld environment smoke](../../artifacts/gui-benchmarks/androidworld/validation.json)
- [AndroidControl parsing check](../../artifacts/gui-benchmarks/androidcontrol/test-validation.json)
- [Applicability and the remaining agent connection](gui-benchmark-feasibility.md)
- [Current agent failure diagnosis](navigation-diagnosis.md) · [Document index](../README.md)
