# LLM 휴대폰 조작 연결 점검

점검일: 2026-11-25. 원본 소스·현재 계약·기존 검증 기록을 대조하고, 에뮬레이터에 설치된 Agent 앱의 요청/부여 권한을 조회했다.
이번 점검은 실행 기능을 추가하거나 기존 33개 기기 테스트를 다시 실행한 작업이 아니다.

후속 변경(2026-11-26): Agent의 Bridge 권한·AIDL 의존성을 추가하고, 실제 클라우드 추론과 Agent UID의 단일 탭을 잇는 [개발용 시연](live-llm-demo.md)을 구현했다.
추가 후속 변경: [Bridge 접근성 관측과 요소 ID 실행](accessibility-agent.md)을 구현했다. 제품용 상시 AgentService와 구분한다.
아래 표는 11월 25일 점검 당시 상태다. 일반 AgentService·관측 레지스트리·여러 단계 실행·trace 검색까지 구현된 것은 아니다.

## 판단

입력 실행·표시 기반은 준비되어 있다. **사용자 요청 → 관측 → LLM 판단 → Bridge 실행 → 새 관측 → 목표 확인**을 조율하는 Android 실행 서비스는 아직 없다.
따라서 API 키와 모델을 설정한 현재 앱만으로 자연어 자동화를 시작할 수 없다.
기존 구조를 유지하면서 AgentService와 추론/관측 어댑터를 연결할 수 있다. 입력이나 커서 표시를 재작성할 필요는 없다.

## 구현과 부족한 부분

P0는 제한된 앱에서 첫 LLM 조작을 성립시키는 데 필요한 항목이다. P1은 일반적인 휴대폰 작업으로 범위를 넓히는 항목이다.

| 우선순위 | 영역 | 현재 코드의 사실 | 필요한 작업 |
| --- | --- | --- | --- |
| P0 | 실행 서비스·제어 | Agent 앱에는 설정/모델 선택 Activity만 있다 | 자연어 태스크 제출·상태·중단, AgentService의 한 단계씩 실행하는 상태 머신 |
| P0 | Agent → Bridge 연결 | Bridge는 Agent UID를 허용하지만 Agent manifest에는 AUTOMATE_UI 요청이 없다. 설치된 앱도 INTERNET만 요청/부여되어 있다 | 권한 선언, AIDL 의존성, 명시적 바인딩, 연결 종료/재연결과 Agent UID의 양성 통합 시험 |
| P0 | 모델 추론 | OpenRouterClient는 GET /models와 GET /key만 구현한다 | 이미지/목표/최근 결과를 보내는 InferenceBackend, 엄격한 결정 파싱·행동 한도 검증·취소·기한 처리 |
| P0 | 관측 일관성과 좌표 | 커서 없는 PNG FD는 있다. foreground 조회와 PNG 캡처는 별도 API다 | 관측 ID에 캡처 시간·앱/task/창·회전·이미지↔화면 변환을 묶고, 캡처 전후 일관성과 실행 전 유효성 확인 |
| P0 | 오래된 관측 거부 | observationId는 문자열 형식·중복 hash에 쓰지만 실제 캡처와 연결해 검증하지 않는다 | 세션 소유 관측 레지스트리와 현재 창/화면 상태 검증. 같은 앱의 새 팝업·화면 변경도 재관측 대상으로 처리 |
| P0 | 결과와 종료 판단 | COMPLETED는 입력 시퀀스 접수다. 일반 앱 목표 검증기는 없다 | 입력 후 새 관측, 제한된 기다림·재관측, 기대 효과와 목표 조건 평가. 모델 FINISH도 검증 후 종료 |
| P0/P1 | 중단·예산·복구 | Bridge의 중복 방지·취소·프로세스 재시작 복구는 있다. 태스크/추론 원장은 없다 | 태스크·추론·행동 ID 연결, 최대 단계/시간/반복 횟수, 중단 뒤 늦게 온 응답 폐기, 불확실 입력 재관측 |
| P1 | 실용적인 행동 | TAP/LONG_PRESS/SWIPE/KEY/BACK만 있다 | 텍스트 입력·교체, 앱 열기, HOME/필요한 시스템 탐색, 명시적인 대상 범위와 실제 앱 시험 |
| P1 | UI 의미 관측 | UI_TREE/CLICK_ELEMENT는 미구현이다 | 접근성 기반 노드·텍스트·bounds·상태와 observation-scoped 요소 핸들. Canvas 등 미관측 영역은 이미지 관측 유지 |
| 프로젝트 목표 필수 | 사용 이력·trace 재활용 | AOSP 계측·호스트 수집/분석 도구가 있다. 상시 기록·장기 저장·작업 흐름 검색은 없다 | Android TraceCollector, 사용 세션/작업 흐름 인덱스, 관련 이력 검색과 모델 입력 요약, 보존/삭제 정책 |
| 실물 배포 단계 | Pixel 지원 | 검증은 x86_64 AOSP 에뮬레이터다 | 호환 ARM64 제품 빌드와 권한·캡처·입력·IME·회전·재부팅·절전의 실물 검증 |

UI 트리와 요소 ID 클릭은 첫 시작의 필수 조건은 아니다. 이미지 입력이 가능한 모델로 제한하면 PNG와 좌표 행동으로 첫 루프를 만들 수 있다.
이때도 관측의 소유권·신선성·좌표 변환·재관측은 필요하다. 시간 경과나 화면 전체의 작은 픽셀 변화만으로 모든 관측을 무효화하기보다, 창 전환·geometry·목표 영역 변화와 관측 불확실성을 구분한다.

## 놓치기 쉬운 실제 연결 문제

### 테스트 도구와 제품 실행 경로가 다르다

[Bridge 테스트](../../automation_bridge/tests/src/com/causalityflinger/bridge/BridgeTests.java)는 Bridge 자체를 targetPackage로 하는 계측이다.
테스트의 getTargetContext().bindService는 Bridge 자체 권한 경로를 사용한다. 따라서 기존 33개 통과가 설정 앱 UID에서 Bridge 호출까지 연결됐다는 증거는 아니다.
이번 설치 패키지 조회에서도 `com.causalityflinger.agent`의 요청/부여 권한은 INTERNET뿐이었다.

[호스트 피드백 수집기](../../scripts/gui-agent-feedback.py)는 `adb input`으로 직접 입력하고 `uiautomator dump`로 트리를 읽는다.
이 경로에 LLM을 붙여도 현재 Bridge의 원장·대상 검증·ActionVisualizer를 자동으로 거치지 않는다.
제품의 실제 행동은 Bridge로 모으고, 호스트 도구의 파서·전후 관측·목표 조건 처리만 재사용하는 편이 현재 설계와 일치한다.
계측 테스트의 UiAutomation도 일반 서비스가 이미 보유한 UI 트리 수집 기능으로 취급하지 않는다.

### 관측 ID가 아직 관측의 증명은 아니다

[ActionRequest](../../automation_bridge/api/com/causalityflinger/bridge/api/ActionRequest.aidl)의 observationId를 임의의 정상 문자열로 만들어도,
현재 실행 검증은 해당 ID의 캡처 존재·소유 세션·촬영 화면을 조회하지 않는다.
패키지/task/화면 크기/회전 검사는 있지만 같은 Activity에서 버튼이 바뀌거나 팝업이 뜬 경우의 의미 변화까지 검사하지 않는다.
클라우드 추론 대기뿐 아니라 커서 이동·도착 대기 동안에도 이런 변화가 생길 수 있다.

[capture 구현](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java)은 캡처 전에 허용된 전경 패키지인지 확인한다.
[PNG 생성](../../automation_bridge/src/com/causalityflinger/bridge/PlatformAdapter.java)은 전후 커서 상태를 확인하지만 앱/task/geometry의 전후 일치 검사는 하지 않는다.
현재 CaptureResult에는 회전·창 ID·이미지 변환·부분 관측 상태도 없다. 전경 정보와 이미지를 묶는 검증 가능한 Observation이 필요하다.
모델에 축소한 이미지를 보내면 그 이미지의 좌표를 실제 display logical px로 명시적으로 변환해야 한다.

### 앱 조작과 시스템 조작은 범위가 다르다

현재 대상 UID 입력 제한은 유지할 가치가 있다. 다만 IME·SystemUI·wallpaper가 다른 UID인 상황에서는 일반 앱을 대상으로 한 입력으로 처리되지 않는 경우가 이미 검증되어 있다.
텍스트 입력과 시스템 탐색은 별도 의미의 도구·권한·대상 정책으로 설계해야 한다. 앱 범위를 무제한 좌표 주입으로 바꾸는 것을 기본 해결책으로 삼지 않는다.
자세한 범위는 [현재 표시·입력 지원표](cursor-visualization.md#어디서-동작하는가)를 따른다.

## 첫 구현 범위

현재 키 저장 방식에 맞춰 Agent APK 안에 `DirectOpenRouterBackend`를 두고, [공통 InferenceBackend 계약](../interfaces/inference.md) 뒤에서 사용한다.
이는 이번 점검의 구현 제안이며 현재 구현된 클래스가 아니다. 처음부터 별도 Gateway 서버를 준비할 필요는 없다.
향후 LocalBackend도 같은 결정 계약을 구현하고 Bridge나 모델별 프롬프트에 실행 권한을 넘기지 않는다.
기존 [Gateway 계약](../interfaces/cloud.md)은 서버 경유 모드다. 직접 연결 모드의 요청·취소·오류 매핑은 구현 전에 별도로 명시해야 한다.

첫 범위는 **사용자가 열어 둔 허용 앱 1개 + 이미지 관측 + 기존 5종 행동 + 매 단계 재관측 + 중단 버튼**으로 제한할 수 있다.

1. Agent UID로 Bridge 바인딩·세션 생성·커서 제외 캡처를 통과시킨다.
2. LLM 없이 고정 Decision을 반환하는 backend로 관측→실행→결과 확인→종료 전체를 검사한다.
3. 선택 모델의 이미지 입력 capability를 확인하고 클라우드 backend를 연결한다. 미확인/텍스트 전용 모델에 이미지를 조용히 생략하지 않는다.
4. 한 응답에서 행동 하나만 받아 지원 타입·좌표·기한·관측 ID·task/session을 검사한 뒤 Bridge를 호출한다.
5. 행동 후 새 화면에서 기대 효과를 확인하고 다음 단계 또는 종료를 결정한다. 변화가 없으면 무한 반복하지 않는다.
6. 텍스트 입력·앱 열기·접근성 트리로 범위를 넓힌다.
7. 사용 이력 수집·작업 흐름 검색을 연결해 원래 목표인 과거 trace 기반 자동화로 확장한다.

첫 모델 연결 자체에는 전체 저수준 trace의 상시 수집을 선행할 필요가 없다. 다만 과거 사용 기록을 활용하는 프로젝트 목표를 완료하려면 7단계가 필요하다.
모델 입력에는 목표·현재 화면·앱/창/좌표계·가능한 UI 요소·최근 행동과 효과·관련 과거 작업 흐름을 우선한다.
입력/GPU/버퍼 원시 로그 전체는 기본 프롬프트에 넣기보다 실패 진단 및 요약 근거로 사용한다.

## 추가해야 할 통합 시험

| 시험 | 통과 조건 |
| --- | --- |
| 실제 Agent UID → Bridge | 권한이 있는 Agent가 캡처/행동 수행, 다른 앱은 거부 |
| 고정 backend 전체 루프 | 실 앱 버튼 상태 변화 확인 후 성공 종료 |
| 클라우드 전체 루프 | 현재 관측에 대한 유효한 결정 1개만 실행, 결과 재관측 |
| 잘못된 모델 응답 | 미지원 도구·혼합 명령·잘못된 좌표·만료 관측에서 입력 0회 |
| 화면/창 변화 | 추론·커서 이동 중 변경되면 재검증 또는 재관측; 오래된 목표 실행 거부 |
| 취소와 늦은 응답 | 취소 후 새 입력 0회, 진행 중 터치 정리 |
| 중복·통신 재시도·재시작 | 추론 결과 재수신이 입력 재실행으로 이어지지 않음 |
| 변화 없는 화면 | 단계/시간/반복 한도에서 종료 또는 사용자에게 상태 반환 |
| 사용자의 직접 개입 | 정책에 따라 중단/일시정지하고 새 관측 없이 다음 행동을 계속하지 않음 |
| 화면·앱 텍스트의 명령 유도 | 관측 데이터가 허용 도구·패키지·권한을 변경하지 못함 |
| 모델/네트워크 교체 | fake LocalBackend로 바꿔도 같은 실행·검증·취소 규칙 유지 |

이번 점검에서는 이 통합 시험이 통과했다고 주장하지 않는다. 현재 확인된 [33개 Bridge 기기 테스트](action-test-matrix.md)는 입력·표시·원장 범위의 근거다.

## 확인한 주요 코드

- [설정 앱 manifest](../../system_app/AndroidManifest.xml): 서비스/Bridge 권한 선언 부재
- [OpenRouterClient](../../system_app/src/com/causalityflinger/agent/OpenRouterClient.java): 설정용 GET만 구현
- [SettingsRepository](../../system_app/src/com/causalityflinger/agent/SettingsRepository.java): 키·선택 모델 저장
- [Bridge 서비스](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java): 호출자·세션·행동·관측 ID 검증 범위
- [플랫폼 어댑터](../../automation_bridge/src/com/causalityflinger/bridge/PlatformAdapter.java): 대상 UID 입력과 PNG 캡처
- [행동 원장](../../automation_bridge/src/com/causalityflinger/bridge/ActionLedger.java): 세션/행동 영속화와 재실행 방지
- [기존 아키텍처](../architecture.md), [이행 계획](../validation-and-rollout.md): 구현 전 컴포넌트와 계약
