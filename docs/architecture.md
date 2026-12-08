# Android GUI Agent 아키텍처 v1

상태: **구현 전 계약 명세**. 작성일: 2026-11-24. 대상: 현재 Android 15 AOSP와 이후 클라우드/온디바이스 전환.

이 명세의 MUST/금지 규칙은 앞으로 구현할 서비스의 요구사항이다. 현재 동작하는 것은
호스트 Python/ADB 수집기, AOSP 계측, [OpenRouter 설정 앱](guides/agent-settings.md)과
[Bridge 0.2 서비스·AIDL·입력·표시·접근성](interfaces/bridge-runtime.md)다.
AgentService·Android TraceCollector·Gateway·로컬 모델과 전체 v1 실행 루프는 아직 구현하지 않았다.
전원 버튼 두 번은 [프롬프트 모달](guides/power-prompt.md)의 PromptOverlayService를 연다. 현재 앱의 task를 유지한 채 서비스 소유 창으로 입력받고, 전송 후 창을 제거한 다음 PromptExecutionService가 단일 요소 클릭을 수행한다. 이 실행기는 전체 v1 AgentService와 구분한다.
2026-11-26에 [직접 OpenRouter 단일 탭 시연](guides/live-llm-demo.md)을 추가했다. 이는 Agent UID에서 추론·Bridge·결과 확인을 잇는 개발용 계측 경로이며 상시 AgentService나 전체 v1 backend 구현과 구분한다.
2026-11-26에 [접근성 요소 ID 기반 모델 연결](guides/accessibility-agent.md)을 추가했다. 실제 Bridge AccessibilityService가 트리를 수집하며 모델은 좌표 대신 요소 ID를 선택한다.
현재 증거는 [GUI 계측 가이드](guides/gui-tracing.md), 구현 순서는 [검증·이행 계획](validation-and-rollout.md)에 있다.

## 책임과 배치

| 컴포넌트 | 권장 배치 | 소유하는 상태 | 허용되는 역할 |
| --- | --- | --- | --- |
| Controller | 신뢰된 설정/제어 앱 | 사용자 요청, 결과 표시 | 태스크 제출·조회·취소 |
| AgentBootstrap | 얇은 시스템 부팅/연결 관리자 | 연결·재연결 상태 | 사용자 준비 상태에 맞춰 AgentService 바인딩 |
| AgentService | `CausalityAgent` 시스템앱의 독립 프로세스·자체 UID | 태스크 상태 머신, 최근 이력, 실행 순서 | 관찰→추론→실행→검증 조율 |
| ObservationBuilder | AgentService의 작업 모듈 | 관측별 요소 핸들, 전후 비교 | UI·이미지·포커스·추적 근거를 모델 입력으로 축약 |
| GoalVerifier | AgentService의 작업 모듈 | 사용자 정의 목표 조건의 평가 | 행동 처리와 태스크 성공을 분리 |
| AutomationBridge | 별도 `CausalityAutomationBridge` 시스템앱 프로세스·자체 UID | 입력 직렬화, action 원장, 관측 핸들 | 권한 있는 캡처·UI 조회·행동 검증·입력 실행 |
| ActionVisualizer | Bridge 내부의 화면 표시 모듈 | 진행 중 action의 표시 상태·오버레이 창/레이어 ID | 실제 agent 클릭·스와이프·실행 단계를 사용자에게 표시 |
| TraceCollector | Bridge의 비동기 작업 모듈 | 추적 구독·순서·유실 수 | 기존 계측을 읽어 관련 근거 제공 |
| InferenceBackend | AgentService 내부 공통 추상화 | 진행 중 추론 요청 | CloudBackend/LocalBackend에 같은 의미의 요청 전달 |
| CloudBackend | AgentService의 비동기 클라이언트 | HTTP 연결·추론 취소 상태 | Gateway와 통신, 모델 출력을 정규 DTO로 변환 |
| CloudGateway | 서버 | 인증, 추론 요청 중복 방지, 임시 업로드 | 공급자 API 키·모델 호출 관리 |
| LocalBackend | 어댑터 + 향후 Agent APK의 `:inference` 프로세스 | 모델·KV cache·추론 작업 | 기기 내 추론, 결과 반환 |
| TraceStore | Android 저장소 모듈 | 태스크/행동 원장, 관측·아티팩트 메타데이터 | 저장·조회·보존·복구 |

별도 프로세스만으로 다른 UID나 권한 격리가 생기지는 않는다. Bridge는 별도 APK/UID로 배치한다.
`:inference`는 Agent APK와 UID를 공유하는 장애·메모리 분리 경계이며 보안 격리 경계로 주장하지 않는다.
모델 백엔드에는 Bridge 핸들을 제공하지 않는다.

```mermaid
flowchart LR
    C[Controller] -->|IAgentControl| A[AgentService]
    B[AgentBootstrap] -->|bind/reconnect| A
    A --> O[ObservationBuilder]
    O -->|IAutomationBridge| X[AutomationBridge]
    A -->|IAutomationBridge| X
    X <-->|Android API| UI[앱 및 시스템 UI]
    X --> T[TraceCollector]
    X -->|실제 행동 상태| AV[ActionVisualizer]
    AV -->|입력을 받지 않는 표시| UI
    A --> V[GoalVerifier]
    A --> M[InferenceBackend]
    M --> CB[CloudBackend]
    CB -->|HTTPS JSON| G[CloudGateway]
    G --> P[클라우드 모델]
    M --> LB[LocalBackend]
    LB -->|IInferenceService| L[온디바이스 추론 프로세스]
    A --> S[TraceStore]
    X --> S
```

## 통신 연결표

| 호출자 → 수신자 | 인터페이스 | 전송 | 계약 문서 |
| --- | --- | --- | --- |
| Controller → AgentService | IAgentControl / ITaskListener | 권한 제한 Binder/AIDL | [태스크 제어](interfaces/control.md) |
| Bootstrap → AgentService | Android 명시적 bind, death/reconnect | Binder 연결 관리 | [수명주기](interfaces/lifecycle.md) |
| AgentService → ObservationBuilder | buildObservation | 기기 내부 비동기 호출 | [관측·행동](interfaces/automation.md) |
| Builder/AgentService → Bridge | IAutomationBridge / IOperationListener | Binder/AIDL + FD 아티팩트 | [관측·행동](interfaces/automation.md) |
| Bridge → TraceCollector | subscribeEvidence / queryEvidence | 비동기 큐, 수집 어댑터 | [계측·저장](interfaces/evidence-and-storage.md) |
| Bridge → ActionVisualizer | setSession / publish / clearSession | 내부 비동기 큐 → 화면 표시 | [동작 시각화](interfaces/action-visualization.md) |
| AgentService → GoalVerifier | evaluate | 기기 내부 비동기 호출 | [관측·행동](interfaces/automation.md) |
| AgentService → InferenceBackend | capabilities / infer / cancel | 공통 비동기 인터페이스 | [모델](interfaces/inference.md) |
| CloudBackend → Gateway | /v1/* | HTTPS JSON + binary upload | [클라우드](interfaces/cloud.md) |
| LocalBackend → 추론 프로세스 | IInferenceService | Binder/AIDL + FD | [모델](interfaces/inference.md) |
| AgentService/Bridge → TraceStore | 원장·아티팩트 API | 내부 호출, 원장별 단일 writer | [계측·저장](interfaces/evidence-and-storage.md) |

같은 APK 내부의 모듈에 불필요한 Binder 경계를 만들지 않는다. 프로세스 간에는 typed parcelable로,
클라우드에는 같은 의미의 JSON DTO로 매핑한다. 이후 독립 업데이트 모듈 경계가 생기면 Stable AIDL의 버전 정책을 적용한다.
문서의 시그니처는 계약 표기이며 컴파일 가능한 `.aidl` 파일은 아니다.
서비스 이름·권한·플랫폼 어댑터·큰 DTO의 FD 매핑은 [Android 바인딩](interfaces/android-bindings.md)에 정의한다.

## 지켜야 할 경계

1. InputDispatcher·SurfaceFlinger·UI 스레드는 모델·네트워크·동기 IPC·추적 소비자를 기다리지 않는다.
2. 서비스는 대기할 수 있지만 관찰·업로드·모델 상주는 활성 태스크와 자원 정책에 따라 수행한다.
3. 태스크·행동·목표 성공의 최종 권한은 기기에 있다. Gateway는 원격 실행 명령을 직접 밀어 넣지 않는다.
4. 클라우드/로컬 교체는 추론 백엔드 변경이다. 입력 실행·목표 검증·원장 의미는 바뀌지 않는다.
5. 로그 미관측, 처리 응답, 성공 swap, GPU 통계, 실제 표시 완료를 각각 구분한다.
6. agent의 실제 동작을 화면에 표시한다. 이 표시가 터치를 가로채거나 모델 관측·목표 검증의 근거를 오염시키지 않아야 한다.

참고: [AIDL](https://source.android.com/docs/core/architecture/aidl),
[Stable AIDL](https://source.android.com/docs/core/architecture/aidl/stable-aidl),
[privileged 권한 설정](https://source.android.com/docs/core/permissions/perms-allowlist).

전체 문서 목록은 [문서 인덱스](README.md)를 따른다.
