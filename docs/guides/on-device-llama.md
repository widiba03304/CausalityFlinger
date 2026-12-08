# llama.cpp 온디바이스 백엔드

[문서 목록](../README.md) · [추론 계약](../interfaces/inference.md) · [프롬프트 진입](power-prompt.md)

현재 OpenCL 구현은 [Mali GPU 백엔드](opencl-llama.md)에 정리한다. 아래 CPU 초기 검증 기록은 이전 버전의 이력이다.

## 실행 경로

전원 두 번 → 프롬프트 모달 → PromptExecutionService → DecisionBackend → LocalDecisionBackend →
Binder/읽기 전용 FD → 격리 UID의 LocalLlamaService → JNI/llama.cpp OpenCL GPU 행렬 계산·CPU 보조 연산 → StepDecision →
현재 관측의 요소 ID 검증 → AutomationBridge → ActionVisualizer와 실제 입력 → 새 관측을 반복한다.

Agent 설정에서 **온디바이스 · llama.cpp** 또는 **클라우드 · OpenRouter**를 선택한다.
로컬은 API 키·인터넷이 필요 없으며 실패 시 자동으로 클라우드에 보내지 않는다. 기존 클라우드 키와 모델 선택은 별도로 보존한다.
현재 제품 실행기는 같은 앱에서 최대 8회 클릭, 전체 240초, 관측마다 단일 결정이라는 기존 범위를 유지한다.

## 모델과 관측 범위

초기 프로필은 공식 `Qwen/Qwen3-1.7B-GGUF`의 `Qwen3-1.7B-Q8_0.gguf`다.
정확한 모델·소스 revision, SHA-256과 크기는 [lock 파일](../../config/llama-cpp.json)에 고정한다.
모델은 APK/시스템 이미지에 넣지 않고 앱의 no-backup 비공개 저장소에 보관한다.
설정의 GGUF 가져오기는 Android 문서 선택기를 이용한다. 임시 파일로 복사·해시·GGUF 헤더 확인 뒤 선택을 바꾸며,
실패하면 이전 선택을 보존한다. 실제 텐서와 채팅 템플릿의 호환성은 최초 모델 로딩에서 검사한다.
다른 GGUF를 가져올 수 있지만 모든 아키텍처/템플릿/크기의 실행 품질을 보장하지 않는다.
파일 최대 4GiB, 복사 중 64MiB 여유를 남기며 작업 실행 중에는 가져오기/삭제를 막는다.

이 버전은 **텍스트 전용 접근성 입력**을 사용한다. 스크린샷을 이해하는 비전 백엔드는 아니다.
컨트롤러가 supportsImages=false를 보고 이미지 없는 요청을 새로 구성하며, 로컬 어댑터에 이미지가 들어오면
CAPABILITY_MISMATCH로 거부한다. Bridge의 일관성 관측에 동반된 PNG FD는 읽거나 로컬 모델에 전달하지 않고 닫는다.
접근성 요소가 없는 Canvas/게임 등의 화면은 이 모델로 조작할 수 없다. 비전 모델과 mmproj/mtmd 연결은 후속 범위다.

LocalPrompt는 현재 enabled/visible/CLICK 요소에만 t0, t1 같은 별칭을 붙이고,
각 요소의 자식 텍스트·설명·선택/체크 상태를 모은다. 모델은 긴 내부 UUID 대신 별칭을 반환한다.
별칭은 해당 관측에만 유효하며 실제 element ID로 바꾼 뒤 Bridge가 다시 검증한다.
원본 트리 잘림, 생략한 타깃 수, 라벨 길이 제한, 이미지 미요청을 입력에 명시한다.
단순 라벨 텍스트만으로 범용 사용자 목표 검증을 대체하지 않는다.

로컬 추론은 Bridge 요소 lease의 30초보다 오래 걸릴 수 있으므로 결과를 받은 뒤 새 관측을 수집한다.
원래 관측과 현재의 **전체 제한된 트리·부모 관계·이름·상태·버튼 경계·창·앱·task·사용자·display/회전**이 일치할 때만
새 요소 ID에 결정을 다시 연결한다. 하나라도 달라지면 STALE_OBSERVATION으로 실패시키며 클릭하지 않는다.
기존 lease나 Bridge의 검증을 느슨하게 늘리지 않는다. 실행 영수증에는 모델 판단에 쓴 관측과 실행 직전 관측 ID를 둘 다 남긴다.

## 추론과 리소스

- llama.cpp revision 고정, Android NDK 27.0.12077973, ARM64, CPU 4 threads, context 4096, batch 256/ubatch 128.
- GGUF의 채팅 템플릿 사용. Qwen3는 non-thinking assistant prefix를 사용한다.
- 현재 타깃 별칭만 허용하는 GBNF 제약 디코딩과 greedy sampling. 결과 최대 160 tokens/4096 bytes.
  모델은 내부적으로 180자 이내의 상태 비교 후 행동을 선택하고, 어댑터는 비교 문구를 제거해 공유 결정 DTO로 변환한다. 비교 원문은 로그/실행 영수증에 보존하지 않는다.
- 네이티브 모델·컨텍스트는 한 작업의 서비스 바인딩 동안 재사용한다. 단계마다 KV cache는 초기화한다.
  재실행 간 영구 KV/prefix cache를 구현했다고 주장하지 않는다.
- 작업 종료 시 바인딩을 닫고 서비스가 모델·컨텍스트를 해제한다. APK/네이티브/AOSP 빌드 캐시는 보존한다.
- 추론 통계는 모델 로드 횟수·캐시 재사용·입출력 토큰·경과 시간이며 원문 프롬프트/이미지/토큰 스트림을 로그에 남기지 않는다.
- cancel은 Binder의 별도 호출에서 atomic flag를 세우고 모델 로딩 progress와 CPU decode abort callback에서 검사한다.
  컨트롤러도 취소·기한 뒤의 결과로 입력하지 않는다. 서비스 사망·OOM·잘못된 출력은 작업 실패이며 입력 재시도의 근거가 아니다.

## 프로세스 경계

서비스는 exported=false, isolatedProcess=true다. 앱과 다른 UID이고 INTERNET/AUTOMATE_UI 권한이 없다.
모델의 임의 경로 대신 이미 연 읽기 전용 GGUF FD를 전달한다. 모델은 앱 파일/키를 직접 열지 못한다.
요청 JSON도 읽기 전용 FD로 전송하고 임시 파일은 호출 직후 삭제한다. Binder 문자열로 큰 관측을 전달하지 않는다.
서비스는 원래 앱 UID 호출만 수락하며 동시에 요청 하나만 처리한다. HTTP 포트나 llama-server를 외부로 열지 않는다.
현재는 전체 비동기 v1 원장/API가 아닌 실행기용 내부 어댑터다.

자세한 실제 AIDL은 [ILocalLlama](../../system_app/aidl/com/causalityflinger/agent/local/ILocalLlama.aidl)와
[callback](../../system_app/aidl/com/causalityflinger/agent/local/ILocalLlamaListener.aidl)에 있다.

## 빌드·설치

```bash
# 고정 소스 다운로드/확인, NDK 증분 빌드, JNI를 포함한 platform 서명 APK 생성
bash scripts/build-agent-sdk.sh
# 검증된 USB SSH 호스트 minjaekim에 연결된 Pixel에 APK/공식 GGUF 설치와 로컬 선택
python3 scripts/install-local-llama-pixel.py --skip-build
```

NDK 빌드는 별도로 `bash scripts/build-local-llama.sh`로도 실행한다. 처음에만 upstream 소스를 다운로드하고 이후 Ninja 캐시를 유지한다.
개발 APK 갱신은 userdata와 AOSP 출력 전체를 지우지 않는다. 시스템 이미지를 다시 플래시할 필요가 없다.
AOSP ARM64 빌드에서는 sync-system-app.py가 JNI 출력만 native-prebuilt/에 스테이징하고 Soong이 APK 의존성으로 포함한다.
x86 에뮬레이터에는 이 ARM64 라이브러리를 사용하지 않는다. 현재 온디바이스 검증 대상은 실제 Pixel 8 Pro다.
기존 x86 클라우드 개발용 ABI 비제한 APK가 필요하면 `CAUSALITY_AGENT_NATIVE=none bash scripts/build-agent-sdk.sh`로 JNI 없이 빌드한다. 이 APK에서는 로컬 추론을 사용할 수 없다.

## 검증

단위/기기 검사는 별칭 오용 거부, 중첩 체크 상태, 추가 출력 거부, 느린 응답의 동일 관측 재연결과 상태/좌표/task 변경 거부, 이미지 거부, 잘못된 모델 가져오기, 백엔드 선택 저장,
격리 UID의 실제 INTERNET/입력 권한 부재를 확인한다. 실제 GGUF 추론/취소는 별도 계측 도구로 실행한다.
`python3 scripts/test-local-llama-pixel.py --install-apks --prompt`는 준비된 기기에서 실제 추론·취소·기기 테스트 후 프롬프트 입력부터 녹화한다.

- [기기 테스트](../../artifacts/local-llama/install-and-tests.log)
- [실제 모델 추론](../../artifacts/local-llama/probe.json)
- [취소 검사](../../artifacts/local-llama/cancel.json)
- [전체 검증 보고서](../../artifacts/local-llama/validation.json)

## upstream 근거

- [llama.cpp Android 공식 빌드 문서](https://github.com/ggml-org/llama.cpp/blob/15fcfc7357f8de73671d39e7d8c594e1beb3052d/docs/android.md)
- [고정 revision의 C API](https://github.com/ggml-org/llama.cpp/blob/15fcfc7357f8de73671d39e7d8c594e1beb3052d/include/llama.h)
- [공식 Qwen3-1.7B GGUF 모델 카드](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/tree/90862c4b9d2787eaed51d12237eafdfe7c5f6077)

### CPU 초기 버전 실기기 결과 (이전 기록)

Pixel 8 Pro에서 기기 검사 40개, 호스트 검사 60개를 통과했다.
실제 GGUF가 한국어 요청으로 올바른 요소를 선택하고, 이미 선택된 값에 DONE을 반환하며, 추론 중 취소도 확인했다(약 1.67초).
실제 프롬프트 “디스플레이 설정을 열고 화면 꺼짐 시간을 2분으로 바꿔줘.”에서 모델이 세 번의 요소 클릭과 DONE을 선택했다.
설정 앱과 소스는 수정하지 않았으며 최종 screen_off_timeout=120000ms를 독립 검사한 뒤 원래 600000ms로 복원했다.
격리 UID는 99010이었고 INTERNET/입력 권한이 모두 없었다. 클라우드 호출·자동 fallback 없이 네 번의 로컬 모델 판단을 사용했다.
모델은 한 번 로드됐고 후속 단계에서 재사용됐다. 클릭 판단에는 각각 약 30.7초, 32.3초, 24.0초가 걸렸다.
초기 작은 모델의 직접 행동 생성에서 완료 대신 재클릭을 택하던 문제는 내부 상태 비교를 생성한 뒤 행동을 선택하도록 보완했다.
이 한 시나리오의 통과가 임의 앱/목표의 정확도를 보장하지는 않는다.

- [프롬프트 입력부터 끝까지 녹화 원본, 129.078초](../../artifacts/local-llama/prompt-demo/raw.mp4)
- [행동·추론·새 관측 ID별 영수증](../../artifacts/local-llama/prompt-demo/validation.json)
- [온디바이스가 선택된 설정 화면](../../artifacts/local-llama/settings.png)

원본은 USB PC의 `Downloads/Pixel8Pro-on-device-demo.mp4`에도 복사하고 파일 크기를 확인했다.
