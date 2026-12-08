# Bridge 0.2 접근성 관측과 요소 클릭

현재 구현 계약이다. v1 전체 명세와 구분하며 기존 좌표/키 API에 관측 API와 요소 클릭을 추가했다.
접근성 연결은 Bridge APK의 `BridgeAccessibilityService`, 수집·관측 레지스트리·입력 실행은 `AutomationBridgeService`가 담당한다.
두 서비스는 같은 `:bridge` 프로세스에 있다. 네트워크와 모델 호출은 Agent APK에서 수행한다.

## 서비스 연결과 권한

- OS가 `BIND_ACCESSIBILITY_SERVICE`로 접근성 서비스를 바인딩한다. `canRetrieveWindowContent`, view ID 보고와 interactive window 조회를 선언한다.
- 일반 배치에서는 사용자가 접근성 서비스 설정에서 활성화해야 한다. platform 서명만으로 자동 연결됐다고 가정하지 않는다.
- 개발 AVD에서는 [연결 도구](../../scripts/enable-bridge-accessibility.py)를 사용한다. 기존 활성 서비스 목록을 보존하며 이 Bridge 항목만 추가/재연결한다.
- 외부 관측·입력 호출은 기존 AUTOMATE_UI signature 권한, 실제 Agent/Bridge UID, 동일 사용자·기본 화면·허용 패키지·세션 검사를 거친다.
- LLM이나 일반 앱에 AccessibilityNodeInfo 또는 서비스 Binder를 넘기지 않는다. 모델은 허용된 관측의 데이터와 요소 ID만 받는다.

`getProtocolInfo()`는 protocolVersion=0.2, supportsUiTree=true, accessibilityConnected를 반환한다.
기능 구현 여부와 현재 서비스 연결 여부를 구분한다. TYPE_TEXT·PINCH·별도 SCROLL/DRAG/DOUBLE_TAP action은 여전히 지원하지 않는다.

## 관측 API

`IAutomationBridge.observe(ObservationRequest, IObservationListener)`를 기존 AIDL 메서드 뒤에 추가했다.
성공은 onObservation(UiObservation), 실패는 onFailed(BridgeError)다. Binder/UI 스레드에서 캡처·트리 순회를 실행하지 않는다.

| 요청 필드 | 의미 |
| --- | --- |
| requestId / sessionId / observationId | 유효한 요청 ID, 호출자 소유 세션, 새 관측 ID |
| maxNodes | 1~128, 기본 128 |
| timeoutMs | 큐 대기·수집·PNG 생성 포함 1~10000ms |

UiObservation은 다음을 반환한다.

| 필드 | 의미 |
| --- | --- |
| foreground | 패키지·UID·task·사용자·boot·display·실제 logical 크기·회전 |
| windowId | 실제 활성 접근성 창. 같은 Activity의 Dialog도 별도 창이면 구분 |
| elements | 현재 활성 창에서 관측한 노드 배열과 부모 관계 |
| png / overlayExcluded | 커서와 ripple을 제외한 PNG의 read-only FD. 수신자가 사용 후 닫음 |
| captureStart/EndMonotonicNs | 관측 구간. 실제 패널 표시 완료 시각이 아님 |
| expiresAtElapsedMs | 관측 lease 만료. 30초 또는 세션 만료 중 먼저 도달한 시각 |
| consistency | 현재는 전후 앱/task/geometry·창·관측한 접근성 revision이 일치한 경우 COHERENT만 성공 |
| truncated / visitedNodes | 노드/문자열 축약 여부와 순회한 노드 수 |

각 UiElement에는 opaque elementId, parentId, packageName, className, text, contentDescription, resourceId,
화면 bounds(left/top/right/bottom), visible/enabled/clickable/longClickable/editable/scrollable/selected/checked/password,
정규화한 접근성 actions가 있다. resourceId는 없거나 반복될 수 있으며 요소 ID의 대체물이 아니다.
현재 순회는 최대 512개 노드를 방문하고, 보이는 허용 앱 노드를 최대 128개 반환한다.
문자열은 각 128자로 제한하고 password 노드의 text/description은 비운다.
원시 UI 내용 전체를 시스템 로그에 복제하지 않는다.

bounds는 display logical px이고 PNG는 같은 display 크기다. 모델용 이미지 축소는 Agent가 수행한다.
모델은 좌표를 반환하지 않으므로 축소 이미지의 점을 실행 좌표로 해석하지 않는다.
현재 최대 4개의 관측을 Bridge 메모리에 유지한다. 만료·퇴출·서비스 연결 변경·Bridge 실행기 재생성 뒤에는 다시 관측해야 한다.
COHERENT는 확인한 관측 구간의 일치 조건이며 앱·렌더러·디스플레이 전체의 원자적 스냅샷을 보장하지 않는다.

## 요소 클릭

ActionRequest.type=`CLICK_ELEMENT`, observationId와 elementId를 지정한다.
expectedPackage/expectedTaskId/화면 geometry 등 기존 검증 필드도 필요하다. durationMs는 TAP과 같은 1~250ms다.
**요청의 x/y/x2/y2는 사용하지 않는다.** 모델 응답에는 이 필드를 허용하지 않는다.

1. 관측의 소유자·세션·lease·연결된 접근성 서비스와 현재 앱/task/boot/화면을 확인한다.
2. 현재 활성 windowId를 확인하고 저장한 노드를 refresh한다.
3. source node ID·창·class/resource/text/description/bounds·관련 상태/action의 fingerprint가 일치해야 한다.
4. 보이고 활성화되어 있고 CLICK action을 지원해야 한다. 중심점이 현재 창 안에 있는지, 더 높은 접근성 창에 덮였는지 확인한다. 자체 커서/ripple 창은 제외한다.
5. 요소 영역 중심을 기기에서 계산해 기존 커서 이동·목적지 대기를 수행한다.
6. 실제 DOWN 직전에 같은 요소를 다시 검증한다. 바뀌면 입력하지 않는다.
7. 기존 UID 대상 MotionEvent DOWN/UP과 원장·ActionVisualizer를 사용한다. AccessibilityNodeInfo.performAction을 직접 호출하는 방식은 아니다.

입력 DOWN이 접수되면 해당 세션의 기존 요소 관측들을 무효화한다. 다음 행동은 새 관측을 사용해야 한다.
같은 action ID 재요청은 관측 재사용 없이 기존 원장 결과를 반환한다. 좌표/키의 기존 payload hash는 변경하지 않았다.
ActionResult에 observationId/elementId/elementResolved/resolvedX/resolvedY를 추가했고, 완료 결과 조회에도 보존한다.
COMPLETED는 입력 시퀀스 접수다. 결과 화면의 변화와 목표 달성은 새 관측으로 따로 확인한다.

| 오류 | 의미 |
| --- | --- |
| ACCESSIBILITY_UNAVAILABLE | 서비스 비연결 또는 활성 트리를 읽을 수 없음 |
| STALE_OBSERVATION | 없는/소비된/만료/퇴출된 관측, 다른 소유 세션, 창·앱·화면·연결 변경 |
| STALE_ELEMENT | 관측에 없는 ID, refresh 실패, fingerprint 변화 또는 중심점 가림 |
| INVALID_ARGUMENT | 잘못된 한도/ID/유지 시간 또는 클릭할 수 없는 노드 |
| TARGET_CHANGED / PERMISSION_DENIED | 기존 대상 UID/패키지 정책과 일치하지 않음 |
| UNAVAILABLE | 예를 들어 새 표시 Surface가 아직 준비되지 않아 깨끗한 캡처를 만들 수 없음 |

관측 실패는 제한적으로 재시도할 수 있다. 입력을 다시 보내는 이유로 삼지 않는다.
텍스트를 그린 Canvas·게임 등이 가상 접근성 노드를 제공하지 않으면 내부 버튼 의미는 수집할 수 없다.
Compose/WebView도 해당 앱이 노출한 접근성 정보 범위만 제공한다. 가려짐 검사와 bounds는 모든 앱의 픽셀 단위 hit-test를 증명하지 않는다.

구현: [접근성 서비스](../../automation_bridge/src/com/causalityflinger/bridge/BridgeAccessibilityService.java),
[관측 레지스트리](../../automation_bridge/src/com/causalityflinger/bridge/ElementRegistry.java),
[서비스 API](../../automation_bridge/src/com/causalityflinger/bridge/AutomationBridgeService.java).
검증·모델 연결은 [운영 가이드](../guides/accessibility-agent.md)를 따른다.
