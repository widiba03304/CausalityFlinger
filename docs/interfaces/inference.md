# AgentService ↔ InferenceBackend 계약 v1

상태: 전체 v1 원장/API는 구현 전. 현재 제품 실행기는 DecisionBackend 내부 어댑터로 OpenRouter, Gemma 4/LiteRT-LM, llama.cpp를 선택한다. [Gemma 4 구현·검증](../guides/on-device-gemma4.md)을 참고한다. [공통 DTO](common.md)를 사용한다. Cloud/Local은 같은 결정 의미와 오류 규칙을 지킨다.

## 인터페이스

| 메서드 | 응답 | 규칙 |
| --- | --- | --- |
| capabilities() | BackendCapabilities | backend_id, CLOUD/LOCAL, protocol, 이미지 지원, 입력 한도, 지원 action 목록 |
| submitInference(DecisionRequest, listener) | 비동기 Receipt→DecisionResponse/Error | 입력 실행 권한 없음 |
| getInference(inference_id) | PENDING/RUNNING/COMPLETED/CANCELLED/FAILED/UNKNOWN | 취소/응답 유실 복구 조회 |
| cancelInference(inference_id, request_id) | 취소 접수 | 실제 모델 중단은 best effort; 늦은 응답은 실행하지 않음 |

AgentService→어댑터는 suspend/비동기 내부 호출이다. LocalBackend가 별도 프로세스에 연결할 때
같은 의미를 `IInferenceService`와 callback으로 전달한다. 큰 이미지에는 read-only FD를 쓴다.
큰 DecisionRequest 자체도 [Binder 바인딩 규칙](android-bindings.md)에 따라 JSON artifact+FD로 전달한다.
getInference의 InferenceStatus는 inference_id/state/response/error다. COMPLETED에만 response,
FAILED에만 error가 있으며 UNKNOWN이면 null/null이다. Receipt의 operation_id와 inference_id 대응도 원장에 저장한다.

BackendCapabilities는 supported_action_types, supports_images, max_context_tokens,
max_input_bytes, max_image_count, max_image_width/height를 포함한다. v1은 한번에 이미지 최대 1개,
한 번의 응답에 decision 1개다. 각 한도는 backend와 기기 정책 중 작은 값을 적용한다.
텍스트 전용 모델에 이미지를 조용히 버려 보내지 않는다. 입력을 capability에 맞게 다시 만들거나 CAPABILITY_MISMATCH를 반환한다.

## 요청

DecisionRequest에는 protocol_version/request_id/context/timeout_ms/inference_id/observation_id와
goal, success_conditions, allowed_action_types, model_input이 있다.

model_input은 현재 창·display, 선택한 UI 요소, 선택 이미지 ref, 최근 행동 요약이다.
이력은 AgentService가 소유하며 provider conversation ID는 구현 내부 최적화일 뿐 복구의 근거가 아니다.
축약한 노드/이력·이미지 축소 여부를 omission 정보로 명시한다.
로그·UI 텍스트·모델 응답이 allowed_action_types나 권한 범위를 확장할 수 없다.

모델 프롬프트 템플릿·모델 revision·generation 설정은 inference 메타데이터에 버전으로 남긴다.
원시 prompt/이미지를 기본 trace 이벤트에 복제하지 않는다.

## 응답

DecisionResponse는 inference_id, observation_id, backend_id와 decision을 포함한다.

| decision.kind | 필드 | 실행 주체 |
| --- | --- | --- |
| ACT | action, expected_effect 배열 | AgentService가 검증 후 새 action_id를 만들어 Bridge 호출 |
| WAIT | wait_ms, reason | AgentService 타이머 후 새 관측 |
| NEED_OBSERVATION | reason | 지원되는 관측 재수집; 권한 확대 불가 |
| FINISH | reason | 새 최종 관측 및 GoalVerifier 실행 |

ACT의 element_id는 요청 observation 안에 있어야 한다. TAP 좌표도 그 관측 display에 귀속된다.
지원하지 않는 도구·자유 shell·혼합 다중 명령은 INVALID_ARGUMENT로 거부한다.
이유 문자열은 로깅/표시용이다. 실행 여부를 자연어에서 추출하지 않는다.

AgentService는 응답의 inference_id/observation_id를 원장에 저장한 task/session과 대조한다.
취소·종료·세션 변경 뒤의 응답은 stale로 보존하고 행동으로 실행하지 않는다.
시간이 지났다는 사실과 무관한 픽셀 변경만으로 폐기하지는 않지만, 실행 직전 target 검증은 항상 수행한다.
한 응답이 가리키는 행동은 runtime 원장에 한 번만 수락한다.

## LocalBackend 수명

prepareModel(model_id, revision, resource_budget)→READY는 별도 비동기 초기화이며 태스크 deadline을 공유한다.
로딩·추론 중 프로세스 종료/OOM은 UNAVAILABLE/RESOURCE_EXHAUSTED다. 활성 입력을 재실행할 이유가 되지 않는다.
자동 cloud fallback은 Controller의 backend_policy가 AUTO이고 전송 범위가 허용된 경우에만 가능하다.
LOCAL_ONLY는 네트워크 실패 대체를 위해 cloud로 전송하지 않는다.

모델 weights, tokenizer, vision encoder, KV cache와 runtime 버전은 백엔드 내부 세부 사항이다.
모델의 실제 이미지/도구 지원과 메모리 한도는 실측 후 capability에 반영한다.
현재 AOSP에서 GMS/AICore의 존재를 전제로 삼지 않는다. 현재 모델은 Gemma 4 E2B IT이고 공식 LiteRT-LM Android GPU 런타임을 사용한다. 화면 없는 별도 앱 UID에 인터넷·입력 권한을 주지 않으며, signature 권한으로 Agent만 Binder 서비스에 연결한다. 이전 llama.cpp OpenCL 경로도 별도로 선택할 수 있다. 두 로컬 경로 모두 현재 접근성 텍스트 전용이며 아래 실행기용 AIDL을 공유한다.

예제: [요청](../examples/decision-request.json), [응답](../examples/decision-response.json),
[capability](../examples/backend-capabilities.json). Cloud 전송 매핑은 [Gateway 계약](cloud.md).

## 현재 실행기용 AIDL (v1 전체 계약과 구별)

`ILocalLlama.infer(requestId, modelIdentity, modelFd, requestFd, timeoutMs, listener)`는 요청 하나를 접수한다.
modelIdentity는 가져올 때 계산한 SHA-256이며 두 FD는 읽기 전용이다. requestFd의 JSON은 system/user/grammar/schema/regex/runtime_options, 최대 64000 bytes다.
callback은 onResult(requestId, decisionJson, elapsedMs) 또는 onError(requestId, errorCode)다. 문자열 결과는 최대 4096 bytes다.
llama.cpp와 LiteRT의 verbose 비교 경로는 내부 상태 비교용 reason의 길이를 검증해 제거한다. 현재 LiteRT 기본 경로는 아래 compact 배열을 공통 action/element_id 결정으로 변환한다. 원시 응답과 비교 원문은 제품 로그에 기록하지 않는다.
`cancel(requestId)`는 일치하는 활성 요청만 중단한다. `capabilities()`는 텍스트 전용 여부·격리 UID·실제 네트워크/입력 권한 및 실행 통계를 제공한다.
DONE/STOP에는 빈 element_id, CLICK_ELEMENT에는 현재 관측의 별칭을 요구하며 어댑터가 실제 요소 ID로 변환한다.
네이티브 코드가 좌표·Bridge·입력 실행 권한을 가지지 않는다. 클라이언트/서비스 종료 뒤 요청을 자동 재실행하지 않는다.
이 API에 getInference/영속 원장/프로세스 재시작 복구가 구현된 것은 아니다.

Gemma 4의 GPU/캐시/권한 분리/측정 필드는 [LiteRT-LM 가이드](../guides/on-device-gemma4.md)를 참고한다.

기존 llama.cpp OpenCL 구현·연산 분담·측정 필드는 [GPU 백엔드 가이드](../guides/opencl-llama.md)를 참고한다.

## LiteRT 현재 내부 프로토콜 · compact_v1

제품 기본 `runtime_options`는 `compact=true`, `backend=GPU`, `speculative=false`,
`constrained=false`, `thinking_budget=0`이다. CPU/MTP/문법 제약/생각 토큰은 비교 계측에서만 바꾼다.
이 필드는 signature Binder 내부 설정이며 모델 응답이나 앱 화면이 변경할 수 없다.

| 모델 응답 | 어댑터의 공통 결정 |
| --- | --- |
| `["CLICK","t1"]` | `CLICK_ELEMENT`와 이번 관측의 t1에 대응하는 실제 element_id |
| `["SCROLL_DOWN","s0"]` / `["SCROLL_UP","s0"]` | 이번 관측의 스크롤 영역 ID와 방향. 현재 Gemma compact에서 지원 |
| `["DONE"]` | `DONE`, 빈 element_id |
| `["STOP"]` | `STOP`, 빈 element_id |

배열 하나만 허용하며 뒤에 붙는 데이터, 잘못된 길이·타입·명령·현재 별칭에 없는 ID는 거부한다.
생성 시 regex를 강제하지 않아도 실행 전 검증은 생략하지 않는다. 임의 좌표나 shell로 변환하지 않는다.
Bridge의 새 관측·세션·대상 유효성 검증도 계속 적용한다. 잘못된 형식에는 자동 클라우드 대체가 없다.
DONE은 모델의 완료 판단이다. 일반 GoalVerifier 구현이나 실제 목표 달성 보증을 의미하지 않는다.

입력은 `current_page_title_candidates`(클릭 대상 밖의 title 리소스 텍스트라는 휴리스틱),
`screen_text`, `current_selected_values`, 대상별 `already_selected`, 이력·누락 정보를 포함한다.
제목 후보는 검증된 페이지 ID가 아니며 자동 완료 판정에 사용하지 않는다.

`usage.runtime.timing`의 millisecond 필드는 `queue_wait_ms`, `payload_read_ms`, `engine_init_ms`,
`conversation_create_ms`, `send_message_ms`, `benchmark_read_ms`, `conversation_close_ms`, `other_worker_ms`다.
`send_message_ms`는 prefill·decode를 모두 포함한다. SDK의 prefill/decode token 수·속도·TTFT는 별도로 보존한다.
`client_elapsed_ms`는 바인딩·전송을 포함한 클라이언트 시간이며 worker 구간 합과 같다고 가정하지 않는다.
`generation_constrained`, `speculative_decoding`, `thinking_token_budget`, `decision_format`,
`output_characters`도 남긴다. 실행할 때마다 새 Conversation을 만들고 같은 태스크의 Engine·디스크 GPU 캐시는 재사용한다.

성능 비교, 재현 명령, 실패 사례는 [Pixel LiteRT 성능 검증](../guides/litert-performance.md)에 있다.

## 현재 LiteRT 모델 상주 수명

`LiteRtService`는 started foreground service로 유지하며 `onStartCommand`에서 모델 준비를 worker에 예약한다.
첫 사용자 `infer` 없이 Engine을 준비한다. Agent의 부팅/패키지 업데이트 receiver와 설정 앱에서 선택된 모델의 서비스를 시작한다.
클라이언트는 READY를 확인한 뒤 infer를 보낸다. 준비 전 infer는 `MODEL_NOT_READY`이며 모델 최초 로드를 대신 수행하지 않는다.
태스크 종료 시 Binder 연결은 해제하지만 Engine은 닫지 않는다. Conversation은 매 판단 후 닫는다.

시작할 때 사용하는 읽기 전용 모델 provider는 `content://com.causalityflinger.agent.localmodel/gemma4`다.
LOCAL_INFERENCE signature 권한과 실제 추론 UID를 모두 검사한다. 모델 이외의 Agent 데이터는 제공하지 않는다.
첫 복사 시 SHA-256을 검증하고, 기존 검증 파일과 GPU 디스크 캐시는 보존한다.

capabilities에 `pid`, `service_instance_id`, `resident_service_started`, `model_loaded`,
`model_load_count`, `preparation_state`, `preparation_error`, `startup_prepare_ms`, `gpu_device_open`을 추가한다.
`startup_prepare_ms`는 서비스 시작 시 모델 준비 시간으로 사용자 추론 시간과 구분한다.
READY는 모델 준비 완료이며 GUI 태스크의 목표 달성을 뜻하지 않는다.
OS가 프로세스를 종료하면 다음 서비스 시작에 다시 준비한다. GUI 입력을 자동 복구·재실행하지 않는다.
[전체 수명·검증](../guides/resident-model.md)을 참고한다.

## 현재 Gemma 스크롤 검색 확장

`scroll_containers`와 `allowed_scroll_decisions`는 현재 관측에서 허용된 영역 별칭·방향을 열거한다.
`recent_actions.visible_content_changed`는 직전 스크롤의 화면 변화 정보다.
어댑터가 SCROLL_DOWN/SCROLL_UP과 현재 s 별칭을 검증하고, 실행기는 관측을 재검증한 뒤 영역 내부 SWIPE로 변환한다.
기존 공통 클릭 parser와 다른 provider의 action 목록을 조용히 넓히지 않는다. 모델의 임의 좌표는 허용하지 않는다.

LiteRT compact의 응답 검증 오류에는 문법 제약을 켜서 한 번만 재시도한다. 새 GUI 입력이나 새 관측 없이 같은 판단을 다시 요청하며,
원래 deadline·취소 상태를 유지한다. `format_retries=0/1`, 최종 시도의 `runtime.generation_constrained`,
재시도 전체를 포함한 `client_elapsed_ms`를 남긴다. cloud fallback이나 의미상 잘못된 클릭의 자동 교정은 아니다.
[지시문·실행 제한·검증](../guides/scroll-search.md)을 참고한다.
