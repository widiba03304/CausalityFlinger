# 전체 AndroidWorld / AndroidControl 모델·양자화 비교

> 이 문서는 이전 자체 프로토콜 실행 기록입니다. 사용자 요청으로 해당 실행을 보존하고 종료했으며, 현재 평가는 [공개 레퍼런스 프로토콜](reference-benchmark-protocol.md)로 진행합니다.

현재 조건은 **스크린샷 + 접근성 트리**다. [진행 보고서](../../artifacts/vision-matrix-v2-20261203/report.md)는 30초마다 갱신한다. 전체 평가가 끝나기 전 점수는 중간 결과다. [설정·모델 파일·SHA256](../../config/gui-benchmark-matrix.json) · [실행 기록](../../artifacts/vision-matrix-v2-20261203/)

## 평가 범위

| 항목 | 범위 |
| --- | --- |
| AndroidWorld | 공식 registry 116개 템플릿 전부, 각각 인스턴스 1개, suite seed 30 |
| AndroidWorld 작업량 | 10조건 × 116 = 1,160개 온라인 에피소드 |
| AndroidControl | 공식 test 1,543개 에피소드 전부, 원본 20 shard 모두 |
| 지시 수준 | high-level / low-level 모두, 각각 8,444단계 |
| AndroidControl 작업량 | 조건당 16,888단계, 총 168,880개 예측 |
| 제한 | 태스크·에피소드·단계 임의 샘플링 없음. World의 공식 complexity 기반 행동 예산 유지 |

World 전체란 모든 가능한 랜덤 파라미터 조합을 뜻하지 않는다. 116개 템플릿을 각각 1회 실행한다. Control train/validation은 테스트 점수에 포함하지 않는다. [공식 AndroidWorld](https://github.com/google-research/android_world) · [공식 AndroidControl](https://github.com/google-research/google-research/tree/master/android_control)

## 모델과 GPU

| 모델 | 양자화 | 이미지 처리·실행 |
| --- | --- | --- |
| Qwen3.5 0.8B | Q4_K_M / Q6_K / Q8_0 | llama.cpp CUDA, 물리 GPU 6 |
| Qwen3.5 2B | Q4_K_M / Q6_K / Q8_0 | 동일 CUDA 경로 |
| Qwen3.5 4B | Q4_K_M / Q6_K / Q8_0 | 동일 CUDA 경로 |
| Gemma 4 E2B IT | 기존 공개 LiteRT 혼합 양자화 파일 유지 | LiteRT-LM 언어·비전 GPU, 물리 GPU 7 전용 컨테이너 |

총 10조건이다. **총 파라미터 8B 이하만 허용**한다. Gemma E2B는 전체 5.1B이며 Qwen3.5 9B는 제외한다. Qwen은 공개 Qwen3.5의 Unsloth GGUF 변환 파일과 크기별 FP16 multimodal projector를 고정 revision·SHA256으로 검증한다. 같은 크기의 세 양자화 조건은 동일한 FP16 projector를 사용한다. Q4_K_M/Q6_K는 혼합 정밀도 형식이다. Gemma와 Qwen은 엔진도 달라 차이를 양자화 하나의 효과로 해석하지 않는다.

CUDA 실행에서 물리 GPU 6은 런타임 ordinal 0이다. Vulkan은 환경변수만으로 GPU를 제한할 수 없으므로 Docker 장치 목록에 물리 GPU 7만 노출한다. 각 조건의 실행 메타데이터에 실제 GPU·UUID·리매핑·명령을 남긴다. 물리 GPU 0–5는 사용하지 않는다.

## 실제 스크린샷 입력

World는 현재 단계에서 저장한 PNG, Control은 해당 단계의 원본 스크린샷을 사용한다. 두 모델 계열 모두 같은 변환을 거친 **실제 PNG 바이트**와 접근성 요소·상태·좌표·최근 행동 8개를 받는다.

- RGB PNG, 종횡비 유지, 긴 변 최대 1,280픽셀. 작은 이미지는 확대하지 않는다.
- 좌표 행동은 축소 이미지의 좌표가 아닌 **원래 화면 픽셀 좌표**다. 원본·전달 이미지 크기를 프롬프트에 명시한다.
- Qwen: OpenAI 호환 `image_url`의 PNG data URI → 크기별 projector. 이미지 토큰 256–1,024.
- Gemma: LiteRT `Content.ImageBytes` + `Content.Text`, GPU vision encoder.
- 모든 응답에 이미지 수, 원본·전달 이미지 크기와 SHA256을 기록한다. 이미지 누락·손상·관측 크기 불일치를 거부한다. 텍스트만으로 조용히 대체하지 않는다.
- Control 정답은 inference 입력과 분리한다. 이전 정답 행동을 제공하는 teacher-forced 다음 행동 평가이며 온라인 에피소드 성공률과 구분한다.

네 색상의 이미지만 바꾸는 합성 검사에서 Gemma와 Qwen3.5 0.8B Q4 모두 red/blue/green/yellow를 맞혔고, 1080×2400 화면을 576×1280으로 축소한 입력도 통과했다. 이는 실제 이미지 전달·인식 검사이며 벤치마크 점수가 아니다. 별도의 빨간 원 위치 선택 합성 검사에서는 두 모델 모두 최초 2문항 중 0개를 맞혔다. 이미지 입력 연결과 GUI 위치 추론 성능을 구분한다. 이 위치 검사로 약한 모델을 평가 대상에서 제외하지 않는다. 각 조건은 자체 검증 결과를 보존한다.

## 행동·완료·채점

모델의 `status: complete`는 **그 단계에서 즉시 종료**한다. 별도 LLM 완료 검사나 두 번째 긍정 확인, 확인용 WAIT는 없다. `extra_completion_model_calls=0`을 기록한다. 행동 전 새 관측과 target 검사는 유지한다.

World는 공식 `task.is_successful(env)`와 공식 종료 선언 조건으로 agent 성공을 집계한다. `infeasible` 선언 자체가 성공을 뜻하지 않는다. click, long_press, double_tap, input_text, scroll/swipe, back/home, enter, open_app, wait, answer, status를 지원한다. 실행 도구는 관측 이후 변화를 확인하고 입력 대상을 재검증한다.

생성 설정은 context 8,192 token, 최대 출력 256 token, temperature 0, top-k 1, top-p 1, seed 0, thinking off, JSON schema 제약이다. 접근성 텍스트는 토크나이저 기준 3,500 token 예산으로 줄이며 생략 요소 수를 기록한다. 모든 조건에서 같은 행동 계약을 사용한다.

Control은 exact action/arguments와 D.3-inspired bbox·Back/앱 실행 동등성 점수를 따로 기록한다. 원본에 목표 요소 bbox ID가 없어 가장 작은 actionable bbox를 찾는 **자체 scorer**이며, 논문·공식 외부 scorer와 동일하다고 주장하지 않는다. 미지원 행동과 잘못된 출력도 전체 분모에 포함한다. [논문의 매칭 정의](https://arxiv.org/html/2406.03679v1#A4.SS3)

## 논문에 보고할 때의 프로토콜 구분

2026-12-03 공식 코드·원논문과 대조한 결과, **전체 데이터를 평가한다는 것과 원논문의 표준 평가 프로토콜을 그대로 재현한다는 것은 다르다.**

AndroidWorld는 고정 commit `55ddaf5edc6f6c25673aed343907d5b9dca66f84`의 공식 116개 태스크·공식 episode runner·공식 `is_successful` evaluator를 사용한다. `oracle if episode.done else 0`도 해당 commit의 공식 `suite_utils._run_task`와 같은 규칙이다. suite seed 30, 태스크당 인스턴스 1개, 해당 버전의 complexity 기반 step budget을 명시해야 한다. 에이전트·관측 동기화·입력 전 검증·체크포인트·병렬 집계는 자체 구현이므로 공식 M3A의 재현이나 모델 단독의 공식 성능이라고 부르지 않는다. 기존 논문과 비교할 때 버전·태스크 인스턴스·행동 예산·입력 정보를 맞춰야 한다. 공식 실행기는 실행/평가 예외를 NaN으로 취급하는 반면 현재 집계는 전체 116 분모와 오류 수를 유지하므로, evaluator error가 발생하면 예외 처리의 차이를 별도로 보고해야 한다. 지금까지 완료된 Q4/Q6 실행의 evaluator error는 0이다.

[공식 에이전트 확장 안내](https://github.com/google-research/android_world#creating-your-own-agent) · [고정 commit의 공식 성공 판정](https://github.com/google-research/android_world/blob/55ddaf5edc6f6c25673aed343907d5b9dca66f84/android_world/suite_utils.py)

AndroidControl은 **공식 raw test split에서 수행한 자체 오프라인 다음 행동 평가**다. 원논문 C.2/D.1/D.3의 프로토콜을 동일하게 구현한 점수가 아니다.

| 항목 | 원논문의 처리 | 현재 실행 |
| --- | --- | --- |
| 입력 행동 | 앞선 클릭과 `input_text`를 합쳐 타깃을 포함한 type 행동으로 구성하고 low-level 지시도 병합 | 원본 클릭·입력 단계를 각각 유지. 에이전트의 입력 계약은 optional index/clear_text/Enter를 포함 |
| 종료 평가 | 에피소드 마지막 화면에 successful/infeasible 종료 단계를 추가 | raw action만 평가하며 종료 정답 단계는 추가하지 않음 |
| 단계 필터 | target UI 요소가 없는 click/long_press 등을 제외하고 LL의 빈 지시를 제외 | 8,444개 원본 단계를 HL/LL 양쪽에 전부 포함. LL 빈 지시 16단계도 포함 |
| 행동 매칭 | 논문의 target bbox와 명시적 동등 행동 기준 | 접근성 요소 중 가장 작은 actionable bbox를 추정하는 자체 matcher |
| 분모·비교 단위 | 전처리 후 HL/LL 각각의 단계와 논문이 지정한 test sub-split | raw test 전체의 동일한 8,444단계씩. sub-split 보조 통계 별도 |

따라서 현재 Control의 9.90%, 45.71% 등의 점수를 원논문 표와 직접 동등한 지표로 비교하면 안 된다. 동일 프로토콜 비교에는 전처리·행동 계약·추론 대상·채점의 정합성 검증이 필요하며, 기존 예측의 재채점만으로 해결되지 않을 수 있다. 기존 결과는 자체 프로토콜 결과로 보존한다. 과거 일부 test를 개발 점검에 사용한 이력도 methods에 공개해야 한다.

[원논문 C.2 행동·D.1 전처리·D.3 매칭](https://arxiv.org/html/2406.03679v1#A3.SS2) · [공식 raw 데이터·행동 설명](https://github.com/google-research/google-research/tree/master/android_control)

## 실행·재개·재현

```bash
bash scripts/build-benchmark-cuda.sh
python3 scripts/prepare-benchmark-models.py
python3 scripts/gui-benchmarks.py exec -- python benchmarks/prepare_full_benchmarks.py
python3 scripts/run-full-matrix.py
python3 scripts/report-full-matrix.py --watch
```

모델은 서비스 시작 시 한 번 로드해 유지한다. CUDA 6과 LiteRT 7의 두 추론 경로를 병행하며, AVD는 독립 컨테이너 4개로 실행한다. CUDA 경로에는 3개, LiteRT 경로에는 1개를 배정하고, 각 모델의 116개 태스크를 작업별 잠금으로 동적으로 나눈다. 오프라인 Control은 온라인 평가와 겹친다. 따라서 wall time은 대기·부하 영향을 포함하며 독립적인 추론 지연 비교로 해석하지 않는다.

실행 전 코드·설정·데이터 manifest를 고정하고 조건 사이에서 변경 여부를 검사한다. 실행 소스 사본도 `provenance/`에 보존한다. 모델·projector의 검증된 다운로드 영수증이 있어야 해당 조건이 시작한다. 저장한 단계·이미지·응답·입력 호출과 checkpoint로 중단 지점부터 재개하며, 완료된 실패를 성공할 때까지 다시 뽑지 않는다.

시작 시 AVD의 Wi-Fi가 켜져 있지만 연결되지 않아 접근성 gRPC 경로가 없었던 환경 오류를 복구했다. 모델 행동에 도달하지 못한 World 시도는 `infrastructure-interruptions/`에 원본을 보존하고 점수에서 제외했다. Control 예측은 유지해 재개한다. [원인·복구·제외 경로](../../artifacts/vision-matrix-20261203/avd-network-recovery.json)

## 병렬 실행으로 전환한 기록

사용자 요청으로 `vision-matrix-v2-20261203`의 기존 결과를 유지하고 실행 스케줄만 변경했다. 전환 시 World 14개 완료 결과와 Control 5,920개 예측의 SHA256을 [보존 manifest](../../artifacts/vision-matrix-v2-20261203/parallel-migration/preserved-results.json)에 기록했다. 완료된 실패도 재시도하지 않는다. 중단 시 진행 중이던 태스크의 이미지·응답은 `interrupted-attempts/`에 보존하고 해당 태스크만 공식 초기화부터 다시 시작한다.

[인스턴스 구성](../../config/androidworld-parallel.json)은 AVD userdata, ADB 서버, emulator gRPC, 임시 디렉터리를 분리한다. 컨테이너마다 5554/8554를 사용하더라도 네트워크 namespace가 달라 충돌하지 않는다. 에뮬레이터에는 NVIDIA 장치를 노출하지 않고 KVM과 CPU 소프트웨어 렌더링을 사용한다. 추론은 계속 물리 GPU 6·7만 사용한다.

각 태스크를 한 worker만 실행하고, 완료된 116개 `result.json`을 단일 집계 잠금 아래 합산한다. 모델·프롬프트·화면 변환·행동·공식 oracle·고정된 태스크 파라미터와 NativeActor는 유지한다. [동일성 검사](../../artifacts/vision-matrix-v2-20261203/parallel-migration/unchanged-policy.json)에 기록했다. 순차 실행 소스·설정·진행 보고서는 `parallel-migration/sequential-provenance/`와 같은 디렉터리의 사본에 보존한다. 전환 후 소스는 별도 provenance로 고정한다. 스케줄 전후 wall time을 독립적인 추론 속도 비교로 사용하지 않는다.

## 가로 화면 데이터 수정

첫 스크린샷 실행은 AndroidControl 18574/008에서 중단됐다. 원본 메타데이터는 1080×2400, 실제 PNG와 접근성 요소는 2400×1080이었다. 전체 8,444개 단계의 PNG 헤더를 점검해 이 1건만 불일치함을 확인했다. PNG의 실제 크기를 좌표계로 사용하도록 decoder를 수정하고, 원본 TFRecord의 forest로 해당 관측과 modal 상태를 다시 구성한다. 이미지·요소·정답은 바꾸지 않는다. 회전 이미지를 강제로 세로로 늘리지 않는다.

[중단된 실행과 원인](../../artifacts/vision-matrix-20261203/report.md)은 보존하며, 수정 후 v2에는 예측을 재사용하지 않는다. 시작 전 전체 이미지 크기 검사를 통과한 manifest를 요구한다. `failed`는 실행 프로그램 오류이고 `interrupted`는 다른 오류 때문에 함께 중단됐다는 의미다. 태스크의 정답 여부와 별개다.

## 이전 결과와의 관계

이미지를 모델에 전달하지 않았던 [text-only v2 실행](../../artifacts/full-matrix-v2-20261202/)은 사용자 요청에 따라 중단하고 원본 결과·당시 설정을 보존했다. 새 실행에는 예측을 재사용하지 않는다. 116개 World 파라미터와 전체 Control 데이터·스크린샷의 검증된 캐시만 재사용한다. 해당 경로는 삭제하면 안 된다.

새 실행은 이미지 추가뿐 아니라 Qwen3 → Qwen3.5, context 4,096 → 8,192 등도 변경했다. 이전 실행과의 차이를 순수한 스크린샷 효과로 주장할 수 없다. 과거 World 12개·Control 20개 test 에피소드를 구현 점검에 사용한 이력도 공개한다. 초기 v1의 생성자 파라미터 복원 오류는 [제외 기록](../../artifacts/full-matrix-20261202/INVALID-RUN.json)에 있으며, 재사용하는 v2 캐시는 116개 모두 파라미터·goal·이미지 복원 검사를 통과했다.

[벤치마크 설치](gui-benchmarks.md) · [이전 부분 평가](androidworld-v3-results.md) · [문서 목록](../README.md)
