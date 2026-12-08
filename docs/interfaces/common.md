# 공통 데이터·전송 규격 v1

상태: 구현 전 계약. 상위 구성은 [아키텍처](../architecture.md).
기계 판독 타입은 [JSON Schema](../schemas/interface-v1.schema.json), 유효한 예제 목록은 [예제 manifest](../examples/manifest.json)에 있다.

## 버전과 직렬화

- 기기 내 비동기 작업 요청은 `protocol_version="1.0"`, `request_id`, `context`, `timeout_ms`를 가진다. 메서드 표에서는 이 공통 envelope를 생략할 수 있다. 가벼운 조회·연결 협상 및 HTTP 업로드는 각 문서의 별도 규격을 따른다.
- Binder는 typed parcelable, 클라우드는 UTF-8 JSON이다. Kotlin 객체를 임의 JSON 문자열/Bundle로 전달하는 계약은 사용하지 않는다.
- Binder 연결 시 major/minor와 capability를 교환한다. major 불일치는 `INCOMPATIBLE_VERSION`이다.
- minor 확장은 선택 필드/협상된 capability로만 한다. 알 수 없는 action/decision enum은 거부한다.
- JSON Schema v1은 알려진 필드만 허용한다. 새 minor의 스키마를 협상하기 전에는 새 필드를 보내지 않는다.
- 중복 키·NaN·Infinity가 있는 JSON은 파싱 단계에서 거부한다. payload/policy/target 해시는 [RFC 8785 JCS](https://www.rfc-editor.org/rfc/rfc8785) 정규 JSON의 UTF-8 바이트에 SHA-256을 적용한다. 해시 대상에서 전송 재시도 시 달라지는 남은 timeout_ms는 제외하며, 각 API의 의미 필드는 모두 포함한다. 소유자·메서드·버전별로 중복 키를 분리한다.
- JSON의 모든 ID는 문자열이다. **64비트 정수·바이트 수·나노초도 10진 문자열**이다. 32비트 카운트·밀리초·픽셀 크기는 JSON integer, 좌표는 유한 JSON number다.
- AIDL의 int64 시각·크기는 `long`으로 매핑한다. uint64 native 식별자는 원래 비트 패턴 또는 10진 문자열을 보존하며 int32로 축소하지 않는다.
- `null`은 값 없음이다. 증거의 참/거짓/알 수 없음은 `TRUE/FALSE/UNKNOWN/UNSUPPORTED`로 구분한다. UNKNOWN을 false로 변환하지 않는다.

## 공통 ID와 소유자

| 필드 | 생성·수명 | 규칙 |
| --- | --- | --- |
| request_id | 호출자, 논리 요청 1회 | 재전송 때 유지; 다른 payload와 재사용 금지 |
| task_id | AgentService, 태스크 전체 | 모델이나 Gateway가 발급/교체하지 않음 |
| session_id | AgentService, 태스크의 실행 세션 | 프로세스 재시작 뒤 복구 가능, boot 변경은 별도 처리 |
| operation_id | 수신 컴포넌트, 비동기 작업 | receipt 수신 뒤 조회/취소에 사용 |
| action_id | AgentService, 실제 행동 1회 | 입력 실행 전에 durable 원장 기록; request 재시도에도 유지 |
| observation_id | ObservationBuilder, 관측 1회 | immutable; 전후 관측은 서로 다른 ID |
| element_id | Builder, 관측 내부 | observation/window에 종속. 영구 resource ID나 전역 View ID가 아님 |
| inference_id | AgentService, 논리 추론 1회 | backend 제출 전에 발급; 결과는 원래 task/session/observation에 귀속 |
| artifact_id | 저장소, 바이트 객체 1개 | 해시·범위·접근 권한과 함께 참조 |
| boot_id | Android 기기 부팅 1회 | 다른 boot의 native IDs/시각을 결합하지 않음 |

`context = {task_id, session_id, user_id, display_id, boot_id}`이며 태스크 생성 전에는
`task_id/session_id`가 null이다. v1 실행/관측은 `display_id=0`만 지원한다.
다른 사용자/화면 접근 요청은 별도 권한·capability가 없으면 거부한다.
Binder UID/PID는 요청 body에서 신뢰하지 않는다. Binder 진입 즉시 실제 호출자 신원을 보존해 작업 큐에 전달한다.

## 시계와 기한

| 용도 | clock_domain | 의미 |
| --- | --- | --- |
| 현재 framework 추적 | DEVICE_MONOTONIC | CLOCK_MONOTONIC/System.nanoTime, suspend 시간 제외 |
| 기기 작업 만료 | DEVICE_BOOTTIME | elapsedRealtimeNanos 계열, suspend 포함 |
| 기존 호스트 관찰 | HOST_MONOTONIC | 호스트에서만 비교 가능 |
| 사람이 보는 기록 | UTC | RFC3339, 지연·순서 판정에 사용하지 않음 |

`Timestamp={clock_domain,boot_id,ns}`를 사용한다. 다른 clock_domain/boot_id의 값을 직접 빼지 않는다.
UTC는 별도 created_at 같은 RFC3339 필드이며 Timestamp.ns로 인코딩하지 않는다.
기한은 수신 시 `timeout_ms`의 남은 예산으로 변환한다. 하위 작업 예산은 남은 상위 예산을 넘지 않는다.
최초 접수의 만료 시각을 저장하며 동일 ID 재시도가 기한을 늘릴 수 없다. 재전송의 더 짧은 예산은 허용한다.
Gateway에는 기기의 절대 나노초 deadline을 보내지 않고 남은 밀리초 예산을 보낸다.
timeout은 작업 미실행을 보장하지 않는다. 특히 입력 실행은 원장 조회·재관찰이 필요하다.

## 비동기 호출과 오류

계약의 `submitX(req, listener)`는 AIDL oneway 제출로 매핑한다. Binder 전송 성공은 접수 성공이 아니다.
worker가 권한·payload·중복을 검사하고 durable 접수 후 `onAccepted(Receipt)`를 보낸다.
완료는 `onCompleted(OperationResult)`, 오류는 `onFailed(Error)`로 알린다.
여기서 Receipt/OperationResult는 API별 구체 타입이다. 별도 타입이 없는 접수는
`Receipt={request_id,operation_id,state=ACCEPTED}`, 취소는
`CancelReceipt={request_id,operation_id,outcome=REQUESTED|ALREADY_TERMINAL,final_state|null}`을 쓴다.
작은 상태 조회와 version/capability 조회만 동기 호출할 수 있다. 네트워크·모델·캡처·대용량 IO는 동기 Binder 호출에 넣지 않는다.

`Error={code,message,retryable,request_id,operation_id,details}`. message는 디버깅용이며 문자열로 분기하지 않는다.

| code | 의미·호출자 처리 |
| --- | --- |
| INVALID_ARGUMENT / INCOMPATIBLE_VERSION | 요청 수정, 같은 payload 재시도 금지 |
| PERMISSION_DENIED / USER_UNAVAILABLE | 권한·사용자 상태 확인; 자동 권한 확대 금지 |
| UNSUPPORTED / CAPABILITY_MISMATCH | 지원 기능 재협상; 모델을 바꿔도 실행 의미를 바꾸지 않음 |
| NOT_FOUND / EXPIRED | 핸들 재사용 금지, 필요하면 새 관측 |
| STALE_OBSERVATION / TARGET_CHANGED | 입력 미실행; 현재 화면 재관찰 |
| TARGET_AMBIGUOUS / BUSY | 다른 대상을 추정 클릭하지 않음; 직렬화/새 관측 |
| IDEMPOTENCY_CONFLICT | 같은 ID의 다른 payload, 호출자 버그 |
| DEADLINE_EXCEEDED / CANCELLED | 원장으로 실제 수행 여부 확인 |
| UNAVAILABLE / RESOURCE_EXHAUSTED | backoff 또는 백엔드 재선택; 이미 실행한 행동 재생 금지 |
| EXECUTION_UNKNOWN / INTERNAL | 실행 여부·효과가 불명확, 재관찰 및 기록 |

`retryable=true`는 추론/조회/전송 재시도 가능성이다. 부작용 있는 행동의 재실행 허가가 아니다.

## 바이트·이벤트 크기

스크린샷·트리 원문·긴 trace는 [ArtifactRef](evidence-and-storage.md)로 전달한다.
Binder 제어 DTO는 최대 64 KiB로 제한하고 큰 바이트는 read-only ParcelFileDescriptor를 사용한다.
전체 Observation/DecisionRequest 같은 논리 DTO가 이 한도를 넘으면 잘라 보내지 않고 JSON artifact와 FD로 전달한다.
필드·범위 검증은 동일하게 적용한다. 실제 서비스 이름·FD 매핑·플랫폼 연결은 [Android 바인딩](android-bindings.md)을 따른다.
이벤트는 소유 stream 내 증가하는 `seq`를 가지며, callback은 메인 스레드를 가정하지 않는다.
순서 복구와 유실 처리는 [이벤트 계약](evidence-and-storage.md), 기본 기한은 [수명주기](lifecycle.md)에 정의한다.
