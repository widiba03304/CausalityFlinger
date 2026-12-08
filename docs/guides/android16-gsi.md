# Pixel 8 Pro용 Android 16 GSI

현재 연결된 husky는 Android 16 / CP1A.260305.018, ARM64, kernel 6.1.145를 사용한다.
기기의 vendor VINTF target-level은 8이며 Treble을 지원하고 부트로더는 이미 잠금 해제되어 있다.
Android 15 드라이버의 펌웨어 요구사항 불일치 후 사용자가 Android 16 경로 진행을 승인했다.
2026-11-27 수정 GSI 설치·정상 부팅과 Agent/Bridge 실기기 테스트를 완료했다.

## 최종 실기기 검증 결과

| 항목 | 결과 |
| --- | --- |
| 기기 | Pixel 8 Pro / husky / 38031FDJG005TQ |
| 실행 OS | Android 16 / API 36 / ARM64 / BP4A.251205.006 |
| 최종 이미지 SHA-256 | 10b6f230c7f7c8679592b1a57132e9fca863c302739a13e1ac6061808ce183df |
| 앱 테스트 | Agent 30개·Bridge 44개 통과 |
| 추가 입력 검사 | 계측을 켠 탭·화면 캡처 테스트 통과, 실제 trace 16개 계층 확인 |
| 전원 버튼 진입 | 주입한 POWER 키 두 번으로 현재 앱 위 프롬프트 모달 표시·포커스·화면 캡처 확인 |
| 유지한 펌웨어 | vendor CP1A.260305.018, bootloader ripcurrent-16.4-14540574, radio g5300i-251202-260127-B-14784800 |
| 데이터 | 최초 설치 시 초기화. 마지막 같은 버전의 캡처 수정 이미지 갱신은 userdata 유지 |
| 호스트 검사 | 58개 통과, 55개 계측 경계·8개 저장소 패치 재현 검사 통과 |
| 검증 범위 밖 | 클라우드 모델 실제 호출, 물리 터치 센서, Pixel 전용 추가 HAL 기능 전체 |

[최종 결과 JSON](../../artifacts/pixel-device/android16-final-validation.json),
[실기기 테스트 결과](../../artifacts/pixel-device/android16-phone-tests.json),
[프롬프트 화면](../../artifacts/pixel-device/android16-phone-prompt.png)을 참조한다.
아래 초기 실패·보완 기록과 최종 성공 결과는 이미지 해시를 기준으로 구분한다.

## 소스와 이미지 구성

| 항목 | 선택 |
| --- | --- |
| 공개 소스 태그 | android-16.0.0_r4 |
| AOSP build ID | BP4A.251205.006 |
| 제품/릴리스/변형 | aosp_arm64 / bp4a / userdebug |
| 소스 | aosp/android-16.0.0_r4 → /data2/minjaekim/CausalityFlinger/aosp/android-16.0.0_r4 |
| 출력 | aosp-out/aosp_arm64 → /home/minjaekim/CausalityFlinger-aosp-out/aosp_arm64 |
| 계측 패치 | instrumentation/patches/android-16.0.0_r4 |
| 프로브 목록 | instrumentation/probes-android16.json |
| 구성 기록 | config/android16-gsi.json |

이 태그는 기기에 설치된 Pixel 월별 빌드 번호와 동일하지 않다. GSI는 vendor 인터페이스를 통해 기기 하드웨어를 사용하므로
OS 이름만으로 호환을 판정하지 않는다. 실제 이미지의 버전/아키텍처, 기기 VINTF와의 호환성, 파티션 구성과 부팅을 검사해야 한다.
VINTF 입력에는 vendor의 XML 51개뿐 아니라 현재 활성 vendor APEX의 지문·얼굴·Wi-Fi·CAS·DRM
인터페이스 조각도 포함한다. 실제 커널 설정과 하드웨어 SKU는 artifacts/pixel-device에 별도로 보관한다.
프레임워크 APEX는 새 후보 이미지에서 확인하며, 기존 순정 시스템의 APEX로 대체하지 않는다.
소스 빌드는 보조 ARM 라이브러리도 만들지만, 현재 기기의 vendor는 ro.zygote=zygote64와
arm64-v8a만 광고한다. GSI의 core_64_bit.mk는 zygote 선택을 vendor 속성에만 기록하며,
이 설치는 vendor를 유지한다. ABI 속성도 init에서 vendor가 system보다 우선한다.
관련 속성과 CONFIG_COMPAT 확인은 device-runtime-abi.txt와 호환 검사 JSON에 보관하며, 실제 부팅 후 확인은 별도다.
Google은 [Android 16 GSI를 Pixel 8/8 Pro에서 검증](https://developer.android.com/about/versions/16/gsi-release-notes)했지만,
이 프로젝트의 수정 이미지는 별도로 검증한다.

기본 설치 대상은 system과 GSI용 vbmeta다. 현재 bootloader, radio, boot/init_boot/vendor_boot,
vendor/vendor_dlkm, dtbo와 pvmfw는 유지하는 구성이다. GSI를 위해 AVB 검증 비활성화와 userdata 초기화가 필요하다.
기존 Google 드라이버/커널을 Android 15 버전으로 교체하지 않는다.
실제 쓰기 전 이미지 체크섬·VINTF·APK 포함 여부·기기 모델/펌웨어/슬롯을 다시 검사한다.

### 최초 완성 이미지 검사와 호환 보완

2026-11-27 최초 Android 16 GSI 빌드가 완료됐으며, 실제 이미지에서 16/API 36/ARM64와 필수 APK 네 개,
계측 라이브러리·공개키를 확인했다. 이 시점의 이미지 SHA-256은
`b5c1909ea157728e526d546cd934c6733a3086b1b8493e71514da639cd3904e5`다.
검사 중 기기에 쓰거나 데이터를 지우지는 않았다.

전체 제품용 checkvintf는 Pixel 전용 HAL을 요구하는 OEM framework matrix가 GSI에 없어 unused HAL 오류를 냈다.
표준 framework/vendor 양방향·커널·deprecated HAL 검사는 유지하고, unused HAL 범위만 Android 16 VTS의
DeviceManifestTest.UnusedHals와 같이 android.*로 제한하는 별도 호스트 검사기를 만들었다.
android.se.omapi 예외와 OEM instance 이름 처리는 해당 VTS와 같고, 원래 제품용 검사 결과도 별도로 보관한다.
실제 후보는 GSI 범위에서 통과했고, 잘못된 커널 1.0.0을 전달한 음성 검사는 실패함을 확인했다.
검사기 소스 변경 diff·원본/VTS 참조 해시·실행 파일 해시는 artifacts/pixel-device/check-vintf-gsi-*에 기록한다.
이는 Pixel 전용 추가 기능의 동작 검증을 의미하지 않는다.

실제 vendor CIL 통합 컴파일에서는 memfd_file 클래스 선언이 후보 플랫폼에 없어 실패했다.
현재 커널에는 memfd_class capability가 노출되지 않고 vendor CIL도 이를 켜지 않는다.
upstream SELinux 정책의 클래스 선언과 file 공통 권한 정의만 이식하며, capability나 새 allow 규칙은 추가하지 않는다.
이 선언만 추가한 별도 검사 입력은 보존 vendor CIL과 컴파일됐으며, 실제 이미지 재빌드 후 같은 검사를 다시 수행한다.
이후 144개 작업의 증분 재빌드를 완료했고, 새 실제 이미지
`f513370c4d9703348560d49797be0a5d1253114af09bae4eff0b421a0c38fe14`의
GSI VINTF와 보존 vendor CIL 통합 컴파일도 통과했다. 정확한 이미지 해시는 검사 JSON을 기준으로 한다.
패치는 system/sepolicy를 포함한 8개 저장소에 보관하며 55개 계측 경계의 재현 검사는 통과했다.
검사 원본은 [정책 호환 기록](../../artifacts/pixel-device/android16-memfd-policy-compatibility.json),
[GSI 검사기 검증](../../artifacts/pixel-device/android16-gsi-vintf-checker-validation.json)을 참조한다.

## 현재 준비 상태

전체 소스 동기화와 원래 소스와 별도의 계측 이식을 마치고 실기기 이미지 빌드·설치를 완료했다.
[소스 진행 상태](../../artifacts/pixel-device/android16-source-sync-status.json)와
[빌드 준비 상태](../../artifacts/pixel-device/android16-preparation-status.json)를 참조한다.
패치·Java 처리 코드 보존 검증 후 증분 빌드 컨테이너를 시작했다.
빌드 상태/로그는 기존 artifacts/aosp-build-status.json과 artifacts/aosp-build-latest.log에 저장한다.

```bash
AOSP_JOBS=24 AOSP_OUTPUT_HOST_DIR=/home/minjaekim/CausalityFlinger-aosp-out AOSP_RELEASE=bp4a \
  bash scripts/start-aosp-build.sh gsi aosp/android-16.0.0_r4
```

에뮬레이터와 Android 15 실기기 소스·패치는 유지한다. x86 출력 삭제 시 보관한 공용 SDK 헤더도 유지한다.
외부 디스크의 소스와 기존 Git 객체 캐시가 컨테이너 안에서도 같은 경로로 보이도록 마운트를 고정했다.
소스·출력 디스크를 각각 감시하고 50GiB 미만이면 산출물을 보존한 채 중단한다.
현재 빌드는 CPU 24개 제한 안에서 병렬 작업 24개를 사용한다. 작업 수를 바꿀 때도 같은 출력 경로를 사용하며
이미 생성된 Ninja 그래프와 컴파일 산출물을 보존한다. 이 기록은 artifacts/pixel-device/android16-build-concurrency-adjustment.json에 남긴다.
GSI는 Soong의 aosp_system_image와 Agent/Bridge 테스트 APK, 호환 검사 도구를 명시적으로 빌드한다.
이미지에 설치되지 않는 ART 테스트 등을 추가 생성하는 droid 전체 대상은 사용하지 않는다.
같은 캐시에서 대상만 줄여 재개했으며, 의존성 명령 수는 187,844개에서 163,381개로 줄었다.
완성된 Soong system.img는 제품 출력 위치로 복사한 뒤 기존 이미지 검사·설치 절차에 전달한다.
대상 변경 기록은 artifacts/pixel-device/android16-target-scope-adjustment.json에 남긴다.

## Android 16 계측 이식

Java에서 제거된 InputEventReceiver.reportTimeline 계측은 native InputFrameMetricsObserver::notify로 옮겼다.
원래 타임라인의 하드웨어 입력 필터는 유지하며, 주입 입력이 걸러진 경우에는 그 이유를 기록한다.
이를 에이전트 입력의 실제 화면 표시 완료로 간주하지 않는다.
Surface::queueBuffer는 Android 16의 좁아진 mutex 범위를 유지하고, 그 안에서 프레임 번호를 읽는다.
SurfaceFlinger의 TransactionState 객체와 새 latch 인수를 사용하며 기존 스케줄링·버퍼 선택 코드를 보존한다.

수동 보완한 Java 함수 9개는 계측을 제외했을 때 upstream 토큰이 일치함을 확인했다.
[보존 검사](../../artifacts/pixel-device/android16-java-port-validation.json),
[패치 재현 검사](../../artifacts/pixel-device/android16-patch-export.log),
[호스트 검사](../../artifacts/pixel-device/android16-host-tests.log)를 참조한다.
실기기 컴파일·부팅·입력·모달·화면 캡처 검사는 최종 이미지에서 통과했다.

Android 16의 GSI는 직접 작성한 Soong 이미지 정의를 사용하므로 PRODUCT_PACKAGES만으로는
프로젝트 앱이 이미지에 들어가지 않는다. sync-system-app.py가 aosp_system_image의 deps에
Agent, AutomationBridge, 전원 버튼 overlay/진입 앱과 선택적 ADB 공개키 모듈을 명시한다.
반복 스테이징 시 중복 추가나 불필요한 파일 갱신이 없는지 호스트 검사로 확인했다.
Android 16 테스트 APK는 android.test.runner/base의 stubs를 참조하도록 갱신했다.
Soong의 CI 테스트 패키징이 절대 출력 경로의 호스트 파일을 기기 파일로 취급하던 부분도
기기 출력 경로 검사로 수정했다. build/make와 build/soong 패치는 같은 버전의 패치 목록에 포함한다.
InputDispatcher의 창 조회는 새 mWindowInfos.findWindowHandle을 사용하고, 감시 연결은 isFocusMonitor로 읽는다.
화면 캡처의 중첩 클래스가 Android 16에서 ScreenCaptureInternal로 이동해, Bridge의 PlatformAdapter는
Android 15 ScreenCapture와 Android 16 ScreenCaptureInternal의 메서드를 한 번 확인하고 캐시한다.
Android 15는 setCaptureSecureLayers(false)를, Android 16은 setSecureContentPolicy(REDACT)와
setProtectedContentPolicy(REDACT)를 명시한다. 두 경로 모두 보안 콘텐츠 제외와 명시적 커서/ripple surface 제외를
필수로 요구하며, 지원하지 않는 API에서는 캡처를 실패 처리한다.
캡처 도중 오류가 발생해도 HardwareBuffer를 닫도록 수명 관리도 정리했다.
[기존 API 35 개발 이미지 캡처 호환 검사](../../artifacts/pixel-device/android15-capture-compat-validation.json)에서 관련 4개 기기 테스트가 통과했으며,
최종 Android 16 실기기에서도 캡처·보안 콘텐츠 제외·커서 제외를 포함한 Bridge 44개 검사가 통과했다.
기존 에뮬레이터는 AP3A.240905.015.A2 / API 35 / VanillaIceCream으로 보고되지만 release 문자열은 14다.
이 개발 이미지의 메타데이터와 실기기용 16 / API 36 / REL 빌드 검증은 구분한다.

## 빌드 이후 검증·설치 연결

현재 승인된 기기용 후속 작업은 artifacts/pixel-device/run-android16-install.py가 담당한다.
빌드가 성공적으로 끝난 다음 실제 이미지를 별도 디스크에 읽기 전용으로 풀고,
버전·ARM64 ELF·계측 문자열·필수 APK 네 개·USB 호스트 공개키를 검사한다.
새 프레임워크 APEX와 보존할 vendor APEX의 VINTF 조각을 합쳐 실제 커널 설정/SKU와 함께 checkvintf에 전달한다.
이후 새 시스템의 SELinux CIL과 기기에서 수집한 vendor CIL을 init의 OpenSplitPolicy와 같은 옵션으로 통합 컴파일한다.
소스 init의 바이너리 정책 버전 30이 실제 커널의 최대 지원 버전 33 이하인지도 확인한다.
선택적 system_ext/product/odm 정책, vendor 버전별 mapping/compat 파일과 genfs 라벨 정책도 포함한다.
이 과정의 성공은 사용자 기기에서 부팅·동작을 확인했다는 뜻이 아니며, 다음 설치·테스트 단계와 구분한다.

scripts/flash-android16-gsi.py는 기본적으로 쓰기 없는 검사만 수행한다.
현재 기기 serial/펌웨어/슬롯, OTA snapshot 부재, 전송 후 체크섬, 복구 이미지와 기존 공개키를 재확인한다.
승인된 실행에서는 vbmeta_a를 부트로더 모드에서, system_a를 fastbootd에서 쓰고 userdata를 초기화한다.
실제 공간 부족 오류가 발생한 경우에만 stock product_a를 해제한다. 커널·vendor·모뎀·부트로더는 플래시하지 않는다.
쓰기 시도 기록이 있으면 같은 작업을 자동 반복하지 않는다. 설치 보호 검사 21개를 포함한 호스트 검사 58개가 통과했다.
파티션 공간 해제 조건은 fastbootd의 실제 resize/create 공간 부족 응답으로 제한한다.
호스트 PC의 전송 버퍼 공간 부족처럼 다른 오류가 발생했을 때는 기기 파티션을 해제하지 않는 검사도 포함한다.

후속 작업은 검사 도구와 테스트 fixture의 해시를 고정하며, 입력이 달라지거나 어느 단계가 실패하면 중단한다.
빌드가 실패해 새 빌드로 이어갈 때는 변경된 빌드를 확인한 뒤 후속 작업도 다시 시작한다.
설치 후 기존 Agent 30개/Bridge 44개 테스트, 계측을 켠 실제 입력/GUI 경로, 전원 버튼 두 번의 모달 표시와 화면 캡처를 수행한다.
클라우드 모델 호출과 물리 터치 센서 검사는 별도이며, 이 테스트만으로 통과했다고 간주하지 않는다.

진행·결과 기록은 다음 파일에 저장한다. 생성 전 파일은 아직 해당 단계에 도달하지 않은 상태다.

- artifacts/pixel-device/android16-install-workflow.json: 후속 작업 진행 상태
- artifacts/pixel-device/android16-image-inspection.json: 실제 이미지 검사
- artifacts/pixel-device/android16-vintf-check.json: 실제 vendor/커널/APEX 호환 결과
- artifacts/pixel-device/android16-sepolicy-check.json: 실제 이미지와 보존할 vendor의 통합 보안 정책 컴파일 결과
- artifacts/pixel-device/android16-flash-status.json: 쓰기 시도와 실제 부팅 결과
- artifacts/pixel-device/android16-phone-tests.json: 기기 앱 테스트·모달·trace 검사

부트로더 잠금 해제와 SSH/Fastboot 왕복 확인은 이미 끝났다. 기본 설치 과정은 USB 호스트에서 원격으로 진행한다.
예외적으로 설치 후 USB 인증 창이 나타나거나 물리 터치 센서를 확인할 때만 기기 화면에서 사용자 조작이 필요할 수 있다.

### 실기기 부팅에서 확인한 앱 패키징 보완

첫 설치에서는 SystemServer가 Agent의 START_FOREGROUND_SERVICES_FROM_BACKGROUND와 TURN_SCREEN_ON
권한 허용 목록 누락을 감지해 재시작했다. 부팅 로그는 android16-first-boot-live.log에 보관한다.
system_app/permissions/privapp-permissions-com.causalityflinger.agent.xml에 두 권한만 명시하고,
system_ext의 etc/permissions에 XML 확장자로 설치하는 prebuilt_etc를 앱 required 및 GSI deps에 포함했다.
전역 privileged permission 검사를 끄지 않으며, 실제 이미지 검사에서도 해당 경로와 두 권한을 확인한다.
파일 이름이 맞지 않는 중간 이미지는 이 검사에서 설치 전에 차단됐다.

vbmeta 적용 후 fastbootd 재연결이 기본 25초보다 오래 걸린 경우에는 실제 기기·모드·슬롯·snapshot·전송 해시를
재확인한 명시적 후속 작업만 사용했다. 앞으로 해당 모드 전환 명령은 150초까지 기다린다.
일반 설치는 여전히 이전 쓰기 기록이 있으면 자동 재시도를 거절한다.
권한 보완 설치는 진단된 이전 상태, 새 이미지 검사, 원래 펌웨어와 USB 호스트의 복구 이미지·공개키를 다시 확인한다.

권한 보완 이미지에서는 실제 정상 부팅과 Agent 30개 테스트가 확인됐다. GSI의 /system_ext는
/system/system_ext를 가리키므로 설치 위치 테스트는 canonical path를 비교한다.
실기기의 Activity 진입 애니메이션이 남아 있을 수 있어 좌표 기반 네이티브 버튼 테스트는 화면 안에서
경계가 안정된 뒤 좌표를 읽는다. 동작 중인 요소의 좌표를 무조건 허용하도록 바꾸지는 않았다.
애니메이션 비활성 테스트도 원래 설정이 없을 때 유효 배율을 복원한 뒤 설정을 삭제하도록 보완했다.
화면 캡처·접근성 요소 클릭·커서 접근 테스트에서 Android 16의 새 보안 캡처 정책 경로를 확인했다.
마지막 같은 버전의 이미지 갱신은 이전 OS/vendor 정상 부팅을 검증한 경우에만 userdata를 유지한다.

## USB 호스트와 복구 준비

Fastboot는 기존 ssh minjaekim 연결의 USB 호스트에서 serial 38031FDJG005TQ를 명시해 실행한다.
기존에 승인된 USB 호스트의 ADB 공개키만 개발 이미지에 포함한다. 개인키는 PC 밖으로 복사하지 않고 ADB 인증도 유지한다.
선택적 공개키 파일은 system_app/local/에 두고 버전 관리에서 제외한다.
Android 16 adbd auth 라이브러리는 읽기 전용 /system/etc/causality_adb_keys도 읽도록 한다.

현재 기기와 같은 CP1A.260305.018 순정 이미지를 Google의 공식 목록에서 찾아 복구용으로 준비한다.
[복구 메타데이터](../../artifacts/pixel-device/recovery-stock.json)에 공식 URL·SHA-256·검증 상태를 기록한다.
이 이미지는 복구용이며 GSI 설치 때 순정 flash-all 스크립트나 부트로더/라디오 플래시를 실행하지 않는다.

[실기기 설치 개요](pixel-device.md) · [AOSP 빌드](aosp-build.md) · [문서 안내](../README.md)
