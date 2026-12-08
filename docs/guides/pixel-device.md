> Commands in this document are run from the repository root. This is an operations guide that carries over the existing environment and run records; it does not mean implementation of a new service interface is complete.

## Installing on a physical Pixel 8 Pro

The path currently in progress is [Android 16 ARM64 GSI](android16-gsi.md). The Android 15 procedure and compatibility check below are an earlier preparation record.

**Result of the currently connected device check (2026-11-26): the Android 15 r34 combination that was being prepared does not match the firmware requirements.**
The device is Android 16 / CP1A.260305.018, and its bootloader and baseband versions differ from those stated by the r34 drivers.
r34 source preparation was stopped, and compilation and flashing were not started. The procedure below does not mean a compatibility verdict is complete.
Check the [OS/firmware comparison report](../../artifacts/pixel-device/os-compatibility.json) first.

The emulator target is `sdk_phone64_x86_64` (x86_64), and the physical Pixel 8 Pro target is
`aosp_husky` (ARM64). An emulator image cannot be flashed onto the physical device.
The same source changes are built separately for the two targets. The two output trees are
separated as `aosp-out/sdk_phone64_x86_64` and `aosp-out/aosp_husky`.
Keeping the full build outputs of both targets requires additional space beyond the minimum
disk calculation from the server check. The default build parallelism is 16 and is adjusted with `AOSP_JOBS`.

### Choosing the source and Google binary versions

First check the physical device’s current model, build number, security update, and bootloader version.
Enable USB debugging in Developer options, connect the device to the server by USB directly, and
approve the debugging-authorization request on the phone screen.

```bash
adb devices -l
adb -s PHONE_SERIAL shell getprop ro.product.device
adb -s PHONE_SERIAL shell getprop ro.build.fingerprint
adb -s PHONE_SERIAL shell getprop ro.build.version.security_patch
adb -s PHONE_SERIAL shell getprop ro.bootloader
```

The device code of the Pixel 8 Pro is `husky`. The physical procedure in this document applies only to that model.
`config/husky-builds.json` registers the following combinations, whose official source tags match the Google binary URLs and SHA-256 values.
**Being on the list does not mean it can be installed on the current phone.** The rollback restriction of the current firmware must be reviewed first.

| AOSP tag | Build number |
| --- | --- |
| `android-15.0.0_r2` | `AP3A.241005.015` |
| `android-15.0.0_r3` | `AP3A.241005.015.A2` |
| `android-15.0.0_r34` | `BP1A.250505.005.B1` |

The `android-15.0.0_r1` currently checked out has no physical-device binary combination registered, so
a `husky` build is rejected. After the device version is confirmed, the full source of the selected tag must be synced.
Do not change the tag with `repo init` while a `repo sync` is running.
Existing changes must be preserved first.

According to Google’s guidance, the May 2025 update for the Pixel 8 family raises the bootloader anti-rollback
version, so after that update it is not possible to return to an older Android 15 build.
Do not arbitrarily install this document’s Android 15 build on a device running a newer OS either.
The source tag must match, and so must the bootloader and radio firmware installed on the device.
This project does not automatically run a firmware downgrade or a compatibility-check bypass.

### Installing binaries and building

`SOURCE_DIR` below is a source path whose **full sync for a tag compatible with the device has finished**.
The driver script selects the official binary by the source `BUILD_ID` and checks SHA-256.
The Google binary license must be read and accepted in the extractor itself; it is not accepted automatically.

```bash
python3 scripts/husky-drivers.py SOURCE_DIR --download-only
python3 scripts/husky-drivers.py SOURCE_DIR
bash scripts/start-aosp-build.sh husky aosp/SELECTED_SOURCE_DIRECTORY
# Emulator build of the same changes
bash scripts/start-aosp-build.sh emulator aosp/SELECTED_SOURCE_DIRECTORY
```

Binaries must be used on a personally owned device under that license and are not redistributed.
Modifying the kernel itself requires a separate Pixel kernel source and build procedure.
The current setup is a flow that uses AOSP platform changes and the supplied kernel and device binaries.

### USB and the bootloader

The devcontainer passes the Linux host’s `/dev/bus/usb` and the USB-device cgroup rules.
Even if the USB device number changes after a reboot into the bootloader, it can be discovered again.
On a remote server, the phone must be connected to **the server’s USB port**.
A phone connected only to a laptop is not visible from the server container.
When running directly on the host, Android platform-tools and appropriate USB permissions are required.

On a physical device, **OEM unlocking** in Developer options must be available.
The procedure cannot continue on a device or carrier model that does not support unlocking.
Bootloader unlock and `flashall -w` **erase the phone’s data**.
Perform the manual steps below only on a test device whose existing data has been backed up.

```bash
adb -s PHONE_SERIAL reboot bootloader
fastboot -s PHONE_SERIAL getvar product
# Run directly only if OEM unlocking is enabled and the backup is finished:
fastboot -s PHONE_SERIAL flashing unlock
# Unlocking must also be confirmed on the device screen.
```

### Flash check and execution

Set `PRODUCT_OUT` to the `Product images:` path printed by the build script.
The next command checks only the device model, lock state, and build output, and does not write.

```bash
bash scripts/flash-husky.sh PHONE_SERIAL PRODUCT_OUT
```

Only after firmware and rollback compatibility have been checked separately and a real install has been decided:

```bash
bash scripts/flash-husky.sh PHONE_SERIAL PRODUCT_OUT \
  --execute --erase-user-data --baseline-reviewed
```

The execution path is `fastboot -s PHONE_SERIAL flashall -w`.
The script does not automatically unlock or relock the bootloader, bypass AVB, or downgrade the bootloader or radio.
`--baseline-reviewed` marks that the review is complete; it is not a feature that automatically judges rollback compatibility.
Do not arbitrarily relock the bootloader while a custom development image is in use.

On 2026-11-26, the ADB connection of the physical Pixel 8 Pro and its already-unlocked state were confirmed read-only.
A full AOSP build for the physical device and a physical flash have not been performed yet.
The flash-branch check is performed with a mock fastboot test that does not use USB.

```bash
python3 -m unittest discover -s tests -v
```

Sources: [per-device binaries](https://developers.google.com/android/drivers#husky),
[build numbers and source tags](https://source.android.com/docs/setup/reference/build-numbers),
[Fastboot installation procedure](https://source.android.com/docs/setup/test/running),
[Pixel bootloader rollback guidance](https://developers.google.com/android/images).


## Connected-device check, 2026-11-26

Properties actually read, and conditions not met, are stored in the [per-device check result](../../artifacts/pixel-device/preflight.json).

| Item | Confirmed result |
| --- | --- |
| Device | Pixel 8 Pro, husky, ARM64 |
| Installed OS | Android 16, CP1A.260305.018, security patch 2026-03-05 |
| Bootloader | ripcurrent-16.4-14540574, already unlocked |
| Current project images | Only the sdk_phone64_x86_64 emulator image exists. No husky output |
| Current source | android-15.0.0_r1 / AP3A.240905.015.A2. No registered husky driver combination |
| Transport path | The adb wrapper uses the server at tcp:127.0.0.1:25037. Phone USB is not directly visible on this server |
| Fastboot | No device in the local list. A fastboot execution path on the USB-connected PC must be obtained |
| Project disk | About 46 GiB free at the time of the check. The 180 GiB bar for starting a new product build was not met |

First obtain a path to control Fastboot from the USB-connected PC, and space for the physical-device build.
Then fix a platform and driver combination that matches the current firmware and rollback conditions, and build it as a separate source and output.
The registered May 2025 driver combination also does not substitute for a compatibility review against the current Android 16 firmware.
Do not work around this by using the existing emulator image or an older bootloader.
This check did not reboot, write partitions, wipe data, or delete caches.

## When only ADB is forwarded to the server

Forwarding an ADB server does not carry the Fastboot USB connection. SSH does not have to be opened on the USB-connected PC.
After the physical-device image is built and verified on the server, copy the files to that PC, and run Fastboot in that PC’s terminal.
The USB-connected PC identified from the current ADB server information is Linux, and the Platform-Tools path is as follows.

Below is a connection check **run on the PC the phone USB is connected to**. It does not write partitions, and it reboots into Android when finished.
Do not run it in the server terminal.

```bash
PLATFORM_TOOLS="$HOME/knowledge_externalization/experiments/01_local_externalization/cache/android-sdk/platform-tools"
"$PLATFORM_TOOLS/fastboot" --version
"$PLATFORM_TOOLS/adb" -s 38031FDJG005TQ reboot bootloader
"$PLATFORM_TOOLS/fastboot" devices -l
"$PLATFORM_TOOLS/fastboot" -s 38031FDJG005TQ getvar product
"$PLATFORM_TOOLS/fastboot" -s 38031FDJG005TQ getvar unlocked
"$PLATFORM_TOOLS/fastboot" -s 38031FDJG005TQ reboot
```

Wait briefly for reconnection, then confirm in `devices -l` that the serial, `product: husky`, and `unlocked: yes` are present.
If `no permissions` is shown, udev permissions on the USB-connected PC must be configured.
If Platform-Tools is not at the path above, use the Linux package from [Google Platform-Tools](https://developer.android.com/tools/releases/platform-tools).
The real flash command is provided after a compatible build, image checksums, and the device check are finished. There is currently no built physical-device image bundle.

## Controlling the USB host over SSH

The user later provided an `ssh minjaekim` connection. That alias connects from the server to localhost:27777,
and the same Pixel 8 Pro was confirmed on the USB-connected PC. A round trip that entered Fastboot, queried `product: husky`, `unlocked: yes`,
and the bootloader and radio versions, and returned to Android was completed.
See the [SSH Fastboot check log](../../artifacts/pixel-device/ssh-fastboot-preflight.log).
A later real flash can run on the PC of this SSH path after the image is verified.

At the user’s request, the x86 build output was removed, freeing about 89 GiB.
The physical-device source is prepared separately as `android-15.0.0_r34` / `BP1A.250505.005.B1`,
and the new build output is separated to `/home/minjaekim/CausalityFlinger-aosp-out`.
See [build disk setup](aosp-build.md) and [progress status](../../artifacts/pixel-device/husky-source-sync-status.json).
Driver download and SHA-256 verification for this tag were finished, and installation was completed after the user explicitly accepted the license.
The [full license text](../../artifacts/pixel-device/google-husky-driver-license.txt) was archived.

The result of porting the existing r1 instrumentation patches to r34 is stored separately under `instrumentation/patches/android-15.0.0_r34/`.
The original emulator source and patches were not overwritten. For the three Java functions ported directly across the version difference,
the tokens of the upstream functions were checked to be identical when the instrumentation wrapper was removed.
Final compilation, boot, and device-behavior validation are required separately.

```bash
python3 scripts/instrument-gui.py --verify \
  --source aosp/android-15.0.0_r34 \
  --patches instrumentation/patches/android-15.0.0_r34
```

## OS compatibility review result

| Item | Connected device | r34 combination being prepared |
| --- | --- | --- |
| Model / architecture | husky / ARM64 | husky / ARM64 |
| Android / API | 16 / 36 | 15 / 35 |
| Security patch | 2026-03-05 | 2025-05-05 |
| Bootloader | ripcurrent-16.4-14540574 | ripcurrent-15.3-13272266 required |
| Baseband | g5300i-251202-260127-B-14784800 | g5300i-241205-250127-B-12973597 required |

The model and architecture match, but the firmware version requirements stated by the driver package are not met.
Vendor’s BoardConfigPartial.mk uses those requirement files when USE_ANDROID_INFO is set.
Passing a board-only Fastboot check produced with a different setting does not prove real firmware compatibility.
This result alone does not establish that every Android 15 custom image is unbootable,
but there is also no basis for installing the current combination safely, so source preparation on that path was stopped.

Android 16 ARM64 GSI is an alternative that can be reviewed. Google states
[Pixel 8/8 Pro validation of the Android 16 GSI](https://developer.android.com/about/versions/16/gsi-release-notes).
That does not substitute for validation of this project’s custom image. Selecting a matching source baseline, porting instrumentation and apps, VINTF and
partition validation, and a boot check are required, and the path is reviewed as one that keeps the current vendor, kernel, and firmware.
The current device’s vendor VINTF manifest was also archived in the check artifacts.
