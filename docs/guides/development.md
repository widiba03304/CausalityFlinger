> 이 문서의 명령은 저장소 루트에서 실행합니다. 기존 환경·실행 기록을 옮긴 운영 가이드이며, 새 서비스 인터페이스의 구현 완료를 뜻하지 않습니다.

# Flutter + Pixel 8 Pro devcontainer

Linux x86_64 Docker 호스트와 활성화된 KVM(`/dev/kvm`)이 필요합니다.
Flutter 3.29.3 / Dart 3.7.2 / JDK 17 / Android API 35를 사용합니다.
AVD는 Android SDK의 `pixel_8_pro` 프로필이며 화면은 1344 × 2992입니다.
에뮬레이터는 컨테이너 내부에서 KVM과 SwiftShader로 실행됩니다.

## VS Code에서 사용

1. Dev Containers 확장 설치 후 이 폴더를 열고 **Dev Containers: Reopen in Container**를 실행합니다.
2. 컨테이너 터미널에서 아래 명령을 실행합니다.

```bash
bash scripts/run-sample.sh
```

샘플 앱을 빌드하고 Pixel 8 Pro에 설치·실행한 뒤
`artifacts/pixel-8-pro-flutter.png`에 실제 에뮬레이터 화면을 저장합니다.
첫 빌드는 SDK/Gradle 의존성 다운로드 때문에 시간이 걸립니다.

## Docker CLI에서 동일하게 실행

```bash
docker build -t causality-flinger-dev -f .devcontainer/Dockerfile .
docker run -d --name causality-flinger-dev --device=/dev/kvm --shm-size=2g \
  -v "$PWD:/workspaces/CausalityFlinger" \
  -v causality-flinger-gradle:/root/.gradle \
  -v causality-flinger-avd:/root/.android/avd \
  causality-flinger-dev
docker exec causality-flinger-dev bash scripts/run-sample.sh
```

컨테이너 기본 사용자는 SDK 설치 및 KVM 접근을 위해 `root`입니다.
바인드 마운트에서 새로 생성한 파일의 소유자도 root가 될 수 있습니다.

## 개발과 화면 캡처

```bash
bash scripts/start-emulator.sh
cd sample_app
flutter run -d emulator-5554
```

실행 중 `r`로 hot reload, `R`로 hot restart를 사용합니다.
다른 터미널에서 `bash scripts/screenshot.sh`로 현재 화면을 다시 저장하거나,
`bash scripts/screenshot.sh artifacts/another-screen.png`로 경로를 지정합니다.
AVD와 Gradle 캐시는 Docker 볼륨에 유지됩니다.
컨테이너 재생성으로 디버그 서명 키가 달라지면 `run-sample.sh`는
기존 샘플 앱을 삭제 후 재설치합니다. 이 경우 샘플 앱 데이터는 초기화됩니다.

헤드리스 실행이므로 에뮬레이터 창 대신 PNG로 화면을 확인합니다.
에뮬레이터 로그는 `artifacts/emulator.log`에 기록됩니다.
종료는 `adb -s emulator-5554 emu kill`, 컨테이너 삭제는
`docker rm -f causality-flinger-dev`로 할 수 있습니다.

참고: [Android 에뮬레이터 CLI](https://developer.android.com/studio/run/emulator-commandline),
[AVD Manager](https://developer.android.com/tools/avdmanager),
[Flutter SDK archive](https://docs.flutter.dev/install/archive).

## 다운로드한 AOSP 시스템 이미지

`downloads/aosp/x86_64-35_r02.zip`은 공식 SDK 저장소의
`system-images;android-35;default;x86_64` 이미지입니다.
Android 15 / API 35 / extension 13 / x86_64 / revision 2로,
현재 Pixel 8 Pro AVD와 API 수준 및 CPU 아키텍처가 같습니다.
Pixel 8 Pro 실물 기기용 펌웨어와는 다르며 Google APIs 이미지와
빌드 번호까지 동일하다는 의미는 아닙니다.

다운로드 출처, 저장소 체크섬 및 검증 결과는
`downloads/aosp/image-info.json`에 기록합니다.
ZIP은 다운로드만 했으며 기존 AVD의 시스템 이미지는 변경하지 않았습니다.

