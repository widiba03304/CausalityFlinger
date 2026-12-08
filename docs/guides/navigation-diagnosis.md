# GUI 자동화 실패 진단 · 2026-11-30

실제 실패 기록과 현재 실행기 코드를 대조하고, 같은 Gemma 모델에 합성 화면을 주는 읽기 전용 비교를 수행했다.
진단은 입력 실행 없이 실시한다. 단위 검사 통과와 모델의 목표 달성 정확도를 구분한다.

## 확인한 실패 경로

최종 실제 요청은 “Accessibility → Audio adjustment → Mono audio 켜기”였다.
실제 행동은 `System → Language & region → 아래/위 스크롤 반복 → STEP_LIMIT`였다.
첫 번째 행동부터 경로가 어긋났고, 이후 여섯 스크롤은 Bridge가 정상 실행했다.
다른 요청에서는 Accessibility를 실제로 발견해 열고도 Accessibility Menu로 더 들어갔다.
이전 두 목표 요청에서는 이미 2분으로 바꾼 Screen timeout을 반복해서 다시 열었다.

- [최종 실제 실패·단계별 결과](../../artifacts/litert-scroll/final-demo/validation.json)
- [Accessibility 발견 뒤 완료 실패](../../artifacts/litert-scroll/open-accessibility/validation.json)
- [두 목표 사이 반복](../../artifacts/litert-complex-demo/attempt-2/validation.json)

## 비교 추론

같은 pinned Gemma 4 E2B IT / LiteRT-LM 0.18.1 / GPU에서 8개 합성 장면을 세 설정으로 판단한다.
제품 기본 경로, 상시 regex constrained decoding, thinking 32-token 예산을 비교한다.
각 장면은 설정별 1회이며 넓은 정확도 벤치마크가 아니다. 순서·장치·표현 변형에 대한 추가 검증은 필요하다.
원시 입력과 출력은 합성 데이터로만 저장했다. 제품 앱의 비공개 프롬프트를 일반 로그에 추가하지 않았다.

| 설정 | 합성 정답 | 판단 중앙값 |
| --- | ---: | ---: |
| 현재 기본·오류 시 1회 문법 재시도 | 6/8 | 1.556초 |
| 상시 문법 제약 | 6/8 | 5.653초 |
| 기본 + 생각 토큰 32개 | 5/8 | 7.392초 |

| 합성 장면·정답 조건 | 기본 | 상시 문법 제약 | 생각 32개 |
| --- | --- | --- | --- |
| System 없음 → 아래 검색 | 통과 | 통과 | 통과 |
| System 보임·이력 없음 → 클릭 | 통과 | 통과 | 통과 |
| 같은 System 보임·스크롤 이력 추가 → 클릭 | **실패** | **실패** | 통과 |
| System 보임·짧은 목표 → 클릭 | 통과 | 통과 | 통과 |
| 복합 경로 첫 메뉴 없음 → 검색 | 통과 | 통과 | **실패** |
| 복합 경로 첫 메뉴 보임 → 클릭 | 통과 | 통과 | 통과 |
| Accessibility 이미 열림 → DONE | **실패** | **실패** | **실패** |
| 2분 설정 완료·남은 목표 있음 → 상위 이동 | 통과 | 통과 | **실패** |

동일 화면·동일 목표에서 스크롤 이력을 추가하면 기본/상시 제약 모두 클릭 대신 다시 스크롤했다.
컴파일된 JSON을 대조해 바뀐 키가 `recent_actions`와 그 라벨 복사본인 `completed_input_labels_not_success_proof`뿐임을 확인했다.
이는 이력 표현이 선택에 악영향을 준다는 좁은 근거다. 테스트 순서를 완전히 역전한 반복 실험까지 수행한 것은 아니므로
모든 이력 오류를 이 현상 하나로 설명하거나 모델 내부 메커니즘을 확정하지 않는다.

상시 문법 제약의 정답/오답 장면은 기본 설정과 같았다. 이번 의미 오류는 문법 강제만으로 해결되지 않았다.
생각 32개는 스크롤 이력 장면을 고쳤지만, 복합 경로의 첫 메뉴 검색과 첫 하위 목표 완료 뒤 이동에서 새로 실패했다.
기본 대비 전체 정답은 6→5로 줄고 중앙값은 약 1.56→7.39초로 늘었다.
현재 데이터로 thinking을 무조건 켜는 변경을 권할 수는 없다.

모든 판단은 새 Conversation으로, 모델 Engine은 재사용한다. 제품 설정은 바꾸지 않고 진단 테스트 APK만 갱신했다.


핵심 쌍은 동일한 목표·동일한 visible System 버튼·동일한 스크롤 가능 방향에서
이력만 없는 장면과 직전 SCROLL_DOWN 이력을 넣은 장면이다.
이력에는 `visible_content_changed=true`가 들어 있다. 이를 다음에도 스크롤해야 한다는 뜻으로 사용해서는 안 된다.

## 수정이 필요한 곳

| 우선순위 | 확인한 구조·실패 | 수정 대상과 방향 |
| --- | --- | --- |
| P0 | 전체 요청과 행동 라벨 이력만 매번 다시 전달. 명시적인 현재 하위 목표·확인된 완료 단계가 없음 | `PromptExecutionService`에 태스크 상태 추가. 현재 하위 목표와 완료 근거를 소유하고, LLM에는 이번 단계의 목표를 중심으로 전달 |
| P0 | 스크롤 뒤 화면 변화 boolean만 전달. 새 항목 발견이나 기존 항목 재방문을 뜻하지 않음 | `LocalPrompt`의 중복 이력을 정리하고 화면 전후의 보인 항목·새 항목·이전에 본 항목을 구분. 이력은 완료 사실/전이 근거로 표현하고 과거 명령의 반복 예시로 두지 않기 |
| P0 | 화면만 바뀌면 진전으로 간주하여 위↔아래 반복이 매번 리셋됨 | `PromptExecutionService`와 별도 진행 추적기에서 page/viewport/현재 하위 목표별 방문·행동을 추적. A→B→A와 동일 상태의 동일 행동을 감지하면 반대 방향 반복 대신 복귀·재계획 또는 명시적 실패 |
| P0 | 현재 화면의 유효한 버튼 ID면 실행. 목표 경로와 관련되는지는 확인하지 않음 | 명시적인 경로/하위 목표가 있을 때 현재 후보와 일치 여부·불확실성을 평가하는 의미 검증 추가. 모호하면 관측/재계획하며 특정 앱 문자열을 하드코딩하지 않기 |
| P1 | DONE을 받으면 루프 종료. 일반 GoalVerifier 미구현 | 새 관측과 하위 목표의 종료 조건을 확인. 페이지 열기와 값 변경을 구분하고, 확인된 조건만 완료 처리 |
| P1 | 노드의 역할·계층·checkable 정보가 축약됨. 모든 메뉴에 already_selected=false/UNCHECKED 부여 | `ElementRegistry`/`UiElement`/`LocalPrompt`에 heading·pane title·checkable·역할·그룹 등 필요한 의미를 유지. 값이 아닌 메뉴에는 unchecked를 표시하지 않기 |
| P1 | 제목 후보가 리소스 접미사와 처음 네 non-action text에 의존 | 제목/페이지 후보를 별도로 추출하고 출처·신뢰도와 탐색 경로를 전달. 제목 없는 화면을 임의로 확정하지 않기 |
| P2 | 지시·출력을 줄이며 생각 토큰을 끈 상태. 모델/표현별 의미 정확도를 충분히 검증하지 않음 | 아래 비교 결과로 문법 제약·thinking의 실제 품질/시간을 판단. 더 긴 지시나 thinking 활성화만으로 해결됐다고 가정하지 않기 |

위 구조의 존재·부재는 코드에서 확인했다. 각 개선이 성공률을 얼마나 높일지는 별도의 회귀 실험이 필요하다.
특히 관측의 역할·계층 누락이 이번 특정 첫 클릭의 직접 원인이라는 것은 아직 입증하지 않았다.

## 현재 코드의 구체적 한계

`LocalPrompt`는 클릭 대상과 하위 텍스트를 문자열 하나로 합치며, 임시 별칭은 매 관측에서 새로 부여한다.
임시 ID는 현재 관측에만 유효하도록 하는 정상적인 안전 설계다. 이 ID를 방문 이력의 영구 ID로 사용해서는 안 된다.
진행 추적에는 페이지·역할·레이블·위치/스크롤 구간 등의 별도 안정적인 서명이 필요하다.

이력은 `completed_input_labels_not_success_proof`와 `recent_actions`에 겹쳐 들어간다.
클릭에는 클릭 뒤 어떤 페이지나 값이 됐는지에 대한 구조화된 결과를 넣지 않고,
스크롤에만 전체 관측의 `visible_content_changed`를 기록한다.
따라서 “클릭 이벤트 완료”와 “현재 하위 목표가 달성됨”을 혼동하지 않는 상태 관리가 필요하다.

`ObservationReconciler.sameScreen()`은 구조·텍스트·기하·선택 상태 전체가 같은지 비교한다.
입력 실행 전 관측 재검증에는 유용하지만, 목표 진전이나 탐색 완료 여부를 측정하는 지표로는 충분하지 않다.
일부 텍스트나 위치 변화도 화면 변화로 보이며, 이전 viewport로 돌아왔는지는 별도로 기억하지 않는다.

형식 오류 재시도는 같은 관측·같은 목표에 문법 제약을 켠다. 유효하지만 잘못된 메뉴 선택이나
유효하지만 불필요한 스크롤은 형식 검사에 통과하므로 이 경로가 의미 오류를 고치지 못한다.
문법 제약도 JSON과 허용 대상·방향을 제한할 뿐, 목표 관련성을 보증하지 않는다.

## 우선하지 않을 조치와 아직 불명확한 점

최종 실제 실행은 모델 load count 1, 전 단계 cache hit, GPU 장치 열림 상태였다.
8개 입력 명령도 모두 Bridge의 COMPLETED였다. 현재 기록의 prefill은 937–1149 tokens이고 설정된 context는 2048이다.
모델 미로딩·스크롤 전달 실패·보고된 컨텍스트 초과가 이번 실패를 설명한다는 근거는 없다.
이 사실만으로 GPU 수치 연산의 모든 가능성이나 모든 입력 누락을 배제한 것은 아니다.

8회 제한은 잘못된 첫 클릭과 반복 이후 종료한 지점이다. 제한만 늘리면 잘못된 경로의 탐색이 길어질 수 있다.
G3/NPU 이전이나 decode 속도 최적화는 지금 관측된 메뉴 선택·진행 기억 문제의 우선 해결책으로 뒷받침되지 않는다.
스크린샷이 필요한 앱도 있겠지만, 합성 장면에서는 필요한 버튼이 텍스트에 명시돼 있어도 오판했다.
따라서 스크린샷 추가가 이 오류를 해결한다는 결론도 아직 없다.

진단 당시 실제 요청의 전체 원시 입력·출력은 제품 로그에 보존하지 않았다.
현재 단계별 실행 결과와 합성 fixture로 원인을 좁혔으며, 실제 요청의 처음 잘못된 토큰이 나온 내부 이유까지 설명할 수는 없다.
개발 전용·명시적 테스트 모드에서 요청 ID별 bounded 관측, 컴파일된 모델 입력, 원시 응답, 검증 결과,
실행 결과와 다음 관측을 연결하는 기록이 필요하다. 제품 기본 로그에 개인 화면 내용을 무차별 저장할 필요는 없다.

## 코드 위치

- [전체 목표 반복·현재 실행 루프·클릭 결과 이력·스크롤 변화·DONE 처리](../../system_app/src/com/causalityflinger/agent/PromptExecutionService.java)
- [입력 축약·중복 이력·현재 대상 검증](../../system_app/src/com/causalityflinger/agent/LocalPrompt.java)
- [관측 일치 비교](../../system_app/src/com/causalityflinger/agent/ObservationReconciler.java)
- [형식 오류의 1회 제약 재시도](../../system_app/src/com/causalityflinger/agent/LocalDecisionBackend.java)
- [추론 서비스의 Conversation·thinking 설정](../../system_app/src/com/causalityflinger/agent/LiteRtService.java)
- [현재 UI DTO의 상태·역할 필드](../../automation_bridge/api/com/causalityflinger/bridge/api/UiElement.aidl)

## 수정 후 수락 기준

1. 항목이 없는 화면 → 스크롤, 같은 항목이 보이는 다음 화면 → 클릭. 스크롤 이력 유무 모두 통과.
2. 현재 페이지가 요청한 페이지 → 추가 하위 메뉴 클릭 없이 완료 확인.
3. 첫 설정 변경이 관측으로 확인됨 → 재설정하지 않고 다음 하위 목표로 진행.
4. 반복 viewport와 위아래 진동 → 8회 소진 전에 감지·복구 또는 설명 가능한 실패.
5. 상시 문법 제약/조건부 재시도/사고 예산을 품질·총 지연으로 비교하고, 실패한 장면을 빼서 성공률을 만들지 않기.
6. 실제 한국어/영어 복합 요청과 다른 메뉴·다른 앱의 holdout에서 독립 결과 검증. 모델이 DONE했다고 통과시키지 않기.

```bash
bash scripts/build-agent-sdk.sh
# Agent/Inference APK는 바꾸지 않고 진단 테스트 APK만 설치한다.
python3 scripts/diagnose-navigation-pixel.py --install-tests
```

- [전체 합성 입력·출력·정답 판정](../../artifacts/navigation-diagnosis/report.json)
- [설정별 진단 요약](../../artifacts/navigation-diagnosis/summary.json)
- [현재 스크롤 구현·기기 검사](scroll-search.md)
- [모델 상주](resident-model.md) · [추론 계약](../interfaces/inference.md) · [문서 목차](../README.md)
