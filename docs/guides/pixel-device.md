> 이 문서의 명령은 저장소 루트에서 실행합니다. 기존 환경·실행 기록을 옮긴 운영 가이드이며, 새 서비스 인터페이스의 구현 완료를 뜻하지 않습니다.

## 실물 Pixel 8 Pro에 설치하기

현재 진행하는 경로는 [Android 16 ARM64 GSI](android16-gsi.md)다. 아래 Android 15 절차와 호환성 점검은 이전 준비 기록이다.

**현재 연결 기기 점검 결과(2026-11-26): 준비하던 Android 15 r34 조합은 펌웨어 요구사항이 일치하지 않는다.**
기기는 Android 16 / CP1A.260305.018이며, r34 드라이버가 명시한 부트로더·baseband 버전과 다르다.
r34 소스 준비를 중단했고 컴파일·플래시를 시작하지 않았다. 아래 절차는 호환 판정 완료를 의미하지 않는다.
[OS/펌웨어 대조 보고서](../../artifacts/pixel-device/os-compatibility.json)를 먼저 확인한다.

에뮬레이터는 `sdk_phone64_x86_64`(x86_64), 실물 Pixel 8 Pro는
`aosp_husky`(ARM64) 타깃입니다. 에뮬레이터 이미지를 실물에 플래시할 수 없습니다.
동일한 소스 변경을 두 타깃에 각각 빌드합니다. 두 출력 트리는
`aosp-out/sdk_phone64_x86_64`와 `aosp-out/aosp_husky`로 분리됩니다.
두 타깃의 전체 빌드 산출물을 유지하려면 서버 점검 때의 최소 디스크 계산보다
추가 공간이 필요합니다. 기본 빌드 병렬도는 16이며 `AOSP_JOBS`로 조정합니다.

### 소스와 Google 바이너리 버전 선택

실물 기기의 현재 모델·빌드 번호·보안 업데이트·부트로더 버전을 먼저 확인합니다.
개발자 옵션에서 USB 디버깅을 활성화하고 서버에 직접 USB로 연결한 뒤,
휴대전화 화면의 디버깅 허용 요청을 승인합니다.

```bash
adb devices -l
adb -s PHONE_SERIAL shell getprop ro.product.device
adb -s PHONE_SERIAL shell getprop ro.build.fingerprint
adb -s PHONE_SERIAL shell getprop ro.build.version.security_patch
adb -s PHONE_SERIAL shell getprop ro.bootloader
```

Pixel 8 Pro의 기기 코드는 `husky`입니다. 이 문서의 실물 절차는 해당 모델에만 적용합니다.
`config/husky-builds.json`에는 공식 소스 태그와 Google 바이너리 URL·SHA-256이
일치하는 다음 조합을 등록했습니다. **목록에 있다는 이유만으로 현재 휴대전화에
설치할 수 있다는 뜻은 아닙니다.** 현재 펌웨어의 롤백 제한을 먼저 검토해야 합니다.

| AOSP 태그 | 빌드 번호 |
| --- | --- |
| `android-15.0.0_r2` | `AP3A.241005.015` |
| `android-15.0.0_r3` | `AP3A.241005.015.A2` |
| `android-15.0.0_r34` | `BP1A.250505.005.B1` |

현재 받는 `android-15.0.0_r1`은 실물용 바이너리 조합을 등록하지 않았으므로
`husky` 빌드는 거부합니다. 기기 버전 확인 후 선택한 태그의 전체 소스를 동기화해야 합니다.
실행 중인 `repo sync`와 동시에 `repo init`으로 태그를 바꾸지 마세요.
기존 변경 사항도 먼저 보존해야 합니다.

Google 안내에 따르면 Pixel 8 계열의 2025년 5월 업데이트는 부트로더 롤백 방지
버전을 올리므로, 업데이트 이후 구형 Android 15 빌드로 돌아갈 수 없습니다.
더 최신 OS의 기기에도 이 문서의 Android 15 빌드를 임의로 설치하지 마세요.
소스 태그뿐 아니라 기기에 설치된 부트로더·라디오 펌웨어가 맞아야 합니다.
이 프로젝트는 펌웨어 다운그레이드나 호환성 검사 우회를 자동 실행하지 않습니다.

### 바이너리 설치 및 빌드

아래의 `SOURCE_DIR`은 **기기와 호환되는 태그로 전체 동기화가 끝난** 소스 경로입니다.
드라이버 스크립트는 소스의 `BUILD_ID`로 공식 바이너리를 선택하고 SHA-256을 검사합니다.
Google 바이너리의 라이선스는 추출기에서 직접 읽고 동의해야 하며 자동 수락하지 않습니다.

```bash
python3 scripts/husky-drivers.py SOURCE_DIR --download-only
python3 scripts/husky-drivers.py SOURCE_DIR
bash scripts/start-aosp-build.sh husky aosp/SELECTED_SOURCE_DIRECTORY
# 동일한 변경의 에뮬레이터 빌드
bash scripts/start-aosp-build.sh emulator aosp/SELECTED_SOURCE_DIRECTORY
```

바이너리는 개인 소유 기기에서 해당 라이선스에 따라 사용해야 하며 재배포하지 않습니다.
커널 자체를 수정하려면 별도의 Pixel 커널 소스 및 빌드 절차가 필요합니다.
현재 구성은 AOSP 플랫폼 변경과 제공되는 커널/기기 바이너리를 사용하는 흐름입니다.

### USB와 부트로더

devcontainer는 Linux 호스트의 `/dev/bus/usb`와 USB 장치 cgroup 규칙을 전달합니다.
부트로더로 재부팅해 USB 장치 번호가 바뀌어도 다시 탐색할 수 있습니다.
원격 서버라면 휴대전화가 **서버의 USB 포트**에 연결되어야 합니다.
노트북에만 연결된 휴대전화는 서버 컨테이너에서 보이지 않습니다.
호스트에서 직접 실행할 경우 Android platform-tools와 적절한 USB 권한이 필요합니다.

실물 기기에서는 개발자 옵션의 **OEM 잠금 해제**가 가능해야 합니다.
잠금 해제를 지원하지 않는 기기/통신사 모델에서는 진행할 수 없습니다.
부트로더 잠금 해제와 `flashall -w`는 **휴대전화 데이터를 삭제**합니다.
기존 데이터를 백업한 테스트용 기기에서만 아래 수동 단계를 수행합니다.

```bash
adb -s PHONE_SERIAL reboot bootloader
fastboot -s PHONE_SERIAL getvar product
# OEM 잠금 해제가 활성화되어 있고 백업이 끝난 경우에만 직접 실행:
fastboot -s PHONE_SERIAL flashing unlock
# 기기 화면에서도 잠금 해제를 확인해야 합니다.
```

### 플래시 점검과 실행

빌드 스크립트가 출력한 `Product images:` 경로를 `PRODUCT_OUT`으로 지정합니다.
다음 명령은 기기 모델·잠금 상태·빌드 출력만 검사하며 쓰기 작업을 하지 않습니다.

```bash
bash scripts/flash-husky.sh PHONE_SERIAL PRODUCT_OUT
```

현재 펌웨어 및 롤백 호환성을 별도로 확인하고 실제 설치하기로 결정한 경우에만:

```bash
bash scripts/flash-husky.sh PHONE_SERIAL PRODUCT_OUT \
  --execute --erase-user-data --baseline-reviewed
```

실행 경로는 `fastboot -s PHONE_SERIAL flashall -w`입니다.
스크립트는 부트로더 잠금 해제·재잠금, AVB 우회, 부트로더/라디오 다운그레이드를
자동 수행하지 않습니다. `--baseline-reviewed`는 검토 완료 표시이며,
롤백 호환성을 자동 판정하는 기능은 아닙니다. 커스텀 개발 이미지를 사용한 상태에서
부트로더를 임의로 다시 잠그지 마세요.

2026-11-26에 실물 Pixel 8 Pro의 ADB 연결과 이미 잠금 해제된 상태를 읽기 전용으로 확인했습니다.
실물용 전체 AOSP 빌드·실물 플래시는 아직 수행하지 않았습니다.
플래시 분기 검사는 USB를 사용하지 않는 모의 fastboot 테스트로 수행합니다.

```bash
python3 -m unittest discover -s tests -v
```

출처: [기기별 바이너리](https://developers.google.com/android/drivers#husky),
[빌드 번호와 소스 태그](https://source.android.com/docs/setup/reference/build-numbers),
[Fastboot 설치 절차](https://source.android.com/docs/setup/test/running),
[Pixel 부트로더 롤백 안내](https://developers.google.com/android/images).


## 2026-11-26 연결 기기 점검

[기기별 점검 결과](../../artifacts/pixel-device/preflight.json)에 실제 읽은 속성과 미충족 조건을 저장했다.

| 항목 | 확인 결과 |
| --- | --- |
| 기기 | Pixel 8 Pro, husky, ARM64 |
| 설치 OS | Android 16, CP1A.260305.018, 보안 패치 2026-03-05 |
| 부트로더 | ripcurrent-16.4-14540574, 이미 unlocked |
| 현재 프로젝트 이미지 | sdk_phone64_x86_64 에뮬레이터용만 존재. husky 산출물 없음 |
| 현재 소스 | android-15.0.0_r1 / AP3A.240905.015.A2. 등록된 husky 드라이버 조합 없음 |
| 전송 경로 | adb 래퍼가 tcp:127.0.0.1:25037 서버를 사용. 이 서버에는 휴대전화 USB가 직접 보이지 않음 |
| Fastboot | 로컬 목록에 기기 없음. USB 연결 PC의 fastboot 실행 경로를 확보해야 함 |
| 프로젝트 디스크 | 점검 당시 약 46GiB 여유. 새 제품 빌드 시작 기준 180GiB 미충족 |

먼저 USB 연결 PC에서 Fastboot를 제어할 경로와 실기기 빌드 공간을 확보해야 한다.
그다음 현재 펌웨어·롤백 조건에 맞는 플랫폼/드라이버 조합을 정해 별도 소스·출력으로 빌드한다.
등록된 May 2025 드라이버 조합도 현재 Android 16 펌웨어에 대한 호환성 검토를 대신하지 않는다.
기존 에뮬레이터 이미지나 구형 부트로더를 쓰는 방식으로 우회하지 않는다.
이 점검에서는 재부팅·파티션 쓰기·데이터 초기화·캐시 삭제를 수행하지 않았다.

## ADB만 서버로 포워딩한 경우

ADB 서버의 포워딩은 Fastboot USB 연결을 전달하지 않는다. USB 연결 PC에 SSH를 열지 않아도 된다.
서버에서 실기기용 이미지를 빌드·검증한 후 파일을 그 PC로 복사하고, Fastboot는 그 PC 터미널에서 실행한다.
현재 ADB 서버 정보로 확인한 USB 연결 PC는 Linux이며 Platform-Tools 경로는 다음과 같다.

아래는 **휴대전화 USB가 연결된 PC에서** 실행하는 연결 검사다. 파티션을 쓰지 않고 끝나면 Android로 재부팅한다.
서버 터미널에서는 실행하지 않는다.

```bash
PLATFORM_TOOLS="$HOME/knowledge_externalization/experiments/01_local_externalization/cache/android-sdk/platform-tools"
"$PLATFORM_TOOLS/fastboot" --version
"$PLATFORM_TOOLS/adb" -s 38031FDJG005TQ reboot bootloader
"$PLATFORM_TOOLS/fastboot" devices -l
"$PLATFORM_TOOLS/fastboot" -s 38031FDJG005TQ getvar product
"$PLATFORM_TOOLS/fastboot" -s 38031FDJG005TQ getvar unlocked
"$PLATFORM_TOOLS/fastboot" -s 38031FDJG005TQ reboot
```

재연결까지 잠시 기다린 뒤 `devices -l`에서 해당 serial, `product: husky`, `unlocked: yes`를 확인한다.
`no permissions`가 표시되면 USB 연결 PC의 udev 권한을 설정해야 한다.
Platform-Tools가 위 경로에 없으면 [Google Platform-Tools](https://developer.android.com/tools/releases/platform-tools)의 Linux 패키지를 사용한다.
실제 플래시 명령은 호환되는 빌드·이미지 체크섬·기기 점검이 끝난 뒤 제공한다. 현재 빌드된 실기기 이미지 묶음은 없다.

## SSH를 통한 USB 호스트 제어

이후 사용자가 `ssh minjaekim` 접속을 제공했다. 해당 별칭은 서버에서 localhost:27777로 연결되며,
USB 연결 PC에서 동일한 Pixel 8 Pro를 확인했다. Fastboot 진입·`product: husky`·`unlocked: yes`와
부트로더/라디오 버전을 조회하고 Android로 복귀하는 왕복 검사를 완료했다.
[SSH Fastboot 검사 로그](../../artifacts/pixel-device/ssh-fastboot-preflight.log)를 참조한다.
이후 실제 플래시는 이미지 검증 후 이 SSH 경로의 PC에서 실행할 수 있다.

사용자 요청으로 x86 빌드 출력을 제거해 약 89GiB를 확보했다.
실기기 소스는 `android-15.0.0_r34` / `BP1A.250505.005.B1`로 별도 준비하며,
새 빌드 출력은 `/home/minjaekim/CausalityFlinger-aosp-out`로 분리한다.
[빌드 디스크 설정](aosp-build.md)과 [진행 상태](../../artifacts/pixel-device/husky-source-sync-status.json)를 참조한다.
이 태그의 드라이버 다운로드와 SHA-256 검증을 마쳤으며, 사용자가 라이선스에 명시적으로 동의한 뒤 설치를 완료했다.
[라이선스 전문](../../artifacts/pixel-device/google-husky-driver-license.txt)을 보관했다.

기존 r1 계측 패치를 r34에 이식한 결과는 `instrumentation/patches/android-15.0.0_r34/`에 따로 저장했다.
원래 에뮬레이터 소스/패치를 덮어쓰지 않았다. 버전 차이로 직접 이식한 Java 함수 3개는
계측 wrapper를 제거했을 때 upstream 함수의 토큰이 동일함을 검사했다.
최종 컴파일·부팅·기기 동작 검증은 별도로 필요하다.

```bash
python3 scripts/instrument-gui.py --verify \
  --source aosp/android-15.0.0_r34 \
  --patches instrumentation/patches/android-15.0.0_r34
```

## OS 호환성 재검토 결과

| 항목 | 연결된 기기 | 준비하던 r34 조합 |
| --- | --- | --- |
| 모델/아키텍처 | husky / ARM64 | husky / ARM64 |
| Android / API | 16 / 36 | 15 / 35 |
| 보안 패치 | 2026-03-05 | 2025-05-05 |
| 부트로더 | ripcurrent-16.4-14540574 | ripcurrent-15.3-13272266 요구 |
| Baseband | g5300i-251202-260127-B-14784800 | g5300i-241205-250127-B-12973597 요구 |

모델/아키텍처는 맞지만 드라이버 패키지가 명시한 펌웨어 버전 요구사항은 충족하지 않는다.
Vendor의 BoardConfigPartial.mk는 USE_ANDROID_INFO가 설정된 경우 해당 요구 파일을 사용한다.
다른 설정으로 생성된 board-only Fastboot 점검을 통과하더라도 실제 펌웨어 호환성이 증명되는 것은 아니다.
이 결과만으로 모든 Android 15 커스텀 이미지가 부팅 불가능하다고 단정하지 않지만,
현재 조합을 안전하게 설치할 수 있다는 근거도 없으므로 해당 경로의 소스 준비를 중단했다.

Android 16 ARM64 GSI는 검토 가능한 대안이다. Google은
[Android 16 GSI의 Pixel 8/8 Pro 검증](https://developer.android.com/about/versions/16/gsi-release-notes)을 명시한다.
이는 이 프로젝트의 커스텀 이미지 검증을 대신하지 않는다. 일치하는 소스 기준 선정·계측/앱 이식·VINTF와
파티션 검증·부팅 검사가 필요하며 현재 vendor/커널/펌웨어를 유지하는 경로로 검토한다.
현재 기기의 vendor VINTF manifest도 점검 아티팩트에 보관했다.
