# 화면 밖 항목 검색 · Gemma 스크롤 행동

현재 Gemma 4/LiteRT compact 경로는 클릭에 더해 세로 스크롤을 선택할 수 있다.
사용자가 요청한 항목이 현재 viewport에 없으면 스크롤로 찾고, 새 화면을 읽은 뒤 다음 행동을 결정하도록 지시한다.
기존 OpenRouter와 llama.cpp의 클릭 어댑터는 이번 변경에서 확장하지 않았다.

## 프롬프트와 입력

추가한 지시의 핵심은 다음과 같다.

> 필요한 항목이 현재 보이지 않으면 스크롤해서 찾고 새 화면을 확인한다.
> 스크롤은 allowed_scroll_decisions에 있는 배열 하나를 그대로 출력한다.
> 이미 끝낸 설정을 다시 누르지 않는다.

전체 지시에는 아래 검색·복구 규칙도 포함한다.

- 사용자에게서 메뉴 경로를 받으면 그 순서를 따른다. 다음 메뉴가 안 보인다고 다른 경로를 택하지 않는다.
- 아래쪽 항목은 SCROLL_DOWN, 지나친 위쪽 항목은 SCROLL_UP으로 찾는다.
- 잘못된 페이지에서는 보이는 Navigate up 버튼으로 돌아온다.
- 화면이 바뀌지 않은 스크롤이나 완료한 설정 클릭을 반복하지 않는다.
- 모든 목표가 완료돼야 DONE이다. 지원되는 경로·검색이 남아 있으면 바로 STOP하지 않는다.

`targets`는 클릭 별칭 t0…를, `scroll_containers`는 스크롤 영역 별칭 s0…와 이동 가능 방향을 제공한다.
`allowed_scroll_decisions`에는 현재 허용된 출력 배열을 열거한다. 예:

```json
{
  "scroll_containers": [
    {"id":"s0","container_class":"android.widget.ScrollView","can_scroll_down":true,"can_scroll_up":false}
  ],
  "allowed_scroll_decisions": [["SCROLL_DOWN","s0"]]
}
```

스크롤 영역은 visible/enabled/scrollable과 실제 접근성 SCROLL_FORWARD/BACKWARD action으로 제한한다.
작거나 화면 밖인 영역을 실행에 사용하지 않으며 입력에 영역을 최대 네 개 포함한다.
페이지 문맥을 잃지 않도록 클릭 영역 밖의 contentDescription으로 표현된 toolbar 제목도 전달한다.
`recent_actions`에 행동과 스크롤 뒤 `visible_content_changed`를 포함한다.

## 실행·검증

`["SCROLL_DOWN","s0"]` / `["SCROLL_UP","s0"]`는 현재 관측의 실제 영역 ID로 변환된다.
새 관측과의 전체 의미·기하 일치 여부를 검사한 뒤, 영역 내부의 중앙 세로 구간에서 420ms 스와이프를 만든다.
아래 항목 검색은 손가락을 위로, 위 항목 검색은 손가락을 아래로 움직인다.
기존 Bridge SWIPE·세션·앱·task·화면 크기 검증과 ActionVisualizer를 사용한다. LLM이 자유 좌표를 지정하지 않는다.

동작 후 다시 관측해 화면의 의미·위치 변화 여부를 기록한다. 변화 없는 스크롤 두 번이면 SCROLL_NO_PROGRESS로 종료한다.
같은 앱, 최대 8회 행동, 240초 제한을 유지한다. 목표 발견이나 모든 앱의 스크롤 성공을 보장하지 않는다.
수평 스크롤·자유 텍스트 입력·일반 GoalVerifier는 추가하지 않았다.

기본 생성은 여전히 문법 제약을 끈다. 다만 구조·명령·별칭·방향 검증에 실패한 LiteRT compact 응답은
**같은 deadline과 관측에서 regex 문법 제약을 켜서 한 번만 재시도**한다. 실패한 응답으로 입력을 실행하지 않는다.
재시도도 실패하면 작업이 실패한다. 취소나 런타임 오류에는 이 재시도를 하지 않는다.
`format_retries`로 재시도 횟수를, `runtime.generation_constrained`로 실제 생성 제약 여부를 구분한다.
재시도에는 문법 준비 시간이 추가될 수 있다. 형식이 유효한 잘못된 메뉴 선택을 자동 교정하는 기능은 아니다.

## 검증 결과

2026-11-30 최종 SDK APK 세 개를 설치했고, 기기에 설치된 파일의 SHA-256이 빌드 결과와 일치함을 확인했다.

| 검사 | 결과 |
| --- | --- |
| 기기 단위 검사 | 51개 통과. 대상·방향 거부, 영역 내부 제스처, 제목 contentDescription, 새 ID 비교·변화 피드백 포함 |
| 호스트 검사 | 60개 통과 |
| 시작 시 모델 준비·클릭/DONE·요청 사이 재사용·취소·복구 | 통과. 이번 변경으로 모델을 요청마다 내리지 않음 |
| 합성 모델 판단 | 항목이 없는 화면에서 SCROLL_DOWN 선택. 항목이 보인 다음에는 CLICK 대신 다시 SCROLL_DOWN을 골라 전체 검사 실패 |
| 실제 스크롤 실행 | 최종 녹화에서 아래/위 스크롤 6회, Bridge SWIPE 완료와 화면 변화 확인 |
| 검증 오류 뒤 재시도 | 실제 실행에서 format_retries=1, generation_constrained=true 확인 |
| 실제 복합 목표 | **실패**. Accessibility 대신 System을 선택했고 이후 스크롤을 반복해 STEP_LIMIT로 종료 |
| 상태 복원 | master_mono를 기존 미지정 상태로, screen_off_timeout을 기존 값으로 복원 |

실행 경로의 검사 통과를 모델의 목표 수행 성공으로 해석하지 않는다.
초기 프롬프트 버전에서는 아래 스크롤 후 숨겨진 Accessibility를 클릭했지만, 들어간 뒤 완료 판단을 못 해 실패했다.
최종 프롬프트 버전의 모노 오디오 작업도 실패했으며 성공으로 보고하지 않는다.
새 지시문만으로 모델의 메뉴 선택·완료 판단이 안정화된 것은 아니다.

최종 probe의 첫 클릭은 형식 재시도를 포함해 7,474ms였고 DONE은 1,351ms였다.
문법 제약 재시도는 상시 빠른 경로보다 느리다. 새로운 지시·입력과 재시도가 추가됐으므로 이전 1.48초 중앙값을 현재 지연 보장으로 쓰지 않는다.

변화 없는 화면 두 번은 감지하지만, 위아래로 움직여 화면이 번갈아 바뀌는 반복은 이 검사로 막지 못한다.
그 경우에도 8회 행동/240초 제한을 유지한다. 수평 목록이나 보안 화면 등 모든 앱에서의 스크롤을 보장하지 않는다.

- [최종 실제 작업 실패 원본(70.3초)](../../artifacts/litert-scroll/final-demo/raw.mp4)
- [최종 기기·모델 검사 구분](../../artifacts/litert-scroll/final-checks/suite-summary.json)
- [기기 검사 51개](../../artifacts/litert-scroll/final-checks/device-tests.log)
- [최종 system 프롬프트 원문](../../artifacts/litert-scroll/system-prompt.txt)
- [이전 프롬프트의 스크롤→접근성 발견→완료 실패](../../artifacts/litert-scroll/open-accessibility/validation.json)

- [검증 보고서](../../artifacts/litert-scroll/validation.json)
- [현재 소스의 프롬프트](../../system_app/src/com/causalityflinger/agent/LocalPrompt.java)
- [스크롤 변환·방향 검사](../../system_app/src/com/causalityflinger/agent/ScrollAction.java)
- [추론 계약](../interfaces/inference.md) · [모델 상주](resident-model.md) · [문서 목차](../README.md)

후속으로 이력 유무·문법 제약·생각 예산을 비교했다. [24개 진단 결과와 수정 우선순위](navigation-diagnosis.md)를 참고한다.
