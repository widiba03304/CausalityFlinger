# Gemma 4 E2B IT · LiteRT-LM

사용자가 지정한 **Gemma 4 E2B IT**를 Google AI Edge Gallery와 같은 공식 Android 런타임으로 실행한다.
기존 llama.cpp/Mali 커스텀 accelerator는 보존하며 설정에서 별도로 선택할 수 있다.

## 모델과 런타임

| 항목 | 고정값 |
| --- | --- |
| 모델 | `litert-community/gemma-4-E2B-it-litert-lm` |
| revision | `7fa1d78473894f7e736a21d920c3aa80f950c0db` |
| 파일 | `gemma-4-E2B-it.litertlm`, 2,583,085,056 bytes |
| SHA-256 | `ab7838cdfc8f77e54d8ca45eadceb20452d9f01e4bfade03e5dce27911b27e42` |
| Android SDK | `com.google.ai.edge.litertlm:litertlm-android:0.18.1` |
| 추론 설정 | GPU, context 2048, compact output 최대 48 tokens, greedy, thinking/MTP/생성 문법 제약 끔 |
| 입력 | Accessibility 텍스트·버튼/스크롤 영역 별칭·선택 상태·방향·실행 이력 |

Gallery `model_allowlists/1_0_23.json`의 Gemma 4 E2B 항목과 업데이트 revision을 참고했다.
구버전 `model_allowlist.json`은 Gemma 3n 목록이므로 현재 모델 선택 근거로 쓰지 않았다.
모델은 이미지/음성도 지원하지만 **현재 프로젝트의 로컬 어댑터는 텍스트 전용**이다.
NPU/AICore/GMS 의존성은 없다. 다른 기기의 공식 성능 수치를 Pixel 8 Pro 실측으로 간주하지 않는다.

## 컴포넌트와 권한

`PromptExecutionService → LocalDecisionBackend(liteRt=true) → ILocalLlama → LiteRtService → 공식 Engine/Conversation`

`ILocalLlama` 이름은 기존 Binder 전송을 재사용한 것이다. LiteRT 서비스는 llama.cpp JNI를 호출하지 않는다.
요청 FD는 JSON `system/user/grammar/schema/regex/runtime_options`, 모델 FD는 읽기 전용이다.
현재 기본 LiteRT 응답은 `["CLICK","t1"]` / `["DONE"]` / `["STOP"]`이다. 생성 문법 초기화는 생략하며,
파서는 응답 길이·타입·명령과 현재 관측의 대상 별칭을 검증한 뒤 공통 결정으로 변환한다.
구조나 허용된 대상·방향 검증에 실패하면 같은 관측·deadline에서 regex 제약을 켜서 한 번만 재시도한다. [스크롤 검색·검증](scroll-search.md)을 참고한다.
이전 verbose+regex 경로는 비교 계측에서 보존한다. [성능 실측·품질 제한](litert-performance.md)을 참고한다.

공식 Android Engine API는 모델 파일 경로를 받는다. AOSP isolated UID는 전달받은 FD를 읽을 수 있어도
앱 데이터 파일을 경로로 다시 여는 것이 금지되어 있다. 이 제약을 우회하거나 SELinux를 완화하지 않고,
**화면 없는 `com.causalityflinger.inference` 별도 앱 UID**로 공식 런타임을 실행한다.
이 앱의 manifest에는 INTERNET/AUTOMATE_UI 권한과 launcher activity가 없다.
exported 서비스는 signature 권한과 Agent UID 확인을 모두 요구한다. Agent 앱과 shared UID를 사용하지 않는다.

모델은 첫 로딩 때 추론 앱 no-backup 경로에 복사해 SHA-256을 다시 확인하고 원자적으로 선택한다.
Agent와 추론 앱에 모델 사본이 하나씩 있으므로 기기 저장 공간은 모델에 약 5.2 GB가 필요하다.
GPU 컴파일 캐시는 추론 앱 no-backup/runtime-cache의 runtime-version/model-hash 전용 디렉터리에 보관한다. APK 업데이트 시 삭제되는 code-cache를 사용하지 않는다.
현재는 서비스가 시작될 때 GPU Engine을 준비하고 **여러 태스크에 걸쳐 메모리에 유지**한다.
첫 사용자 요청에서도 준비된 Engine을 사용하며, 태스크 종료·Binder 연결 해제로 모델을 내리지 않는다.
각 판단의 Conversation은 닫고 다음 판단에는 새로 만든다. 원시 prompt/응답/이유는 일반 로그에 넣지 않는다.
부팅·설정·모델 가져오기 시 시작 조건, 읽기 전용 provider, 권한과 실측은 [모델 상주 가이드](resident-model.md)에 있다.
Agent 설정에서 모델을 제거해도 추론 앱의 검증된 모델 사본/컴파일 캐시는 남는다. 완전 삭제는 추론 앱 데이터 삭제로 한다.

취소는 `Conversation.cancelProcess()`로 전달한다. 초기화 등 네이티브 작업이 종료되지 않으면 5초 뒤
추론 앱 자신의 프로세스를 종료한다. Agent는 취소/기한 뒤의 결과로 입력을 실행하지 않는다.
cloud/CPU 자동 fallback은 없다. 기존 Bridge의 세션·앱·화면·관측 유효성 검사는 유지한다.

## 빌드·설치·검증

의존성과 모델 주소/해시는 [`config/litert-lm.json`](../../config/litert-lm.json)에 고정한다.
Kotlin 2.4 메타데이터와 Java 21 클래스에 맞춰 보존된 AOSP JDK 21, 고정 R8 9.5.34를 사용한다.
다운로드·AOSP·llama.cpp 빌드 캐시를 삭제하지 않는다.

```bash
python3 scripts/prepare-litert-lm.py
bash scripts/build-agent-sdk.sh
# 다운로드한 pinned .litertlm이 downloads/models/에 있어야 한다.
python3 scripts/install-litert-gemma4-pixel.py
python3 scripts/test-litert-gemma4-pixel.py --install-apks
python3 scripts/pixel-prompt-demo.py --litert
```

설정의 `온디바이스 · Gemma 4 E2B IT`를 선택한다. 가져오기는 pinned 모델만 허용한다.
실제 추론 테스트는 정답 버튼 선택, 이미 체크된 목표의 DONE, Engine 재사용, 서로 다른 UID,
INTERNET/AUTOMATE_UI 미부여, 취소를 확인한다. 테스트 자체는 클릭을 주입하지 않는다.
프롬프트 데모는 실제 modal 입력부터 Bridge 클릭·최종 설정 관측까지 검증하고 원본 영상을 저장한다.

실측 산출물은 `artifacts/litert-gemma4/`에 기록한다. GPU 설정 값만으로 OpenCL 실행을 단정하지 않고
런타임의 OpenCL 생성 로그와 GPU 장치 FD를 함께 확인한다. 미완료/실패한 시연은 성공으로 보고하지 않는다.
GPU 백엔드에서도 embedding/tokenizer/sampler 등 일부 보조 처리는 CPU를 사용한다. 전체 계산이 GPU라는 뜻은 아니다.
이번 변경은 SDK APK 빌드/설치로 검증하며, 전체 AOSP 이미지는 다시 빌드하지 않는다.

## 최적화 이전 Pixel 8 Pro 검증 결과 · 2026-11-28

| 검사 | 결과 |
| --- | --- |
| 실제 모델 결정 | Display 요소 선택 / 이미 선택된 2분은 DONE, 두 경우 통과 |
| GPU API | 공식 런타임의 OpenCL 라이브러리 로드·OpenCL 장치 생성 로그 확인 |
| 권한 분리 | UID 10125, `platform_app`, INTERNET/AUTOMATE_UI 모두 미부여, Agent와 별도 UID |
| Engine 재사용 | 같은 태스크 두 번째 결정 `model_cache_hit=true`, load count 1 |
| 첫 GPU 준비 | 약 47.7초. 모델 최초 복사/준비가 포함된 첫 실행은 더 길 수 있음 |
| 저장 캐시로 재시작 | 초기화 2,919 ms |
| 실제 버튼 판단 | 첫 판단 11,576 ms, 다음 판단 9,257 / 8,134 ms |
| 이미 선택된 상태의 DONE | 7,704 ms |
| 생성 속도 | 이 테스트에서 약 6.5–7.2 tokens/s (SDK 보고값) |
| 취소 | 1,535 ms, 입력 주입 없음 |
| 기기 검사 / 호스트 검사 | 43 / 60개 통과 |
| 실제 GUI 작업 | 한국어 prompt → Display → Screen timeout → 2 minutes, 3회 클릭 / 6 input events |
| 독립 목표 확인 | 화면과 `screen_off_timeout=120000` 모두 확인. 검사 후 원래 600000으로 복원 |
| 영상 | 프롬프트 창 입력부터 담은 편집 없는 원본 53.86초 |

이전 응답을 정리하기 전에 다음 요청이 들어와 BUSY가 발생하던 순서 문제를 수정했다.
또한 선택 상태를 CHECKED/UNCHECKED 문자열만으로 전달하면 모델이 이미 선택된 값을 다시 누르는 문제가 있었다.
현재는 Accessibility에서 얻은 `current_selected_values` 목록과 각 대상의 `already_selected` boolean도 전달한다.
합성 화면 테스트와 실제 기기 작업 모두 이 입력으로 검증했다. 합성 fixture의 입력/이유는 테스트 보고서에만 있고
제품 실행에서는 원시 prompt/이유를 기록하지 않는다.

실행기 자체의 일반 GoalVerifier는 여전히 구현 전이다. 위의 특정 설정 목표는 테스트가 별도로 확인했다.
현재 최적화 결과와 남아 있는 완료 판단 오류는 [성능 검증 문서](litert-performance.md)에서 별도로 관리한다.

- [전체 결과](../../artifacts/litert-gemma4/validation.json)
- [실제 모델 판단·권한·캐시](../../artifacts/litert-gemma4/probe.json)
- [OpenCL 런타임 로그](../../artifacts/litert-gemma4/opencl-runtime.log)
- [실제 GUI 작업 결과](../../artifacts/litert-gemma4/prompt-demo/validation.json)
- [프롬프트부터 촬영한 원본 영상](../../artifacts/litert-gemma4/prompt-demo/raw.mp4)

사용자 PC에도 `/home/minjaekim/Downloads/Pixel8Pro-Gemma4-demo.mp4`로 전달했다.

## 공식 자료

- [Gallery 저장소](https://github.com/google-ai-edge/gallery)
- [현재 Gallery 모델 목록](https://github.com/google-ai-edge/gallery/blob/main/model_allowlists/1_0_23.json)
- [모델 카드](https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm)
- [LiteRT-LM Android/Kotlin API](https://github.com/google-ai-edge/LiteRT-LM/blob/v0.18.1/docs/api/kotlin/getting_started.md)
- [공통 추론 계약](../interfaces/inference.md), [기존 llama.cpp](on-device-llama.md), [문서 목차](../README.md)
