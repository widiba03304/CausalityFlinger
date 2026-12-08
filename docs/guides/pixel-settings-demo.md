# Pixel 8 Pro의 28단계 설정 조작 데모

실물 Pixel 8 Pro의 Android 16 GSI에서 수정하지 않은 Android 설정 앱을 조작한 영상이다.
이번 실행은 **고정 시나리오를 따르는 개발용 제어기**이며 클라우드 LLM을 호출하지 않는다.
실제 관측은 AutomationBridge의 AccessibilityService와 커서 제외 화면 캡처를 사용하고,
클릭할 때마다 새 관측의 요소 ID를 Bridge에 전달한다. 대상 앱의 소스 코드는 읽거나 변경하지 않았다.

- [단계별 한국어 자막 영상](../../artifacts/pixel-settings-journey/demo.mp4)
- [휴대전화 원본 녹화](../../artifacts/pixel-settings-journey/raw.mp4)
- [기기 응답·동작·설정 복원 검증](../../artifacts/pixel-settings-journey/validation.json)
- [Bridge 동작 로그](../../artifacts/pixel-settings-journey/bridge-actions.log)

## 녹화한 흐름

| 단계 | 실제 동작 |
| --- | --- |
| 1–3 | 디스플레이 설정 → 다크 모드 → 글자·화면 크기 화면 |
| 4–8 | 글자 크기 두 단계 증가 → 미리보기 가로 스와이프 → 글자 크기 복원 |
| 9–11 | 화면 요소 크기 증가 → 크기 복원 → 뒤로 |
| 12–17 | 화면 꺼짐 시간을 10분에서 2분으로 변경 → 다시 10분으로 복원 |
| 18–22 | 디스플레이 및 설정 목록 스크롤 → 시스템 → 언어·지역 화면 |
| 23–28 | 뒤로 이동 및 역방향 스크롤 → 화면 테마 복원 → 설정 첫 화면 |

17개 CLICK_ELEMENT, 4개 SWIPE, 7개 BACK으로 구성된다. 클릭 좌표는 제어기가 지정하지 않고
Bridge가 실제 접근성 요소의 현재 위치를 다시 검사해 계산한다. SWIPE는 현재 화면의 안전한 영역 안에서
기존 Bridge 입력·시각화 경로로 실행한다. 녹화에는 실제 커서·눌림·스와이프·ripple이 포함된다.
영상은 약 2분 12초이며 속도를 바꾸지 않았다. 한국어 자막은 휴대전화 영상 밖의 추가 하단 영역에 넣었다.

## 변화와 복원 검증

글자 크기 증가와 화면 꺼짐 시간 변경은 기기의 실제 설정값으로 확인했다.
끝날 때 글자 배율 1.0, 화면 밀도 360, 화면 꺼짐 시간 600000ms, 라이트 테마를 복원했다.
UI에서 역방향 조작한 뒤 초기 설정 키 및 기본값 상태를 다시 맞추고 비교한다.
글자 크기 UI가 리허설 중 자동으로 추가한 Font size 빠른 설정 타일은 SystemUI의 set-tiles 명령으로 제거했다.
Android의 내부 자동 추가 이력은 남겨 타일이 즉시 다시 추가되지 않도록 했다.

화면 테마·글자 크기·화면 밀도가 바뀌면 Bridge는 기존 세션을 취소한다. 제어기는 완료된 입력을 반복하지 않고,
명시적으로 같은 앱 범위의 새 세션을 열어 화면을 다시 관측한다. 이 경로를 8번 확인했다.
토스트가 임시로 활성 접근성 창이 되는 동안에는 다음 요소가 다시 보일 때까지 기다린다.
잘못되거나 오래된 요소를 임의 좌표로 대체하지 않으며, 주입 결과가 불확실한 입력은 재생하지 않는다.

## 재현

```bash
bash scripts/build-agent-sdk.sh
python3 scripts/pixel-settings-journey.py run
```

기존 ssh minjaekim 연결의 USB 호스트와 serial 38031FDJG005TQ만 사용한다.
스크립트는 개발용 Agent 테스트 APK만 설치한다. 제품 Agent·Bridge·설정 APK와 AOSP 빌드 출력은 교체하지 않는다.
실제 조작은 Agent UID의 SettingsJourneyDemo → AutomationBridge 경로다.
준비·녹화·결과 회수·복원에는 호스트 ADB 도구를 사용한다.

[실기기 설치·검증](android16-gsi.md) · [접근성 API](../interfaces/accessibility.md) · [문서 안내](../README.md)
