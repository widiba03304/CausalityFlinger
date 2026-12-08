# Agent 클릭·동작 시각화 계약

상태: 탭·길게 누르기·스와이프 커서 표시의 **0.2 구현 및 기기 테스트가 있다**.
현재 동작은 [Bridge 실행 계약](bridge-runtime.md), 재현은 [실기 가이드](../guides/cursor-visualization.md)를 따른다.
아래에는 구현 범위와 앞으로 완성할 v1 요구사항을 함께 정리한다. 요소 ID 클릭은 0.2에서 접근성 재검증 후 기존 실제 터치/시각화 경로를 사용한다. 텍스트 입력은 후속 단계다.
앱 화면 위에 별도의 표시 레이어를 사용하며, 기존 OpenRouter 설정 화면과 구분한다.
[실행 계약](automation.md), [계측·저장](evidence-and-storage.md), [Android 바인딩](android-bindings.md)을 함께 적용한다.

## 사용자에게 보여줄 내용

| 행동 | 화면 표시 |
| --- | --- |
| CLICK_ELEMENT / TAP | 실제 입력 위치의 커서 누름·클릭 피드백 |
| LONG_PRESS | 누른 커서 유지, UP에서 놓기 |
| SWIPE | 커서를 누른 채 실제 MOVE 위치로 이동, 끝점에서 놓기 |
| TYPE_TEXT | 향후 텍스트 입력도 툴팁 없이 표현. 입력 문자열은 표시하지 않음 |
| KEY / BACK | 기존 커서 유지. 가상의 클릭 위치·누름을 만들지 않고 로그에 기록 |
| 거부·취소·수행 여부 불명 | 누름 해제·필요 시 커서 정리. 세부 오류는 상태 API/Controller에서 확인 |

사용자 터치를 그대로 표시하는 개발자 옵션과 달리, agent가 실행한 행동에만 표시를 붙인다.
툴팁·단계 라벨은 표시하지 않는다. 단계 번호·행동 ID는 로그와 상태 API에 보존한다.
커서의 실제 이동과 누름·놓기 모양으로 실행을 보여준다.
기본적으로 자동화 실행 중 표시를 켠다. 관찰·추론 대기와 실제 클릭은 서로 구분한다.
LLM이 클릭을 제안했다는 이유만으로 실제 클릭 표시를 띄우지 않는다.

## 컴포넌트와 내부 인터페이스

ActionVisualizer는 AutomationBridge 내부 모듈이다. LLM이나 외부 앱이 표시 좌표를 직접 지정하지 않는다.
기존 공개 ActionRequest/ActionResult와 이벤트 enum을 바꾸지 않고, Bridge의 실행 상태를 UI 표시로 변환한다.
아래 시그니처는 v1 목표 계약이다. 현재 내부 Java 진입점은 prepare/preview/publish/moved/clear이며,
세션 관리와 캡처 요청은 Bridge 0.2 AIDL을 거친다. v1의 ActionVisualEvent 타입은 아직 JSON Schema에 구현하지 않았다.

| 호출자 → 대상 | 내부 호출 | 의미 |
| --- | --- | --- |
| Bridge → Visualizer | setSession(context, enabled) | 사용자·display·세션 범위를 정하고 준비 상태 조회 |
| Bridge → Visualizer | publish(ActionVisualEvent) | 실행 상태와 실제 좌표를 비동기 전달 |
| Bridge → Visualizer | clearSession(context, reason) | 세션의 표시·애니메이션 정리 |
| Builder → Bridge 캡처 어댑터 | 표시 창/레이어 제외 조회 | 모델·목표 검증용 관측에서 해당 표시 제외 |

ActionVisualEvent는 context, action_id, observation_id, step_index, seq,
action_type, phase, device Timestamp, 실행 시 display 크기·회전, 실제 좌표/경로를 가진다.
phase는 실행 준비/입력 시작/입력 종료/거부/취소/수행 여부 불명으로 구분한다.
표시 이벤트에는 API 키·입력 문자열·원시 prompt를 넣지 않는다.
이 내부 타입의 직렬화·기계 판독 스키마는 실행 서비스 구현 시 기존 계약과 함께 확정한다.

## 입력 실행·trace와의 연결

1. Bridge가 action_id를 원장에 기록하고 대상을 재검증한다.
2. APPROACHING으로 이전 위치에서 목적지까지 이동하고 PREVIEW 목적지 버퍼 제출 후 240ms 대기한다. 취소/기한/대상을 재확인한 뒤 실제 입력을 시작한다. 이후 입력 진행은 표시 애니메이션을 기다리지 않는다.
3. Visualizer가 같은 action_id의 상태를 갱신한다. seq가 오래된 이벤트·다른 세션 이벤트를 무시한다.
4. 표시 기록은 task/session/action_id로 행동 원장·trace와 연결한다. 화면 표시 자체를 앱 수신이나 작업 성공의 증거로 사용하지 않는다.

좌표는 DISPLAY_LOGICAL_PX를 사용한다. 화면 회전·크기·사용자·display가 바뀌면 오래된 표시를 폐기한다.
원장은 실제 입력 상태의 기준이며, 표시 이벤트 유실/늦은 렌더링이 입력 수행 이력을 변경하지 않는다.
표시의 생성·갱신·정리도 추적하되, 기존 native 입력/프레임 ID가 자동으로 action_id와 연결된다고 주장하지 않는다.

## 입력·관측 간섭 방지

- 표시 창은 터치를 받거나 앱 포커스를 빼앗지 않아야 한다. Android의 overlay 입력 제한을 포함해 대상 앱의 실제 입력 수신으로 검증한다.
- 모델용 스크린샷·UI 트리에서는 표시 레이어/창을 제외한다. 제외된 창/레이어의 소유 ID를 Bridge가 관리한다.
- 캡처에서 제외할 수 없으면 표시를 숨기고 숨김 반영을 확인한 뒤 캡처한다. 깨끗한 관측을 보장할 수 없으면 INCONSISTENT/오류로 남기고 새 관측을 요구한다.
- 사람에게 실행 과정을 보여주기 위한 별도 녹화에는 표시를 포함할 수 있다. 모델용 관측과 목적을 구분한다.
- 표시 자체도 렌더링 로그를 만들 수 있다. 그 창/Surface/레이어 ID를 구분해 보존하고, 대상 앱의 입력 효과나 성공 프레임으로 오인하지 않는다.
- 큐·애니메이션은 유한하게 관리한다. DOWN 이전의 표시 이동·목적지 버퍼·240ms 대기만 기다린다. DOWN 이후 입력 진행은 표시 소비자를 기다리지 않는다.
- 실제 UP 좌표의 ripple은 독립 창으로 최대 6개, 각각 약 1.7초 유지한다. 커서가 이동해도 따라가지 않으며 모델 캡처에서 함께 제외한다.

## 종료·실패

태스크 종료·취소·사용자 전환·잠금·Bridge 종료 시 표시를 정리한다.
시각화가 불가능하면 사용자에게 알리고 AgentService가 새 행동 발행을 중단하도록 전달한다.
이미 시작한 입력 시퀀스의 정리와 실제 수행 사실 기록은 계속해야 한다. 표시 실패를 이유로 클릭을 다시 보내지 않는다.
표시 기능을 끄는 설정을 추가하더라도 실제 동작의 원장/trace 기록은 유지한다.

구현 수락 기준은 [검증·구현 순서](../validation-and-rollout.md)에 정의한다.
