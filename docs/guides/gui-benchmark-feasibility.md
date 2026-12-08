# AndroidWorld·AndroidControl 적용 가능성 · 2026-11-30

이 문서는 설치 전 조사 기록이다. 후속 실제 환경 구성과 실행·검증 상태는
[벤치마크 설치 가이드](gui-benchmarks.md)에서 관리한다.

**둘 다 적용 가능하다.** AndroidControl은 기록된 상태에서 다음 행동을 평가하는 오프라인 평가에,
AndroidWorld는 실제 앱 조작과 결과 검증을 수행하는 온라인 평가에 사용한다.
현재 환경에서는 **AndroidControl 어댑터 + 서버의 별도 AndroidWorld 기준 AVD**가 현실적인 경로다.
Pixel 8 Pro는 현재 OS와 모델을 유지하고, 초기에는 Gemma GPU 추론 장치로 재사용할 수 있다.

이 문서는 공식 자료·현재 코드·서버/기기의 읽기 전용 점검에 근거한다.
벤치마크 실행, 앱/데이터 초기화, 전체 데이터 다운로드나 벤치마크 점수 산출은 아직 하지 않았다.

## 두 평가의 역할

| 항목 | AndroidWorld | AndroidControl |
| --- | --- | --- |
| 제공물 | 실제 Android 환경, 태스크 생성·초기화·평가 로직, 예제 agent | 인간 조작 데모의 goal·step instruction·스크린샷·접근성 트리·정답 행동 |
| 평가 | agent가 실제로 행동한 뒤 목표 달성 여부 판정 | 기록된 상태에서 다음 행동을 예측하여 정답 행동과 비교 |
| 지금 프로젝트에 유효한 질문 | 잘못된 경로에서 복구하는가, 스크롤 반복을 벗어나는가, 작업을 끝내는가 | 현재 항목을 정확히 고르는가, 이력이 판단에 어떤 영향을 주는가, 명령/대상을 맞추는가 |
| 현재 적용 난이도 | 중간. 별도 AVD와 agent/모델 연결 어댑터, 행동 범위 확장 필요 | 낮음~중간. TFRecord/proto 입력·대상·점수 변환 필요 |
| 실기기 재플래시 | 기준 AVD를 쓰면 필요 없음 | 필요 없음 |

AndroidWorld 공식 README는 116개 태스크·20개 앱을 소개한다.
현재 main 소스의 launcher는 Pixel 6/API 33에서 개발·검증했으며 다른 설정은 미검증이라고 명시한다.
이는 물리 Pixel 6가 필요하다는 뜻이 아니라 기준 에뮬레이터 프로필이다.
공식 agent 중 T3A가 텍스트 전용이므로 현재 접근성 텍스트 모델도 평가 대상으로 연결할 수 있다.

AndroidControl 공식 README는 15,000개 이상의 데모와 833개 앱, 고수준 목표와 저수준 단계 지시를 제공한다고 설명한다.
이 데이터만으로 833개 앱을 원래 상태로 다시 실행하는 환경이 제공되는 것은 아니다.
오프라인 평가는 다른 정답 경로나 실패 뒤 복구 능력을 충분히 평가하지 못한다는 한계가 원 논문에도 명시되어 있다.

출처: [AndroidWorld README](https://github.com/google-research/android_world),
[기준 OS 명시](https://github.com/google-research/android_world/blob/main/android_world/env/env_launcher.py),
[T3A](https://github.com/google-research/android_world/blob/main/android_world/agents/t3a.py),
[AndroidControl README](https://github.com/google-research/google-research/blob/master/android_control/README.md),
[AndroidControl 논문·평가 한계](https://arxiv.org/html/2406.03679v1#S6).

## 현재 서버·휴대전화 점검

| 항목 | 확인 결과 | 의미 |
| --- | --- | --- |
| 서버 CPU / RAM | x86_64 Xeon, 논리 CPU 64개 / 251GiB, 확인 시 사용 가능 RAM 약 212GiB | 단일 기준 AVD와 평가 프로세스를 위한 자원은 있음 |
| 가상화 | /dev/kvm 존재. 일반 사용자 직접 접근은 불가, 기존 Docker 이미지에서 --user 0:0 + --device로 KVM API 12 응답 확인 | 기존 컨테이너 실행 방식을 사용할 수 있음. AVD 부팅까지 검증한 것은 아님 |
| SDK / 이미지 | 컨테이너에 emulator와 API 35 이미지 있음. API 33 이미지는 없음 | AndroidWorld용 API 33 이미지·AVD를 별도 준비해야 함 |
| 현재 AVD | 보존된 AOSP Android 15/API 35, x86_64 | 현재 이미지를 공식 기준 환경으로 간주할 수 없음 |
| Python | 호스트 3.10.16. 확인한 AndroidWorld pyproject는 >=3.11 | 별도 Python 환경 또는 전용 컨테이너 필요 |
| 프로젝트 디스크 | 확인 시 약 80.8GiB 여유 | 기준 환경 도입 자체를 막는 수준은 아니지만 전체 데이터·영상 무제한 보존은 피해야 함 |
| Pixel | husky / Android 16 / API 36 / arm64-v8a / debuggable=1 | 모델 장치로 유지 가능. AndroidWorld 기준 환경과는 다름 |
| 기기 앱 | com.android.deskclock, com.android.documentsui, com.android.contacts | 공식 코드가 사용하는 일부 Google 앱 패키지와 다름 |

[환경 기록](../../artifacts/benchmark-feasibility/current-environment.json),
[컨테이너 KVM 점검](../../artifacts/benchmark-feasibility/docker-kvm-root-check.txt),
[기기 앱 패키지](../../artifacts/benchmark-feasibility/device-app-packages.json)를 보존했다.
호스트의 기본 KVM 권한 부족은 컨테이너 경로로 해결 가능한 것으로 확인했으며, 벤치마크 불가능의 근거로 쓰지 않는다.

## AndroidWorld를 현재 실기기에 바로 연결하기 어려운 이유

### 공식 controller가 에뮬레이터 연결을 생성함

확인한 `get_controller()`는 console_port/adb_port/grpc_port와 `EmulatorLauncherConfig`, `EmulatorConfig`를 구성한다.
접근성 수집도 `A11yGrpcWrapper`에 연결된다. 공식 README는 `-grpc 8554`로 에뮬레이터를 시작하도록 안내한다.
휴대전화가 SSH 경유 ADB에 연결돼 있는 것만으로 이 에뮬레이터 API가 생기지는 않는다.
실기기를 환경 자체로 쓰려면 controller와 접근성 전송을 실기기에 맞게 어댑트해야 한다.

[공식 controller](https://github.com/google-research/android_world/blob/main/android_world/env/android_world_controller.py).

### OS·앱 버전과 평가 대상 경로가 다름

공식 adb 매핑은 시계를 `com.google.android.deskclock`, 연락처를 `com.google.android.contacts`,
파일 앱을 `com.google.android.documentsui`로 지정한다. 현재 기기는 해당 AOSP 패키지를 사용한다.
패키지명만 바꾸더라도 앱 화면·리소스·데이터베이스 구조와 초기화/평가 로직의 호환성을 다시 확인해야 한다.
Android 16에서 동작하도록 포팅하는 것은 가능성이 있지만, 기본 설정 그대로 실행하는 일과 다르다.
그 점수는 기준 AndroidWorld 환경의 점수와 구분해야 한다.

[공식 앱 매핑](https://github.com/google-research/android_world/blob/main/android_world/env/adb_utils.py),
[태스크별 검증 예시](https://github.com/google-research/android_world/blob/main/android_world/task_evals/single/clock.py).

### 초기화는 개발 기기의 상태를 적극 변경함

태스크는 날짜·시간을 고정하고 앱 데이터를 준비/초기화한다. 앱 snapshot 구현은 앱 데이터 디렉터리를 복사·복원하며,
일부 평가기는 root로 DB를 읽는다. 현재 기기는 debuggable이라 권한 가능성은 있으나,
일상 개발 기기의 현재 앱 데이터·시각을 유지하는 시험과는 운영 방식이 다르다.
이 점 때문에 별도 AVD의 데이터 상태를 재현 가능하게 유지하는 구성이 적합하다.
이번 점검에서는 이런 setup을 실기기에 실행하지 않았다.

[태스크 수명](https://github.com/google-research/android_world/blob/main/android_world/task_evals/task_eval.py),
[앱 상태 복원](https://github.com/google-research/android_world/blob/main/android_world/utils/app_snapshot.py).

## 현재 agent 쪽에 필요한 어댑터와 확장

| 연결 지점 | 현재 상태 | 필요한 작업 |
| --- | --- | --- |
| 입력 | 프로젝트 UiObservation과 임시 요소/스크롤 별칭 | AndroidWorld State.forest 또는 AndroidControl proto를 같은 관측 DTO로 변환. 역할·계층·좌표·누락을 보존 |
| 추론 호출 | Agent UID의 signature Binder/FD 호출. 외부 Python이 바로 호출할 API는 없음 | 서명된 테스트 진입점에서 관측 JSON을 읽고 현재 LocalDecisionBackend를 호출해 결정 반환 |
| 행동 출력 | CLICK, 세로 SCROLL, DONE/STOP | benchmark JSONAction으로 변환. text/open_app/back/home/wait/long_press 등 빠진 행동을 분명히 처리 |
| 동작 범위 | 현재 foreground 앱 하나, 8회/240초 | 벤치마크의 홈 시작·앱 이동·태스크별 budget을 수용하는 평가 모드. 현재 제한 그대로면 지원 범위 때문에 실패할 태스크가 많음 |
| 독립 채점 | 제품 일반 GoalVerifier 미구현 | 온라인 평가는 공식 TaskEval.is_successful() 사용. 모델의 DONE이나 자체 성공 주장으로 채점하지 않음 |
| 제품 제어기 | PromptExecutionService 안에 모델 호출·관측·입력 루프가 결합 | 전체 agent 평가 시 상태/의사결정 코어를 분리해 재사용. 평가용 Python 루프를 새로 만들고 제품 실행기도 평가했다고 주장하지 않기 |

Bridge 자체에는 BACK/KEY/LONG_PRESS/SWIPE가 있지만 현재 LLM의 compact 행동에는 대부분 노출하지 않는다.
TYPE_TEXT는 Bridge에도 미구현이다. 없는 기능을 벤치마크가 대신 해결해 주지는 않는다.
공식 AndroidWorld action 공간은 [JSONAction](https://github.com/google-research/android_world/blob/main/android_world/env/json_action.py)에 있다.

기준 AVD에 production Bridge APK를 넣는 경로도 별도 호환성 검증이 필요하다.
Bridge는 INJECT_EVENTS/INTERNAL_SYSTEM_WINDOW 등 platform 권한과 숨겨진 framework API를 사용하므로,
다른 서명·다른 OS의 기본 SDK 이미지에 설치되는 것만으로 권한과 기능이 보장되지 않는다.
초기에는 공식 환경의 관측·입력 executor를 쓰면 이 이식 문제를 피할 수 있지만, 이 경우 Bridge/시각화 전체 스택의 평가는 아니다.

## 모델을 Pixel에 유지하는 구성

```text
서버의 AndroidWorld runner + 기준 Android 13 AVD
    ├─ 공식 초기화·관측·입력·평가
    └─ 관측/목표를 SSH·ADB의 개발용 테스트 통로로 전달
           → Pixel의 Agent 어댑터 → 현재 LocalDecisionBackend
           → 별도 UID의 Gemma 4 / LiteRT-LM / Mali GPU
           ← 다음 행동
```

이는 구현 가능한 연결 설계이며 아직 구현·실행한 구성이 아니다.
현재 APK의 native 라이브러리에는 x86_64도 있지만, 제품 GPU 확인은 `/dev/mali0` 열림에 의존하고
서비스는 GPU로 모델을 미리 준비한다. x86 에뮬레이터에 APK를 복사하는 것만으로 현재 GPU 경로가 동작하지 않는다.
Pixel을 모델 장치로 유지하면 현재 Mali 추론을 재사용하면서 기준 AVD를 조작할 수 있다.
모델·프롬프트만 평가하는 단계와 전체 상태 제어기를 재사용하는 단계를 구분해 보고해야 한다.

이 구성의 지연에는 host-device 전송이 추가된다. 추론 시간, 전송 시간, GUI 실행 시간과 전체 태스크 시간을 나눠 측정한다.
Pixel 실기기의 전체 UI 성능이나 실제 Bridge 지연을 이 에뮬레이터 결과로 대체하지 않는다.
추론 앱에 인터넷 권한을 추가할 필요는 없으며 기존 signature 경계도 유지할 수 있다.

## AndroidControl의 적용과 제한

공개 저장소 메타데이터를 열람한 결과 데이터 shard는 20개, 압축 합계는 **49,930,232,975 bytes = 약 46.50GiB**다.
한 shard는 약 2.18–2.49GiB다. split 파일도 공개돼 있다. 실제로 train/validation/test와 IDD/category_unseen/app_unseen/task_unseen 구분 파일을 읽었고, 첫 shard의 HTTP HEAD 응답 200을 확인했다. shard 본문은 내려받지 않았다.
전체를 내려받은 뒤 PNG를 전부 풀지 않고, shard/episode를 순차 처리하거나 고정된 초기 샘플을 사용하는 구성이 가능하다.
전체 다운로드·압축 해제본·중간 변환본·영상까지 동시에 보관할 공간은 별도로 계획해야 한다.

[조회한 객체 메타데이터](../../artifacts/benchmark-feasibility/androidcontrol-object-metadata.json),
[크기 계산](../../artifacts/benchmark-feasibility/androidcontrol-storage-summary.json),
[공식 저장 위치](https://console.cloud.google.com/storage/browser/gresearch/android_control).

필요한 처리는 TFRecord(GZIP) 읽기, AndroidAccessibilityForest proto 해석,
화면 크기와 클릭 좌표의 변환, 우리 요소 별칭의 원래 bounding box 대응이다.
원 논문은 행동 종류/인자를 비교하고, 요소 동작에는 정답 대상 bounding box 안의 좌표 등 동등성 규칙을 적용한다.
단순 문자열 동일성만을 점수로 삼으면 다른 별칭이나 동등한 Back 동작을 잘못 채점할 수 있다.

고수준 목표 평가에는 정답 `step_instructions`를 주지 않는다.
저수준 지시 평가와 고수준 목표 평가는 나눠 기록하고, 정답 과거 행동을 주는 teacher-forced 평가인지 명시한다.
모델이 잘못 고른 행동을 실제로 수행한 뒤의 상태는 데이터에 없으므로, 이를 온라인 복구 시험으로 취급할 수 없다.

현재 text-only 입력과 지원하지 않는 action, 트리에서 표현되지 않는 정답 대상은 각각 coverage/failure로 기록한다.
지원되는 클릭 장면만 골라놓고 전체 벤치마크 점수라고 부르지 않는다.
정해진 split을 유지하고 train/dev에서 손본 프롬프트를 동일 test 표본에 계속 맞추는 누출도 피해야 한다.

[공식 데이터 형식](https://github.com/google-research/google-research/blob/master/android_control/README.md),
[행동 동등성·오프라인 평가의 한계](https://arxiv.org/html/2406.03679v1#A4.SS3).

## 도입 순서

1. **AndroidControl 오프라인 baseline:** 입력 변환과 실제 Pixel 모델 호출을 연결하고, 고정 test 표본에서 현재 정책의 행동 종류·대상·스크롤 방향 정확도와 지원 범위를 측정한다.
2. **AndroidWorld 기준 AVD:** API 33 이미지·Python 3.11+ 환경을 별도로 구성하고 공식 태스크 초기화/평가가 정상인지 확인한다.
3. **agent 연결·행동 범위 확장:** 공식 step(goal) 진입과 우리 정책/제어 코어를 연결한다. 원래 home 시작·step budget을 유지하고 미지원 행동을 명시한다.
4. **공식 online 목표 달성률:** 같은 태스크·seed에서 변경 전후를 비교한다. 오판·반복·환경 실패를 구분하고 공식 evaluator의 DB/정답 상태는 agent 입력에 넣지 않는다.
5. **실기기 검증:** 기준 환경에서 개선한 정책을 현재 Pixel/Bridge로 검증한다. 실기기 AndroidWorld 포팅 점수는 기준 환경 점수와 따로 관리한다.

이 경로에 AOSP 전체 재빌드나 휴대전화 Android 13 다운그레이드는 필요하지 않다.
이번 조사 기준 AndroidWorld main commit은 `55ddaf5edc6f6c25673aed343907d5b9dca66f84`다.
실제 구축 시 Python 의존성·APK 버전·데이터 split·task seed·입력 모달리티·지원 action·budget을 함께 고정해야 한다.

- [점검 요약 JSON](../../artifacts/benchmark-feasibility/feasibility.json)
- [직전 오류 진단](navigation-diagnosis.md) · [현재 스크롤 지원](scroll-search.md) · [문서 목차](../README.md)
