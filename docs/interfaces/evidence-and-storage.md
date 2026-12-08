# 계측·이벤트·TraceStore 계약 v1

상태: 구현 전. 현재 로그와 호스트 도구의 실제 의미는 [GUI 가이드](../guides/gui-tracing.md)에 있다.

## TraceCollector

| API | 요청 | 결과 |
| --- | --- | --- |
| subscribeEvidence | context, filter, after_seq, listener | subscription_id, EvidenceBatch/GAP |
| queryEvidence | context, action_id, evidence_window | 근거 목록·coverage·계보·모호성 |
| unsubscribe | subscription_id | 수집 해제 |

초기 어댑터는 logcat의 `CausalityGUI schema=1`, `CausalityAction schema=agent1`을 읽는다.
정식 서비스에서는 bounded queue/ring을 사용할 수 있지만 동기 수집자를 입력/렌더링 hot path에 연결하지 않는다.
schema=1 원본을 새 인터페이스 protocol_version=1.0과 혼동하지 않는다.

EvidenceFact는 kind, state, source, correlation, native_ids, observed_at, artifact_ref를 가진다.
kind는 INPUT_INJECTED/INPUT_DELIVERED/INPUT_ACK/APP_HANDLED/VIEW_DISPATCH/VIEW_CLICK/TEXT_CHANGED/
RENDER_ATTEMPT/FRAME_SUBMITTED/BUFFER_LATCHED/GPU_COMPLETED/DISPLAY_PRESENTED/WINDOW_FOCUS/DROP이다.
state는 TRUE/FALSE/UNKNOWN/UNSUPPORTED이고, correlation은 EXACT_ID_CHAIN/CANDIDATE/AMBIGUOUS/UNAVAILABLE다.
원본 scope key는 `(boot_id,pid,tid,layer,op,span)`이다. 재시작한 PID나 다른 boot의 ID를 결합하지 않는다.

native_ids에는 event_id(uint32 정규화), dispatch_seq, pid/window, vsync_id,
surface/frame, queue/frame, transaction/merged IDs, layer/buffer, split parent/child를 담을 수 있다.
서로 다른 종류의 id를 하나의 전역 id로 해석하지 않는다.

| 관측 | 허용되는 해석 |
| --- | --- |
| publish + 같은 seq/event의 앱 수신/ACK | 대상 앱 채널 전달·처리 응답 |
| HWUI.drawFrame의 input_id | 렌더링 시도와 입력의 연결 |
| HWUI.render did_draw/did_swap/error와 out_id | 실제 성공 swap의 제출 프레임 |
| SF.latch new_buffer_latched=1 + layer/frame/buffer | 실제 선택된 새 버퍼 |
| HWUI.surfaceStats gpu_completed_known=1 | 해당 callback의 GPU/acquire 시각 |
| SF.presentFence present_time_known=1 | 지원되고 신뢰 가능한 실제 fence 시각 |
| CausalityAction의 시작/끝과 좌표·종류 | 직렬 명령 구간의 후보 연결; native action ID 전파 아님 |

현재 PresentFences=false이면 DISPLAY_PRESENTED는 UNSUPPORTED다. native OUT·앱 ACK·dirty 영역·트리 안정화로 대체하지 않는다.
캡처 중간 유입/유실/부분 scope는 coverage에 표시하고 완전한 ID 연결의 증거에서 제외한다.
드롭·키 반복·취소·fallback의 모든 합성 계보가 완전하다고 가정하지 않는다.

## 이벤트 배달

EventEnvelope는 protocol_version, context, stream_id, seq, event_type, emitted_at, payload_ref를 가진다.
seq는 stream 안에서 증가한다. 재전달은 허용하므로 `(stream_id,seq)`로 deduplicate한다.
전역 stream 간 순서는 보장하지 않는다. 재연결은 after_seq로 replay한다.
보존 범위를 벗어나면 GAP(first_available_seq,dropped_count)를 보내고 snapshot/query를 요구한다.
손실 수는 알 수 없으면 null로 표기한다.

초기 제한은 batch 최대 64개, callback batch 64 KiB 이하, 구독별 큐 256개다.
느린 소비자는 telemetry를 유실할 수 있으며 GAP을 받는다. 영속 태스크/행동 원장 갱신은 telemetry 유실과 별개다.
메인/Binder callback 스레드에서 inference·캡처·재연결을 직접 수행하지 않는다.

## TraceStore 소유권

AgentService는 TaskLedger/InferenceLedger/ObservationIndex의 단일 writer다.
Bridge는 SessionLedger/ActionLedger의 단일 writer다. 두 APK가 같은 DB 파일을 직접 공유하지 않는다.
AgentService의 행동 상태 복사본보다 Bridge.getAction이 입력 실행 여부에 대해 우선한다.
컴포넌트 간 원자적 DB transaction은 보장하지 않으며 [재조정](lifecycle.md)으로 복구한다.

| API | 동작 |
| --- | --- |
| commitTaskTransition(task_id, expected_version, transition) | CAS로 상태·event를 함께 저장 |
| reserveAction(action_id, payload_hash, context) | 입력 전에 durable 중복 방지 예약 |
| updateAction(action_id, expected_version, evidence) | 실행 사실 상태 커밋 |
| putObservation(observation) | immutable 메타데이터 저장 |
| beginArtifact(metadata) / commitArtifact(hash,length) | 쓰기 완료·검증 뒤 ref 발급 |
| openArtifact(context, artifact_id) | 권한 확인 뒤 read-only FD와 메타데이터 |
| replayEvents(stream_id,after_seq,limit) | 순서 있는 원장/이벤트 조회 |
| enforceRetention(budget) | 고정된 활성 항목을 보존하면서 회수 |

ArtifactRef는 `{location,store_id,artifact_id,mime_type,sha256,byte_length}`다.
location은 DEVICE 또는 GATEWAY이며 기기 로컬 경로·임의 URL은 포함하지 않는다.
store_id로 Agent/Bridge의 해당 저장소 Binder에 라우팅한다. 다른 APK의 ref를 자신의 DB에서 직접 열지 않는다.
LocalBackend의 IInferenceService에는 같은 ref와 ID로 대응되는 read-only FD attachment를 전달한다.
read-only FD의 receiver가 사용 후 close한다. sender는 복제한 전달용 FD를 닫는다.
artifact_id는 만료 뒤 재사용하지 않는다. 바이트 객체는 immutable이고 hash/length를 확인한다.
이미지·UI 트리·긴 로그는 ref로, 짧은 상태와 핵심 요소는 DTO로 전달한다.

## 보존·다중 사용자

모든 레코드는 소유 UID, user_id, task/session에 귀속된다. 다른 사용자 잠금 해제 상태를 추정하지 않는다.
태스크 내용과 관찰은 사용자 잠금 해제 뒤 credential-encrypted 저장소에서 사용한다.
부팅 전 저장소에는 바인딩에 필요한 비민감 상태만 둔다.

초기 운영 기본값: 종료 태스크 7일, 캡처/trace 바이트 24시간 또는 256 MiB 예산 중 먼저 도달한 것.
활성 작업·진행 중 업로드의 artifact와 미확정 action 원장은 회수하지 않는다.
action 중복 방지 tombstone은 태스크 종료 후 최소 24시간 보존한다. 조회 시 만료된 ID는 EXPIRED다.
원장 보존을 위한 공간이 부족하면 새 행동을 RESOURCE_EXHAUSTED로 거부하고 먼저 입력하지 않는다.
모델 weights/KV cache는 별도 자원 예산이며 trace 회수 정책에 포함하지 않는다.

삭제·보존 정책은 기기 데이터와 Gateway 업로드 각각 적용한다. UI 원문·이미지는 접근 제어된 artifact이며 기본 로그에 복제하지 않는다.
