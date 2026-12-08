# Android 서비스·플랫폼 바인딩 v1

상태: 아래 표는 v1 목표 배치다. [설정 Activity](settings.md)와 Bridge 서비스/AIDL의
[0.1 구현](bridge-runtime.md)이 있으며, AgentService/LocalInferenceService는 아직 없다.
[아키텍처](../architecture.md), [공통 규격](common.md)의 논리 계약을 Android에 매핑한다.

## 서비스 연결

| 제공자 | 명시적 서비스 컴포넌트 | 인터페이스 | 연결 허용자 |
| --- | --- | --- | --- |
| Agent APK | `com.causalityflinger.agent/.AgentService` | `com.causalityflinger.agent.api.IAgentControl` | 승인된 Controller UID, Bootstrap |
| Bridge APK | `com.causalityflinger.bridge/.AutomationBridgeService` | `com.causalityflinger.bridge.api.IAutomationBridge` | Agent UID |
| Agent APK `:inference` | `com.causalityflinger.agent/.LocalInferenceService` | `com.causalityflinger.agent.api.IInferenceService` | 동일 UID, exported=false |

Agent 제어는 `com.causalityflinger.permission.CONTROL_AGENT`, Bridge는
`com.causalityflinger.permission.AUTOMATE_UI` signature 권한을 선언한다.
같은 platform 서명만으로 모든 시스템앱을 허용하지 않는다. 각 엔드포인트는 별도 UID/패키지 허용 목록도 검사한다.
공유 system UID를 사용하지 않는다. 서비스 연결 대상은 intent action 검색이 아닌 ComponentName으로 고정한다.
Bootstrap에는 태스크/입력 실행 권한을 자동 부여하지 않는다. 연결 유지와 readiness 조회만 허용한다.

연결 직후 `getProtocolInfo()`로 `{major,minor,service_kind,capabilities}`를 조회한다.
readiness는 `READY/USER_LOCKED/DEPENDENCY_UNAVAILABLE/STOPPING`과 공통 Error 또는 null을 반환한다.
준비되지 않은 서비스를 바인딩할 수는 있지만 태스크/행동 접수는 거부한다. 제어 메서드는 [제어 계약](control.md),
Bridge 메서드는 [자동화 계약](automation.md), 추론 메서드는 [모델 계약](inference.md)을 그대로 구현한다.

## callback과 큰 데이터

`submitTask/openSession/submitCapture/submitAction/submitInference`는 worker에 넘기는 oneway 제출이다.
각 API의 typed listener가 `onAccepted(해당 Receipt)`, `onCompleted(해당 Result)`, `onFailed(Error)`를 제공한다.
태스크의 진행은 별도 ITaskListener 이벤트로 전달한다. Binder 스레드가 모델/캡처 완료를 기다리지 않는다.
Receipt 이후 오류에도 operation_id를 보존한다. 접수 응답 유실은 동일 request_id로 조회/재제출해 복구한다.

read-only FD 전송에는 `ArtifactAttachment={ref:ArtifactRef,fd:ParcelFileDescriptor}`를 사용한다.
Ref의 `(location,store_id,artifact_id)`와 첨부 바이트의 sha256/byte_length가 모두 일치해야 한다.
이미지는 이미지 ref+attachment로, 큰 UI 트리/DecisionRequest/Observation은 `application/json` ref+attachment로 보낸다.
해당 JSON은 [스키마의 명명된 타입](../schemas/interface-v1.schema.json)을 검증한다.
64 KiB 이하 제어 DTO에는 `payload_type`, `payload_ref`, 별도 이미지 attachment 목록만 담을 수 있다.
이는 논리 DTO의 직렬화 방식이며 동일 내용을 inline과 FD 양쪽에 넣어 충돌시키지 않는다.
완료 listener가 죽어도 원장·artifact를 보존하므로 getTask/getAction/getInference로 복구한다.

## Bridge → Android 플랫폼

별도 priv-app이라는 이유만으로 다른 앱의 UI 트리 접근·입력·캡처 권한이 모두 생기지는 않는다.
v1 구현은 아래 어댑터를 사용하고, 실제 연결/권한이 확인된 기능만 SessionReceipt에 광고한다.

| 기능 | v1 연결 방식 | 부재/실패 의미 |
| --- | --- | --- |
| UI 트리·요소 상태 | Bridge APK의 AccessibilityService, 사용자별 활성화·연결, canRetrieveWindowContent 및 창 조회 설정 | 연결 전 UNAVAILABLE, 노드 미노출은 coverage 한계 |
| 화면 이미지 | platform API의 비동기 ScreenCapture 어댑터, 허용된 display=0 | 권한 부족은 PERMISSION_DENIED, secure/protected 영역은 우회하지 않고 누락 표시 |
| TAP/SWIPE/LONG_PRESS/CLICK_ELEMENT | 검증된 logical 좌표를 MotionEvent로 변환해 InputManager 주입 | INJECT_EVENTS 권한 필요; 반환값은 앱 처리/표시 성공이 아님 |
| KEY/BACK | 허용된 KeyEvent 경로 | Android keycode 허용 목록 밖은 거부 |
| TYPE_TEXT | 연결된 접근성 노드의 ACTION_SET_TEXT, APPEND는 현재 텍스트를 검증해 결합 | editable/노드 지원 확인, 지원 안 되면 UNSUPPORTED |
| 창 포커스·크기·회전 | window/display 상태 어댑터와 캡처 메타데이터 | UI 트리와 다른 시점이면 BEST_EFFORT/INCONSISTENT |
| 파이프라인 근거 | 기존 CausalityGUI 계측의 비동기 TraceCollector | 로그 유실은 GAP/UNKNOWN |
| agent 동작 표시 | Bridge의 ActionVisualizer가 소유한 별도 창/레이어 | 터치 비수신·포커스 비점유·관측 제외를 실기 검증한 뒤 사용 |

CLICK_ELEMENT는 v1에서 검증된 터치 영역의 탭이다. 임의로 접근성 ACTION_CLICK으로 바꾸지 않는다.
요소의 터치 가능한 지점을 확인할 수 없으면 TARGET_AMBIGUOUS/UNSUPPORTED를 반환한다.
TYPE_TEXT는 터치/IME 전체 경로를 통과했다고 주장하지 않는다. ActionResult의 `execution_route`에
`MOTION_EVENT/KEY_EVENT/ACCESSIBILITY_SET_TEXT/NOT_DISPATCHED/UNKNOWN`을 남긴다.
접근성 연결은 사용자 설정에서 명시적으로 활성화해야 한다. 제품 이미지의 초기 설정 정책은 별도 배포 작업이다.
이 문서는 권한 자동 허용이나 접근성 자동 활성화를 구현하지 않는다.

Android 15 체크아웃에서 연결 지점을 확인할 소스:
`frameworks/base/core/java/android/accessibilityservice/AccessibilityService.java`,
`frameworks/base/core/java/android/window/ScreenCapture.java`,
`frameworks/base/services/core/java/com/android/server/input/InputManagerService.java`.
모든 경로의 기준은 `aosp/android-15.0.0_r1/`다.

실제 AIDL 작성 시 이 DTO 이름과 필드를 typed parcelable로 매핑하고 major/minor 협상 테스트를 먼저 통과해야 한다.
독립 배포/업데이트 경계가 생기기 전에는 Stable AIDL/VINTF 안정성을 이미 보장한다고 표시하지 않는다.

오버레이의 구체 창 타입·권한·레이어 캡처 제외 방식은 플랫폼 구현 시 선정하고 검증한다.
platform 서명이나 touchable=false 설정만으로 다른 앱에 입력이 전달된다고 가정하지 않는다.
요구하는 표시 동작과 내부 인터페이스는 [동작 시각화 계약](action-visualization.md)을 따른다.
