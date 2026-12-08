# 서비스 시작 시 Gemma 모델 준비·메모리 상주

현재 Gemma 4/LiteRT 경로는 **서비스 시작 시 모델을 로드하고, 요청이 끝나도 Engine을 유지**한다.
첫 사용자 프롬프트를 모델 로드의 시작점으로 사용하지 않는다.
이전에는 한 요청의 여러 클릭에서는 재사용했지만, 요청이 끝나 Binder 연결을 해제하면 Engine도 닫았다.

## 시작과 수명

| 시점 | 동작 |
| --- | --- |
| LiteRT 모델이 선택되고 설치된 상태에서 설정 앱 열기·선택·가져오기 완료 | 추론 foreground service 시작 |
| 부팅 완료 또는 Agent APK 업데이트 | 선택된 LiteRT 모델이 있으면 서비스를 시작 |
| 추론 서비스 시작 | worker에서 모델 준비. `PREPARING → READY`, 사용자 추론 요청 불필요 |
| 준비 중 요청 도착 | Agent가 READY를 기다림. 초기화를 중복 실행하지 않음 |
| 첫 사용자 요청 | 이미 초기화한 GPU Engine 재사용 |
| 각 판단 종료 | Conversation을 닫아 현재 판단의 상태 정리 |
| 전체 요청 종료·Agent Binder 연결 해제 | Engine과 GPU 리소스 유지. 유휴 시간에 따른 자동 해제 없음 |
| 다음 요청 | 새 Conversation과 현재 화면 입력으로 같은 Engine 재사용 |
| 모델 제거 | 설정 앱이 추론 서비스를 중지하여 메모리 해제. 기존 디스크 캐시는 보존 |
| OS 프로세스 종료·명시적 강제 종료·재부팅·추론 APK 업데이트 | 기존 메모리는 소멸. 서비스가 다시 시작되면 모델을 다시 로드 |

`START_STICKY`와 `specialUse` foreground service로 서비스의 수명을 태스크 바인딩과 분리한다.
foreground 상태는 메모리 상주의 우선순위를 높이지만, Android의 메모리 회수나 사용자의 강제 종료를 막는 보장은 아니다.
재시작은 새 모델 준비를 포함하며, 종료된 GUI 작업을 자동 재실행하지 않는다.
이 변경은 현재 선택된 LiteRT 경로에 적용한다. 보존된 llama.cpp 경로의 수명은 바꾸지 않았다.

## 모델 전달과 권한

서비스 시작 시 Agent의 `content://com.causalityflinger.agent.localmodel/gemma4`에서 읽기 전용 FD를 연다.
provider는 signature 권한과 **호출자의 실제 추론 앱 UID**를 모두 검사한다.
현재 가져온 pinned Gemma 모델 하나만 제공하며, 임의 경로·쓰기·query/insert/update/delete를 지원하지 않는다.
처음에는 추론 앱에 복사하면서 크기·SHA-256을 검증한다. 이미 검증해 보관한 파일과 GPU 컴파일 캐시는 재사용한다.

추론 앱은 별도 UID이고 인터넷·입력 권한을 계속 갖지 않는다.
새로 사용하는 권한은 foreground service 유지와 읽기 전용 모델 provider 접근에 관한 것이다.
Agent에는 부팅 완료 수신을 추가한다. 일반 로그에 모델 프롬프트나 응답을 추가하지 않는다.

서비스 시작에서 Engine을 준비하고, Agent는 `capabilities()`의
`resident_service_started`, `model_loaded`, `preparation_state=READY`를 확인한 후 `infer`를 보낸다.
모델이 없는 상태의 `infer`는 `MODEL_NOT_READY`로 거부한다. 기본 모델의 최초 초기화를 `infer`에서 수행하지 않는다.
CPU/MTP 비교를 위해 이미 준비된 Engine의 설정을 변경하는 계측 경로는 별도로 유지한다.

상태 확인용 메타데이터는 `pid`, `service_instance_id`, `model_load_count`, `startup_prepare_ms`,
`preparation_state`, `preparation_error`, `gpu_device_open`이다. 요청별 통계의
`runtime.model_cache_hit`와 함께 보면 서비스 재시작·모델 재로딩·재사용을 구분할 수 있다.
모델 가중치를 유지하는 것이며, 이전 요청의 대화 내용이나 KV 상태를 다음 요청에 이어 붙이는 기능은 아니다.

## 실물 Pixel 8 Pro 검증

| 검사 | 결과 |
| --- | --- |
| 추론 호출 전 모델 준비 | READY, GPU 장치 열림, load count 1, 추론 통계는 빈 객체 |
| 서비스 시작 시 모델 준비 | 3,044ms. 기존 모델·GPU 디스크 캐시 사용 |
| Agent 강제 종료 | 추론 PID 19800 유지 |
| 새 Agent 프로세스의 첫 요청 | 같은 서비스 인스턴스·load count 1·cache hit |
| 서로 다른 요청의 판단 | 1,537 / 1,507ms, 사이에 연결 해제·2초 대기, 재로드 없음 |
| 취소·이후 재요청 | 133ms에 취소, 이후 같은 Engine으로 CLICK/DONE 통과 |
| 추론 프로세스 유휴 메모리 | Android 보고 PSS 약 2.25GiB / RSS 약 2.38GiB |
| 실제 GUI 조작 | 프롬프트 입력 → Display → Screen timeout → 2 minutes, 3회 클릭·6 events |
| 실제 판단 시간 | 1,643 / 1,508 / 1,459ms. 세 판단 모두 cache hit, 초기화 구간 10 / 3 / 3ms |
| 목표 독립 검증 | UI와 `screen_off_timeout=120000` 확인 후 기존 `600000` 복원 |
| 기기 / 호스트 검사 | 46 / 60개 통과 |
| 원본 영상 | 22.93초. PC Downloads에 `Pixel8Pro-Gemma4-resident-demo.mp4` 전달 |

앱이 바인딩하지 않는 유휴 상태에서도 Android가 `isForeground=true`, `startRequested=true`로 보고하는 것을 확인했다.
이번 검증은 재부팅 없이 추론 서비스의 cold start를 수행했다. 부팅/패키지 업데이트 receiver는 등록했으며 실제 재부팅 시험을 수행했다고 주장하지 않는다.

기존 응답 축약·생성 문법 제약 설정과 파서·Bridge 재검증은 그대로다.
이미 열린 페이지를 완료로 판단하지 못하는 알려진 모델 오류와 일반 GoalVerifier 미구현도 그대로 남는다.
이 변경은 모델 수명에 관한 것이며, 모델 판단 정확도를 개선했다고 주장하지 않는다.

```bash
bash scripts/build-agent-sdk.sh
python3 scripts/test-litert-gemma4-pixel.py --install-apks \
  --output-dir artifacts/litert-resident-model
python3 scripts/pixel-prompt-demo.py --resident
python3 -m unittest discover -s tests
```

`startup` 검사는 첫 추론 전에 Engine이 로드됐는지 확인한다.
이어서 Agent를 강제 종료하고도 추론 PID가 유지되는지, 다음 프로세스의 첫 요청이 준비된 모델을 쓰는지 확인한다.
`resident`는 독립 backend 인스턴스 사이에 연결을 해제하고도 같은 Engine을 재사용하는지 검사한다.
취소는 warm 모델에서도 확실히 진행 중인 요청을 취소하도록 100ms 시점에 요청하며, 이후 새 요청으로 복구를 검증한다.

- [최종 검증](../../artifacts/litert-resident-model/validation.json)
- [첫 추론 이전의 준비 상태](../../artifacts/litert-resident-model/startup.json)
- [Agent 종료 뒤 서비스 유지](../../artifacts/litert-resident-model/lifetime.json)
- [서로 다른 요청 사이 모델 재사용](../../artifacts/litert-resident-model/resident.json)
- [실제 GUI 작업](../../artifacts/litert-resident-model/prompt-demo/validation.json)
- [원본 영상](../../artifacts/litert-resident-model/prompt-demo/raw.mp4)
- [모델·설치·권한](on-device-gemma4.md) · [이전 성능 비교](litert-performance.md) · [추론 계약](../interfaces/inference.md) · [문서 목차](../README.md)

## 추가 복합 목표 시도 · 실패 기록

사용자 요청으로 더 복잡한 작업인 “화면 꺼짐을 2분으로 변경 → 설정 첫 화면으로 복귀 → 배터리 퍼센트 표시 켜기”를 시험했다.
한국어 요청, 영어 요청, 단계·종료 조건을 명시한 영어 요청을 각각 실행했고 세 번 모두 `STEP_LIMIT`로 실패했다.
실제 LLM이 매번 현재 접근성 관측에서 다음 클릭을 선택했다. 녹화용 호스트가 조작 순서를 대신 실행하지 않았다.

한국어 요청에서는 2분 항목을 반복 선택했고, 영어 두 요청에서는 2분 선택 후 Navigate up과 Screen timeout 재진입을 반복했다.
배터리 퍼센트 설정까지 완료하지 못했다. 상위 화면 버튼은 실제 접근성 정보에 존재하므로 버튼 미노출로 설명되는 실패는 아니다.
현재 실행기는 완료된 하위 목표를 별도로 관리하지 않고 원래 전체 목표와 클릭 이력을 매 판단에 전달한다.
이번 결과는 모델의 복합 목표 수행이 아직 안정적이지 않음을 보여주며, 성공한 단일 목표 시연과 구분해야 한다.

영상은 편집하지 않았다. 각 시도 후 화면 꺼짐 600000ms와 기존 배터리 퍼센트 설정 미지정 상태로 복원했다.
실패 영상은 사용자 PC에 `Downloads/Pixel8Pro-Gemma4-complex-attempt-failed.mp4`로 전달했다.

- [세 시도·실패 원인·복원 확인](../../artifacts/litert-complex-demo/validation.json)
- [영어 복합 목표 시도의 원본 영상](../../artifacts/litert-complex-demo/attempt-2/raw.mp4)
- [한국어 요청 결과](../../artifacts/litert-complex-demo/attempt-1/validation.json)
- [단계 명시 요청 결과](../../artifacts/litert-complex-demo/attempt-3/validation.json)
