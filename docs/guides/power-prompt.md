# 전원 버튼 두 번 누르기로 요청하기

전원·잠금 버튼을 빠르게 두 번 누르면 카메라 대신 Agent 프롬프트 창이 열린다.
현재 구현은 Activity 화면이 아닌 **PromptOverlayService의 모달 오버레이**다. 원래 앱의 task/Activity를 유지하고 입력 창만 그 위에 표시한다.
프롬프트를 입력하고 전송 화살표를 누르면 모달이 사라진 뒤, 원래 사용하던 앱 화면을 접근성 트리·이미지로 관측해 선택 모델에 전달한다.
현재 실행 범위는 **같은 앱에서 최대 8번의 행동**이다. Gemma compact는 요소 ID 클릭과 세로 스크롤을 지원하며, 다른 어댑터는 기존 클릭 경로를 유지한다. [스크롤 검색 가이드](scroll-search.md)를 참고한다. 각 동작 뒤 새 화면과 접근성 트리를 읽고 모델이 다음 클릭 또는 DONE/STOP을 선택한다. 독립 BACK 명령·자유 텍스트 입력·과거 trace 검색을 수행하는 전체 AgentService는 아니다.

## 사용자 동작

- 전원 버튼 두 번: 하단의 반투명 프롬프트 모달 표시. 이미 열려 있으면 같은 창을 사용하고 입력 중인 문구를 보존한다.
- 전송 화살표: 빈 입력에서는 비활성화하며 명시적으로 입력한 요청만 보낸다. 키·모델 설정이 없으면 안내하고 전송하지 않는다.
- 닫기·바깥 영역·뒤로: 창을 닫는다. 자동으로 모델을 호출하지 않는다.
- 처리 중: 알림과, 다시 연 입력 창에 중단 버튼을 제공한다. 중단 후 늦게 온 모델 응답으로 새 클릭을 보내지 않는다.
- 완료: 동작 접수와 후속 화면 관측을 알린다. 일반 사용자 목표를 완전히 달성했다고 판단하는 범용 검증기는 아직 없다.

프롬프트는 2,000자로 제한하며 Activity 상태·자동 완성 데이터에 저장하지 않는다. 창을 닫으면 입력 내용을 지운다.
앱이 저장하는 최근 실행 결과에는 상태·모델·action/element/observation ID·접수 이벤트 수가 있으며 원문 요청이나 API 키를 넣지 않는다.
처리 중인 요청은 하나만 허용한다. 앱 프로세스 재시작 후 작업을 자동 재실행하지 않는다.

## 버튼 연결

Android 15 AOSP의 기존 두 번 누르기 감지, 화면 깨우기와 긴급 제스처 경로를 사용한다.
SystemUI의 `config_cameraGesturePackage`만 platform 서명 overlay로 `com.causalityflinger.agent.powerentry`에 연결한다.
이 APK의 PowerEntryActivity는 SystemUI가 전달한 `camera_launch_source=1`(POWER_DOUBLE_TAP)일 때 PromptOverlayService.SHOW를 보낸 뒤 즉시 끝난다. 진입 Activity는 Theme.NoDisplay이며 사용자에게 Activity 화면을 띄우지 않는다.
다른 카메라 제스처 source는 설치된 실제 카메라 앱으로 전달한다. 카메라 앱의 런처 진입은 변경하지 않는다.
긴급 제스처를 끄거나 보안 잠금을 우회하지 않는다. 잠긴 기기에서는 입력·자동화를 위해 정상 잠금 해제가 필요하다.

SystemUI는 두 번 누르기 제스처를 내부적으로 camera gesture라고 부른다. 이 로그 이름이 남아도 실제 열리는 화면은 Agent다.
별도 KEYCODE_SLEEP에는 두 번 누르기를 연결하지 않았다. 한 번 누르기·길게 누르기·다섯 번 긴급 처리 정책은 그대로다.
다섯 번 긴급 제스처는 실제로 발동시키는 시험을 하지 않는다.

일반 `config_doublePressOnPowerTargetActivity`를 사용하는 방법도 있지만, 현재 AOSP에서는 긴급 제스처 경로가 두 번째 입력을 먼저 처리하므로 사용하지 않는다.
그 검토 중 사용한 Android framework overlay 설정은 최종 APK에 포함하지 않는다.

## 컴포넌트와 인터페이스

| 구성 | 인터페이스·책임 |
| --- | --- |
| CausalityAgentPowerShortcut | SystemUI 리소스 overlay. 제품 이미지에는 기본 정적 overlay, 개발 APK는 활성화 가능한 동적 overlay |
| CausalityAgentPowerEntry | signature AUTOMATE_UI로 보호된 전용 진입 Activity. SystemUI source를 보고 Agent 또는 원래 카메라로 전달 |
| PromptOverlayService | signature 권한으로 보호된 SHOW/HIDE 진입. TYPE_APPLICATION_OVERLAY의 focusable 모달·입력·키보드·닫기·페이드 담당 |
| PromptActivity | 이전 알림/개발 도구용 NoDisplay 호환 진입. 모달 서비스에 SHOW만 전달하고 종료, UI 없음 |
| PromptExecutionService | exported=false, 사용자 요청 중에만 specialUse foreground service. RUN의 goal 문자열을 검증하고 최대 8회 행동 실행 |
| Agent → AutomationBridge | 기존 0.2 AIDL로 세션·observe·CLICK_ELEMENT·closeSession. 타깃은 창을 닫은 뒤의 원래 앱 하나로 제한 |
| Inference | OpenRouterTapClient.inferStep, 선택한 이미지 지원 모델과 암호화 키 사용. CLICK_ELEMENT와 현재 요소 ID 또는 빈 ID의 DONE/STOP 반환 |

SHOW/HIDE 액션은 `com.causalityflinger.agent.SHOW_PROMPT` / `com.causalityflinger.agent.HIDE_PROMPT`다. 외부에서 요청 문구를 전달해 자동 실행하는 경로는 없다.
모달은 SYSTEM_ALERT_WINDOW와 platform 서명의 INTERNAL_SYSTEM_WINDOW 권한으로 Settings의 일반 overlay 숨김 정책에서도 표시되며 잠금 화면을 우회하지 않는다.
전송 시 키보드를 숨기고 160ms 퇴장 및 창 제거를 마친 뒤 RUN을 보낸다. 화면 꺼짐에는 대기 중인 전송을 폐기하고 즉시 창을 제거한다.

RUN/STOP 액션은 `com.causalityflinger.agent.RUN_PROMPT` / `com.causalityflinger.agent.STOP_PROMPT`다.
RUN의 goal은 빈 문자열을 제외한 최대 2,000자다. Foreground notification은 진행 상태와 취소 PendingIntent를 제공한다.
실행 예산은 240초이며 세션·관측·실행 직전의 취소와 기한을 검사한다. 네트워크 자체의 취소는 즉시 보장하지 않지만 응답 뒤 입력을 막는다.
CLICK_ELEMENT 중 취소는 Bridge 세션 닫기로 전달한다. 이미 접수된 입력을 되돌리지는 않는다.
완료 후 새 접근성 관측을 수집하고 세션을 닫는다. 불확실하거나 실패한 클릭은 자동 재시도하지 않는다.

## 개발 설치와 재현

```bash
bash scripts/build-agent-sdk.sh
# Agent/Tests는 기존 SDK 개발 설치 절차로 갱신한 뒤:
python3 scripts/configure-power-prompt.py
python3 scripts/enable-bridge-accessibility.py
# 실제 전원 키 두 번으로 창을 열고 녹화
python3 scripts/test-power-prompt.py
# 저장된 키로 창에 요청 입력→실제 LLM→Bridge→수정하지 않은 설정 앱 확인
python3 scripts/test-power-prompt.py --live
```

configure 도구는 전용 emulator-5556에 서명된 진입 APK와 SystemUI overlay를 설치·활성화한다.
기존 개발 검토용 `power_button_double_press` override를 제거하고, 카메라 제스처 감지는 켜서 진입 라우터를 사용할 수 있게 한다.
`emergency_gesture_enabled`는 변경하지 않는다. 요청 상태를 보여주기 위한 알림 권한과 모달 표시용 SYSTEM_ALERT_WINDOW 앱 작업도 허용한다.
실물에서는 해당 ARM64 제품에 APK/overlay를 포함하고 접근성·알림·잠금 상태를 별도로 검증해야 한다.
시스템 이미지 전체나 AOSP 출력 캐시를 지우지 않고 개발 APK만 증분 빌드한다.

- [실제 요청 시연 결과](../../artifacts/power-prompt/live-validation.json)
- [요청 창→실행 영상](../../artifacts/power-prompt/demo.mp4)
- [입력 창 이미지](../../artifacts/power-prompt/prompt.png)
- [설정·추론·프롬프트 검사](../../artifacts/power-prompt/device-tests.log)
- [호스트 검사](../../artifacts/power-prompt/host-tests.log)
- [모달 오버레이](../../system_app/src/com/causalityflinger/agent/PromptOverlayService.java), [요청 실행기](../../system_app/src/com/causalityflinger/agent/PromptExecutionService.java)
- [진입 라우터](../../system_app/power_entry/src/com/causalityflinger/agent/power/PowerEntryActivity.java), [overlay](../../system_app/power_shortcut/res/values/config.xml)
- [접근성 실행 계약](../interfaces/accessibility.md), [이전 개발용 요소 시연](accessibility-agent.md)

## 모달 디자인과 검증

Siri를 참고한 어두운 유리 느낌의 패널, 얇은 청록/청색/라일락/분홍 테두리와 연한 광채를 사용한다.
상단의 작은 빛 표식·Agent 라벨·닫기, 큰 입력 영역과 원형 전송 화살표만 남겼다.
시각 자산은 Android Canvas/Shader로 그린다. 반복해서 깜박이거나 가짜 음성 입력 상태를 만들지 않는다.
배경 blur가 지원되지 않는 기기에서는 반투명 패널과 scrim을 유지한다.

등장 페이드는 220ms, 패널 이동은 260ms, 퇴장은 160ms다. 시스템 애니메이션 제거 설정을 따른다.
키보드와 system-bar insets에 맞춰 하단 위치를 계산하며 IME 애니메이션 진행 중에도 위치를 갱신한다.
동일 SHOW는 창을 중복 생성하지 않고 입력 중인 문구를 보존한다.

최종 개발 APK를 설치한 emulator-5556에서 설정/추론/모달 기기 검사 **30개**, 호스트 검사 **36개**를 통과했다.
모달 검사는 원래 task 유지, 창 포커스와 페이드 완료, 명시적 전송, 입력 한도,
중복 호출, 닫기와 실제 키보드 위 배치를 확인한다. 화면 꺼짐 처리는 현재 interactive 상태도 검사해
전원 두 번 누르기의 첫 번째 화면 꺼짐 방송이 늦게 도착해 새 모달을 닫는 경우를 막는다.

실제 전원 키 두 번 → 입력 → 전송 → OpenRouter → 접근성 요소 선택 → 실제 탭 → 새 화면 관측도 통과했다.
수정하지 않은 설정 앱의 ‘네트워크 및 인터넷’을 열고 해당 화면의 Internet 항목을 검사했다.
이는 시연의 특정 목표를 검증한 결과이며 실행기 자체의 범용 목표 검증기는 아니다.
새 모달 버전은 재부팅 없이 개발 APK 업데이트로 검사했으며 실물 Pixel 검증은 포함하지 않는다.

- [최종 모달 검증 보고서](../../artifacts/prompt-modal/validation.json)
- [현재 모달 화면](../../artifacts/prompt-modal/portrait.png)
- [실제 요청 실행 영상](../../artifacts/prompt-modal/demo.mp4)
- [이전 Activity 버전 결과](../../artifacts/prompt-modal/before/validation.json)


## Pixel 8 Pro 실제 클라우드 요청 시연

현재 실기기에서는 전원 두 번 → 프롬프트 입력·전송 → GPT-4.1 mini의 화면/접근성 관측 기반 판단 → 세 번의 요소 클릭 → 화면 꺼짐 시간 2분 선택을 확인했다.
네 번의 실제 모델 응답(클릭 3회와 DONE 1회)이 사용됐으며, 개발 검증기가 실제 설정 값 120000ms를 별도로 검사했다.
원본 영상은 26.494초이며 편집·자막·속도 변경이 없다. 촬영 후 기존 10분 설정으로 복원했다.

- [녹화 원본](../../artifacts/pixel-prompt-demo/raw.mp4)
- [실제 실행·검증 결과](../../artifacts/pixel-prompt-demo/validation.json)
- [녹화 도구](../../scripts/pixel-prompt-demo.py)
- [실기기 개발 연결 도구](../../scripts/configure-pixel-prompt-demo.py)

개발 시연의 프롬프트 입력과 전송은 테스트가 UI를 통해 수행한다. 다음 동작 선택에는 고정 좌표나 사전 선택 버튼 목록을 쓰지 않는다.
휴대전화에 인터넷 연결이 없어 시연 중에만 USB로 PC의 loopback CONNECT 터널을 사용했다. HTTPS는 공식 OpenRouter까지 유지하며 키·요청 본문을 터널 로그에 남기지 않는다.
기존 에뮬레이터의 사용자 승인 키는 전용 테스트 도구가 앱 비공개 파일로 잠시 전달한 뒤 삭제하고, 휴대전화의 Android Keystore로 다시 암호화해 저장했다.
이 터널/자격 증명 도구는 개발 계측 전용이며 제품 서비스의 통신 설정이나 외부 API가 아니다.

재현 순서는 SDK APK 빌드 → `python3 scripts/configure-pixel-prompt-demo.py` → `python3 scripts/pixel-prompt-demo.py`다.
USB PC의 `Downloads/Pixel8Pro-prompt-demo.mp4`에도 원본을 복사한다. 초기 화면 꺼짐 시간이 이미 2분이면 실제 변경을 증명할 수 없으므로 녹화를 거부한다.
