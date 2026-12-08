> Commands in this document are run from the repository root. This is an operations guide that carries over the existing environment and run records; it does not mean that a new service interface has been fully implemented.

# Flutter + Pixel 8 Pro devcontainer

A Linux x86_64 Docker host and enabled KVM (`/dev/kvm`) are required.
Flutter 3.29.3 / Dart 3.7.2 / JDK 17 / Android API 35 are used.
The AVD uses the Android SDK `pixel_8_pro` profile, and the screen is 1344 × 2992.
The emulator runs inside the container with KVM and SwiftShader.

## Use from VS Code

1. Install the Dev Containers extension, open this folder, and run **Dev Containers: Reopen in Container**.
2. In the container terminal, run the command below.

```bash
bash scripts/run-sample.sh
```

It builds the sample app, installs and runs it on the Pixel 8 Pro, then
saves the actual emulator screen to `artifacts/pixel-8-pro-flutter.png`.
The first build takes time because SDK and Gradle dependencies are downloaded.

## Run the same way from the Docker CLI

```bash
docker build -t causality-flinger-dev -f .devcontainer/Dockerfile .
docker run -d --name causality-flinger-dev --device=/dev/kvm --shm-size=2g \
  -v "$PWD:/workspaces/CausalityFlinger" \
  -v causality-flinger-gradle:/root/.gradle \
  -v causality-flinger-avd:/root/.android/avd \
  causality-flinger-dev
docker exec causality-flinger-dev bash scripts/run-sample.sh
```

The container's default user is `root` so it can install the SDK and access KVM.
Files newly created on the bind mount may also be owned by root.

## Development and screen capture

```bash
bash scripts/start-emulator.sh
cd sample_app
flutter run -d emulator-5554
```

While it is running, use `r` for hot reload and `R` for hot restart.
From another terminal, `bash scripts/screenshot.sh` saves the current screen again, or
`bash scripts/screenshot.sh artifacts/another-screen.png` specifies a path.
The AVD and Gradle caches are kept in Docker volumes.
If recreating the container changes the debug signing key, `run-sample.sh`
uninstalls and reinstalls the existing sample app. In that case the sample app data is reset.

Because the run is headless, the screen is checked from the PNG rather than an emulator window.
Emulator logs are written to `artifacts/emulator.log`.
Stop it with `adb -s emulator-5554 emu kill`, and remove the container with
`docker rm -f causality-flinger-dev`.

References: [Android emulator CLI](https://developer.android.com/studio/run/emulator-commandline),
[AVD Manager](https://developer.android.com/tools/avdmanager),
[Flutter SDK archive](https://docs.flutter.dev/install/archive).

## Java formatting

Owned Java under `automation_bridge/`, `system_app/`, `benchmarks/`, `instrumentation/java/`, and `trace_probe/` uses Google Java Format. AOSP trees are not formatted.

```bash
pip install pre-commit
pre-commit install
pre-commit run google-java-format --all-files   # optional full pass
./scripts/format-java.sh                        # same formatter without git
```

`pre-commit` runs the formatter on staged owned `*.java` files before each commit.

## Downloaded AOSP system image

`downloads/aosp/x86_64-35_r02.zip` is the
`system-images;android-35;default;x86_64` image from the official SDK repository.
It is Android 15 / API 35 / extension 13 / x86_64 / revision 2, and
it matches the current Pixel 8 Pro AVD in API level and CPU architecture.
It is different from firmware for a physical Pixel 8 Pro, and it does not mean that the build number matches a Google APIs image.

The download source, repository checksum, and verification result are
recorded in `downloads/aosp/image-info.json`.
Only the ZIP was downloaded; the system image of the existing AVD was not changed.

## Java formatting

Owned Java under `automation_bridge/`, `system_app/`, `benchmarks/`, `instrumentation/java/`, and `trace_probe/` uses Google Java Format. AOSP trees are not formatted.

```bash
pip install pre-commit
pre-commit install
pre-commit run google-java-format --all-files   # optional full pass
./scripts/format-java.sh                        # same formatter without git
```

`pre-commit` runs the formatter on staged owned `*.java` files before each commit.
