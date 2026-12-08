> Commands in this document are run from the repository root. This is an operations guide that carries over the existing environment and run records; it does not mean that a new service interface has been fully implemented.

The current build also includes the [OpenRouter settings system app](agent-settings.md).
After reflecting `system_app/` changes into AOSP, the existing output and cache are reused.

## AOSP source changes and build preparation

The source checkout is at `aosp/android-15.0.0_r1`, and
the official `android-15.0.0_r1` tag is used. This is source for an x86_64 emulator
on the same Android 15 / API 35 as the current AVD.
It does not mean the source matches a Google APIs image down to the build number.
The emulator product for this version is `sdk_phone64_x86_64`, and
it is used together with the Pixel 8 Pro hardware profile.

Source sync status is checked in `artifacts/aosp-sync-status.json`, and the log in
`artifacts/aosp-sync.log`. Only when `state: complete`
has the full source sync succeeded.

```bash
cat artifacts/aosp-sync-status.json
tail -f artifacts/aosp-sync.log
```

The sync script uses a shallow checkout and 8 concurrent jobs, and
stops the sync if free disk space is below 120GiB.
The updated devcontainer image adds the AOSP build packages.
An existing container must be recreated with **Dev Containers: Rebuild Container**.
A full emulator build is run by the incremental build procedure below.
Replacing the existing AVD's image and flashing a physical device are not run automatically.

The server check result was saved to `artifacts/aosp-server-check.json`.
CPU and RAM are sufficient, and securing additional free disk space before a full build is recommended.
The official baseline is at least 400GB and 64GB of RAM for source and build.
Source and build products are kept on the bind-mount path, and
they must not be created in the writable layer of the Docker store (`/data3/docker`), which has little free space.

References: [AOSP development environment requirements](https://source.android.com/docs/setup/start/requirements),
[Building the AOSP emulator](https://source.android.com/docs/setup/test/avd).


## Incremental builds and cache preservation

On the Docker host, start a full emulator build with the command below.
It runs in the background container `causality-aosp-builder`.

```bash
bash scripts/start-aosp-build.sh emulator
cat artifacts/aosp-build-status.json
tail -f artifacts/aosp-build-latest.log
docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' causality-aosp-builder
```

**Run the same command again** after code changes. The build script does not run `clean`, `clobber`,
delete the output folder, or resync the full source.
Soong/Ninja intermediate products, dependencies, and execution logs remain in `aosp-out/` and
rerun the work affected by the change. A separate ccache is not enabled.

The build-tool image ID is pinned in `aosp-cache/builder-image.txt`, and
the in-container path (`/workspaces/CausalityFlinger`), user UID,
host name, build user name, and product/variant are also kept.
`aosp-cache/home` retains the build user's home and tool caches.
If the build settings differ from the existing output, the script stops without deleting files.
When a branch or tools are changed on purpose, a separate output path should be considered.

Even if the container is deleted, source, output, and the home cache remain on the host bind mounts.
Do not clean these directories or prune the pinned Docker image.
On each restart, only the container is created anew and the existing output directory is used as-is.
Build products are not placed in the Docker writable layer.

Build concurrency defaults to 16 jobs, and the container limit is 24 CPUs / 160GiB of RAM.
The first full build checks for at least 180GiB free, and a rebuild of a successful output checks for at least 50GiB free.
If free disk space falls below 50GiB during a run, the build stops and intermediate products are preserved.
Status JSON and per-run logs are stored in `artifacts/`.
After the first build succeeds, an incremental build can be confirmed again with the same command.

### Build results confirmed on this server

Both a full build and an unchanged incremental build succeeded for Android 15 `android-15.0.0_r1`, `sdk_phone64_x86_64-trunk_staging-userdebug`.

| Check | Result |
| --- | --- |
| First-run total elapsed time (including environment setup) | 8,194 seconds, about 2 hours 17 minutes |
| Total elapsed time of an unchanged rebuild in a new container | 241 seconds, about 4 minutes |
| Ninja result of the rebuild | `ninja: no work to do.` |
| Clang/Javac work in the rebuild | 0 |
| Native object sample | 500/500 kept size, mtime, and inode |
| Java compile JAR sample | 100/100 kept size, mtime, and inode |

The times above are records of verification runs with no code changes. After a real code change,
only the changed modules and their dependents are rebuilt, so the elapsed time differs.
The verification report was saved to `artifacts/aosp-cache-verification.json`, and the first-build status to
`artifacts/aosp-first-build-status.json`.

The generated kernel, system, vendor, and ramdisk images are in
`aosp-out/sdk_phone64_x86_64/target/product/emu64x/`.
The images were not swapped into the Google APIs AVD that was already running.


### 2026-11-26 switch to a physical-device build

**An additional compatibility check confirmed a firmware-requirement mismatch in the r34 drivers, and preparation of that source was stopped.**
The disk layout below was prepared; it is not a state in which a physical-device build and flash succeeded.
See the [OS compatibility check](pixel-device.md).

At the user's explicit request, the `aosp-out/sdk_phone64_x86_64` output was deleted.
According to the [deletion record](../../artifacts/pixel-device/x86-build-removal.json), about 89.16GiB was freed, and
free space on the project disk immediately after deletion was about 134.41GiB. The emulator incremental-build record above is verification from before the deletion.
The AOSP source, the shared tool cache, and the separately copied emulator runtime image were kept.
The 16MB of shared framework headers needed for app SDK builds were preserved in `aosp-cache/platform-headers/`, and
the Agent/Bridge SDK build tools use these files when the previous output is absent.

Physical-device source is prepared separately in `aosp/android-15.0.0_r34`.
Output uses a separate disk at `/home/minjaekim/CausalityFlinger-aosp-out`, and
`aosp-out/aosp_husky` is linked to that product output.
Using `AOSP_OUTPUT_HOST_DIR` of `start-aosp-build.sh` keeps the in-container output path while
selecting the host output disk. The build watcher checks both the source disk and the output disk.

```bash
AOSP_OUTPUT_HOST_DIR=/home/minjaekim/CausalityFlinger-aosp-out \
  bash scripts/start-aosp-build.sh husky aosp/android-15.0.0_r34
```

Use this command after full source sync, instrumentation porting, and installation of matching drivers are finished.
See the [physical-device check and transfer path](pixel-device.md) and the [source preparation status](../../artifacts/pixel-device/husky-source-sync-status.json).
