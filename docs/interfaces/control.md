# Controller ↔ AgentService 계약 v1

상태: 구현 전. [공통 규격](common.md)을 함께 적용한다.

## API

| 메서드 | 입력 | 접수·응답 | 부작용 |
| --- | --- | --- | --- |
| getProtocolInfo | 없음 | major/minor, 기능 목록 | 없음 |
| submitTask | TaskRequest, ITaskListener | onAccepted(TaskReceipt), 이후 TaskEvent | 태스크 생성 |
| cancelTask | context, task_id, request_id, reason | CancelReceipt | 중단 요청 |
| getTask | context, task_id | TaskSnapshot | 없음 |
| subscribeTask | context, task_id, after_seq, listener | subscription_id, replay/live TaskEvent | 구독 |
| unsubscribe | subscription_id | 완료 | 구독 해제 |

TaskRequest는 goal(문자열), success_conditions(배열), allowed_packages, timeout_ms, backend_policy를 가진다.
기본 backend_policy는 `CLOUD_ONLY`, 이후 `LOCAL_ONLY/AUTO`를 capability 협상으로 지원한다.
TaskReceipt는 task_id/session_id/operation_id/state를 반환한다. task_id는 접수 시 AgentService가 발급한다.
allowed_packages와 사용자/화면 범위는 신뢰된 Controller의 제한을 더 좁힐 수만 있다. 모델은 이를 확장하지 못한다.

TaskSnapshot에는 state, state_version, last_event_seq, current_observation_id,
current_action_id, outstanding_inference_id, goal_result, terminal_error가 포함된다.
큰 이력은 snapshot에 넣지 않고 아티팩트/페이지 조회로 제공한다.

## 상태 머신

```mermaid
stateDiagram-v2
    [*] --> QUEUED
    QUEUED --> OBSERVING
    OBSERVING --> PLANNING
    PLANNING --> EXECUTING
    PLANNING --> WAITING
    PLANNING --> VERIFYING
    WAITING --> OBSERVING
    EXECUTING --> VERIFYING
    VERIFYING --> OBSERVING
    VERIFYING --> SUCCEEDED
    VERIFYING --> COMPLETED_UNVERIFIED
    EXECUTING --> RECONCILING
    RECONCILING --> OBSERVING
    RECONCILING --> FAILED
```

모든 비종료 상태는 취소 시 CANCELLING→CANCELLED, 회복 불가 오류 시 FAILED로 갈 수 있다.
사용자 잠금/화면 비활성은 WAITING(reason=USER_UNAVAILABLE)이며 전체 deadline은 계속 흐른다.
종료 상태는 SUCCEEDED/COMPLETED_UNVERIFIED/FAILED/CANCELLED이고 immutable이다.

- SUCCEEDED는 등록된 목표 조건을 새 관측에서 평가해 모두 TRUE일 때만 사용한다.
- 조건 없이 모델이 finish를 제안하면 새 최종 관측을 남기고 COMPLETED_UNVERIFIED로 종료한다. 완료 제안과 검증 성공을 분리한다.
- 모델의 expected_effect는 중간 행동 확인용이며 Controller가 정의한 태스크 성공 조건을 대체하지 않는다.
- 관측 불가/지원 안 됨은 UNKNOWN/UNSUPPORTED다. 목표가 거짓이라는 뜻으로 바꾸지 않는다.

## 접수·취소·재연결

동일 소유자의 같은 request_id+정규 payload 재전송은 원래 TaskReceipt를 반환한다.
같은 ID의 다른 payload는 IDEMPOTENCY_CONFLICT다. 연결 종료만으로 태스크가 취소되지는 않는다.
Controller는 저장한 task_id와 last_event_seq로 재연결한다.

cancelTask는 취소 요청을 접수한 뒤 새 관찰·추론·행동의 발행을 막는다.
AgentService는 Bridge.closeSession도 요청해 아직 dispatch하지 않은 작업을 중단한다.
이미 dispatch된 터치는 되돌릴 수 없다. 진행 중 행동의 사실 상태를 [행동 원장](automation.md)에 남기고
후속 동작 없이 태스크를 CANCELLED로 종료한다. 취소 뒤 도착한 추론 결과는 stale로 저장하고 실행하지 않는다.
터미널 상태의 cancelTask는 해당 상태를 그대로 반환한다.

TaskEvent의 event_type은 TASK_ACCEPTED/STATE_CHANGED/OBSERVATION_READY/INFERENCE_FINISHED/
ACTION_UPDATED/GOAL_EVALUATED/TASK_FINISHED/GAP이다. 이벤트는 알림이며 getTask와 원장이 최종 상태 조회 경로다.
state_version은 상태 커밋마다 증가하고, CAS(expected_state_version) 충돌이면 재조회한다.

Binder 공개 엔드포인트는 signature 권한과 허용된 실제 UID를 검사한다. Task 권한은 user_id와 소유 호출자에 귀속된다.
부팅 관리자가 연결돼 있다는 이유만으로 일반 앱이 태스크를 제출할 수 없어야 한다.

예제: [TaskRequest](../examples/task-request.json). 실행 루프와 복구는 [수명주기](lifecycle.md)를 따른다.
