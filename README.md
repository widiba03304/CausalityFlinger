# CausalityFlinger

사용자가 Android 앱을 사용하는 과정을 trace로 기록하고, 나중에 사용자가 자연어로 작업을 요청하면
관련 trace를 활용해 앱 조작을 자동화하는 프로젝트입니다.

trace에는 사용자의 입력, 앱의 처리, UI 상태와 화면 변화의 연결 관계를 담습니다.
자동화 시에는 과거 사용 기록에서 요청과 관련된 작업 흐름을 찾고, 현재 화면 상태에 맞게 행동을 결정한 뒤 결과를 확인하는 것을 목표로 합니다.

## 목표 동작

1. **사용 기록:** 사용자가 평소처럼 앱을 사용하면 입력·UI 변화·앱 처리·렌더링 관련 trace를 수집합니다.
2. **기록 정리:** 수집한 trace를 사용 세션과 작업 흐름으로 묶어 나중에 조회할 수 있도록 저장합니다.
3. **자연어 요청:** 사용자가 원하는 작업을 자연어로 입력합니다.
4. **관련 trace 활용:** 요청과 관련된 과거 사용 기록을 찾아 현재 화면 정보와 함께 LLM agent에 제공합니다.
5. **자동화와 실행 표시:** agent가 앱을 조작하는 동안 앱 화면 위의 마우스 커서가 누르고, 실제 스와이프 좌표를 따라 움직였다가 놓는 모습을 보여줍니다. 툴팁은 없으며, 단계 정보는 로그에 남깁니다.
6. **결과 검증:** 새 관측과 trace를 통해 요청한 결과가 달성됐는지 확인합니다.

이 흐름에서 trace는 과거 사용 경험과 실행 결과를 판단하는 근거로 사용합니다.
첫 추론 백엔드는 클라우드로 구성하고, 이후 온디바이스 LLM으로 교체할 수 있도록 설계하고 있습니다.

## 현재 구현 상태

현재는 **trace 수집·분석 기반, LLM 설정용 시스템 앱, 입력 실행·표시 Bridge의 0.2 구현을 갖춘 단계**입니다.
사용 기록을 검색해 자연어 요청을 자동 수행하는 전체 실행 루프는 아직 연결하지 않았습니다.

| 영역 | 현재 상태 |
| --- | --- |
| AOSP 개발 환경 | Android 15 소스·x86_64 에뮬레이터와 Android 16 ARM64 GSI 증분 빌드 환경. 실물 Pixel 8 Pro에 Android 16 / API 36 / BP4A.251205.006 설치·정상 부팅 및 앱 테스트 완료 |
| 입력·GUI 계측 | AOSP의 입력 전달, View/UI 처리, 프레임 생성·버퍼 제출·합성 등 20개 계층의 55개 경계에 구조화 로그 추가 |
| trace 수집·분석 | 호스트 Python/ADB 도구로 로그를 수집하고 입력 ID·프레임·트랜잭션·버퍼 사이의 연결 및 미관측 구간 분석 |
| 행동 전후 관측 | Bridge의 접근성 트리·창/화면·커서 제외 PNG와 호스트 trace 근거 수집. 개발 시연에서 새 UI 관측으로 목표 조건 확인 |
| OpenRouter 설정 앱 | 시스템 이미지에 포함. API 키 암호화 저장·삭제·인증 확인, 모델 목록 검색·선택·직접 입력 지원 |
| 컴포넌트 인터페이스 | 관측·행동·추론·저장·태스크 제어·취소·복구의 v1 명세와 JSON Schema 작성 |
| 사용자 사용 이력 저장·검색 | 상시 수집 서비스, 사용 세션/작업 흐름 정리, 장기 저장·관련 trace 검색은 구현 예정 |
| 자연어 기반 자동화 | 전원 버튼 두 번으로 현재 앱 위에 모달을 띄워 같은 앱 내 최대 8번의 행동으로 작업을 요청. Gemma compact 경로는 요소 클릭·세로 스크롤 검색을 지원. 모달은 별도 Activity 화면 없이 서비스 창으로 표시. foreground service가 매 단계 관측·모델 판단·실행을 반복. 독립 뒤로 명령·텍스트 입력을 포함하는 실행 계획과 과거 trace 검색은 후속 단계 |
| 접근성 기반 요소 선택 | Bridge의 실제 AccessibilityService에서 활성 창의 요소·상태·위치를 수집. LLM은 요소 ID를 반환하고 Bridge가 재검증·좌표 계산 후 클릭 |
| LLM 요소 선택 시연 | 실제 Agent UID에서 OpenRouter에 이미지·접근성 트리를 전달. 수정하지 않은 설정 앱에서 메뉴 열기·돌아가기를 요소 ID로 실행하고 새 UI로 결과 확인 |
| AutomationBridge | 별도 APK/프로세스에 좌표 기반 탭·길게 누르기·스와이프·키/뒤로, 세션 정책, 중복 방지 원장·취소·복구 구현. 접근성 관측·요소 ID 재검증 후 탭 지원. 텍스트 입력·전체 v1은 후속 단계 |
| agent 동작 시각화 | 기존 청회색/눌림 청록색 본체와 가는 밝은 윤곽선의 둥근 종이비행기 표시. 등장/퇴장 fade와 얇은 ripple·접촉점을 지원. 누르면 본체가 내려앉고 그림자가 작아지며, 이전 위치에서 목적지로 부드럽게 이동한 뒤 실제 DOWN/MOVE/UP에 맞춰 동작하며 클릭 자리에 ripple 잔향을 남김. 모델용 캡처에서 제외. 일반 앱 공통 방식이며 시스템 창·사용자·화면 범위는 문서에 명시 |
| 온디바이스 LLM | **Gemma 4 E2B IT + 공식 LiteRT-LM GPU** 연결. 화면 없는 별도 추론 앱 UID, 인터넷·입력 권한 없음, 접근성 텍스트 기반 버튼 선택. 기존 llama.cpp도 별도 선택 가능. [설치·검증·범위](docs/guides/on-device-gemma4.md) |
| 이전 부분 평가 기록 | 별도 API 33 AndroidWorld AVD·116개 태스크와 AndroidControl 20개 shard 준비. 동일 Gemma 4 E2B IT·물리 GPU 7로 12개 재평가 완료. 공식 agent 성공 0/12, 종료 시 goal 완전 달성 1→3/12·복합 1개 부분 달성. 형식 재생성 108→0, 스위치 상태 전달·입력·실제 복구를 검증했으나 정책/완료 판정과 예산 경계 문제가 남음. AndroidControl 기존 결과는 고수준 33/111·저수준 49/111. [최종 비교·남은 문제](docs/guides/androidworld-v3-results.md) · [이전 비교](docs/guides/androidworld-v2-results.md) · [설치](docs/guides/gui-benchmarks.md) |
| 전체 벤치마크 비교 | **공개 레퍼런스 프로토콜로 전체 재평가 중.** AndroidWorld는 공식 실행기·집계 함수, AndroidControl은 InfiGUI-R1 배포 데이터·평가기 사용. 두 번의 완료 확인을 제거하고, Gemma 4 E2B(총 5.1B) + Qwen3.5 0.8B/2B/4B·양자화 총 10조건을 평가. 총 파라미터 8B 이하만 허용. 기존 결과를 유지하며 독립 에뮬레이터 4개로 World 병렬 실행. 조건당 AndroidWorld 116개 전체, AndroidControl test 1,543개·8,444단계의 high/low 전체. [현재 프로토콜·진행률](docs/guides/reference-benchmark-protocol.md) |

현재 trace 로깅은 **기본적으로 꺼져 있으며 명시적으로 켜서 수집**합니다.
아직 사용자의 모든 앱 사용을 상시 기록하는 상태는 아닙니다.
화면 이미지와 UI 트리는 별도 관측 도구로 수집하며, 프레임워크 로그 자체에 화면 픽셀 전체를 저장하지 않습니다.
로그가 관측되지 않은 경우, 앱이 입력을 처리한 경우, 프레임이 생성된 경우, 실제 표시된 경우, 사용자 목표가 달성된 경우를 구분합니다.
현재 에뮬레이터에서는 실제 display present fence가 지원되지 않는 제한이 있습니다.

설정 앱은 `com.causalityflinger.agent`이며 `/system_ext/priv-app/CausalityAgent/`에 설치됩니다. GSI의 실제 경로는 `/system/system_ext/priv-app/CausalityAgent/`이며 `/system_ext`는 이 위치를 가리킵니다.
설정 화면은 모델 목록과 키 인증 확인을 제공하며, 키와 모델을 설정하는 것만으로 자동화 작업이나 LLM 추론이 시작되지는 않습니다.
별도 개발용 실행기로 [접근성 기반 LLM 요소 선택 시연](docs/guides/accessibility-agent.md)을 실행할 수 있습니다.
시스템 이미지 빌드·부팅, 호스트 테스트 36개와 시스템 앱 기기 테스트 16개의 검증 기록은
[설정 앱 가이드](docs/guides/agent-settings.md)에서 확인할 수 있습니다.
Bridge는 이전 위치에서 커서를 이동한 뒤 입력하며, 실제 앱 수신·버튼·키·스크롤·접근성 관측·요소 ID 실행을 포함한 기기 테스트 44개를 통과했습니다.
Agent 설정·추론·프롬프트 모달 테스트 30개와 호스트 테스트 58개도 통과했습니다. 실물 Pixel 8 Pro의 최종 Android 16 이미지에서도 Agent 30개·Bridge 44개, 계측을 켠 입력 동작, 전원 버튼 두 번의 프롬프트 모달 표시를 검증했습니다. 해당 입력에서 16개 계층의 trace를 확인했으며, 클라우드 모델 호출과 물리 터치 센서 검사는 이 실기기 설치 검증에 포함하지 않았습니다. 현재 앱 유지·키보드 위 배치와 실제 요청 실행 결과는 [프롬프트 모달 가이드](docs/guides/power-prompt.md)에 있습니다. 수정하지 않은 설정 앱에서 실제 LLM이 두 번 요소를 선택한 영상과 결과는 [접근성 가이드](docs/guides/accessibility-agent.md)에 있습니다.
행동별 검증 범위와 시연 영상은 [행동 검증표](docs/guides/action-test-matrix.md)에 정리했습니다.

## 코드 구성

| 경로 | 역할 |
| --- | --- |
| `system_app/` | OpenRouter 키·모델 설정 시스템 앱의 원본 소스와 Android 계측 테스트 |
| `automation_bridge/` | AutomationBridge 0.2 AIDL·입력 실행·원장·ActionVisualizer·기기 테스트 |
| `instrumentation/` | AOSP 계측 경계 목록과 저장소별 패치 |
| `scripts/` | 소스 반영·증분 빌드·에뮬레이터 실행·trace 수집·분석 도구 |
| `trace_probe/`, `tests/` | 입력·GUI 경로 확인용 앱/도구와 호스트 회귀 테스트 |
| `aosp/`, `aosp-out/`, `aosp-cache/` | AOSP 체크아웃, 빌드 출력, 보존하는 빌드 캐시 |
| `docs/` | 아키텍처·인터페이스 명세·운영 가이드 |

실물 Pixel 8 Pro에는 기존 vendor·커널·부트로더·모뎀을 유지하는 [Android 16 ARM64 GSI](docs/guides/android16-gsi.md) 설치와 검증을 완료했습니다. 최초 설치 때 userdata를 초기화했으며, 정상 부팅 후 마지막 같은 버전의 수정 이미지는 데이터를 유지해 적용했습니다. 증분 빌드 캐시도 유지합니다.

[실기기 28단계 설정 조작 영상](docs/guides/pixel-settings-demo.md)은 접근성 요소 ID 클릭·스와이프·여러 화면 이동과 설정 복원을 보여주는 고정 시나리오 데모입니다.

## 상세 문서

상세 명세와 실행 절차는 `docs/`에서 관리합니다.

- [전원 버튼 두 번 누르기·프롬프트 요청](docs/guides/power-prompt.md)
- [OpenRouter 키·모델 설정 앱](docs/guides/agent-settings.md)
- [전체 문서 안내](docs/README.md)
- [컴포넌트 구성과 통신 연결표](docs/architecture.md)
- [공통 인터페이스 규격](docs/interfaces/common.md)
- [태스크 제어](docs/interfaces/control.md) · [관측·행동·목표 검증](docs/interfaces/automation.md)
- [agent 클릭·동작 시각화](docs/interfaces/action-visualization.md)
- [Bridge 현재 구현 API](docs/interfaces/bridge-runtime.md) · [커서·지원 범위·테스트](docs/guides/cursor-visualization.md) · [행동 검증표](docs/guides/action-test-matrix.md)
- [LLM 조작 연결 점검과 최소 구현 순서](docs/guides/llm-agent-readiness.md)
- [접근성 기반 LLM 요소 선택·실제 설정 앱 시연](docs/guides/accessibility-agent.md)
- [접근성 API·권한·관측/요소 유효성](docs/interfaces/accessibility.md)
- [OpenRouter 실제 단일 클릭 시연·영상](docs/guides/live-llm-demo.md)
- [Android 서비스 바인딩](docs/interfaces/android-bindings.md)
- [클라우드/로컬 추론 인터페이스](docs/interfaces/inference.md) · [Gateway HTTP API](docs/interfaces/cloud.md)
- [계측·이벤트·저장](docs/interfaces/evidence-and-storage.md) · [수명주기·복구](docs/interfaces/lifecycle.md)
- [JSON Schema](docs/schemas/interface-v1.schema.json) · [요청·응답 예제](docs/examples/manifest.json)
- [현재 구현과 검증·구현 순서](docs/validation-and-rollout.md)
- [개발 환경·샘플 실행](docs/guides/development.md) · [AOSP 증분 빌드](docs/guides/aosp-build.md)
- [Pixel 실물 기기](docs/guides/pixel-device.md) · [GUI 계측과 테스트 기록](docs/guides/gui-tracing.md)

실물 Pixel 8 Pro에서 [프롬프트 입력부터 실제 LLM의 3단계 조작까지 촬영한 원본과 검증](docs/guides/power-prompt.md#pixel-8-pro-실제-클라우드-요청-시연)을 확인할 수 있습니다. 이전 클라우드 UI 버전의 검증 기록입니다.

- [llama.cpp 온디바이스 백엔드·설정·모델 설치·검증](docs/guides/on-device-llama.md)

현재 실물 Pixel 8 Pro의 기본 백엔드는 **Gemma 4 E2B IT + 공식 LiteRT-LM OpenCL GPU**입니다. 인터넷·입력 권한이 없는 별도 추론 앱으로 실행하며, 접근성의 버튼 이름과 선택 상태를 읽습니다. 스크린샷·음성 입력과 NPU 실행은 아직 연결하지 않았습니다.

한국어 프롬프트 창에서 요청해 Display → Screen timeout → 2 minutes를 세 번 클릭하고, 실제 설정값 변경까지 확인했습니다. 응답 축약과 반복 생성 문법 초기화 생략으로 동일 합성 화면의 판단 중앙값은 **8.14초 → 1.48초**로 줄었습니다. GPU와 기존 저장 캐시를 유지하고 MTP는 끕니다. 현재는 서비스 시작 시 모델을 준비해 요청이 끝나도 메모리에 유지합니다. 최근 스크롤 확장 빌드의 기기 단위 검사 51개와 호스트 검사 60개를 통과했습니다. 모델의 스크롤 후 클릭 선택 검사는 실패가 남아 있습니다. 모델 상주 도입 당시의 서비스 시작 준비는 약 3.04초였으며, 준비 후 실제 세 판단은 1.64초 / 1.51초 / 1.46초였습니다. 이후 스크롤 지시와 입력이 추가됐고 형식 오류 시 문법 제약 재시도가 있으므로 현재 지연 보장은 아닙니다. 모델·GPU 디스크 캐시를 사용한 측정이며 최초 설치의 준비 시간은 더 길 수 있습니다.

이전 최적화 비교의 합성 품질 검사는 기존·최적화 버전 모두 6/8이었습니다. 이미 열린 페이지를 완료로 판단하지 못하는 모델 오류가 남아 있습니다. 일반 GoalVerifier도 아직 구현 전이며, 위 설정 변경은 테스트가 UI와 설정값을 독립 확인한 결과입니다. 두 설정을 순서대로 바꾸는 추가 복합 목표는 메뉴 재진입 반복으로 실패했습니다. [복합 목표 실패 기록·원본 영상](docs/guides/resident-model.md#추가-복합-목표-시도--실패-기록)을 함께 참고하세요.

- [Gemma 4 구성·권한·설치·실측·현재 제한](docs/guides/on-device-gemma4.md)
- [화면 밖 항목 찾기·스크롤 지시·실행·응답 검증 재시도](docs/guides/scroll-search.md)
- [서비스 시작 시 모델 로드·요청 사이 메모리 유지](docs/guides/resident-model.md)
- [모델 상주 후 23초 원본 영상](artifacts/litert-resident-model/prompt-demo/raw.mp4) · [모델 상주 검증](artifacts/litert-resident-model/validation.json)
- [최적화 비교·구간별 원인·정확도 제한](docs/guides/litert-performance.md)
- [최적화 후 27초 원본 영상](artifacts/litert-optimization/prompt-demo/raw.mp4) · [최종 검증](artifacts/litert-optimization/validation.json)
- [최적화 이전 54초 원본 영상](artifacts/litert-gemma4/prompt-demo/raw.mp4) · [이전 검증](artifacts/litert-gemma4/validation.json)
- [보존한 llama.cpp CPU 초기 버전](docs/guides/on-device-llama.md) · [커스텀 Mali OpenCL 경로와 성능 한계](docs/guides/opencl-llama.md)

최신 스크롤 검색 확장에서는 실제 위·아래 스와이프를 확인했습니다. 다만 Accessibility 경로로 모노 오디오를 켜는 실제 작업은 잘못된 메뉴 선택과 반복 스크롤로 실패했습니다. [지시문·실행·검사 통과와 모델 실패의 구분](docs/guides/scroll-search.md)을 참고하세요.

- [현재 GUI 자동화 실패 진단·스크롤 이력 영향·수정 우선순위](docs/guides/navigation-diagnosis.md)

- [AndroidWorld·AndroidControl 적용 가능성·환경 점검·필요 어댑터](docs/guides/gui-benchmark-feasibility.md)
- [AndroidWorld·AndroidControl 설치 환경·실행 명령·검증 결과](docs/guides/gui-benchmarks.md)
- [AndroidWorld 0/12 로그·화면 원인 분석과 수정 우선순위](docs/guides/androidworld-failure-diagnosis.md)
- [Gemma 유지·관측/행동/루프 수정·동일 12개 재평가](docs/guides/androidworld-v2-results.md)
- [단일 행동 계약·모달·실제 복구·완료 증거 검증 수정과 재평가](docs/guides/androidworld-v3-results.md)
- [서버 GPU 6·7번 제한·실행 방법](docs/guides/gpu-policy.md)

- [전체 AndroidWorld·AndroidControl 모델/양자화 비교 — 실행 범위와 진행률](docs/guides/full-benchmark-matrix.md)

- [현재 평가: AndroidWorld 공식 실행·집계 / AndroidControl InfiGUI-R1 공개 프로토콜](docs/guides/reference-benchmark-protocol.md)
- [AndroidControl 스크린샷 기준과 접근성 입력 조건 비교](docs/guides/androidcontrol-accessibility-comparison.md)
