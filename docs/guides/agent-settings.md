# Agent Settings system app

The source is `system_app/`, the Android package is `com.causalityflinger.agent`, and the Soong module is `CausalityAgent`.
The [settings interface](../interfaces/settings.md) defines storage, communication, and state meaning.
The app provides settings only. The GUI automation service and model-inference execution are later stages.

## Use

1. From the emulator app list, open **Agent Settings** (the launcher entry is also labeled in Korean).
2. Enter an OpenRouter API key and press **Save key** (the button is also labeled in Korean).
3. Confirm authentication with **Check saved key** (also labeled in Korean). No inference request is made.
4. In **Choose model** (also labeled in Korean), select a model using the search and image-input filters.
5. If the list is unavailable, enter and save an ID of the form `provider/model-name` directly.

The key and model persist across app and device restarts. Deleting the key removes only the copy stored on this device.
Clearing app data or performing a factory reset clears the settings. Only the user enters a valid key, and the key is not included in the repository or the build image.

## AOSP inclusion and incremental build

`scripts/build-aosp.sh` acquires the build lock, then uses `scripts/sync-system-app.py` to copy only the required changes from the canonical source into AOSP's `packages/apps/CausalityAgent/`. Source changes are made in `system_app/`.
The product makefile inherits `product.mk` and includes the app at `system_ext/priv-app/CausalityAgent/`.
It uses the platform signature but keeps its own UID, and the only permission it currently requests is INTERNET.
The emulator and husky build paths are supported. Preparing an image and drivers for a physical device follows the [device guide](pixel-device.md).

From the repository root, update through the system image:

```bash
bash scripts/start-aosp-build.sh emulator
```

Build only the app and instrumentation tests quickly:

```bash
bash scripts/build-system-app.sh
```

Both paths reuse the same pinned Docker image, OUT_DIR, build user, and lock.
They do not delete output or caches. The module-build APK is copied to `system_app/build/`.
A module-only build does not change the system image of an emulator that is already running.
The app test APK is not included in the product image.

## Verification

After building the app and tests, on the dedicated AOSP emulator:

```bash
docker exec causality-aosp-trace adb -s emulator-5556 install -r /workspaces/CausalityFlinger/system_app/build/CausalityAgentTests.apk
docker exec causality-aosp-trace adb -s emulator-5556 shell am instrument -w com.causalityflinger.agent.tests/android.test.InstrumentationTestRunner
```

The instrumentation tests use a separate ciphertext, Keystore alias, and preferences with a `.test` suffix.
They do not overwrite the real key or model saved by the user. They verify encryption, tamper detection, deletion, settings persistence, model parsing, the authentication header, non-disclosure of errors, and redirect blocking.
Successful authentication with a real valid key can be confirmed after the user registers a key in the app.

## Confirmed run results

On 2026-11-24, the system-image build and reboot completed on Android 15 `sdk_phone64_x86_64-trunk_staging-userdebug`.
The app's actual path is `/system_ext/priv-app/CausalityAgent/CausalityAgent.apk`, and
the SYSTEM/PRIVILEGED/SYSTEM_EXT state, platform signature, and separate UID were confirmed on the device.

| Check | Result |
| --- | --- |
| Host-tool and build-sync regression tests | 36 passed |
| Android instrumentation tests against the real system app | 16 passed |
| OpenRouter public catalog query and image-input filter | Confirmed on device |
| Kill and relaunch the app process after selecting a model | Selection retained; restored to unselected after the test |
| Korean locale, dark mode, and 1.3× text size | Confirmed on the emulator screen |
| Authentication with a real user API key | Not run because no key was provided; use the app's saved-key check button |

See the [verification record](../../artifacts/agent-settings/validation.json),
the [system-app test log](../../artifacts/agent-settings/native-system-tests.log),
the [settings screen](../../artifacts/agent-settings/system-settings-ko.png),
and the [model-selection screen](../../artifacts/agent-settings/system-models-ko.png).
The built [app APK](../../system_app/build/CausalityAgent.apk) is a build product excluded from source control.
