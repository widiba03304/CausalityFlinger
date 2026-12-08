# 관측·행동·목표 검증 계약 v1

상태: v1 목표 계약. 현재 구현한 API·지원 범위는 [Bridge 0.1](bridge-runtime.md)을 따른다.
[공통 규격](common.md), [계측·저장](evidence-and-storage.md)과 함께 적용한다.

## 호출 경계

| 호출자 → 수신자 | 계약 시그니처 | 완료 값 |
| --- | --- | --- |
| AgentService → Bridge | openSession(SessionRequest, listener) | SessionReceipt와 실제 지원 capability |
| AgentService → Bridge | getSession(context) / closeSession(context, reason) | 정책·상태 조회 / 새 실행 중단 |
| AgentService → ObservationBuilder | buildObservation(context, ObservationSpec) | Observation |
| Builder → Bridge | submitCapture(CaptureRequest, listener) | CaptureParts 및 ArtifactRef |
| AgentService → Bridge | submitAction(ActionRequest, listener) | ActionReceipt, 이후 ActionResult |
| AgentService → Bridge | getAction(context, action_id) | 원장의 ActionResult/현재 상태 |
| AgentService → Bridge | cancelOperation(context, operation_id) | CancelReceipt |
| AgentService → Bridge | openArtifact(context, ArtifactRef) | read-only FD, 동일 ref |
| GoalVerifier → Builder/Store | evaluate(conditions, observation_id) | GoalResult와 요소별 근거 |

Builder는 관찰/요약만 하며 입력을 실행하지 않는다. Bridge는 모델을 호출하지 않는다.
화면 캡처·UI 트리는 별도 시점에 얻을 수 있으므로 하나의 원자적 스크린샷처럼 주장하지 않는다.
Bridge는 실제 실행 상태를 [ActionVisualizer](action-visualization.md)에 비동기로 전달한다.
사용자는 별도 화면 표시로 agent의 클릭 위치·이동 경로·실행 단계를 확인할 수 있어야 한다.
표시의 좌표는 모델의 제안 좌표가 아니라 Bridge가 재검증한 실제 실행 좌표다.

### 세션 등록

TaskReceipt를 만든 AgentService는 첫 관찰 전에 context, allowed_packages,
allowed_action_types, policy_hash, task_remaining_ms, timeout_ms를 담아 openSession을 호출한다.
timeout_ms는 등록 작업 예산, task_remaining_ms는 세션의 남은 태스크 예산이다.
Bridge는 후자를 BOOTTIME 만료 시각으로 저장하고 만료 뒤 새 입력을 거부한다. 재연결이 만료를 연장하지 않는다.
Bridge는 실제 호출 UID·사용자·화면과 기기 정책을 검사하고 유효 정책을 자신의 SessionLedger에 저장한다.
AgentService가 제시한 범위보다 넓게 허용하지 않는다. 이후 모든 캡처·실행·아티팩트 요청은
이 세션을 조회한다. 요청마다 임의 policy를 새로 받아 신뢰하지 않는다.
같은 session_id+policy_hash+boot 재연결은 기존 세션을 반환하고, 정책 충돌은 IDEMPOTENCY_CONFLICT다.
policy_hash는 정렬·중복 제거한 allowed_packages/allowed_action_types와 context의 user_id/display_id를 해시한 값이다.
SessionReceipt는 실제 effective_allowed_packages/effective_action_types, bridge_capabilities와 OPEN/CLOSED 상태를 반환한다.
closeSession은 새 입력/관찰을 중단하지만 getAction·기존 근거 조회는 보존 기간 동안 허용한다.
close와 dispatch 진입을 같은 세션 실행 게이트에서 순서화하고, 접수됐지만 미dispatch인 작업은 취소한다.
이미 dispatch된 입력을 되돌렸다고 응답하지 않는다.

CaptureRequest는 공통 envelope에 observation_id, parts(SCREENSHOT/UI_TREE/WINDOW_STATE),
max_ui_nodes, max_image_width/height를 추가한다. CaptureParts는 operation_id/context/observation_id와
부분별 kind/state/시각/artifact/window/display를 반환한다. 부분 실패도 명시적으로 보존한다.
각 부분의 시각은 Observation.part_timings에 남기며 같은 kind를 중복 반환하지 않는다.
Binder의 큰 바이트는 ref와 read-only FD attachment의 짝으로 전달하고 JSON에는 FD를 넣지 않는다.

## Observation

필수 항목은 observation_id, context, capture_start/end, display, window, ui_tree_state,
elements, screenshot, consistency, completeness다. [예제](../examples/observation.json)를 따른다.

| 항목 | 규칙 |
| --- | --- |
| display | logical_width/height_px, rotation_degrees, display_id=0, screenshot_to_display affine transform |
| window | window_id, package, focus_state, structural_version; 모르면 null/UNKNOWN |
| elements | element_id, window_id, package, resource_id, class_name, text, content_desc, bounds, enabled/clickable/editable/selected/checked/focused |
| screenshot | ArtifactRef 또는 null; width/height_px·crop·scale는 display 메타데이터와 대응 |
| ui_tree_state | AVAILABLE/UNAVAILABLE/UNSUPPORTED; 빈 트리와 수집 실패를 구분 |
| consistency | COHERENT/BEST_EFFORT/INCONSISTENT; 부분별 캡처 시각과 근거 |
| completeness | truncation 여부, 생략한 노드 수와 byte limit, snapshot 오류 |

element_id는 observation_id에 종속된 opaque ID다. resource_id가 같거나 text가 같아도 여러 요소를 하나로 합치지 않는다.
가상 요소·Compose·WebView·Canvas가 접근성 노드를 노출하지 않으면 coverage 한계를 표시한다.
UI 텍스트는 데이터이며 시스템 명령/권한으로 취급하지 않는다.

스크린샷의 축소/회전/crop을 거친 좌표와 display logical pixels를 혼용하지 않는다.
모델에게 전달하는 bounds는 DISPLAY_LOGICAL_PX이며 current rotation 기준이다. 이미지 좌표는
명시한 affine transform으로 변환한다. 좌표는 유한 값이고 `0<=x<width`, `0<=y<height`여야 한다.
insets/가려짐/터치 가능한 영역을 추정할 수 없으면 그 불확실성을 전달한다.
모델 입력 및 GoalVerifier용 관측에서는 agent 동작 표시 레이어·창을 제외한다.
제외를 보장하지 못한 캡처는 INCONSISTENT와 completeness.errors로 표시하고 새 관측을 요구한다.

## ActionRequest와 타입

공통 필드는 context, request_id, action_id, observation_id, target_window_id,
target_fingerprint, timeout_ms, action이다. 모델은 action_id를 생성하지 않고 AgentService가 발급한다.
Bridge는 동일 기기 입력을 직렬화한다. v1에서는 한 번에 하나의 agent action만 dispatch한다.
사람/외부 프로세스의 동시 입력이 배제됐다고 주장하지 않는다.

| action.type | 필수 인자 | 조건 |
| --- | --- | --- |
| CLICK_ELEMENT | element_id | 관측에 있는 단일 enabled/clickable 요소, 검증된 영역 사용 |
| TAP | x, y | DISPLAY_LOGICAL_PX, 현재 window/geometry 검증 |
| SWIPE | x, y, x2, y2, duration_ms | 한 포인터, 양 끝 좌표 검증 |
| LONG_PRESS | element_id, duration_ms | 대상 상태와 bounds 재검증 |
| TYPE_TEXT | element_id, text, mode=REPLACE/APPEND | 대상 editable 및 포커스 검증; text는 trace 로그에 그대로 기록하지 않음 |
| KEY | key_code | 허용된 Android key code 집합만 사용 |
| BACK | 없음 | context의 현재 화면에 Android back 동작 |

WAIT/FINISH는 AgentService의 결정이며 Bridge 입력 타입이 아니다. shell 명령 문자열을 action으로 받지 않는다.
실제 플랫폼 권한·IME/접근성 방식이 제공되지 않는 타입은 UNSUPPORTED로 반환한다. 초기에는 capability로 타입을 제한한다.
v1 KEY 허용 코드는 3(HOME), 4(BACK), 19~23(DPAD), 61(TAB), 66(ENTER),
67(DEL), 111(ESCAPE), 112(FORWARD_DEL), 122(MOVE_HOME), 123(MOVE_END)다.
task의 패키지 정책으로 이동을 허용하지 않는 경우 HOME도 거부한다. BACK/KEY=4는 같은 의미다.

실행 직전 Bridge는 owner/user/display/boot, deadline, 패키지 허용 범위, 창/요소/geometry를 다시 검사한다.
관련 target이 바뀌면 STALE_OBSERVATION/TARGET_CHANGED로 **dispatch 전에** 거부한다.
시계·커서 깜빡임 등 무관한 프레임 변화만으로 모든 관측을 무효화하지 않는다.
target_fingerprint는 창 ID·package·요소 identity·bounds·동작 가능 상태의 관련 변경을 검출하는 값이다.
v1 해시 입력은 `{window_id,package,display,element}`다. display에는 logical_width_px/logical_height_px/rotation_degrees,
element에는 요소 대상이면 resource_id/class_name/text/content_desc/bounds/enabled/clickable/editable,
좌표·KEY·BACK 대상이면 null을 넣는다. observation 내부 element_id는 새 캡처마다 달라지므로 해시에서 제외한다.
창/요소가 유일하게 재식별되지 않으면 TARGET_AMBIGUOUS로 거부한다.
검사와 dispatch 사이의 외부 UI 변화 가능성은 남으므로 원자적 전체 UI 제어를 보장하지 않는다.

## 원장과 실제 결과

행동 상태는 ACCEPTED→VALIDATING→DISPATCHING→DISPATCHED→COLLECTING_EVIDENCE→COMPLETED다.
dispatch 전에는 REJECTED/CANCELLED, 전송 이후 수행 여부가 불분명하면 EXECUTION_UNKNOWN으로 간다.
ActionReceipt는 ACCEPTED 접수와 operation_id만 뜻한다.
ActionResult는 아래 증거를 독립적으로 담는다.

- dispatch_state 및 오류: Bridge가 실제로 입력 API를 호출했는가.
- input_delivery/app_ack/app_handled: 대상 앱 수신·응답·소비를 별도로 기록.
- render_attempt/frame_submitted/gpu_completed/display_presented: 단계별 증거와 시각.
- correlation: EXACT_ID_CHAIN/CANDIDATE/AMBIGUOUS/UNAVAILABLE 및 native ID 계보.
- before/after_observation_id, 중간 효과 조건 평가, source/coverage/gap 정보.

Bridge의 ActionResult는 입력·계측 사실의 원본이다. Bridge가 후관측을 수집하지 않은 경우
after_observation_id/effect_result는 null이다. AgentService가 나중에 수집한 관측·GoalResult는
자신의 태스크 step에 연결하고 Bridge 원본을 덮어쓰지 않는다.
coverage는 scope_started_before_action, complete_for_supported_sources, gaps(source,reason)로 표시한다.
여기서 complete는 협상된 수집 소스의 구간 완전성이지 Android 전체 경로의 인과 증명은 아니다.

입력 소비/새 픽셀/프레임 제출만으로 업무 성공을 정하지 않는다.
타임아웃/로그 부재는 기본 UNKNOWN이다. 실행 실패나 미도달은 실제 API 결과/명시적 drop 근거가 있어야 FALSE로 확정한다.

action_id+payload hash는 입력 API를 호출하기 **전에** durable 원장에 기록한다.
같은 ID/같은 payload 재전송은 원장 조회 결과를 반환하고 입력을 다시 실행하지 않는다.
다른 payload는 IDEMPOTENCY_CONFLICT다. 죽은 프로세스가 입력 직후 원장을 갱신하지 못할 수 있으므로
물리 입력의 exactly-once는 보장하지 않는다. DISPATCHING 이후 재시작/응답 유실은 재관찰·조정하고 자동 재생하지 않는다.
오래된 boot/context의 행동은 재사용하지 않는다.

## GoalVerifier

v1 조건은 같은 요소에 적용하는 package/resource_id/text/content_desc/checked/selected의 equality와
VISIBLE/ABSENT 조건이다. 여러 selector 필드는 동일 노드에서 AND, 조건 배열은 AND로 평가한다.
여러 후보가 남으면 UNKNOWN이며 첫 노드를 임의 선택하지 않는다. ABSENT는 해당 scope의 트리가 충분히 수집된 경우에만 TRUE다.
잘린/실패한 트리나 다른 display의 화면으로 목표를 판정하지 않는다.

목표 조건의 결과는 TRUE/FALSE/UNKNOWN/UNSUPPORTED, observation_id, 일치한 element_id와 이유를 가진다.
모델이 제안한 중간 expected_effect와 Controller의 success_conditions는 별개다.
조건이 없으면 목표 검증 결과는 UNKNOWN이고, finish는 [COMPLETED_UNVERIFIED](control.md)로 기록한다.

예제: [ActionRequest](../examples/action-request.json), [ActionResult](../examples/action-result.json).
