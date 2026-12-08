# CloudBackend ↔ CloudGateway HTTP 계약 v1

상태: 구현 전. 공급자별 응답은 Gateway에서 [공통 DecisionResponse](inference.md)로 정규화한다.
이 Gateway 경유 배치에서는 단말이 공급자 API 키를 보관하지 않는다.
사용자 요청으로 구현한 직접 연결 설정은 [설정 앱 계약](settings.md)을 따르며 이 Gateway API와 구분한다. Gateway는 기기 인증에서 얻은 principal로 요청을 scope한다.
이름이 같은 task/request/artifact ID만으로 다른 principal의 자료에 접근할 수 없다.

## 전송

- HTTPS, JSON은 `Content-Type: application/json`. 비밀은 query string에 넣지 않는다.
- `Authorization: Bearer <short-lived-device-token>` 사용. 토큰 발급/등록은 배포 환경의 관리 API이며 모델 도구로 노출하지 않는다.
- 변경 요청은 `Idempotency-Key: <request_id>`를 보낸다. JSON body의 request_id(추론은 decision_request.request_id)와 다르면 400. binary PUT은 header ID와 예약된 upload_id/hash로 검증한다.
- 같은 principal+request_id+정규 payload는 같은 결과/job을 돌려준다. 다른 payload는 409 IDEMPOTENCY_CONFLICT.
- 입력 캡처/실행의 지시를 서버가 단말에 push하는 엔드포인트는 v1에 없다.

## 엔드포인트

| 메서드·경로 | body / 성공 응답 | 의미 |
| --- | --- | --- |
| GET /v1/capabilities | GatewayCapabilities, 200 | models 배열의 model_alias와 BackendCapabilities |
| POST /v1/artifact-uploads | ArtifactUploadRequest → ArtifactUploadReceipt, 201 | 업로드 예약, upload_id/expires_in_ms 반환 |
| PUT /v1/artifact-uploads/{upload_id}/content | 정확한 binary → Gateway ArtifactRef, 200 | 해시·길이 검증 후 읽기 가능 |
| POST /v1/decisions | CloudDecisionRequest → CloudJob, 202 | 추론 접수, PENDING/RUNNING 또는 재요청의 기존 상태 |
| GET /v1/decisions/{job_id} | CloudJob, 200 | PENDING/RUNNING/COMPLETED/FAILED/CANCELLED |
| DELETE /v1/decisions/{job_id} | CloudCancelRequest → CloudJob, 202 | best-effort 취소 |

CloudDecisionRequest는 `model_alias`와 공통 `decision_request`를 감싼다.
ArtifactUploadRequest는 protocol_version/request_id/mime_type/byte_length/sha256,
CloudCancelRequest는 protocol_version/request_id/timeout_ms를 가진다.
CloudJob에는 job_id/inference_id/state/response/error/retry_after_ms가 있다.
COMPLETED일 때만 response가 존재하고, FAILED일 때만 error가 존재한다. 상태와 payload의 조합이 다르면 protocol error다.
FINISH를 포함한 response도 태스크 종료 명령이 아니라 모델 결정이다.

기본 polling 간격은 250ms에서 시작해 최대 2초로 늘리며 서버 retry_after_ms와 남은 deadline을 따른다.
실시간 token 스트리밍은 v1 범위가 아니다. 추후 추가해도 완성·검증된 DecisionResponse만 실행 후보가 된다.

## 아티팩트 매핑

CloudBackend는 device ArtifactRef를 read-only로 열고 필요 바이트만 업로드한다.
공급자 전송 전에 등록된 screenshot과 UI 범위 정책을 적용한다.
공통 DTO의 screenshot 참조를 `location=GATEWAY`인 새 ArtifactRef로 변환하며 observation_id/해시는 추적 가능하게 보존한다.
Gateway는 `location=DEVICE` 참조, 기기 로컬 경로/FD, 임의 다운로드 URL을 받지 않는다.
업로드가 완료되지 않았거나 hash/byte_length가 맞지 않으면 추론을 시작하지 않는다.
공급자 API의 image/file ID는 Gateway 내부 정보이며 Android action target으로 반환하지 않는다.

## 기한·재시도·오류

decision_request.timeout_ms는 수신 시 남은 추론 예산이다. 서버는 내부 monotonic deadline으로 바꾼다.
클라우드 응답이 기기 deadline을 연장하지 못한다. timeout 뒤 job 조회/취소는 가능하지만 늦은 응답의 행동은 실행하지 않는다.
HTTP 재전송은 동일 inference_id/request_id로 한다. 원격 job 중복 방지는 기기 입력의 exactly-once 보장과 별개다.

| HTTP | 오류 예 |
| --- | --- |
| 400 | INVALID_ARGUMENT, INCOMPATIBLE_VERSION |
| 401/403 | 인증 만료, PERMISSION_DENIED |
| 404/410 | NOT_FOUND, 만료된 job/artifact |
| 409 | IDEMPOTENCY_CONFLICT |
| 413 | 입력/이미지 크기 제한 초과 |
| 429 | RESOURCE_EXHAUSTED, Retry-After 사용 |
| 502/503 | 공급자 오류, UNAVAILABLE |
| 504 | DEADLINE_EXCEEDED |

오류 body는 공통 Error다. 401 갱신은 1회, 429/5xx는 남은 예산에서 backoff 재시도한다.
4xx를 다른 행동으로 바꿔 자동 보정하지 않는다. 단말은 네트워크 재시도를 이유로 Bridge 행동을 재실행하지 않는다.

job 결과/중복 키는 종료 후 최소 24시간 보관한다. 이미지 업로드는 기본 1시간 만료이며 실행 중 job이 참조하면 종료까지 고정한다.
provider 로그/저장 정책과 배포별 인증은 출시 전 설정해야 한다. 이 문서는 실제 서버가 존재함을 뜻하지 않는다.

예제: [CloudDecisionRequest](../examples/cloud-request.json), [CloudJob](../examples/cloud-job.json).
