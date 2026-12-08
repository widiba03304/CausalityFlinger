# 접근성 요소를 사용하는 LLM agent

2026-11-26에 추가한 Bridge 0.2 경로다. 대상 앱의 소스 수정·전용 SDK·테스트용 contentDescription 없이,
접근성 서비스가 얻은 활성 창의 실제 UI 요소를 모델에 제공하고 모델이 선택한 요소 ID를 실행한다.
[이전 좌표 단일 탭 시연](live-llm-demo.md)은 개발 경로의 이전 기록이다.

## 실행 경로

`앱 → Bridge AccessibilityService → observe(요소·창·PNG) → Agent/OpenRouter → CLICK_ELEMENT(element_id) → Bridge 재검증·좌표 계산 → 실제 터치 → 새 observe`

Agent는 노드의 ID·부모·text/description/class/resource·bounds·활성/클릭/편집/선택 상태·지원 action을 받는다.
LLM 응답은 `{"action":"CLICK_ELEMENT","element_id":"관측에 있는 ID"}` 하나다.
좌표·임의 도구·모르는 ID·보이지 않거나 비활성인 클릭 대상은 모델 응답 계약에서 제외한다.
Bridge는 실행 직전에 현재 노드와 창을 다시 검사하고 기존 커서 이동·누름·ripple을 유지한다.

UiAutomation은 실제 관측 경로에 사용하지 않는다. 개발용 계측 실행기는 사용자 요청과 모델 호출을 조율할 뿐이며,
접근성 조회·노드 보관·ID 해석은 실제 Bridge 서비스에 있다. 다른 권한 있는 Agent 클라이언트도 같은 AIDL을 사용한다.
사용자용 상시 AgentService·범용 목표 검증기·과거 trace 검색은 아직 별도 후속 작업이다.

## 연결·빌드·검증

```bash
bash scripts/build-automation-bridge.sh
bash scripts/build-agent-sdk.sh
# 전용 emulator-5556에서 기존 접근성 서비스 항목을 보존하고 Bridge를 활성화
python3 scripts/enable-bridge-accessibility.py
# 노드 관측·ID/창/상태 변화·중단/소비/퇴출·설정 앱의 실제 요소 클릭
python3 scripts/test-automation-bridge.py --sdk --accessibility-only --animations
# 기존 입력·시각화 회귀와 새 접근성 검사를 모두 실행
python3 scripts/test-automation-bridge.py --sdk --animations
# 저장된 OpenRouter 키로 수정하지 않은 Android 설정 앱에서 두 번 조작·녹화
python3 scripts/run-cloud-tap-demo.py --elements
```

실물 일반 배치에서는 접근성 설정에서 서비스를 활성화해야 한다. 위 연결 도구는 전용 개발 AVD용이다.
테스트 도구가 Bridge APK를 강제 재시작하면 Android가 접근성 연결을 crashed 상태로 표시할 수 있다.
테스트 초기화는 이미 활성화된 Bridge 항목만 재연결한다. UiAutomation을 쓰는 기존 검사는
FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES를 지정해 실제 서비스를 억제하지 않는다.
Agent UID의 LLM 시연에서는 UiAutomation을 전혀 연결하지 않는다.

## 실제 LLM 시연

대상은 원래 시스템 이미지에 들어 있는 `com.android.settings`다. 소스·APK를 변경하지 않는다.
준비 단계에서 ADB로 설정 첫 화면을 연 뒤, 다음 두 목표를 각각 독립된 새 관측으로 수행한다.

1. Network & internet 메뉴 열기 → 새 접근성 관측에서 Internet 항목 확인.
2. 화면의 뒤로 버튼으로 설정 첫 화면 돌아가기 → Connected devices 항목 확인.

각 단계에서 모델이 새로운 요소 ID를 반환한다. 좌표는 Bridge가 계산하며 fallback 좌표를 넣지 않는다.
첫 추론 대기 후 녹화를 시작하고, 두 번째 추론은 녹화 안에서 실행한다.
실행기에는 테스트 앱 전용 probe_* 표식이나 getRootInActiveWindow 호출이 없다.
목표 확인 문자열은 개발용 시연의 수락 조건이며 앱 내부 함수나 리소스 구현을 읽지 않는다.

- [최종 시연 결과·모델 응답·입력 수](../../artifacts/accessibility-agent/validation.json)
- [시연 영상](../../artifacts/accessibility-agent/demo.mp4)
- [실행기](../../system_app/tests/src/com/causalityflinger/agent/AccessibilityAgentDemo.java)
- [추론 클라이언트](../../system_app/src/com/causalityflinger/agent/OpenRouterTapClient.java)
- [API·한도·오류·권한 계약](../interfaces/accessibility.md)

트리 전후 JSON과 스크린샷은 artifacts/accessibility-agent/accessibility-demo에 저장한다.
설정 첫 화면에서 모델이 선택한 LinearLayout 자체의 text는 비어 있었지만, 부모/자식 관계에 연결된 `Network & internet`과 요약 문구를 보고 해당 행을 선택했다.
두 번째는 description이 `Navigate up`인 ImageButton을 선택했다. 두 단계 모두 모델 응답에는 요소 ID만 있었다.

최종 검증: Bridge 전체 기기 테스트 **44개**, Agent 설정·추론 **24개**, 호스트 **36개**가 통과했다.
Bridge에 추가한 11개 검사는 실제 트리 수집·좌표 없는 요소 클릭·ID 범위·소비/중복·창/노드 변화·수집 한도·서비스 중단·취소·기한·관측 퇴출과 수정하지 않은 Settings 조작을 포함한다.
실제 클라우드 호출은 두 단계 모두 성공했고, 각 단계의 새 관측에서 기대한 화면 요소를 확인했다. 제품 APK 해시는 시연과 전체 회귀 검사에서 일치한다.

- [전체 Bridge 검사](../../artifacts/automation-bridge/device-validation.json)
- [접근성 통합 검증 기록](../../artifacts/accessibility-bridge/validation.json)
- [Agent 검사 출력](../../artifacts/accessibility-agent/device-tests.log)
- [호스트 검사 출력](../../artifacts/accessibility-agent/host-tests.log)

키는 기존 Agent의 Keystore/AES-GCM 저장소를 사용하며 소스·로그·모델 프롬프트에 넣지 않는다.
트리는 현재 세션에 허용된 앱의 활성 창에서만 수집한다. PNG는 현재 디스플레이 캡처이므로 상태 표시줄·IME·다른 창이 포함될 수 있다.
현재 시연은 단일 앱 화면으로 검증했으며, 일반 다중 창 전송 범위를 제한하는 crop/가림 정책은 추가 작업이다.
화면의 텍스트가 실행 도구나 허용 패키지를 확장하지 못한다.
