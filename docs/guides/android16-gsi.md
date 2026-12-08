# Android 16 GSI for Pixel 8 Pro

The currently connected husky uses Android 16 / CP1A.260305.018, ARM64, kernel 6.1.145.
The device's vendor VINTF target-level is 8, it supports Treble, and the bootloader is already unlocked.
After the Android 15 driver firmware-requirement mismatch, the user approved proceeding on the Android 16 path.
On 2026-11-27, installation of the modified GSI, a normal boot, and Agent/Bridge physical-device tests were completed.

## Final physical-device verification results

| Item | Result |
| --- | --- |
| Device | Pixel 8 Pro / husky / 38031FDJG005TQ |
| Running OS | Android 16 / API 36 / ARM64 / BP4A.251205.006 |
| Final image SHA-256 | 10b6f230c7f7c8679592b1a57132e9fca863c302739a13e1ac6061808ce183df |
| App tests | Agent 30 and Bridge 44 passed |
| Additional input checks | Tap and screen-capture tests with instrumentation enabled passed; 16 real trace layers confirmed |
| Power-button entry | Two injected POWER keys showed the prompt modal above the current app, and focus and screen capture were confirmed |
| Firmware kept | vendor CP1A.260305.018, bootloader ripcurrent-16.4-14540574, radio g5300i-251202-260127-B-14784800 |
| Data | Reset on the first install. The last same-version capture-fix image update kept userdata |
| Host checks | 58 passed; 55 instrumentation-boundary and 8 repository-patch reproduction checks passed |
| Outside the verification scope | A real cloud-model call, the physical touch sensor, and the full set of extra Pixel-specific HAL features |

See the [final results JSON](../../artifacts/pixel-device/android16-final-validation.json),
the [physical-device test results](../../artifacts/pixel-device/android16-phone-tests.json),
and the [prompt screen](../../artifacts/pixel-device/android16-phone-prompt.png).
The early failure and remediation records below and the final success result are distinguished by image hash.

## Source and image composition

| Item | Choice |
| --- | --- |
| Public source tag | android-16.0.0_r4 |
| AOSP build ID | BP4A.251205.006 |
| Product/release/variant | aosp_arm64 / bp4a / userdebug |
| Source | aosp/android-16.0.0_r4 → /data2/minjaekim/CausalityFlinger/aosp/android-16.0.0_r4 |
| Output | aosp-out/aosp_arm64 → /home/minjaekim/CausalityFlinger-aosp-out/aosp_arm64 |
| Instrumentation patches | instrumentation/patches/android-16.0.0_r4 |
| Probe list | instrumentation/probes-android16.json |
| Composition record | config/android16-gsi.json |

This tag is not identical to the Pixel monthly build number installed on the device. A GSI uses device hardware through the vendor interface, so
compatibility is not judged from the OS name alone. The real image's version and architecture, compatibility with the device VINTF, partition layout, and boot must be checked.
VINTF input includes not only the vendor's 51 XML files but also fingerprint, face, Wi-Fi, CAS, and DRM
interface fragments of the currently active vendor APEXes. The real kernel configuration and hardware SKU are kept separately in artifacts/pixel-device.
Framework APEXes are confirmed on the new candidate image and are not replaced with APEXes from the existing stock system.
The source build also produces auxiliary ARM libraries, but the current device's vendor advertises only ro.zygote=zygote64 and
arm64-v8a. The GSI's core_64_bit.mk records the zygote choice only in a vendor property, and
this install keeps the vendor. The ABI property also prefers vendor over system in init.
Confirmation of the related properties and CONFIG_COMPAT is kept in device-runtime-abi.txt and the compatibility-check JSON, and confirmation after a real boot is separate.
Google [verified the Android 16 GSI on Pixel 8/8 Pro](https://developer.android.com/about/versions/16/gsi-release-notes),
but this project's modified image is verified separately.

The default install targets are system and the GSI vbmeta. The current bootloader, radio, boot/init_boot/vendor_boot,
vendor/vendor_dlkm, dtbo, and pvmfw are a configuration that is kept. AVB verification must be disabled and userdata reset for the GSI.
The existing Google drivers and kernel are not replaced with the Android 15 versions.
Immediately before a real write, image checksums, VINTF, whether the APKs are included, and the device model, firmware, and slot are checked again.

### First completed-image check and compatibility remediation

The first Android 16 GSI build completed on 2026-11-27, and the real image was confirmed as 16/API 36/ARM64 with the four required APKs,
the instrumentation library, and the public key. The image SHA-256 at this point is
`b5c1909ea157728e526d546cd934c6733a3086b1b8493e71514da639cd3904e5`.
Nothing was written to the device and no data was erased during the check.

Full-product checkvintf reported an unused-HAL error because the OEM framework matrix that requires Pixel-specific HALs is absent from the GSI.
The standard framework/vendor bidirectional, kernel, and deprecated-HAL checks are kept, and only the unused-HAL range is limited to android.* ,
matching Android 16 VTS DeviceManifestTest.UnusedHals, by a separate host checker.
The android.se.omapi exception and OEM instance-name handling match that VTS, and the original product-check result is also kept separately.
The real candidate passed in the GSI scope, and a negative check that passed a wrong kernel 1.0.0 was confirmed to fail.
The checker source-change diff, original/VTS reference hashes, and executable hash are recorded in artifacts/pixel-device/check-vintf-gsi-*.
This does not mean operational verification of extra Pixel-specific features.

Integrated compilation of the real vendor CIL failed because the memfd_file class declaration was absent from the candidate platform.
The current kernel does not expose the memfd_class capability, and the vendor CIL does not enable it either.
Only the class declaration and the common file permission definition from the upstream SELinux policy are ported; no capability or new allow rule is added.
A separate check input that added only this declaration compiled with the preserved vendor CIL, and the same check is run again after the real image is rebuilt.
An incremental rebuild of 144 tasks was then completed, and the new real image
`f513370c4d9703348560d49797be0a5d1253114af09bae4eff0b421a0c38fe14`
also passed GSI VINTF and integrated compilation of the preserved vendor CIL. The exact image hash is taken from the check JSON.
Patches are kept in 8 repositories including system/sepolicy, and the reproduction check of 55 instrumentation boundaries passed.
The check originals are the [policy compatibility record](../../artifacts/pixel-device/android16-memfd-policy-compatibility.json)
and the [GSI checker validation](../../artifacts/pixel-device/android16-gsi-vintf-checker-validation.json).

## Current preparation status

Full source sync and instrumentation porting separate from the original source are finished, and the physical-device image build and install are complete.
See the [source progress status](../../artifacts/pixel-device/android16-source-sync-status.json) and
the [build preparation status](../../artifacts/pixel-device/android16-preparation-status.json).
After verifying that patches and Java handling code were preserved, the incremental build container was started.
Build status and logs are stored in the existing artifacts/aosp-build-status.json and artifacts/aosp-build-latest.log.

```bash
AOSP_JOBS=24 AOSP_OUTPUT_HOST_DIR=/home/minjaekim/CausalityFlinger-aosp-out AOSP_RELEASE=bp4a \
  bash scripts/start-aosp-build.sh gsi aosp/android-16.0.0_r4
```

The emulator and Android 15 physical-device source and patches are kept. The shared SDK headers saved when the x86 output was deleted are also kept.
Mounts were pinned so that source on the external disk and the existing Git object cache are visible at the same path inside the container.
The source disk and the output disk are watched separately, and if either is below 50GiB the build stops while preserving products.
The current build uses 24 parallel jobs within a 24-CPU limit. The same output path is used when the job count changes, and
the Ninja graph and compile products already generated are preserved. This record is left in artifacts/pixel-device/android16-build-concurrency-adjustment.json.
The GSI explicitly builds Soong's aosp_system_image, the Agent/Bridge test APKs, and the compatibility-check tools.
The full droid target, which also generates ART tests and similar items that are not installed in the image, is not used.
The build resumed on the same cache with only the target reduced, and the dependency command count fell from 187,844 to 163,381.
The completed Soong system.img is copied to the product output location and then handed to the existing image check and install procedure.
The target-change record is left in artifacts/pixel-device/android16-target-scope-adjustment.json.

## Android 16 instrumentation port

The InputEventReceiver.reportTimeline instrumentation removed from Java was moved to native InputFrameMetricsObserver::notify.
The original timeline's hardware-input filter is kept, and when an injected input is filtered out, the reason is recorded.
This is not treated as completion of actual on-screen display of an agent input.
Surface::queueBuffer keeps Android 16's narrowed mutex scope and reads the frame number inside it.
It uses SurfaceFlinger's TransactionState object and the new latch argument, and preserves the existing scheduling and buffer-selection code.

Nine manually remediated Java functions were confirmed to match upstream tokens when instrumentation is excluded.
See the [preservation check](../../artifacts/pixel-device/android16-java-port-validation.json),
the [patch reproduction check](../../artifacts/pixel-device/android16-patch-export.log),
and the [host checks](../../artifacts/pixel-device/android16-host-tests.log).
Physical-device compile, boot, input, modal, and screen-capture checks passed on the final image.

Android 16's GSI uses a hand-written Soong image definition, so PRODUCT_PACKAGES alone does not
put the project apps into the image. sync-system-app.py names Agent, AutomationBridge, the power-button overlay/entry app, and the optional ADB public-key module
in the deps of aosp_system_image.
Host checks confirmed that repeated staging does not add duplicates or refresh files unnecessarily.
Android 16 test APKs were updated to reference the stubs of android.test.runner/base.
The part of Soong's CI test packaging that treated a host file at an absolute output path as a device file was
also fixed with a device-output-path check. The build/make and build/soong patches are included in the patch list of the same version.
InputDispatcher's window lookup uses the new mWindowInfos.findWindowHandle, and a watch connection is read with isFocusMonitor.
The nested class for screen capture moved to ScreenCaptureInternal in Android 16, so Bridge's PlatformAdapter
checks the methods of Android 15 ScreenCapture and Android 16 ScreenCaptureInternal once and caches them.
Android 15 specifies setCaptureSecureLayers(false), and Android 16 specifies setSecureContentPolicy(REDACT) and
setProtectedContentPolicy(REDACT). Both paths require exclusion of secure content and explicit exclusion of the cursor/ripple surfaces,
and capture fails on an API that does not support them.
Lifetime management was also cleaned up so that a HardwareBuffer is closed even if an error occurs during capture.
In the [existing API 35 development-image capture compatibility check](../../artifacts/pixel-device/android15-capture-compat-validation.json), the 4 related device tests passed, and
on the final Android 16 device the 44 Bridge checks, including capture, secure-content exclusion, and cursor exclusion, also passed.
The existing emulator reports AP3A.240905.015.A2 / API 35 / VanillaIceCream, but the release string is 14.
Metadata of this development image is distinguished from verification of the physical-device 16 / API 36 / REL build.

## Post-build verification and install connection

The currently approved follow-up work for the device is handled by artifacts/pixel-device/run-android16-install.py.
After the build ends successfully, the real image is unpacked read-only onto a separate disk, and
version, ARM64 ELF, instrumentation strings, the four required APKs, and the USB-host public key are checked.
VINTF fragments of the new framework APEXes and the vendor APEXes to preserve are combined and passed to checkvintf together with the real kernel configuration and SKU.
The new system's SELinux CIL and the vendor CIL collected from the device are then compiled together with the same options as init's OpenSplitPolicy.
It also checks that the binary policy version 30 of the source init is at or below the real kernel's maximum supported version 33.
Optional system_ext/product/odm policy, per-vendor-version mapping/compat files, and genfs label policy are included.
Success of this process does not mean boot and behavior were confirmed on the user's device; it is distinguished from the next install and test stage.

scripts/flash-android16-gsi.py performs a write-free check by default.
It reconfirms the current device serial, firmware, and slot, absence of an OTA snapshot, the checksum after transfer, the recovery image, and the existing public key.
An approved run writes vbmeta_a in bootloader mode and system_a in fastbootd, and resets userdata.
stock product_a is released only when a real out-of-space error occurs. The kernel, vendor, modem, and bootloader are not flashed.
If a write-attempt record exists, the same work is not repeated automatically. 58 host checks, including 21 install-protection checks, passed.
The partition-space release condition is limited to fastbootd's real resize/create out-of-space response.
A check is also included that does not release a device partition when a different error, such as insufficient transfer-buffer space on the host PC, occurs.

Follow-up work pins hashes of the check tools and test fixtures, and stops if the input changes or any stage fails.
When a build fails and continues into a new build, the changed build is confirmed and the follow-up work is started again.
After install, the existing Agent 30 / Bridge 44 tests, the real input/GUI path with instrumentation enabled, the modal shown by two power-button presses, and screen capture are performed.
A cloud-model call and a physical touch-sensor check are separate, and these tests alone are not treated as having passed them.

Progress and result records are stored in the following files. A file that has not been created yet means that stage has not been reached.

- artifacts/pixel-device/android16-install-workflow.json: follow-up work progress
- artifacts/pixel-device/android16-image-inspection.json: real image check
- artifacts/pixel-device/android16-vintf-check.json: real vendor/kernel/APEX compatibility result
- artifacts/pixel-device/android16-sepolicy-check.json: integrated security-policy compilation result of the real image and the vendor to preserve
- artifacts/pixel-device/android16-flash-status.json: write attempts and the actual boot result
- artifacts/pixel-device/android16-phone-tests.json: device app tests, modal, and trace checks

Bootloader unlock and the SSH/Fastboot round trip are already finished. The default install proceeds remotely from the USB host.
Exceptionally, user action on the device screen may be needed only when a USB authorization dialog appears after install or when the physical touch sensor is checked.

### App-packaging remediation confirmed on a physical-device boot

On the first install, SystemServer detected that Agent's START_FOREGROUND_SERVICES_FROM_BACKGROUND and TURN_SCREEN_ON
were missing from the permission allowlist and restarted. The boot log is kept in android16-first-boot-live.log.
Only those two permissions are named in system_app/permissions/privapp-permissions-com.causalityflinger.agent.xml, and
a prebuilt_etc that installs it under system_ext etc/permissions with an XML extension was included in the app's required set and the GSI deps.
The global privileged-permission check is not turned off, and the real image check also confirms that path and the two permissions.
An intermediate image whose file name did not match was blocked by this check before install.

When fastbootd reconnection after applying vbmeta took longer than the default 25 seconds, only an explicit follow-up
that reconfirmed the real device, mode, slot, snapshot, and transfer hash was used. From now on, that mode-switch command waits up to 150 seconds.
A normal install still refuses an automatic retry if a previous write record exists.
The permission-remediation install reconfirms the diagnosed previous state, the new image check, the original firmware, and the recovery image and public key on the USB host.

On the permission-remediation image, a real normal boot and the 30 Agent tests were confirmed. The GSI's /system_ext
points at /system/system_ext, so the install-location test compares the canonical path.
A coordinate-based native-button test reads coordinates after the bounds have settled inside the screen, because a physical device may still have an Activity entry animation.
It was not changed to unconditionally allow coordinates of an element that is still moving.
The animation-disabled test was also adjusted so that, when the original setting is absent, it restores the effective scale and then deletes the setting.
Screen-capture, accessibility element-click, and cursor-approach tests confirmed Android 16's new secure-capture policy path.
The last same-version image update keeps userdata only when a previous OS/vendor normal boot has been verified.

## USB host and recovery preparation

Fastboot runs on the USB host of the existing ssh minjaekim connection, specifying serial 38031FDJG005TQ.
Only the ADB public key of the USB host that was already approved is included in the development image. The private key is not copied off the PC, and ADB authentication is kept.
The optional public-key file is placed in system_app/local/ and excluded from version control.
The Android 16 adbd auth library also reads the read-only /system/etc/causality_adb_keys.

A stock image of the same CP1A.260305.018 as the current device is found in Google's official list and prepared for recovery.
The [recovery metadata](../../artifacts/pixel-device/recovery-stock.json) records the official URL, SHA-256, and verification status.
This image is for recovery, and the stock flash-all script or a bootloader/radio flash is not run when the GSI is installed.

[Physical-device install overview](pixel-device.md) · [AOSP build](aosp-build.md) · [Document guide](../README.md)
