# 부팅·태스크 실행·복구 계약 v1

상태: 구현 전. [제어](control.md), [자동화](automation.md), [모델](inference.md), [원장](evidence-and-storage.md) 계약을 연결한다.

## 부팅과 연결

1. AgentBootstrap은 시스템 준비 뒤 명시적 컴포넌트로 AgentService를 bind한다. 부팅 단계에서 네트워크/모델 준비를 기다리지 않는다.
2. 연결 시 protocol/capability를 협상한다. Bridge/추론 프로세스의 Binder death를 감시한다.
3. 사용자 잠금 해제·대상 사용자/화면 준비 전에는 민감 관측·업로드·UI 행동을 시작하지 않는다.
4. TaskLedger를 읽고 미종료 태스크를 복구한다. 미확정 action은 Bridge 원장과 대조한다.
5. 서비스는 idle로 대기한다. 활성 태스크가 생기면 필요한 관측·계측·추론 자원을 활성화한다.

platform 서명, `priv-app`, manifest permission, 권한 allowlist, SELinux는 별도 설정 항목이다.
자체 UID를 사용하고 system UID 공유를 기본 전제로 삼지 않는다.
`android:persistent`는 시스템앱에서 검토할 수 있는 배치 옵션이며 Service 생명주기·무조건적인 모델 상주를 대신하지 않는다.

## 정상 1회 루프

```mermaid
sequenceDiagram
    participant C as Controller
    participant A as AgentService
    participant O as ObservationBuilder
    participant B as AutomationBridge
    participant M as InferenceBackend
    participant S as TraceStore
    C->>A: submitTask
    A->>S: durable task + state
    A-->>C: TaskReceipt
    A->>B: openSession(context, policy_hash, 범위)
    B-->>A: SessionReceipt
    A->>O: buildObservation
    O->>B: submitCapture
    B-->>O: capture parts + artifacts
    O-->>A: immutable observation
    A->>M: submitInference(observation_id)
    M-->>A: DecisionResponse
    A->>B: submitAction(action_id, observation_id)
    B->>S: reserveAction before input
    Note over B: target 재검증 후 dispatch
    B-->>A: ActionResult + evidence
    A->>O: fresh observation
    O-->>A: after observation
    Note over A: GoalVerifier; 다음 루프 또는 종료
```

## 기본 예산

아래는 v1 구현 기본값이며 무한 대기를 허용하지 않는다. 호출자는 더 짧게 제한할 수 있고, 긴 값은 설정/능력 협상으로 변경한다.

| 작업 | 기본 상한 |
| --- | --- |
| 태스크 전체 | 300,000 ms |
| 관측 1회 | 10,000 ms |
| 추론 1회 | 45,000 ms |
| 로컬 cold model prepare | 120,000 ms |
| target 검증+입력 dispatch | 10,000 ms |
| 입력 후 효과 관찰 | 10,000 ms |
| WAIT 결정 | 1~5,000 ms, 이후 새 관측 |
| Binder 재연결 | 250ms→최대 5초 backoff, 상위 deadline 내 |

모든 하위 예산은 남은 태스크 예산으로 clamp한다. 관측 두 표본이 같다는 사실만으로 앱/네트워크 작업 완료를 판단하지 않는다.
전체 예산 소진 시 새 행동을 중단하고 실제 수행 상태를 기록한다.

## 실패·취소 행렬

| 발생 시점 | 필수 처리 |
| --- | --- |
| 추론 전 관측 실패 | UNKNOWN/오류 기록, 예산 내 새 관측 |
| 모델 응답 형식/버전 오류 | 실행하지 않음, 예산 내 제한된 재요청 |
| cloud timeout/응답 유실 | 같은 inference/request ID로 조회·재시도, 입력 자동 반복 금지 |
| 실행 전 target 변경 | STALE_OBSERVATION, 새 관측부터 재계획 |
| Bridge 연결 종료, 원장은 VALIDATING | 원장 조회 후 미dispatch 확인된 경우에만 새 진행 |
| Bridge 연결 종료, 원장은 DISPATCHING 이후 | EXECUTION_UNKNOWN, 관찰·원장으로 재조정; 자동 입력 재생 금지 |
| AgentService 종료 | 저장된 상태·action 원장 대조; provider 대화 이력에 의존하지 않음 |
| Local inference 프로세스 OOM | 추론 실패/백엔드 상태 갱신; AgentService 유지 |
| device boot_id 변경 | 진행 중 native 증거·요소 핸들 폐기; 미종료 태스크는 FAILED로 종료하고 새 입력을 발행하지 않음 |
| 사용자 잠금/전환/화면 비활성 | 새 UI 행동 중단, 사용자 범위 재검증 |
| 취소 뒤 늦은 결과 | 저장하되 다음 행동을 발행하지 않음 |

cancel 요청과 종료 커밋은 state_version으로 순서화한다. 이미 터미널 커밋됐다면 원래 결과를 반환한다.
행동 완료 이벤트가 먼저 보였다는 이유만으로 취소된 태스크를 다시 실행하지 않는다.
v1은 같은 boot의 프로세스 재시작을 복구한다. 재부팅으로 BOOTTIME 기준이 바뀌면 기존 기한을 연장해 복구하지 않는다.
미확정 dispatch가 있으면 EXECUTION_UNKNOWN, 그 외에는 UNAVAILABLE로 실패 원인을 기록한다.
Controller가 새 태스크를 제출하면 새 boot/session에서 관측부터 시작한다.

참고: [Android Service](https://developer.android.com/guide/components/services),
[persistent 속성](https://developer.android.com/guide/topics/manifest/application-element#persistent).
