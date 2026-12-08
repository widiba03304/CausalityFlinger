# Pixel 8 Pro · Gemma 4 LiteRT 성능 검증

Gemma 4 E2B IT와 LiteRT-LM 0.18.1을 유지하면서, 실제 Pixel 8 Pro의 판단 지연을 줄였다.
기본 설정은 **OpenCL GPU · compact 응답 · MTP 끔 · thinking 끔 · 생성 문법 제약 끔**이다.
완료 판단의 알려진 실패가 있으므로 이 결과를 범용 자동화의 정확도 보증으로 사용하지 않는다.

## 변경과 원인

이전에는 매 판단에서 `reason/action/element_id` JSON을 생성했다. 현재 모델은
`["CLICK","t1"]`, `["DONE"]`, `["STOP"]` 중 하나를 생성한다. 공통 파서가 실제 element_id로 변환한다.
최종 비교에서 출력 토큰 중앙값은 28.5개에서 7개로 줄었다. 모델 응답의 이유는 실행 계약에 필요하지 않다.

출력 축약만으로는 약 3.4초의 `createConversation` 지연이 남았다. 같은 compact 응답에서
생성 문법 제약을 끄자 이 구간은 약 12ms가 됐다. 고정 버전의 소스에는 새 Conversation의
LLGuidance provider 생성과 전체 vocabulary를 순회하는 tokenizer 초기화가 있다.
측정과 소스를 함께 보면 반복 문법 초기화가 주요 원인이다. 모델 KV 복사가 원인이라고 확인된 것은 아니다.

- [Conversation 소스 스냅샷](../../artifacts/litert-hybrid-research/runtime_conversation_conversation.cc)
- [LLGuidance 초기화 소스 스냅샷](../../artifacts/litert-hybrid-research/runtime_components_constrained_decoding_llg_constraint_provider.cc)

생성 시 문법을 강제하지 않으므로 모델이 잘못된 형식을 낼 가능성은 있다.
응답 파서는 하나의 배열·명령·타입·길이·현재 관측의 별칭을 검증하고, 잘못된 응답은 입력으로 실행하지 않는다.
Bridge의 세션·대상·관측 재검증도 유지한다. 모델은 입력 실행 권한을 갖지 않는다.

## 비교 방법과 결과

실물 Pixel 8 Pro, 동일 pinned 모델, SDK 0.18.1, greedy, context 2048에서 측정했다.
각 변형은 초기화용 warmup을 제외하고 네 화면을 두 번씩 판단한다.
Settings에서 Display 선택, 이미 2분인 값 완료, 10분에서 2분 선택, 이미 열린 Display 페이지 완료가 검사 대상이다.
추론 비교는 합성 접근성 데이터만 사용하며 실제 입력을 주입하지 않는다.
시간은 8회 판단의 클라이언트 wall-time 중앙값으로, 모델의 최초 준비 시간은 포함하지 않는다.

최종 동일 fixture v2 비교(각 8회):

| 설정 | 판단 중앙값 | 출력 토큰 중앙값 | Conversation 생성 | 합성 정답 |
| --- | ---: | ---: | ---: | ---: |
| 기존 GPU · verbose · 문법 제약 | 8.138초 | 28.5 | 3500.5ms | 6/8 |
| 적용 GPU · compact · 문법 제약 끔 | 1.475초 | 7 | 13ms | 6/8 |

이 비교에서는 판단 시간이 81.9% 줄었다(약 5.5배). 실험 초기에는 7.790초 → 약 1.2초였고, 위 표는 제목 후보·입력 안내를 보강한 최종 빌드의 재측정값이다.

아래는 최종 재측정 전 후보 비교다. 이후 제목 후보·프롬프트를 보강했으므로 위 표와 입력 크기가 완전히 같지는 않다.
모두 같은 모델·기기·8회 측정이며, 정답은 각 6/8이었다.

| 실험 후보 | 판단 중앙값 | 결과 |
| --- | ---: | --- |
| GPU compact + 문법 제약 | 5.002초 | 반복 문법 준비 지연이 남음 |
| GPU compact + MTP, 문법 제약 끔 | 1.454초 | 기본 GPU보다 느려 미적용 |
| CPU 4 threads compact, 문법 제약 끔 | 2.728초 | decode는 빠르지만 전체 응답은 GPU보다 느림 |
| GPU compact + thinking 32 tokens | 6.671초 | 완료 판단 실패 해결 못함 |


MTP는 문법 제약과 함께 실행할 때 네이티브 오류로 측정을 완료하지 못했다.
문법 제약을 끈 MTP는 실제 실행됐지만 짧은 응답에서 더 느렸다. 따라서 제품 기본값에 적용하지 않았다.
CPU는 decode tokens/s가 더 높았지만 prefill을 포함한 전체 응답은 GPU가 더 빨랐다.
32 thinking-token 예산을 추가한 실험도 느렸으며 아래 완료 판단 실패를 해결하지 못했다.

## 정확도와 제한

**전체 합성 품질 검사는 통과하지 않았다.** 기존·최적화 경로 모두 같은 네 종류 중 세 종류에서 정답을 냈고,
8회 중 6회만 통과했다. 이미 Display가 열린 상태에서 “디스플레이 설정을 열어줘”라고 요청하면
DONE 대신 하위 버튼을 선택하는 실패가 두 번 있었다. 실패 보고서는 `quality_failed` 상태로 보존한다.
다른 순서로 시작하거나 thinking 예산을 추가해도 같은 오류가 났다.

이번 적용 근거는 이 작은 비교에서 기존 정답 사례의 회귀가 없고, 별도 실제 설정 변경 시연이 통과한 것이다.
품질 검사를 모두 통과했다는 의미가 아니다. 입력·모델·앱 범위를 넓힌 정확도 검증은 추가로 필요하다.
현재 화면 제목 후보도 LLM 입력에 제공하지만, 리소스 이름에 근거한 휴리스틱이며 검증된 페이지 ID가 아니다.
모델 판단을 특정 목표 문자열로 덮어써서 테스트를 통과시키지 않는다.

일반 GoalVerifier는 아직 구현 전이다. DONE만으로 실제 목표 달성을 보증할 수 없다.
실제 설정 시연은 테스트가 UI와 시스템 설정값을 독립 확인한다.
현재 사용자 실행 루프는 같은 앱에서 최대 8번의 요소 클릭을 지원하며 스크롤·텍스트 입력은 아직 연결하지 않았다.

## 실기기 적용과 시연

한국어 프롬프트 창 입력 → Display → Screen timeout → 2 minutes를 실제로 실행했다.
3회 클릭·6 input events 후 UI와 `screen_off_timeout=120000`을 독립 확인했고, 검사 후 기존 `600000`으로 복원했다.
편집 없는 원본은 **26.84초**이며, 이전 버전의 같은 목표 원본은 53.86초였다. 녹화 시간에는 프롬프트 입력·대기도 포함된다.

실제 화면의 첫 판단은 클라이언트 기준 5,579ms(Engine 준비 3,206ms 포함), 다음 판단은 1,590ms / 1,388ms였다.
합성 화면의 1.475초 중앙값을 첫 실행 시간이나 모든 앱의 보장 지연으로 해석하지 않는다.
기기 검사 45개·호스트 검사 60개, CLICK/DONE 추론, 취소, GPU 실행과 권한 분리를 통과했다.
사용자 PC에는 `/home/minjaekim/Downloads/Pixel8Pro-Gemma4-optimized-demo.mp4`로 전달했다.

APK를 증분 빌드해 설치했다. 모델·GPU 디스크 캐시·AOSP/llama.cpp 빌드 캐시를 보존했다.
기본 GPU/no-MTP 캐시 경로를 변경하지 않았으며 새 CPU/MTP 실험에만 별도 경로를 사용했다.
추론 앱은 별도 UID이고 인터넷·입력 권한이 없다. 자동 클라우드 대체는 없다.

## 재현

```bash
bash scripts/build-agent-sdk.sh
python3 scripts/test-litert-gemma4-pixel.py --install-apks \
  --output-dir artifacts/litert-optimization/smoke
python3 scripts/benchmark-litert-pixel.py --variants baseline fast
python3 scripts/benchmark-litert-pixel.py --variants compact mtp cpu fast_mtp fast_cpu
python3 scripts/pixel-prompt-demo.py --optimized
python3 -m unittest discover -s tests
```

기기 계측은 하나씩 실행한다. 각 변형의 원시 합성 응답은 테스트 보고서에만 기록하며,
제품 실행에서는 원시 프롬프트·응답을 일반 로그에 남기지 않는다.

- [최종 검증 결과](../../artifacts/litert-optimization/validation.json)
- [동일 입력의 정답·회귀 비교](../../artifacts/litert-optimization/paired-correctness.json)
- [구간별 비교 결과](../../artifacts/litert-optimization/benchmark-summary.json)
- [기존 경로의 실패 포함 결과](../../artifacts/litert-optimization/baseline.json)
- [새 경로의 실패 포함 결과](../../artifacts/litert-optimization/fast.json)
- [추론·취소·권한 검사](../../artifacts/litert-optimization/smoke/probe.json)
- [실제 작업 결과](../../artifacts/litert-optimization/prompt-demo/validation.json)
- [편집 없는 원본 영상](../../artifacts/litert-optimization/prompt-demo/raw.mp4)
- [모델·권한·설치](on-device-gemma4.md) · [추론 계약](../interfaces/inference.md) · [문서 목차](../README.md)
