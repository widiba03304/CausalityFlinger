# OpenRouter 단일 클릭 시연

현재 권장 경로는 [접근성 요소 ID 기반 시연](accessibility-agent.md)이다. 아래는 그 전에 작성한 좌표 기반 단일 클릭 경로의 기록이다.

2026-11-26에 추가한 개발용 계측 실행기다. 일반 사용자용 태스크 화면이나 상시 AgentService를 구현한 것은 아니다.
기존 설정 앱에 암호화 저장한 키와 선택 모델을 사용해, **실제 Agent UID → 클라우드 추론 → Bridge TAP → 네이티브 결과 확인**을 연결한다.

## 시연 흐름

1. 개발용 실행기가 테스트 앱을 연다. 앱 실행은 시연 준비이며 모델의 행동으로 세지 않는다.
2. Agent 앱 UID로 Bridge에 바인딩하고 허용 패키지를 테스트 앱 하나로 제한한 세션을 연다.
3. Bridge에서 커서 없는 PNG를 받아 672×1496 이미지로 축소한다. 현재 화면의 활성 UI 요소 이름·이미지 좌표 bounds도 함께 구성한다.
4. `openai/gpt-4.1-mini`에 “Open dialog 버튼을 한 번 눌러 대화상자를 열어라”라는 목표와 관측을 보낸다.
5. 모델은 `{"action":"TAP","x":...,"y":...}` 한 개를 반환한다. 지원 필드·정수·이미지 범위를 검사하고 display 좌표로 변환한다.
6. 시험 오라클은 모델의 점이 요청한 네이티브 버튼 안인지 확인한다. 실패하면 입력하지 않으며 좌표를 보정하지 않는다.
7. 녹화를 시작하고 그 모델 좌표를 그대로 Bridge에 전달한다. 실제 DOWN/UP과 ActionVisualizer가 동작한다.
8. 새 접근성 관측에서 대상 패키지·`Probe dialog` 제목·`Window focus probe` 메시지를 확인하고 새 캡처를 남긴다.
9. 세션을 닫아 커서 퇴장을 마친다.

클릭 직후 Bridge가 UNAVAILABLE을 반환하면 캡처만 100ms 간격으로 최대 12회 시도한다.
클릭을 재실행하지 않는다. 이후에도 깨끗한 캡처를 얻지 못하면 개발용 사람 확인 스크린샷을 별도로 남기고
`after_capture`와 `after_bridge_capture_error`로 구분한다. 이 대체 이미지를 모델용 깨끗한 관측이라고 취급하지 않는다.

UI 요소는 계측의 UiAutomation으로 읽는다. 이 경로가 제품용 UI_TREE 서비스 구현을 뜻하지 않는다.
버튼 이름·위치는 실행 시 실제 UI에서 수집하며 고정 클릭 좌표나 실패 시 대체 좌표를 넣지 않는다.
스크린샷만 사용한 초기 호출에서는 모델 좌표가 버튼을 벗어나 입력 전에 거부했다. 이후 UI 요소 정보도 전달하는 방식으로 변경했다.

## 실행

```bash
bash scripts/build-agent-sdk.sh
# 키가 이미 설정 앱에 암호화 저장되어 있을 때
python3 scripts/run-cloud-tap-demo.py
# 새 키를 전달할 때: 준비 메시지 뒤 입력하며 터미널에는 표시하지 않는다.
python3 scripts/run-cloud-tap-demo.py --key-stdin
```

키를 명령행 인자·소스·환경 파일·로그에 쓰지 않는다.
표준 입력에서 받은 키는 기기의 Agent 전용 cache에 소유 UID/0600으로 잠시 전달하고, 실행기가 읽은 즉시 삭제한다.
이후 기존 Android Keystore/AES-GCM 저장소에 암호화해 보관한다. 이미지나 모델 프롬프트에 키를 넣지 않는다.
모델은 현재 카탈로그에서 이미지 지원을 확인한 뒤 설정 앱의 선택 모델로 저장한다.
모델에게 전달하는 것은 테스트 앱의 화면과 UI 요소 정보다.

빌드는 기존 framework header·SDK·platform 서명을 사용한다. AOSP 원본에는 동기화하지만 전체 시스템 이미지와 빌드 캐시는 재생성하지 않는다.
업데이트된 시스템 앱 APK는 개발 기기의 `/data/app`에 설치될 수 있으며 기반 시스템 앱과 UID는 유지한다.

## 코드와 근거

- [단일 클릭 추론 클라이언트](../../system_app/src/com/causalityflinger/agent/OpenRouterTapClient.java)
- [실제 Agent UID의 시연 실행기](../../system_app/tests/src/com/causalityflinger/agent/CloudTapDemo.java)
- [개발 빌드](../../scripts/build-agent-sdk.sh), [비밀 입력·기기 실행·녹화 도구](../../scripts/run-cloud-tap-demo.py)
- [모델 좌표·실제 입력·목표 확인 결과](../../artifacts/llm-tap-demo/validation.json)
- [시연 영상](../../artifacts/llm-tap-demo/demo.mp4)
- [설정/추론 검증 22개](../../artifacts/llm-tap-demo/device-tests.log), [호스트 테스트 36개](../../artifacts/llm-tap-demo/host-tests.log)

기존 Bridge 33개 기기 테스트와 이번 22개 Agent 테스트는 서로 다른 범위다.
추론 테스트는 모의 네트워크로 잘못된 행동·좌표·응답·HTTP 오류와 capability/권한을 검사하고, 시연은 별도로 실제 OpenRouter를 호출한다.
최종 성공 호출의 모델/완료 ID·토큰/비용·좌표·Agent UID·실제 입력 수·목표 확인을 결과 JSON에 남긴다.
해당 usage는 그 호출의 값이며 앞선 개발 중 호출을 합산한 총비용은 아니다.

최종 실행에서는 모델이 이미지 좌표 `(336, 1337)`을 반환했고, 실제 화면 좌표 `(673, 2675)`로 변환해 DOWN/UP 2개를 전달했다.
추론은 2,339ms였으며 네이티브 대화상자 제목·메시지·패키지를 확인했다.
클릭 뒤 첫 캡처의 UNAVAILABLE에 대해 캡처만 한 번 재시도했고, 최종 `after_capture=bridge_clean`으로 커서 제외 캡처까지 성공했다.

직접 추론 요청 형식은 OpenRouter의 [Chat Completions](https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request),
[이미지 입력](https://openrouter.ai/docs/guides/overview/multimodal/image-understanding),
[구조화 응답](https://openrouter.ai/docs/guides/features/structured-outputs)을 따른다.

## 남은 범위

여러 단계 계획·일반 목표 검증·관측 레지스트리·제품용 UI 트리·텍스트 입력·과거 trace 검색·사용자용 실행/중단 화면은 후속 작업이다.
모델은 Bridge 핸들을 받지 않는다. 이 실행기는 테스트 앱의 단일 탭만 허용한다.
첫 호출과 녹화 시작 사이의 대기는 30초로 제한하며, 세션이 만료되거나 창/화면 geometry가 달라지면 입력을 거부한다.
비정상 종료로 남은 Bridge 세션은 최대 180초 동안 새 세션을 막을 수 있다. 실행 중인 세션을 임의로 지우거나 입력을 재생하지 않는다.
전체 부족한 부분은 [연결 점검](llm-agent-readiness.md), 현재 입력 지원 범위는 [Bridge 가이드](cursor-visualization.md)를 따른다.
