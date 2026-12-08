# 이전 원형 표시 구현·검증 기록

이 문서는 커서 UI로 바꾸기 전 원형 마커·툴팁의 구현과 지연/jitter 측정 기록이다.
현재 빌드·동작·지원 범위는 [커서 가이드](cursor-visualization.md)를 따른다.

[현재 실행 계약 0.1](../interfaces/bridge-runtime.md)을 구현한 APK와 기기 테스트다.
LLM 연결 없이 실제 입력 주입과 화면 표시를 검증한다. 현재 검증 장치는 전용 AOSP Android 15
`causality-aosp-trace` 컨테이너의 `emulator-5556`이다.

## 빌드

저장소 루트에서 기존 AOSP framework 헤더와 고정 SDK 빌더를 재사용한다.
AOSP 출력·캐시를 변경하거나 삭제하지 않으며, 빠른 빌드 산출물은 `automation_bridge/build/sdk/`에 저장한다.
Soong APK는 `automation_bridge/build/`에 두어 동시에 빌드해도 서로 덮어쓰지 않는다.

```bash
bash scripts/build-automation-bridge.sh
```

앱/테스트/권한 거부 확인용 APK를 생성한다. 앱과 테스트는 AOSP platform 키로,
거부 확인용 앱은 기존 trace probe의 별도 debug 키로 서명한다.
최초에는 기존 `scripts/build-trace-probe.sh`의 fixture APK와 debug 서명 키가 필요하다.
이 빠른 빌드는 현재 Android 15 AOSP 헤더에 맞춘 개발용 빌드이며 다른 Android 버전 호환성을 검증하지 않는다.

Soong 모듈로 빌드하는 경우:

```bash
bash scripts/build-system-app.sh
```

설정 앱과 Bridge 앱/테스트를 기존 OUT_DIR·고정 이미지·빌드 잠금으로 빌드한다.
`sync-system-app.py`가 `system_app/`와 `automation_bridge/` 변경분을 AOSP에 복사하고,
제품 설정은 CausalityAgent와 CausalityAutomationBridge를 포함한다.
시스템 이미지까지 갱신하려면 기존 `start-aosp-build.sh emulator` 절차를 사용한다.
모듈 APK를 adb로 설치하는 검증과 시스템 이미지에 미리 포함해 부팅하는 배치를 구분한다.

## 실제 기기 테스트

```bash
python3 scripts/test-automation-bridge.py --sdk
# 짧은 클릭·스와이프 녹화와 화면 캡처
python3 scripts/test-automation-bridge.py --sdk --demo
# Soong으로 빌드한 APK 검증
python3 scripts/test-automation-bridge.py
```

전체 회귀 검증은 14개 테스트를 실행한다. --demo는 별도의 녹화용 instrumentation으로 클릭·스와이프 2단계를 보여주며,
모델용 캡처 제외 검증을 녹화 성공으로 대체하지 않는다. 녹화는 에뮬레이터 부하를 줄이기 위해 672×1496으로 저장한다.
스크립트는 명시된 전용 AVD에 APK를 설치하고 GUI Trace Probe 앱을 조작한다.
일반 사용자 앱이나 설정 앱의 API 키/모델 데이터를 초기화하지 않는다.
fixture의 카운터는 각 테스트에서 앱을 재시작해 0으로 만든다.
개발용 AVD의 adb root를 사용해 Bridge 소유의 테스트 캡처만 가져온다.

| 검증 | 확인하는 근거 |
| --- | --- |
| 실제 탭 | 다른 UID의 Probe 앱 counter 증가, 입력 API 접수 결과 |
| 실제 표시 위치 | UiAutomation 화면 캡처의 주입 좌표 픽셀에 원형 표시가 존재 |
| 모델용 캡처 제외 | 화면에 표시가 있는 동안 readback한 PNG에 해당 표시가 없음 |
| 스와이프 | 이동 이벤트·앱 수신, 화면 캡처의 실제 경로 픽셀 |
| 길게 누르기·키 | 유지 시간 이후 입력 수신, DPAD_DOWN에 따른 counter 변화 |
| 중복·위조 payload | 같은 행동은 counter를 다시 올리지 않음, 다른 payload는 충돌 |
| 잘못된 좌표·task·geometry·미지원 타입 | 거부되고 counter가 바뀌지 않음 |
| 외부 터치 | Probe 앱은 수신하지만 agent 표시를 생성하지 않음 |
| 취소·세션 만료 | 후속 입력 거부, 포인터/표시 정리 |
| 서비스 프로세스 재시작 | 완료 행동과 수행 불명 행동의 영속 조회, 자동 재생 없음 |
| 권한 없는 앱 | platform 서명이 다른 앱의 bindService가 SecurityException으로 거부 |

표시 검증은 onDraw 호출만으로 성공 처리하지 않고 실제 화면 픽셀을 확인한다.
fixture는 GPU 타임라인 검증을 위해 추가 프레임을 그리므로 캡처 readback이 렌더링을 방해하지 않도록 간격을 둔다.
실제 display present fence 완료를 계측했다고 해석하지 않는다.

출력은 `artifacts/automation-bridge/`의 `device-tests.log`, `device-validation.json`,
`device-trace.log`, `evidence/*.png`와 선택적인 `demo.mp4`다.
테스트용 서비스 프로세스 강제 종료는 Bridge 자신의 UID/PID만 대상으로 하며, 미확정 pointer의 테스트 정리는 별도 CANCEL 이벤트로 수행한다.
자동화 런타임이나 native trace ID 전체 연결, 요소 ID 클릭·텍스트 입력·UI 트리 수집은 후속 단계다.

## 확인한 결과

2026-11-24, AOSP Soong의 Bridge 앱/테스트 모듈 빌드, 호스트 회귀 테스트 36개,
해당 APK를 설치한 AOSP 에뮬레이터에서의 기기 테스트 14개가 통과했다.
별도의 녹화용 instrumentation에서도 클릭→스와이프 2단계 표시를 확인했다.
이번 배치는 기존 AOSP 이미지에 platform 서명 APK를 설치한 검증이다.
제품 이미지 포함 규칙은 등록했으며, 새 전체 이미지의 생성·부팅 검증과 구분한다.

- [전체 검증 기록](../../artifacts/automation-bridge/legacy-marker/validation.json)
- [기기 테스트 기록](../../artifacts/automation-bridge/legacy-marker/device-validation.json)
- [클릭·스와이프 시연 영상](../../artifacts/automation-bridge/legacy-marker/demo.mp4)
- [클릭 표시](../../artifacts/automation-bridge/legacy-marker/demo-1.png)
- [스와이프 표시](../../artifacts/automation-bridge/legacy-marker/demo-2.png)
- [표시를 제외한 모델용 캡처](../../artifacts/automation-bridge/evidence/tap-clean.png)

## 표시 지연 개선

표시 위치가 맞는 것과 입력 직후 표시되는 것은 별도로 검증한다.
현재는 DOWN 접수 직후 디스크 기록보다 먼저 표시를 요청하고, 표시 주변의 작은 창만 그린다.
세션 시작 시 보이지 않는 창에서 도형·글꼴 렌더링을 준비하고 빈 버퍼로 지운 뒤 사용한다.
동일한 종료 표시는 버퍼를 재사용하며, 주기적인 전체 화면 다시 그리기를 제거했다.

2026-11-24 동일 AOSP 에뮬레이터(1344×2992, SwiftShader)에서 실제 탭 8회·스와이프 4회를 측정했다.
측정 루프에서는 화면 캡처와 녹화를 수행하지 않았다. 단위는 ms이며, 12개 표본의 결과로 성능 보장은 아니다.

| DOWN 접수 이후 구간 | 수정 전 SDK 빌드 | 수정 후 SDK 빌드 | 최종 Soong 빌드 |
| --- | ---: | ---: | ---: |
| 표시 요청 중앙값 / 최대 | 2.12 / 115.40 | 0.12 / 0.17 | 0.13 / 8.17 |
| 메인 스레드 적용 중앙값 / 최대 | 2.59 / 115.61 | 1.51 / 52.54 | 1.57 / 12.54 |
| 첫 프레임 제출 중앙값 / 최대 | 107.57 / 1804.69 | 57.87 / 391.24 | 39.38 / 215.62 |

프레임 제출은 GPU 버퍼 제출 콜백까지의 시간이다. 실제 디스플레이에 표시되는 시각이나
영상·원격 화면 전송 지연을 포함하지 않는다. 에뮬레이터의 소프트웨어 GPU와 호스트 부하에 따른 지연은 남는다.
표시 유지 시간 약 1.8초는 읽을 수 있도록 남겨 두는 시간이며, 다음 행동의 표시를 기다리게 하지 않는다.
이전 표시의 타이머가 새 위치의 표시를 지우지 않는 회귀 테스트를 추가해, 현재 기기 테스트는 14개다.

```bash
# 기본값은 Soong APK. 같은 에뮬레이터를 쓰는 테스트/녹화와 동시에 실행하지 않는다.
python3 scripts/measure-visualizer-latency.py --label after
# SDK 경로는 --sdk를 추가한다. --label before는 수정 전 소스로 빌드했을 때만 사용한다.
```

측정·기기 테스트 스크립트는 동일 잠금을 사용해 서로의 앱 설치와 실행을 중단하지 않도록 한다.

- [수정 전 측정](../../artifacts/automation-bridge/latency-before/report.json)
- [수정 후 동일 SDK 빌드 측정](../../artifacts/automation-bridge/latency-after/sdk/report.json)
- [최종 Soong 빌드 측정](../../artifacts/automation-bridge/legacy-marker/latency-report.json)
- [측정용 instrumentation](../../automation_bridge/tests/src/com/causalityflinger/bridge/VisualizationLatency.java)

## 영상의 위치 jitter 수정

2026-11-24 지연 개선 후 녹화 영상에서 실제 위치 흔들림을 확인했다.
영상 해상도는 기기의 절반인 672×1496이며, 첫 클릭 원의 중심이 x=213에서 x=235로,
스와이프 표시도 가로 22픽셀 이동했다. 기기 좌표로는 44픽셀이다.
클릭은 약 11.9ms, 스와이프는 약 24.4ms 뒤 다음 녹화 프레임에서 올바른 위치로 돌아왔다.

원인은 작은 표시 창의 위치·크기를 바꾸면서 새 버퍼의 로컬 좌표와 창의 실제 위치가
같은 프레임에 적용되지 않은 것이다. 클릭 라벨과 스와이프 라벨의 폭 차이가 창의 왼쪽 원점을 바꾼다.
새 그림이 이전 창 원점에 잠깐 표시되면서 화면 전체 좌표가 어긋났다.
WindowManager.LayoutParams.setCanPlayMoveAnimation(false)를 설정해 창의 이동과 새 버퍼를
동일한 draw transaction에 적용하도록 수정했다. 전역 애니메이션 배율이 이미 0이어도 필요한 설정이다.
관련 Android 15 코드는 WindowState.canPlayMoveAnimation과 updateSurfacePosition의 applyWithNextDraw 분기다.

| 녹화 프레임에서의 최대 좌표 변동 | 수정 전 | 수정 후 |
| --- | ---: | ---: |
| 클릭 원 경계 | 22px (21프레임) | 0px (18프레임) |
| 스와이프 경로 경계 | 22px (21프레임) | 0px (18프레임) |

이 수치는 녹화에 포함된 프레임의 공간적 안정성이다. 화면에 제출된 모든 프레임이나 시간 간격의
균일성을 보장하는 값이 아니다. 이 영상은 화면 변화 시 프레임을 내보내는 가변 프레임 레이트이므로,
정지 구간의 긴 PTS 간격만으로 렌더링 지연·프레임 드롭을 판단하지 않는다.
스와이프 표시는 현재 전체 경로를 보여주는 정적인 안내이며, MOVE 좌표를 따라 움직이는 포인터가 아니다.

```bash
python3 scripts/test-automation-bridge.py --demo
python3 scripts/analyze-bridge-demo.py artifacts/automation-bridge/demo.mp4 \
  --output artifacts/automation-bridge/jitter-analysis/after.json --assert-stable
```

분석기는 이 데모의 고정된 화면·색·좌표 범위를 사용한다. H.264 색 변화를 허용하도록
경계 변동 2픽셀 이내를 안정으로 판정하며, 일반 앱 영상 분석기로 사용하지 않는다.

- [수정 전 영상](../../artifacts/automation-bridge/jitter-analysis/before.mp4)
- [수정 전 프레임 좌표](../../artifacts/automation-bridge/jitter-analysis/before.json)
- [수정 후 영상](../../artifacts/automation-bridge/legacy-marker/demo.mp4)
- [수정 후 프레임 좌표](../../artifacts/automation-bridge/jitter-analysis/after.json)

[프레임 비교 그림](../../artifacts/automation-bridge/jitter-analysis/tap-comparison.png)의 위 행은 수정 전, 아래 행은 수정 후이며,
각 행의 왼쪽은 첫 표시 프레임, 오른쪽은 안정된 프레임이다. 동일한 영역을 4배 확대했다.
