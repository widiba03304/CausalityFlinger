# 행동·커서 이동 검증표

2026-11-26, Android 15 AOSP `emulator-5556`에서 Bridge 기기 테스트 **44개 전체 통과**, Agent 설정·추론 **24개 통과**, 호스트 테스트 **36개 통과**.
기존 입력·표시 33개에 실제 접근성 관측·요소 ID 실행 검사 11개를 추가했다. [접근성 API](../interfaces/accessibility.md), [실제 LLM 시연](accessibility-agent.md)을 참조한다.
현재 구현은 `cursor-v10-approach`다. Pixel 8 Pro 화면 프로필을 사용한 에뮬레이터 검증이며 실물 단말 검증은 포함하지 않는다.

## 커서 이동과 실제 입력

이전 표시 위치가 있으면 누르지 않은 커서가 목적지로 이동한다. 이동 시간은
`min(600, 180 + 0.6 × 거리(dp))`ms, 보간은 `t²(3−2t)`다.
목적지 버퍼 제출을 확인하고 240ms 대기한 뒤 대상 앱·task·화면을 재검증해 실제 DOWN을 보낸다.
이동 중에는 `pressed=false`, `inputMonotonicNs=0`이며 앱에 DOWN/MOVE를 보내지 않는다.
SWIPE는 출발점까지 이 과정을 거친 뒤 누른 채 실제 접수된 MOVE 좌표를 따른다.
첫 표시에는 이전 위치가 없어 목적지에서 fade in하고, 같은 지점 연속 탭에는 이동을 만들지 않는다.
시스템 애니메이션 제거 설정에서는 목적지에 바로 표시한다.

## 검사 범위

| 영역 | 실제로 검사한 경우 | 성공 판단 근거 |
| --- | --- | --- |
| 접근성 관측·요소 클릭 | 실제 트리·창·노드 상태, ID 범위/소비/퇴출, 요소 변경·창 전환·서비스 중단·취소/기한·수집 한도 | 잘못된 요소는 입력 0회, 새 ID 클릭은 실제 앱 처리, 수정하지 않은 Settings 메뉴 전환 |
| 이동 후 클릭 | 이전 위치부터 수평 이동, 복수 중간 위치, 도착 후 클릭 | 중간 좌표의 단조 진행, 이동 중 무입력·미눌림, 도착·버퍼 제출·240ms·DOWN의 순서, 앱 DOWN/UP 2회와 MOVE 0회 |
| 이동 중 중단 | 취소, 50ms 기한 초과, Settings로 대상 전환 | 새 DOWN 0회, 결과의 취소·기한 초과·TARGET_CHANGED |
| 동작 설정 | 애니메이션 제거, 같은 좌표 연속 탭 | 불필요한 이동 없음, 실제 목적지 입력 수신 |
| TAP | 화면 내 9개 위치/반복 조합, 1·80·250ms | 앱에서 받은 DOWN/UP 좌표·횟수와 counter |
| LONG_PRESS | 500·1000·2000ms, 네이티브 버튼 900ms | 앱 이벤트의 UP−DOWN 시간, 실제 long-click listener |
| SWIPE | 상하좌우·대각선 8방향 400ms, 미세 거리 1ms | 실제 앱 MOVE 수신과 최종 UP 좌표, 커서 끝점 |
| 네이티브 버튼·대화상자 | 적용 버튼 탭·길게 누름, 대화상자 열기와 BACK | 실제 버튼 listener, UI 상태 및 대화상자 닫힘 |
| KEY | DPAD 상하좌우·중앙, TAB, ENTER, DEL, ESCAPE, FORWARD_DEL, HOME/END(텍스트 이동) | 12개 코드 각각의 앱 DOWN/UP 수신, 포인터 터치 0회 |
| 편집 키 | 준비된 `agent`에서 좌우·처음/끝 이동, 앞/뒤 삭제 | 네이티브 EditText의 선택 위치와 최종 `gen` 텍스트 |
| BACK | 대화상자 닫기, 스크롤 Activity에서 이전 화면 복귀 | BACK action이 주입하는 코드 4의 실제 UI 효과와 이전 Activity 확인 |
| 실제 스크롤 | 세로 ScrollView·가로 HorizontalScrollView의 정방향/역방향 SWIPE | 네이티브 scroll offset 증가와 감소; 단순 이벤트 접수와 구분 |
| 표시와 관측 | 실제 좌표·눌림/해제·중간 스와이프, 이전 클릭에 고정된 ripple | 일반 스크린샷에는 표시, 모델용 캡처에는 커서·ripple 제외 |
| 앱과 시스템 창 | 다른 UID 앱, Settings, Launcher, 키보드, overlay-hide, secure 창 | 실제 표시/입력/캡처 결과와 대상 UID 제한 구분 |
| 중복·복구 | 중복 action, payload 충돌, 입력 중 취소, 세션 만료, 프로세스 재시작 | 중복 주입 없음, 완료 결과 복구, 불확실 입력 자동 재생 없음 |
| 거부 경로 | 미지원 action 6종, 잘못된 요청 15종 및 기존 좌표/대상 검사 | 오류 코드와 injectedEvents=0, 대상 앱 새 터치 0회 |
| 호출 권한 | platform 서명이 없는 별도 APK | 서비스 바인딩 거부 |

편집 테스트의 초기 문자열은 시험 앱이 준비한다. Bridge의 자유 텍스트 입력 API가 구현되었다는 의미는 아니다.
테스트 fixture의 accessibility extras는 앱이 실제 받은 입력을 관측하기 위한 시험용 통로다.

## 근거와 재현

- [전체 44개 기기 결과와 APK 해시](../../artifacts/automation-bridge/device-validation.json)
- [기기 테스트 출력](../../artifacts/automation-bridge/device-tests.log)
- [호스트 36개 결과](../../artifacts/automation-bridge/approach/host-tests.log)
- [종합 검증 기록](../../artifacts/automation-bridge/validation.json)
- [클릭·스와이프 영상](../../artifacts/automation-bridge/demo.mp4)
- [10단계 동작 영상](../../artifacts/automation-bridge/showcase.mp4)
- [테스트 소스](../../automation_bridge/tests/src/com/causalityflinger/bridge/BridgeTests.java)
- [표시·빌드 가이드](cursor-visualization.md), [현재 API 계약](../interfaces/bridge-runtime.md)

각 테스트의 `evidence/actions-<test>.json`은 요청·결과·접수 이벤트 수를 기록한다.
일부 기존 비동기 검사는 이 목록 밖에서 실행하므로 JSON 행 수를 전체 요청 수라고 해석하지 않는다.
중복 action 결과에도 원래 injectedEvents가 반환되므로 이를 단순 합산해 실제 주입 횟수라고 하지 않는다.

```bash
python3 scripts/test-automation-bridge.py --sdk --animations
python3 scripts/test-automation-bridge.py --demo --animations
python3 scripts/test-automation-bridge.py --showcase --animations
python3 -m unittest discover -s tests
```

## 현재 지원 한계

지원하는 action은 **TAP, LONG_PRESS, SWIPE, KEY, BACK, CLICK_ELEMENT**이다.
TYPE_TEXT, PINCH, SCROLL, DRAG, DOUBLE_TAP이라는 별도 action은 미구현이며 거부한다.
실제 스크롤은 SWIPE로 검사했다. 멀티터치·핀치·접근성 노드가 없는 영역의 의미 해석·자유 텍스트 입력과 모든 Android 앱의 호환성을 보장하지 않는다.
키보드·wallpaper·SystemUI의 별도 UID, 보안 캡처, 화면/사용자 제한은 [표시 범위](cursor-visualization.md#어디서-동작하는가)를 따른다.
현재 에뮬레이터 녹화와 버퍼 제출 시각은 실물 패널의 표시 지연 측정이 아니다.
