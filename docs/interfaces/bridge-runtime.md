# AutomationBridge 실행 구현 0.2

현재 구현의 계약이다. [v1 자동화 명세](automation.md) 전체를 구현한 API는 아니며
`getProtocolInfo().protocolVersion="0.2"`로 구분한다. 현재 지원 범위만 사용해야 한다.
Bridge가 실제 입력·화면 표시·접근성 관측·요소 ID 해석을 제공한다. 모델과 네트워크는 Agent APK에 있으며 상시 AgentService는 후속 단계다.
접근성 API와 요소 클릭의 세부 계약은 [Bridge 0.2 접근성](accessibility.md)을 따른다.

## 배치와 소스

| 항목 | 현재 구현 |
| --- | --- |
| APK / Soong 모듈 | `com.causalityflinger.bridge` / `CausalityAutomationBridge` |
| 서비스 | `.AutomationBridgeService`, 같은 APK의 `:bridge` 프로세스 |
| 호출 인터페이스 | `com.causalityflinger.bridge.api.IAutomationBridge` typed AIDL |
| 입력 / 원장 / 표시 | 직렬 worker / 자체 UID의 CE SQLite / 같은 프로세스의 메인 UI 스레드 |
| 입력 구현 | InputManager의 실제 MotionEvent/KeyEvent 주입. 대상 UID를 지정해 다른 앱으로 입력이 바뀌는 것을 제한 |
| 표시 구현 | ActionVisualizer의 별도 창, NOT_TOUCHABLE / NOT_FOCUSABLE / TRUSTED_OVERLAY |
| 화면 관측 | WindowManager 화면 캡처, 표시 SurfaceControl 제외, PNG read-only FD |

원본 코드는 `automation_bridge/`에 있다.
[AIDL](../../automation_bridge/api/com/causalityflinger/bridge/api/IAutomationBridge.aidl),
[서비스](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java),
[시각화](../../automation_bridge/src/com/causalityflinger/bridge/ActionVisualizer.java),
[입력·캡처](../../automation_bridge/src/com/causalityflinger/bridge/PlatformAdapter.java),
[원장](../../automation_bridge/src/com/causalityflinger/bridge/ActionLedger.java)을 참조한다.

Android 15 AOSP의 platform API를 사용한다. platform 서명이 필요하며, 네트워크나 LLM을 호출하지 않는다.
서비스 접근은 `com.causalityflinger.permission.AUTOMATE_UI` signature 권한으로 제한한다.
각 Binder 메서드에서도 실제 호출 UID를 검사해 같은 사용자 범위의 Agent UID와 자체 UID만 허용한다.
Agent가 연결할 때는 해당 uses-permission을 선언해야 한다. 일반 앱이 인텐트/방송으로 입력을 지시하는 경로는 없다.

## 실제 API

| 메서드 | 결과 / callback | 의미 |
| --- | --- | --- |
| getProtocolInfo | BridgeInfo | 0.2 버전·접근성 연결·지원 action·제외 캡처 지원·서비스 PID |
| getForegroundState | ForegroundState | 현재 앱·UID·task·사용자·화면 크기·회전·boot count |
| openSession(SessionRequest, listener) | onSession(SessionResult) / onFailed | 허용 패키지와 세션을 영속 접수하고 표시 창 준비 |
| submitAction(ActionRequest, listener) | onAccepted → onCompleted / onFailed | 행동 예약, 검증, 입력 주입, 실제 입력 시퀀스 결과 |
| getAction(sessionId, actionId) | ActionResult 또는 null | 해당 호출자 소유의 원장 조회 |
| closeSession(sessionId, listener) | onClosed / onFailed | 새 행동 중단, 진행 중 포인터 정리, 표시 제거 |
| capture(CaptureRequest, listener) | onCapture(CaptureResult) / onFailed | 허용된 현재 앱의 PNG를 FD로 전달 |
| observe(ObservationRequest, listener) | onObservation(UiObservation) / onFailed | 실제 접근성 요소·창/화면 메타데이터·커서 제외 PNG |
| getVisualizationState | VisualizationState | action ID·누름 상태·현재 좌표·입력 샘플/그리기/첫 프레임 제출 시각 |

getForegroundState/getAction 등 작은 조회를 제외한 작업은 비동기이며, 입력과 캡처를 Binder/UI 스레드에서 수행하지 않는다.
openSession과 submitAction의 자료형은 같은 디렉터리의 `.aidl` 파일이 기준이다.
공개 v1 JSON Schema의 타입·필드 이름으로 이 0.2 Binder를 호출하면 안 된다.

SessionRequest는 taskId/sessionId/requestId, allowedPackages, userId/displayId, timeoutMs를 가진다.
동시에 활성 세션 하나, 기본 화면 0, 서비스와 같은 사용자만 지원한다. 세션 상한은 300초다.
같은 세션의 재접속은 정책이 일치해야 하며 만료 시각을 연장하지 않는다.

ActionRequest는 session/action/request/observation ID, 예상 앱·task·화면 크기·회전,
stepIndex, type, 좌표·끝 좌표·유지 시간 또는 keyCode, timeoutMs를 가진다.
전체 요청 대기 시간도 행동 예산에 포함하며, 입력 대기 큐는 최대 32개다.

## 지원 범위와 결과 의미

| 행동 | 현재 지원 |
| --- | --- |
| TAP | 유한한 화면 내 logical 좌표. 1~250ms 유지 |
| LONG_PRESS | 500~2,000ms 유지 |
| SWIPE | 시작·끝 좌표, 최대 2,000ms, 이동 이벤트 및 끝점 전달 |
| KEY / BACK | 허용 목록의 Android 키. KEY의 임의 코드와 HOME은 지원하지 않음 |
| CLICK_ELEMENT | 현재 관측의 요소 ID를 Bridge에서 재검증하고 위치를 계산해 실제 탭. 모델/요청의 좌표는 무시 |
| UI_TREE | observe에서 지원. 활성 창의 제한된 접근성 트리와 PNG를 함께 반환 |
| TYPE_TEXT / PINCH / DRAG / DOUBLE_TAP / 별도 SCROLL | 미구현, UNSUPPORTED |

좌표 TAP 등 기존 행동은 앱 패키지·task·UID·화면 geometry를 재검증한다.
CLICK_ELEMENT는 추가로 관측 lease·활성 창·현재 요소 fingerprint·가려짐을 검사한다.
기존 좌표 행동의 observationId를 요소 관측 검증으로 소급 해석하지 않는다. 전체 v1의 모든 관측/행동 계약을 구현한 것은 아니다.

ActionResult의 COMPLETED는 입력 API가 시퀀스를 접수했다는 의미다.
앱 처리 완료·프레임 표시 완료·사용자 목표 달성을 뜻하지 않는다.
앱의 실제 수신은 테스트 fixture의 counter 등 별도 근거로 확인한다.

SQLite에 action ID와 payload hash를 입력 전에 기록하고, 동일 행동 재요청은 원래 결과를 반환한다.
다른 payload의 ID 재사용은 IDEMPOTENCY_CONFLICT다. 미확정 DISPATCHING/DISPATCHED는
서비스 프로세스 재시작 후 EXECUTION_UNKNOWN으로 남기고 자동 재생하지 않는다.
프로세스가 입력 중 죽으면 이미 전달한 DOWN 등을 되돌릴 수 있다고 주장하지 않는다.

## 표시와 깨끗한 캡처

포인터 행동은 이전 커서 위치가 있으면 APPROACHING으로 180~600ms 이동한다. 이동 중 pressed=false, inputMonotonicNs=0이며 실제 입력을 주입하지 않는다.
도착 후 PREVIEW 목적지 버퍼 제출을 확인하고 240ms 대기한 다음 실제 DOWN을 전달한다. 첫 표시에는 이전 위치 없이 해당 위치에서 fade in한다.
대기는 timeout에 포함하며 취소·만료·잠금·기한 초과를 확인한다. 이동/목적지 버퍼 준비가 3초 안에 끝나지 않으면 입력하지 않는다.
대기 후 대상 앱/task/geometry를 재검증한다. KEY/BACK은 이 단계를 거치지 않는다.
실제 DOWN 접수 직후 디스크 기록보다 먼저 누름 상태를 발행한다. 커서 끝이 logical 입력 좌표다.
툴팁·단계 라벨·고정 원·미리 그리는 경로는 없다. 입체적인 본체가 누르면 내려앉고 놓으면 복원되며,
넓은 그림자와 작은 접촉 그림자를 전환한다. 실제 UP 후에는 고정 좌표에 ripple을 약 1.7초 남긴다. 커서 끝은 고정하며 이 변형이 입력 좌표를 바꾸지 않는다.
SWIPE의 각 MOVE가 실제로 접수된 뒤 그 좌표를 전달한다. Choreographer에서 최신 샘플을 합쳐
누른 커서를 움직이며, 입력을 기다리게 하거나 종료 후 가상의 드래그를 재생하지 않는다.
커서는 첫 포인터 행동 이후 세션 동안 남는다. KEY/BACK은 가짜 화면 좌표나 클릭을 만들지 않는다.
시스템 애니메이션 제거 설정에서는 크기·퍼짐 효과 대신 눌림 색을 사용한다.

표시 창 크기 80×80dp와 local hotspot을 고정하고, setCanPlayMoveAnimation(false)를 사용한다.
첫 커서 버퍼가 제출된 뒤 240ms fade in, 세션 닫기는 160ms fade out이다.
Fade는 SurfaceControl alpha로 수행하며 추가 커서 버퍼 제출을 기다리지 않는다.
원장/입력 종료는 즉시 처리하고 onClosed는 fade와 창 제거 후 전달한다. 새 세션이 먼저 준비되면 이전 창을 제거하면서 해당 콜백도 완료한다. HIDING 동안은 visible=true일 수 있지만 새 입력을 받지 않는다.
새 세션 준비는 이전 fade/창을 먼저 정리한다. 화면 꺼짐·사용자 전환·회전·서비스 종료는 즉시 제거한다.
세션 준비 시 보이지 않게 도형을 렌더링하고 빈 버퍼로 지운 뒤 창의 opacity를 복원한다.
세션을 닫고 바로 다시 열어도 메인 스레드에서 이전 창을 제거한 뒤 새 창을 준비한다.
회전·화면 꺼짐·사용자 변경·취소·종료 시 커서를 정리한다. 입력 중에는 그리기를 기다리지 않는다.
새 action의 generation과 이동 샘플 시각으로 이전 프레임·콜백·샘플이 현재 커서를 바꾸지 않게 한다.
커서 창은 NOT_TOUCHABLE/NOT_FOCUSABLE이며, 기본 화면 0의 일반 앱에 같은 방식으로 표시한다.
다만 표시 레이어와 입력 대상 UID 정책 때문에 모든 시스템 화면을 지원하는 것은 아니다.
런처 배경의 wallpaper 동시 전달이나 IME 창처럼 UID가 다른 대상은 TARGET_CHANGED로 구분한다.
입력 API 호출 이후의 실패는 보수적으로 EXECUTION_UNKNOWN을 유지하며 자동 재생하지 않는다.
현재 권한에서 overlay-hide 예외와 FLAG_SECURE의 차이 등은 [커서 가이드](../guides/cursor-visualization.md#어디서-동작하는가)를 참조한다.

CaptureRequest.includeVisualization=false가 모델용 기본값이다.
커서와 모든 활성 ripple 창의 SurfaceControl을 제외하므로 사람이 보고 있는 표시를 숨기지 않고 캡처할 수 있다.
CaptureResult.overlayVisibleDuringCapture는 실제 readback 전후에 같은 action의 visible 상태가 유지됐는지 나타낸다.
PNG 압축이나 전송 후 자연스럽게 표시가 사라지는 것과 캡처 시점의 제외를 구분한다.
캡처 시 현재 foreground 패키지도 세션 허용 범위인지 검사하며, secure 콘텐츠 캡처를 켜지 않는다.

CausalityBridge 태그의 schema=bridge0.1 로그에 action/visual 이벤트, session_id/action_id,
상태·좌표·DEVICE_MONOTONIC 시각을 남긴다. DOWN_ACCEPTED와 ENQUEUED/APPLIED/DRAWN/COMMITTED 단계로
입력 접수→표시 요청→메인 스레드 적용→CPU 그리기→프레임 제출 시간을 구분한다.
MOVE_ACCEPTED와 POINTER_MOVED로 실제 접수 샘플과 표시 적용 샘플을 구분한다.
PREVIEW_REQUESTED / APPROACH_STARTED / APPROACH_POSITION / APPROACH_ARRIVED / PREVIEW_COMMITTED / RIPPLE_STARTED도 같은 action_id로 기록한다.
VisualizationState.previewCommittedMonotonicNs는 PREVIEW 프레임 제출 시각이다.
rippleCount와 rippleX/Y, lastRippleMonotonicNs는 활성 개수와 마지막 ripple 정보를 나타낸다.
approachStartedMonotonicNs와 arrivalMonotonicNs는 표시 이동 시작/도착 논리 시각이다. x/y는 이동 중 현재 표시 위치다.
APPROACHING, PREVIEW와 NOT_INJECTED는 실제 입력 접수 전이며 pressed=false, inputMonotonicNs=0이다.
VisualizationState.pressed/actionType/inputMonotonicNs를 제공하며, 스냅샷은 새 객체로 교체한다.
VisualizationState.firstFrameCommittedMonotonicNs는 첫 프레임 제출 콜백 시각이며,
실제 패널 표시 완료 시각을 뜻하지 않는다. 기존 CausalityGUI 로그와는 별도다.
행동 로그와 native 입력 ID/프레임 ID 사이의 완전한 인과 연결은 아직 구현하지 않았다.

빌드·실기 검증·캡처 예제는 [커서 실행 가이드](../guides/cursor-visualization.md)를 따른다.
