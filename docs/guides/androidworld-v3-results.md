# Gemma 유지 · 단일 행동 계약·모달·복구·완료 검증 수정

2026-12-02, [v2의 0/12 결과](androidworld-v2-results.md)에서 확인한 구현 문제를 수정한다. 모델은 동일 Gemma 4 E2B IT이며, 기존 12개 태스크 instance·seed·홈 시작·공식 행동 예산을 보존한다. 이 작업의 범위는 호스트 평가 어댑터다. 실물 APK/제품 Bridge를 실행하는 평가는 아니다.

이번 실험은 알려진 실패를 바탕으로 제어부를 수정한 개발 비교다. 새 hold-out 성능이나 전체 AndroidWorld 점수로 해석하지 않는다. 기존 결과와 진단 시도는 삭제하거나 덮어쓰지 않는다.

## 수정 사항

| 문제 | 변경 |
| --- | --- |
| JSON 형식 재생성 중 행동 의도가 바뀜 | 한 개 JSON object를 첫 토큰부터 LLGuidance로 제약한다. 형식 실패 후 의미를 다시 생성하는 재시도를 제거한다. 정상적인 단일 object/단일 object 배열의 명확한 키 별칭만 같은 의미로 정규화하고, 다중 행동·모호한 키·미지원 인자는 거부한다 |
| 48 token에서 JSON/입력 내용이 잘림 | 최대 출력 96 token. context 2048·동일 샘플링·thinking/MTP off·동일 모델 파일은 유지 |
| 권한 창에서 앱 재실행 | `task_app`과 active window owner를 구분. 권한 controller나 작은 modal 창에서는 OPEN_APP을 제공하지 않음. 현재 열린 앱 자체의 재실행도 제외 |
| 클릭 가능한 행에서 자식 스위치 상태가 사라짐 | 하나의 비클릭 checkable 자식을 가진 행은 해당 checked·toggle role을 함께 제공. 독립 클릭 자식·형제의 상태를 빌려오지 않으며 복수 스위치는 읽기 전용 상태로 별도 관측. 탭 selected와 원본에 존재하는 range도 보존. 클릭 직전 상태가 달라지면 입력 취소 |
| 의미 없는 부모 target 클릭 | 실제 자식 control이 있는, 자체 label이 비어 있는 큰 클릭 부모를 제외. 부모 행에만 클릭이 있고 자식이 단순 텍스트인 정상 행은 유지 |
| 입력칸의 포커스 클릭 반복 | editable target에는 포커스·전체 선택·교체 입력을 수행하는 TYPE_TEXT를 제공. 중복되는 CLICK/LONG_PRESS 포커스 행동은 제외 |
| 반복 차단만 하고 계속 같은 결정을 생성 | 키보드를 제외한 앱 내용으로 상태를 정규화하고 같은 상태에서 두 번 시도한 행동을 다음 생성 grammar에서 제외. 이미 맞는 필드 값은 재입력하지 않고 no-op·피드백으로 처리. 계속 같은 상태로 돌아오면 실제 BACK→HOME→STOP 복구를 수행. 복구 입력도 공식 step budget과 이력에 기록 |
| 변화하는 시계 숫자 때문에 클릭 전 검사가 연속 실패 | 유일한 resource·package·class·window와 위치·상태가 같은 시계 형식 readout의 숫자 변화만 허용. 중복·이동·일반 label 변경·입력칸·switch에는 적용하지 않음. 실행 당시 새 element ID로 반복 횟수를 기록 |
| 실행 전 거절이 이력에 없고 3회면 평가 중단 | 거절된 결정을 실행되지 않은 행동으로 이력·마스킹에 반영. 제어 오류 3회면 실제 복구를 예약. 거절 시의 preflight 관측도 별도로 보존 |
| DONE을 말하지 않아 완료 검사 자체가 시작되지 않음 | 새 행동 뒤 또는 화면 상태가 바뀌면 별도 완료 검사를 수행. 같은 Gemma가 현재 UI evidence ID로 전체 목표를 검토하며, 두 번의 새 관측에서 연속 확인해야 완료로 종료 |
| 같은 모델의 잘못된 완료 판정 | 사용자 goal의 원문 span 후보 중 데이터 값을 추출해 긍정 판정을 검증. 생성·입력의 값 존재와 삭제의 값 부재를 구분하고, 편집 후 확인/저장이 남은 폼은 완료로 종료하지 않음. 인용 evidence ID는 현재 관측에 실제 존재해야 함. 완료 검사에는 actor 이력과 복구 피드백을 넣지 않음 |

값 후보는 사용자 문장의 일반적인 word span, 인용 문자열·파일명에서 생성한다. 앱 이름과 일반 기능어를 걸러 모델이 문장 전체를 데이터 값으로 복사하지 못하게 한다. 태스크 클래스·정답·공식 oracle은 이 경로에 들어가지 않는다. 같은 Gemma가 후보에서 값만 선택하며, 새 모델은 추가하지 않는다.

이 값 검사는 완전한 자연어 논리 증명이 아니다. 인용 문자열·파일명은 대소문자까지 그대로 비교하고, 다른 값은 UI 표기의 대소문자·공백·구두점 차이를 정규화한다. 추가로 일치한 UI evidence도 응답에 기록한다. 값이 화면에 존재하는 것과 저장/삭제 등 전체 작업이 완료된 것은 다르므로 모델의 의미 판정 및 독립적인 공식 채점도 유지한다.

삭제에서는 지워져야 할 이름이 계속 보인다면 완료를 거부하며, 이름이 사라졌다고 해서 무조건 완료로 인정하지는 않는다. 예를 들어 다른 폴더를 보고 있어 안 보일 수도 있으므로 전체 목표의 의미 검사는 여전히 필요하다. 영어 데이터 값 추출의 일반 언어 cue·span 후보 역시 완전한 다국어 intent parser는 아니다.

제약 디코딩은 문법에 맞는 prefix를 제한하지만, 출력 토큰 한도에서 문자열이 끊기는 것까지 막지는 못한다. 이런 응답은 불완전한 JSON으로 거절하고 입력을 실행하지 않는다. 의미를 다시 생성하는 형식 재시도 대신 다음 단계에서 새 관측을 요청하며, 제어 오류가 연속되면 정해진 복구를 수행한다. 따라서 **형식 재생성 0건과 최종 불완전 응답 0건은 다른 지표**다.

## 별도 검증 화면

기존 12개 앱의 정답을 프롬프트에 심는 대신 [작은 독립 앱](../../benchmarks/fixtures/control/ControlActivity.java)을 만들어 실제 에뮬레이터에서 입력·저장·실행 상태·권한 modal을 검사한다. 검증이 끝나면 앱을 제거해 평가 환경에 남기지 않는다.

- [독립 검증 결과](../../artifacts/gemma-world-v3-validation/validation.json)
- [검증 실행 코드](../../benchmarks/validate_androidworld_v3.py)
- [호스트 회귀 검사](../../artifacts/gemma-world-v3-final-20261202/host-tests.log) · [실행 환경 검사](../../artifacts/gemma-world-v3-final-20261202/runtime-tests.log)

검증 도중 editable target을 반복 클릭하는 문제, 잘못된 값인데도 같은 모델이 완료라고 판단하는 문제, 데이터 값으로 문장 전체를 복사하는 문제를 발견하고 수정했다. 이 과정은 `artifacts/gemma-world-v3-20261202/diagnostics/` 아래에 보존한다. 각 전체 실행의 시작 전에 코드를 고정하며, 이 진단 결과는 점수에 합치지 않는다.

최종 독립 검증의 상태는 `completed_with_model_failures`다. 입력 실행·값 불일치 완료 거부·권한 허용·실제 BACK/HOME 동작의 구조 검사는 통과했다. 정상 저장값에 대한 긍정 판정과 다른 요청값에 대한 부정 판정도 맞았지만, Gemma는 실행 중인 operation을 미완료로 판단하는 오류를 새 관측 두 번에서 모두 냈다. 이를 성공으로 표시하거나 assertion을 우회한 점수로 합치지 않는다. 모델 의미 판정의 실패를 따로 보존하고, 제어부 검사와 구분한 상태에서 정식 평가를 진행한다.

완료 검사 호출은 화면의 요소 배치가 같아도 **새 행동 뒤에는 다시 수행**한다. 저장 상태처럼 읽기 전용 텍스트만 바뀌는 효과도 이력에 반영한다. 프레임 안정성에 쓰는 geometry signature가 같다는 이유로 완료 확인을 생략하지 않는다.

추가 코드 점검에서 앱 상태 key에 키보드가 섞이는 점과 삭제/미저장 폼의 완료 경계 조건을 보강했다. 해당 중간 실행은 [진단으로 전체 제외](../../artifacts/gemma-world-v3-20261202/diagnostics/invalid-state-and-postcondition-trial/INVALID-RUN.json)하고 완료된 양성 태스크도 재사용하지 않은 채 12개를 처음부터 다시 실행한다.

시계 항목 거절 후 조기 종료를 발견한 전체 실행은 `artifacts/gemma-world-v3-20261202/`에 그대로 보존한다. 이후 preflight·거절 복구와 앱 카탈로그 우선 진입 지시를 수정한 중간 실행은 `artifacts/gemma-world-v3b-20261202/`다. 이 실행은 스위치 자식 상태가 모델 입력에서 빠진 것을 찾아 초기에 [중단·제외](../../artifacts/gemma-world-v3b-20261202/INVALID-RUN.json)했다. 해당 상태 전달·입력 전 상태 재검사까지 보강한 최종 전체 실행은 `artifacts/gemma-world-v3-final-20261202/`다. 최종 점수에 이전 실행의 성공 사례를 골라 합치지 않는다. 각 실행의 전체 목록·설정·실행 소스를 보존한다. 홈의 추천 앱과 시계 widget은 이전 사용 이력과 시간의 영향을 받으므로, 공식 task instance가 같아도 시작 PNG가 byte 단위로 같은 실험은 아니다.

[기존 스위치 관측 24건 재검사](../../artifacts/gemma-world-v3-final-20261202/observation-projection-replay.json) · [기존 시계 실패 6건 재검사](../../artifacts/gemma-world-v3-final-20261202/preflight-replay.json). 시계는 숫자만 바뀐 3건을 허용하고 크기가 달라진 3건은 계속 거절한다.

AndroidWorld의 현재 접근성 프로토콜은 수집 화면의 SeekBar range/current 값을 제공하지 않았다. 필드가 제공되면 모델 입력에 보존하지만 없는 값을 만들어 넣지는 않는다. 스크린샷도 모델에 입력하지 않는 현재 평가에서는 이런 수치·시각 정보에 관측 한계가 남는다.

관측은 `atomic_snapshot:false`다. 스톱워치 009의 PNG에는 약 18초, 접근성 텍스트에는 07이 기록돼 동적 readout의 시점 차이도 확인됐다. 안정성 검사는 버튼 등 작은 anchor의 배치와 상태를 확인하며, 모든 동적 숫자를 이미지와 같은 시점의 값으로 보장하지 않는다. 이 화면의 Pause·Stopwatch 상태는 일치하고 모델 입력에도 Pause가 있었으므로, 해당 완료 실패는 이 숫자 차이만으로 설명되지는 않는다.

## 평가 조건과 기록

- 모델 SHA-256: `ab7838cdfc8f77e54d8ca45eadceb20452d9f01e4bfade03e5dce27911b27e42`
- 물리 NVIDIA GPU **7만** 노출. 컨테이너 내부 NVML/CUDA ordinal은 0일 수 있다.
- LiteRT-LM 0.18.1 / NVIDIA WebGPU-Vulkan / top-k 1, top-p 1, temperature 0, seed 0.
- **v2와 다른 추론 설정은 첫 생성부터 제약 적용, 최대 출력 48→96이다.** 모든 추론 설정이 같다는 비교로 표시하지 않는다.
- 모델에는 접근성 텍스트만 제공. 이미지와 원본 forest는 관측 동기화 및 사후 검토용이다.
- 사용자 데이터 값 추출·actor·완료 verifier 요청을 구분해 저장한다. 추가 추론 횟수/비용을 숨기지 않는다.
- 공식 oracle은 episode 종료 뒤에만 호출한다. 완료 verifier에는 goal과 UI·공개 앱 목록 이외의 evaluator 정보가 들어가지 않는다.

[설정](../../artifacts/gemma-world-v3-final-20261202/evaluation-config.json) · [태스크별 공식 판정](../../artifacts/gemma-world-v3-final-20261202/androidworld/summary.json) · [실행 로그](../../artifacts/gemma-world-v3-final-20261202/androidworld-run.log) · [종료 상태](../../artifacts/gemma-world-v3-final-20261202/execution-status.json)

## 결과

12개 전체 평가가 완료됐고 wrapper 종료 코드는 **0**이다. **공식 agent 성공은 0/12로 개선되지 않았다.** 종료 뒤 공식 goal 검사에서는 3개가 완전히 충족됐고 복합 과제 1개가 0.5점을 받았다. goal 점수 합계 3.5를 성공 태스크 3.5개로 표현하지 않는다.

| 지표 | v2 | 최종 v3 |
| --- | ---: | ---: |
| 공식 agent 완전 성공 | 0/12 | 0/12 |
| 종료 시 goal 완전 달성 | 1/12 | 3/12 |
| goal 부분 달성 | 0 | 1 (0.5점) |
| 공식 step 수 | 140 | 140 |
| 실제 입력 | 71 | 120 |
| 형식 재생성 | 108 | 0 |
| 최종 actor 응답 거절 | 0 | 1 |
| 실제 BACK/HOME 복구 입력 | 0 | 2 (모두 BACK) |
| 동일 값 재입력 생략 | 0 | 15 |
| 실제 모델 생성 횟수, 형식 재생성 포함 | 248 | 271 |
| 태스크 실행시간 합계 | 22.0분 | 38.1분 |

최종 모델 생성은 actor 136 + verifier 123 + 값 추출 12 = 271회다. v2는 actor 요청 140회에 형식 재생성 108회를 더해 **248회**다. 비교 도구는 이제 `raw_responses` 개수를 세므로 요청 수를 생성 횟수로 잘못 표시하지 않는다. 과거 실행 파일은 수정하지 않았고, 새 비교 JSON에 이 집계 방식을 적용했다. 중앙 actor 요청 시간은 약 5.07→4.39초지만 전체 실행시간은 늘었다. 추가 관측·실제 입력·검사와 실행 환경 변동이 섞인 결과이므로 단일 요인의 속도 향상/저하로 해석하지 않는다.

[v2 대비 비교 JSON](../../artifacts/gemma-world-v3-final-20261202/comparison-v2.json) · [최초 실행 대비 비교 JSON](../../artifacts/gemma-world-v3-final-20261202/comparison-baseline.json)

| 태스크 | 공식 agent | 종료 시 goal | 관측된 실패/결과 |
| --- | ---: | ---: | --- |
| AudioRecorderRecordAudio | 0 | 0 | 초기 설정·샘플레이트 변경에 머물러 녹음하지 못함 |
| CameraTakePhoto | 0 | 0 | 카메라 앱 대신 설정의 Camera 권한 메뉴 탐색 |
| ClockStopWatchRunning | 0 | 1 | 실행 달성. Pause·증가한 시간이 보여도 완료 검사 false |
| ClockTimerEntry | 0 | 0 | 요청 시간을 입력하지 않고 시계 설정·볼륨으로 이동 |
| ContactsAddContact | 0 | 0 | 이름·번호 입력 후 번호 삭제/재입력, 저장 미완료 |
| MarkorCreateNote | 0 | 0 | 이름·확장자 칸에 전체 파일명 입력/반복, 생성 미완료 |
| MarkorDeleteNote | 0 | 0 | 편집·보기 전환과 파일 설정 탐색, 삭제 미완료 |
| OpenAppTaskEval | 0 | 1 | 앱은 열었으나 멈추지 않고 요청하지 않은 John/Doe 입력 |
| SystemBluetoothTurnOff | 0 | 1 | 마지막 10번째 행동에서 끔. 이후 완료 확인 예산 없음 |
| SystemBrightnessMax | 0 | 0 | Chrome·Chrome 설정을 탐색하다 실제 BACK 복구 |
| SystemWifiTurnOn | 0 | 0 | checked=true를 받고도 완료 false, 다시 눌러 끔 |
| TurnOffWifiAndTurnOnBluetooth | 0 | 0.5 | Wi-Fi를 끈 상태로 끝났으나 Bluetooth 활성화 미달성 |

## 남은 병목과 해석

**관측 전달·입력 제어만의 문제는 아니다.** Wi-Fi 004·006은 모델에게 `checked=true`가 실제 전달됐는데도 완료 검사가 false였고 actor가 다시 눌러 껐다. 스톱워치 008·009도 Pause와 Stopwatch가 현재 입력에 존재하는데 false였다. 반대로 Bluetooth는 마지막 행동에 성공했으므로, 완료 검사가 틀렸다고 단정할 기회 자체가 없었다. 두 사례를 같은 원인으로 묶지 않는다.

현재 병목은 Gemma와 이 프롬프트/출력 계약의 **경로 선택·작업 진행·완료 판정**이다. 모델 가중치만의 한계라고 분리 증명한 실험은 아니다. actor와 verifier가 같은 모델이며, 목표와 맞는 화면에서도 잘못된 부정 판정이 나고 목표와 무관한 앱/입력을 선택한다. 다음 정책 실험은 같은 관측을 사용한 판단·완료 검사 비교로 분리해야 한다. 태스크별 정답 규칙을 넣거나 공식 oracle로 agent를 유도하지 않았다.

완료 처리에도 남은 설계 제약이 있다. 현재 방식은 새 관측 두 번의 긍정을 다음 step에서 받으므로 마지막 행동에 달성하면 공식 예산 안에 확인할 수 없다. 현재 화면만 증거로 받는 verifier는 여러 화면에 걸친 복합 목표의 이전 달성 상태도 충분히 추적하지 못한다. 검증된 하위 목표의 상태 기록과 예산 경계의 읽기 전용 완료 확인은 후속 제어 설계 대상이다. 이 실험의 점수를 올리려고 예산 종료 뒤 DONE을 붙이지 않았다.

관측의 비원자성과 원본에 없는 range 값, 이미지를 모델에게 주지 않는 제약도 남아 있다. 따라서 공식 0/12가 전부 모델 가중치 탓이거나 관측 문제가 완전히 사라졌다고 결론 내리지 않는다. 다만 정확한 버튼/상태가 제공된 장면에서의 잘못된 판단은 기록으로 확인됐다.

[남은 실패의 근거 목록](../../artifacts/gemma-world-v3-final-20261202/residual-diagnosis.json) · [실행 중인데 미완료라고 한 입력/출력](../../artifacts/gemma-world-v3-final-20261202/androidworld/ClockStopWatchRunning/009.json) · [해당 화면](../../artifacts/gemma-world-v3-final-20261202/androidworld/ClockStopWatchRunning/009.png) · [Wi-Fi 켜짐을 받고 다시 누른 단계](../../artifacts/gemma-world-v3-final-20261202/androidworld/SystemWifiTurnOn/004.json)

## 검증과 오류 집계

- 호스트 회귀 검사 125개: 124 통과, Pillow 의존 검사 1개 생략. 같은 검사를 포함한 평가 환경 검사 46개는 모두 통과.
- [기록 감사](../../artifacts/gemma-world-v3-final-20261202/trace-audit.json): 140단계·원본 forest/관측/이미지 261쌍·모델 응답 271개·실제 입력 120건·정상 기기 ACK 161개를 검사했다. 소스 고정, 이미지 hash, 원본과 요소 일치, target 재연결/상태·입력 위치, GPU 7 제한을 확인했다. 이는 의미적인 태스크 성공을 보증하는 검사가 아니다.
- 출력 한도에 걸린 불완전 JSON 1건은 실행 없이 거절했다. 실행 전 거절 2건과 불안정 관측 1건도 재관측했다. 형식 재생성은 하지 않았다.
- 화면 캡처 10초 타임아웃 1건은 관측 없는 RUNTIME_ERROR 단계로 남았고 다음 단계에서 회복했다. 비교 JSON의 `empty_observations=1`은 이 관측 없는 단계를 뜻한다. 내부 수집 중 버린 빈 트리 샘플 9개와 구분한다. 평가기 자체의 error 결과는 0건이다.
- 모델 서버는 전체 응답에서 물리 GPU 7·동일 모델 hash·load count 1을 유지했다. [물리/컨테이너 ordinal 확인](../../artifacts/gemma-world-v3-final-20261202/gpu-ordinal-verification.json)과 [실행 manifest](../../artifacts/gemma-world-v3-final-20261202/execution-manifest.json)를 저장했다.
- [독립 앱 검증](../../artifacts/gemma-world-v3-validation/validation.json)은 제어 경로 검사 통과·모델 의미 판정 오류 2건으로 구분한다. 이 결과를 정식 AndroidWorld 점수에 더하지 않았다.

[최종 검증 요약](../../artifacts/gemma-world-v3-final-20261202/validation-summary.json) · [비교·감사 도구의 고정 소스](../../artifacts/gemma-world-v3-final-20261202/analysis-source-hashes.json)

읽기 전용 기록 감사는 아래처럼 재실행한다. Pillow가 포함된 평가 환경을 사용한다.

```bash
python3 scripts/gui-benchmarks.py exec -- python scripts/audit-world-run.py artifacts/gemma-world-v3-final-20261202
```

## 재실행

아래 명령은 추론 서버가 실행 중이지 않은 경우의 예시다. 이미 상주한 서버를 재사용한다면 첫 명령을 생략하고, 현재 서버의 `inference-server.json`을 새 출력 폴더에 복사해야 한다. runner가 해당 metadata의 정책 source hash와 현재 파일을 비교한다. 다른 소스의 서버를 재사용할 수 없으며, 재시작은 이 프로젝트의 전용 서버만 대상으로 한다. 기존 출력 경로는 보존하고 새 실험 폴더를 지정한다.

```bash
python3 scripts/start-gemma-benchmark.py --gpu 7 --output artifacts/gemma-world-v3-new-run
python3 scripts/gui-benchmarks.py start
python3 scripts/run-world-v3.py --output artifacts/gemma-world-v3-new-run
python3 scripts/compare-androidworld.py --baseline artifacts/gemma-world-v2-20261130 \
  --candidate artifacts/gemma-world-v3-new-run \
  --allow-inference-change max_output_tokens --allow-inference-change constrained_decoding
```

[정책·출력 검증](../../benchmarks/androidworld_policy_v3.py) · [복구 제어](../../benchmarks/androidworld_control_v3.py) · [실행 루프](../../benchmarks/run_androidworld_v3.py) · [문서 목차](../README.md)
