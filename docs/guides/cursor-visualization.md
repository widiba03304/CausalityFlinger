# 종이비행기 형태의 ActionVisualizer

AutomationBridge 0.2의 현재 화면 표시다. 기본 화면의 일반 앱 위에 작은 종이비행기 형태의 표시를 띄운다.
[이전 원형 마커·툴팁의 지연 및 jitter 검증](automation-bridge.md)은 이전 UI의 기록이다.
API와 실행 의미는 [Bridge 계약](../interfaces/bridge-runtime.md)을 따른다.

## 표현과 입력 연결

현재 동작은 cursor-v10-approach다. 꼬리·중앙 선 없는 둥근 종이비행기 형태를 유지하고,
사용자가 선호한 기존 청회색 본체와 눌림 시 청록색 팔레트를 복원하고, 0.65dp의 밝은 윤곽선을 사용한다.
이후 모양·효과 개선에서도 이 팔레트를 유지한다. 어두운 바닥면을 따로 그리던 두께 표현은 제거하고,
부드러운 접촉 그림자와 연한 청색 ambient glow로 높이를 표현한다. 실제로 누르면 청록색으로 바뀌며 낮아진다.
각도·크기 변형의 원점은 실제 입력 좌표에 고정한다.

| 단계 | 표현과 시간 |
| --- | --- |
| 첫 표시 | 이전 위치가 없으면 클릭 위치에서 240ms fade in |
| APPROACHING | 이전 표시 위치에서 목적지까지 180~600ms 동안 부드럽게 이동. 실제 터치는 주입하지 않음 |
| PREVIEW | 목적지에 도착한 버퍼 제출 후 240ms 대기하고 대상 앱을 재검증한 뒤 실제 DOWN 전달 |
| DOWN | 접수된 터치와 함께 90ms에 걸쳐 눌리고 그림자가 좁아짐 |
| UP | 본체는 180ms 동안 복원. 해당 좌표에 70ms fade in으로 ripple 시작 |
| Ripple | 1.5dp의 민트색 한 겹 링이 약 600ms 동안 6→28dp로 퍼짐. 첫 300ms는 또렷하게 유지한 뒤 작은 접촉점과 함께 총 1.7초 동안 사라짐 |
| 세션 닫기 | 커서와 남은 ripple이 160ms 동안 fade out한 뒤 창 제거 |

Ripple은 같은 반지름의 어두운 대비선 3.2dp와 밝은 중심선 1.5dp를 겹쳐 밝은 배경에서도 읽히게 하며, 별도 이중 원은 그리지 않는다.
기존의 굵은 흰 테두리·검은 바닥면·강한 민트 glow·안쪽 보조 링은 사용하지 않는다.
정지 상태의 반복·둥둥 떠다니는 애니메이션은 없다. 색·투명도·반지름만 짧게 바뀐다.
[현재 기기 검증](../../artifacts/automation-bridge/validation.json)에서 APK와 근거 파일을 연결한다.

선행 표시는 실제 입력이 아니다. PREVIEW는 pressed=false, inputMonotonicNs=0이며,
대기와 프레임 제출 시간을 행동 timeout에 포함한다. 대기 중 취소·잠금·기한 초과를 확인하고
입력 직전에 대상 앱/task/geometry를 다시 검사한다. 이동/목적지 버퍼가 3초 내 준비되지 않으면 입력하지 않는다.
거부된 입력은 새 눌림이나 ripple을 만들지 않는다. KEY/BACK은 가짜 포인터 클릭을 만들지 않는다.

이동 시간은 거리(dp)에 따라 min(600, 180 + 0.6×거리)ms이며 smoothstep으로 시작과 끝을 감속한다.
표시용 APPROACHING 좌표와 실제 입력 좌표는 구분한다. x/y는 이동 중 현재 표시 위치, arrivalMonotonicNs는 목적지에 도착한 논리 시각이다.
approachStartedMonotonicNs는 이동 시작 시각이고, previewCommittedMonotonicNs는 목적지 버퍼가 제출된 시각이다.
키 입력은 커서 위치를 만들지 않으며 다음 포인터 행동은 마지막 표시 위치에서 출발한다. 같은 지점 반복 입력은 불필요한 이동을 만들지 않는다.
이동 중 취소·기한 초과·대상 변경은 실제 DOWN 없이 종료한다. 애니메이션 제거 설정에서는 목적지로 즉시 전환한다.

LONG_PRESS는 실제 DOWN~UP 동안 누른 상태를 유지한다. SWIPE는 접수된 MOVE 좌표만 프레임 단위로 합쳐 표시하고,
UP 끝점에서 놓는다. DOWN 이후 입력 worker는 그리기를 기다리지 않는다.
미래 좌표를 예측하거나 입력 종료 후 가상의 드래그를 재생하지 않으며, 커서를 움직이려고 별도 입력을 주입하지 않는다.

커서는 첫 포인터 행동 이후 세션 동안 남는다. 고정 80×80dp 창과 local hotspot을 유지하고,
setCanPlayMoveAnimation(false)로 창 이동 보간을 막는다. Fade는 SurfaceControl 레이어의 투명도만 바꾸고 창의 위치·크기는 바꾸지 않는다.
등장은 첫 커서 버퍼의 제출 이후 시작하며, fade 동안 동일한 버퍼를 재사용해 HWUI 재그리기를 기다리지 않는다.
Ripple은 고정된 클릭 좌표의 독립된 96×96dp 터치 불가 창이며 최대 6개를 유지한다.
새 행동으로 커서가 움직여도 이전 ripple은 원래 좌표에 남는다.

그림자와 glow는 세션 준비 때 소프트웨어 Canvas로 한 번씩 만들고 이후 텍스처 투명도만 섞는다.
프레임마다 blur를 다시 계산하지 않는다. 세션을 닫고 바로 열면 이전 fade와 창을 메인 스레드에서 정리한 뒤 새 세션을 준비한다.
closeSession의 onClosed는 fade와 창 제거가 끝난 뒤 전달해, 클라이언트가 바로 연결을 해제해도 퇴장 효과가 잘리지 않게 한다.
화면 꺼짐·사용자 전환·회전·서비스 종료에는 fade를 기다리지 않고 즉시 제거한다.

시스템의 애니메이션 제거 설정에서는 등장·퇴장 fade와 시간에 따른 본체 변형을 즉시 상태 전환으로 대체한다.
Ripple은 고정 크기 링과 접촉점의 페이드로 확인시킨다. 입력 좌표·눌림 상태·캡처 제외 규칙은 동일하다.

## 어디서 동작하는가

특정 앱 SDK나 앱 코드에 의존하지 않는다. 세션의 allowedPackages에 포함된 일반 앱을 바꿔서 사용할 수 있다. 커서 표시 자체는 앱 전환 후에도 같은 별도 창으로 유지된다.
단, **커서가 보이는 범위와 Bridge가 입력을 허용하는 범위는 별개**다.

| 화면/조건 | 커서 표시 | 현재 입력 또는 관측의 제한 |
| --- | --- | --- |
| 일반 앱·설정의 Activity | 같은 오버레이 방식 | 세션 허용 패키지와 현재 앱·task·UID·화면 geometry가 일치해야 함 |
| AOSP 런처 | 다른 앱에서 남은 커서도 런처 위에 표시됨 | 빈 배경 좌표 터치는 별도 wallpaper UID로도 전달되어 현재 targeted input이 거부되는 사례를 재현 |
| 일반 앱의 자체 Dialog·WebView·SurfaceView | 앱 영역 위에 표시 가능 | 앱에 들어간 입력의 성공은 별도 확인 필요. 요소 관측·ID 클릭은 앱이 노출한 접근성 노드 범위에서 지원 |
| 소프트 키보드 | NOT_FOCUSABLE로 IME와 독립 배치. 일반 단일 창에서는 위에 표시 가능 | IME는 다른 UID다. 앱 UID를 대상으로 한 좌표 입력으로 키보드까지 클릭할 수 없음 |
| 상태 표시줄·알림창·내비게이션 등 SystemUI | 더 높은 시스템 창에 가려질 수 있음 | foreground Activity와 실제 입력 대상 UID가 달라 현재 앱 대상 입력이 거부될 수 있음 |
| setHideOverlayWindows(true)인 앱 | 현재 AOSP Bridge는 INTERNAL_SYSTEM_WINDOW 권한 예외로 표시 가능 | 일반 오버레이 앱과 동작이 다름. OEM 변경이나 다른 권한 배치까지 보장하지 않음 |
| FLAG_SECURE / 보호된 콘텐츠 | 이 플래그만으로 별도 커서를 숨기지 않음 | 모델용 캡처에서 보호 앱의 픽셀은 검게 제외될 수 있음. 내용을 보고 자동화할 수 있다는 뜻이 아님 |
| 잠금 화면·화면 꺼짐 | 세션 취소·제거 또는 입력 거부 | readyUser의 interactive/keyguard 검사 |
| 다른 사용자·업무 프로필·보조 화면·가상 화면 | 현재 지원하지 않음 | 같은 사용자와 displayId=0만 지원 |
| 부팅 전·서비스 중단·회전/구성 변경 | 창이 없거나 제거됨 | 서비스와 세션 재준비 필요. recovery/bootloader는 Android 서비스 밖임 |

커서 창은 TYPE_APPLICATION_OVERLAY이며, 모든 시스템 창 위에 뜨는 최상위 하드웨어 커서가 아니다.
NOT_TOUCHABLE / NOT_FOCUSABLE로 터치를 가로채거나 앱 포커스를 가져가지 않는다.
TRUSTED_OVERLAY와 INTERNAL_SYSTEM_WINDOW는 현재 platform 서명 배치의 권한이다.
이를 근거로 모든 제조사의 보안 화면을 지원한다고 주장하지 않는다.

근거는 현재 AOSP의 [창 레이어 정책](../../aosp/android-15.0.0_r1/frameworks/base/services/core/java/com/android/server/policy/WindowManagerPolicy.java),
[오버레이 숨김 예외](../../aosp/android-15.0.0_r1/frameworks/base/services/core/java/com/android/server/wm/WindowState.java),
[창 플래그의 IME 규칙](../../aosp/android-15.0.0_r1/frameworks/base/core/java/android/view/WindowManager.java),
[대상 UID 입력 어댑터](../../automation_bridge/src/com/causalityflinger/bridge/PlatformAdapter.java),
[세션 검증](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java)이다.

## 캡처·상태·로그

모델용 캡처의 기본값 includeVisualization=false는 커서와 활성 ripple 창 모두의 SurfaceControl을 제외한다.
화면에 커서가 남아 있는 동안에도 커서 없는 이미지를 얻는다. 보안 콘텐츠 캡처는 활성화하지 않는다.

VisualizationState.x/y는 최신 표시 적용 좌표이며, pressed는 입력의 누름 상태다.
actionType과 inputMonotonicNs를 추가했다. 스냅샷은 발행 후 변경하지 않고 새 객체로 교체한다.
previewCommittedMonotonicNs는 PREVIEW의 첫 프레임 제출 시각이다. firstFrameCommittedMonotonicNs는 실제 입력 이후 첫 프레임의 제출 시각으로 별개다.
rippleCount와 rippleX/Y, lastRippleMonotonicNs는 활성 개수와 마지막 ripple의 좌표·생성 시각이다.
visible은 커서를 표시하도록 요청한 논리 상태이며, 다른 창에 가려지지 않았다는 증거는 아니다.
lastDrawMonotonicNs와 firstFrameCommittedMonotonicNs도 실제 패널 표시 완료 시각은 아니다.

CausalityBridge의 action/MOVE_ACCEPTED는 주입이 접수된 좌표,
visual/POINTER_MOVED는 표시 프레임에 적용한 최신 좌표다. 둘을 action_id로 연결할 수 있다.
서비스 내부의 디스크 기록·렌더링과 독립적으로 입력을 접수하고, 중복 행동은 다시 주입하지 않는다.

## 빌드·검증

```bash
# 빠른 개발 빌드: 기존 framework header 사용, 기존 AOSP 출력·캐시 유지
bash scripts/build-automation-bridge.sh
python3 scripts/test-automation-bridge.py --sdk

# 외형만 변경했을 때: 실제 탭/깨끗한 캡처, 길게 누름, 중간 드래그 좌표 확인
python3 scripts/test-automation-bridge.py --visual-only

# 제품에 포함되는 Soong 모듈 빌드와 검증
bash scripts/build-system-app.sh
python3 scripts/test-automation-bridge.py

# 시스템 애니메이션은 녹화 동안만 켜고 이전 설정으로 복원
python3 scripts/test-automation-bridge.py --demo --animations
# 이동 후 탭, 길게 누름, 다방향 스와이프, 키, 네이티브 대화상자/BACK의 10단계
python3 scripts/test-automation-bridge.py --showcase --animations
```

기기 테스트는 기존 33개에 접근성 검사 11개를 더한 44개다. 선행 표시와 실제 입력의 시각 순서, PREVIEW 중 취소 시 무입력,
이전 클릭 위치에 고정된 ripple과 캡처 제외를 포함한다. 실제 네이티브 버튼·대화상자·텍스트 편집 키와 가로/세로 스크롤도 검사한다. 실제 다른 UID 앱의 입력 수신, 커서 좌표·중간 드래그 샘플·눌림/해제,
모델 캡처 제외, 중복·취소·재시작, 런처/설정 전환, overlay-hide/secure 창, IME 표시와 대상 UID 제한을 검사한다.
Bridge 앱과 계측 테스트 APK는 platform 서명이며, 외부 테스트 fixture APK는 일반 debug 서명이다.
서명 없는 앱이 Bridge를 호출할 수 없다는 기존 검증도 유지한다.
테스트·녹화·지연 측정은 기본적으로 SDK/Soong 중 최신 Bridge APK 묶음을 선택한다.
--sdk는 SDK 묶음을 명시적으로 선택한다.

동일 에뮬레이터 테스트·녹화·지연 측정은 같은 잠금을 사용한다.
기존 analyze-cursor-demo.py는 ripple을 도입하기 전 cursor-v6의 고정 fixture용이다.
독립된 ripple의 밝은 링과 커서 끝을 구분하지 않으므로 현재 영상의 수치 검증에 사용하지 않는다.
현재 순서와 좌표는 기기 테스트의 커밋/입력 시각·실제 입력 수신·이전 위치의 ripple 픽셀·캡처 제외로 검증한다.
원형 마커용 analyze-bridge-demo.py와 혼용하지 않는다.

런처/IME의 대상 UID 불일치는 TARGET_CHANGED로 구분하고, 이미 입력 API를 호출한 경우
보수적으로 EXECUTION_UNKNOWN을 유지한다. 이 경우 커서의 새 클릭 피드백을 만들거나 입력을 자동 재전송하지 않는다.
AOSP InputDispatcher는 wallpaper 등 함께 전달될 창의 UID도 검사한다. 임의 UID 입력으로 제한을 우회하지 않는다.

- [최종 검증 기록](../../artifacts/automation-bridge/validation.json)
- [현재 전체 44개 기기 테스트 결과](../../artifacts/automation-bridge/device-validation.json)
- [행동별 검증표와 실제 수신 근거](action-test-matrix.md)
- [커서 시연 영상](../../artifacts/automation-bridge/demo.mp4)

## 최종 확인 결과

2026-11-26, Bridge 0.2의 전체 기기 테스트 44개가 통과했다. 제품 APK의 커서 외형은 cursor-v10-approach를 유지한다.
요소 ID 기반 입력도 기존 커서 이동·누름·ripple을 사용한다. [수정하지 않은 설정 앱의 LLM 시연](accessibility-agent.md)에서 두 단계의 요소 선택·실제 입력·새 접근성 관측을 확인했다.
아래 11월 25일의 33개/10단계 기록은 이전 APK의 검증 이력이다.

2026-11-25, cursor-v10-approach를 Android 15 AOSP 에뮬레이터에 설치했다.
이전 위치에서 누르지 않은 채 이동하고, 도착 후 실제 클릭한다. 기존 청회색/눌림 청록색,
둥근 형태·그림자·glow·고정 ripple·등장/퇴장 fade는 유지했다.

기기 테스트를 19개에서 33개로 확장했다. 8방향 스와이프·미세 스와이프·길게 누름 시간 경계·
12개 비-BACK 키·실제 네이티브 버튼·텍스트 편집 키·대화상자/BACK·가로/세로 실제 스크롤과
이동 중 취소/기한 초과/대상 변경, 애니메이션 제거 설정을 포함해 전체 통과했다.
호스트 테스트 36개, 클릭/스와이프 2단계 녹화와 다종 행동 10단계 녹화도 통과했다.
수신 앱의 좌표·DOWN/MOVE/UP·키·scroll offset과 실제 화면을 근거로 검사했다.
녹화 프레임 분석은 이전 지점과 목적지 사이에 누르지 않은 커서의 여러 중간 위치가 있음을 별도로 확인한다.
자세한 검증 항목과 한계는 [행동 검증표](action-test-matrix.md)에 있다.

기존 AOSP framework header를 사용하는 platform 서명 APK 개발 빌드로 검증하고 원본 소스를 AOSP에 동기화했다.
시스템 이미지 전체 재빌드·실물 핸드셋 검증은 포함하지 않으며 기존 빌드 출력과 캐시는 유지했다.

- [이동 후 클릭·스와이프 영상](../../artifacts/automation-bridge/demo.mp4)
- [10단계 동작 영상](../../artifacts/automation-bridge/showcase.mp4)
- [녹화 프레임의 중간 이동 분석](../../artifacts/automation-bridge/approach/motion-analysis.json)
- [현재 검증 기록](../../artifacts/automation-bridge/validation.json)
