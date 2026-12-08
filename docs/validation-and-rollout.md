# 인터페이스 검증과 구현 순서

작성일: 2026-11-24. 이 문서는 설계의 수락 기준이다. 아래 서비스/API가 이미 구현됐다는 뜻은 아니다.

## 현재 구현과 예정 구성의 대응

| 현재 존재하는 것 | 앞으로 대응할 컴포넌트 | 현재 없는 부분 |
| --- | --- | --- |
| `scripts/gui-agent-feedback.py` | ObservationBuilder, GoalVerifier, Bridge 클라이언트의 동작 참고 | Android 서비스·Binder·영속 태스크 루프 |
| `scripts/analyze-gui-trace.py`, `scripts/analyze-gui-pipeline.py` | TraceCollector의 파서·ID 연결 참고 | Android 내 수집 어댑터·구독 API |
| `trace_probe/native/trace-marker.c` | 기기 monotonic 시각/행동 구간 참고 | native action ID가 모든 레이어로 전파되는 기능 |
| AOSP의 CausalityGUI 계측과 `instrumentation/` 패치 | 계측 입력 | 새 서비스의 AIDL/권한/저장소 |
| `scripts/test-gui-trace.py`, `scripts/report-gui-audit.py`, `tests/` | 호스트 도구 회귀 검증 | 아래 신규 계약의 Android 통합 테스트 |
| `system_app/` | Controller의 OpenRouter 설정 화면 | 태스크 제어·자동화 실행 서비스 연결 |
| `automation_bridge/` | AutomationBridge / ActionVisualizer 0.2, 접근성 관측·요소 ID 탭 | 텍스트 입력·전체 v1 API·상시 AgentService 연결 |
| `OpenRouterTapClient`와 `CloudTapDemo` 개발용 계측 | InferenceBackend/CloudGateway/LocalBackend | 단일 탭 직접 클라우드 시연 이외의 공통 backend·Gateway·온디바이스 런타임 |

현재 계측의 확인 범위와 미관측 구간은 [GUI 운영 가이드](guides/gui-tracing.md)에 보존한다.
그 문서의 기존 단위/실기 테스트 결과는 신규 서비스의 conformance 통과 기록으로 재사용하지 않는다.

## 명세 파일 검증

[JSON Schema](schemas/interface-v1.schema.json)는 Draft 2020-12이고 `$defs`의 명명된 DTO를 검증한다.
스키마 루트 자체는 API payload 타입이 아니다. 예를 들어 ActionRequest는
`$ref="#/$defs/ActionRequest"`와 같은 스키마의 `$defs`를 함께 사용한다.
[예제 manifest](examples/manifest.json)는 파일과 검증할 타입을 연결한다.
예제의 ID·해시·시각·화면·증거는 모두 **설계용 합성 데이터**이며 실제 서비스 호출 기록이 아니다.

스키마는 필드·타입·열거형·기본 수치 한도·결정의 단일 타입·상태별 응답 조합을 검사한다.
아래 사항은 수신 컴포넌트의 의미 검증으로 별도 확인한다.

| 검증 항목 | 필수 기대 결과 |
| --- | --- |
| JSON 중복 키/비유한 수, 알 수 없는 major/action/decision | 파싱/검증 실패, 입력 실행 없음 |
| 64비트 시각·ID, uint32 native event ID | 문자열로 정밀도 보존, 실제 signed/unsigned 범위도 검사 |
| 호출자 UID·사용자·display·boot·세션 정책 | 위조한 body 권한 무시, 범위 밖 요청 거부 |
| element/window/observation/inference/action 간 ID | 같은 태스크·세션 소속 검증, stale 응답 실행 금지 |
| bounds·affine transform·회전·좌표·가려짐 | 현재 display와 일치, 범위 밖/대상 모호성은 실행 전 거부 |
| artifact 길이·해시·소유 저장소·FD | 불일치/만료/다른 principal 거부, 큰 DTO가 Binder 제어 한도를 넘지 않음 |
| CLOUD_ONLY/LOCAL_ONLY/AUTO | LOCAL_ONLY에서 이미지/텍스트 외부 전송 없음; AUTO만 허용된 fallback |
| Cloud 요청의 screenshot | GATEWAY의 업로드 완료된 소유 ref만 수락 |
| 목표 조건 | 같은 노드 AND, 조건 배열 AND; 모호/잘린 트리의 ABSENT는 UNKNOWN |
| 처리·프레임·GPU·present·목표 | 서로 독립 평가, 지원 안 되는 present는 UNSUPPORTED |

## 구현 시 필수 장애 시험

| 상황 | 통과 조건 |
| --- | --- |
| 같은 task/action/inference 요청을 여러 번 제출 | 같은 접수/결과, 물리 입력 중복 없음 |
| 같은 ID에 다른 의미 payload | IDEMPOTENCY_CONFLICT |
| Bridge를 reserve 전/후·dispatch 전/후에 종료 | 원장과 재관찰로 조정; DISPATCHING 이후 무조건 재생 금지 |
| Agent/Controller 연결 종료 후 재연결 | 상태·이벤트 replay, 누락은 GAP, 종료 상태 유지 |
| 추론 중 취소·종료 뒤 늦은 ACT 수신 | 결과만 보존, Bridge 호출 없음 |
| 사용자 잠금/전환·화면 비활성 | 새 행동 중단, 사용자 범위 재검증 후 예산 내 관찰 |
| 기기 재부팅 | 이전 태스크 실패 원인 보존, 이전 boot의 입력·기한 자동 재개 없음 |
| 느린 trace 구독자·큐 초과 | 입력/렌더링 비차단, GAP과 유실 수 표시 |
| 디스크 부족·FD 누수·모델 OOM | dispatch 전 저장 실패 거부, 원장 보존, Agent 복구 가능 |
| agent 클릭·스와이프 표시 | 실제 실행 좌표·단계와 일치, 사용자 터치와 구분, 표시 창이 입력/포커스를 가로채지 않음 |
| 표시가 켜진 상태에서 화면 관찰 | 모델용 이미지·UI 트리에서 표시 창/레이어 제외, 자신의 표시를 클릭하거나 목표 달성으로 오판하지 않음 |
| 화면 회전·취소·사용자 전환·표시 실패 | 좌표가 어긋난 표시 중단·표시 정리, 실제 실행 사실 보존, 사용자에게 표시 불가 상태 알림 |
| cloud 응답 유실/429/5xx | 예산 내 동일 요청 조회/재시도, action 재실행 없음 |
| CloudBackend와 fake LocalBackend 교체 | 동일 DTO 의미·권한·목표 검증·입력 원장 규칙 유지 |

## 이행 단계

1. **계약 고정:** 이 문서와 스키마를 기준으로 typed parcelable/AIDL, fake Bridge/backend 및 계약 검증기를 작성한다.
2. **기기 실행 루프:** Agent/Bridge APK, 권한, Accessibility 연결, 영속 원장, 캡처·단일 입력·취소·재시작 복구와 [동작 시각화](interfaces/action-visualization.md)를 구현한다. 모델 없이 고정 Decision으로 클릭 표시·앱 입력 수신·관측 분리를 함께 검증한다.
3. **클라우드 추론:** Gateway 인증·업로드·중복 방지·poll/cancel과 CloudBackend를 연결한다. 기존 probe에서 관찰→행동→새 관찰→목표 검증까지 확인한다.
4. **계측 통합:** 기존 ID 연결/모호성/유실 의미를 Android TraceCollector로 옮긴다. 호스트 분석 결과와 표본 비교한다.
5. **온디바이스:** capability를 실측한 LocalBackend를 붙이고 메모리·cold start·취소·OOM·백엔드 교체 시험을 수행한다.
6. **Pixel 실물:** 동일 계약을 ARM64 제품에 적용하되 지원 capture/input/present 기능을 재협상한다. 에뮬레이터의 실제 표시 제한을 실물의 사실로 복사하지 않는다.

빌드/캐시 보존과 실물 이미지 준비는 [AOSP 빌드](guides/aosp-build.md), [Pixel 기기](guides/pixel-device.md)를 따른다.
명세 초안의 범위는 문서·스키마·예제였다. 이후 추가한 설정 앱과 빌드·검증 절차는
[설정 앱 가이드](guides/agent-settings.md)에 기록한다. 자동화 실행 서비스는 여전히 후속 단계다.
