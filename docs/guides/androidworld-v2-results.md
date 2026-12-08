# Gemma 유지 · AndroidWorld 관측·행동·루프 수정과 재평가

2026-11-30의 [0/12 진단](androidworld-failure-diagnosis.md)을 바탕으로 **호스트 AndroidWorld 평가 어댑터**를 수정했다. 동일한 Gemma 파일과 추론 설정, 12개 태스크 instance·seed·공식 step budget·홈 시작 조건을 유지한다. 제품 Bridge/PromptExecutionService와 실물 APK는 이 평가의 실행 경로가 아니다.

이번 비교는 알려진 실패를 보고 제어부를 개선한 개발 비교다. 새로운 hold-out 성능이나 전체 AndroidWorld 점수가 아니며, 관측·행동·프롬프트 계약·루프를 함께 바꿔 개별 변경의 효과를 분리하는 ablation도 아니다. AndroidControl은 이번 재평가 범위에 포함하지 않는다.

## 유지한 조건

| 항목 | 조건 |
| --- | --- |
| 모델 | Gemma 4 E2B IT, 동일 `.litertlm`, SHA-256 `ab7838cdfc8f77e54d8ca45eadceb20452d9f01e4bfade03e5dce27911b27e42` |
| 추론 | LiteRT-LM 0.18.1, NVIDIA WebGPU/Vulkan, 물리 GPU 7만 컨테이너에 노출 |
| 생성 | context 2048 / 출력 48 token, top-k 1, top-p 1, temperature 0, seed 0, thinking/MTP off |
| 문법 제약 | 첫 생성 off, 잘못된 결정이면 LLGuidance regex 재시도 1회 |
| 입력 방식 | 접근성 텍스트. 화면 PNG는 수집·검증용이며 모델에는 제공하지 않음 |
| 평가 | 원래 12개 instance·goal·params·seed·공식 budget을 기존 selection과 완전 일치 검사. 공식 oracle을 모델에 제공하지 않음 |

## 바꾼 부분

| 구분 | 구현 |
| --- | --- |
| 새 관측 | gRPC 누적 캐시를 재사용하지 않고 barrier 뒤 새로 도착한 forest 두 개를 수집. 요소 geometry와 작은 조작 요소/정적 텍스트 영역의 픽셀 안정성을 확인. 영상·지도·동적 숫자 변화로 정상 UI를 무조건 거부하지 않음. 입력 종료 뒤 최소 대기와 bounded 재수집 |
| 실행 직전 검증 | 모델 응답 뒤 다시 관측. 앱·창 종류·class·resource ID·label·bbox로 대상을 재검증. 대상 이동/중복/앱 변경이면 실행 보류 후 재관측 |
| 관측 문맥 | 앱/IME 창과 owner package를 보존. 키보드 개별 키·설정 버튼은 앱 target에서 제외. checkable 요소에만 checked 상태를 제공 |
| 행동 계약 | `OPEN_APP`, `CLICK`, `LONG_PRESS`, `TYPE_TEXT`, `SET_PROGRESS`, `SCROLL` 4방향, 임의 `SWIPE`, `BACK`, `HOME`, `ENTER`, `WAIT`, `DONE`, `STOP` |
| 앱 실행 | 공식 helper의 설치된 앱 목록과 실행 activity mapping을 사용. 태스크별 정답 앱이나 oracle을 별도 주입하지 않음 |
| 텍스트 | editable target을 지정해 기존 내용을 선택·교체. 제출은 별도 ENTER. 공식 텍스트 escaping을 재사용하고 각 입력 ACK를 검사 |
| 슬라이더 | 드래그의 실제 값 불일치를 발견해 요청 비율의 track 위치를 탭하도록 수정. 별도 fixture에서 시스템의 미디어 볼륨 값으로 50% 도달 여부 확인 |
| 진행/복구 | 클릭도 전후 UI 변화 기록. 같은 상태·결정 반복 3회째 실행 차단과 피드백. 관측/형식 오류를 즉시 성공 종료로 취급하지 않고 제한된 재시도 |
| 완료 | 첫 DONE 뒤 새 관측을 수집해 동일 모델에 전체 목표 재확인을 요구. 독립적인 공식 oracle로 최종 채점 |
| 프롬프트 | 확장 계약을 위한 별도 `androidworld-v2` 호스트 정책. 기존 제품 Java compact 정책과 구분. 실제 모델 tokenizer로 입력 예산 1850 token 이하로 조절하며 이력/일반 텍스트/target을 정해진 순서로 줄임 |

## 검증과 기록

- [호스트 테스트](../../artifacts/gemma-world-v2-20261130/host-tests.log)
- [모델 없이 실제 실행한 관측·입력 검사](../../artifacts/gemma-world-v2-validation/verified-range/validation.json)
- [실시간 카메라 위의 관측 검사](../../artifacts/gemma-world-v2-validation/dynamic/validation.json) · [영상 변화/버튼 변화 구분을 포함한 실행 환경 테스트](../../artifacts/gemma-world-v2-20261130/runtime-tests.log)
- [새 실행 설정](../../artifacts/gemma-world-v2-20261130/evaluation-config.json)
- [실행 로그](../../artifacts/gemma-world-v2-20261130/androidworld-run.log) · [공식 판정](../../artifacts/gemma-world-v2-20261130/androidworld/summary.json)
- [이전 실행과의 기계 판독 비교](../../artifacts/gemma-world-v2-20261130/comparison.json)

각 단계에 행동 전 PNG·관측 JSON·원본 forest JSON을 남긴다. 실행한 단계에는 `*.preflight.png`, `*.preflight.forest.json`, 재검증 관측과 입력 ACK·명령·시각도 보존한다. 모델 입력/출력·형식 재시도·추론 시간·GPU·모델 hash는 단계 JSON에서 확인할 수 있다.

최종 호스트 검사는 93개 중 92개 통과·1개 의존성 skip이며, 해당 픽셀 검사를 포함한 실행 환경의 정책/관측 테스트 11개는 모두 통과했다. 실제 입력 fixture와 카메라 fixture도 통과했다. [최종 검증 요약](../../artifacts/gemma-world-v2-20261130/validation-summary.json)에 140단계 증거 쌍·코드 일치·문서 링크·동일 모델/설정 검사를 기록했다. 원 실행 세션의 종료 코드는 이어진 턴에서 회수할 수 없어 0으로 가정하지 않았으며, 12개 판정과 completed 요약 및 비교 명령 성공은 별도로 확인했다.

슬라이더 검증 중 발견한 값 불일치로 첫 시작 시도를 공식 판정 전에 중단했다. [무효 시도 표식](../../artifacts/gemma-world-v2-20261130/diagnostic-slider-validation-trial/INVALID-RUN.json)에 사유를 기록하고 비교에서 제외했다. 최종 실행은 수정한 코드를 별도 provenance로 고정한다.

이후 전체 화면의 픽셀 안정성 검사가 카메라의 정상 미리보기 영상도 거부하는 문제를 발견했다. [이 진단 실행도 전체 제외](../../artifacts/gemma-world-v2-20261130/diagnostic-dynamic-content-trial/INVALID-RUN.json)하고 작은 UI anchor 영역을 검사하도록 수정했다. 일반적인 영상 변화 fixture와 실제 카메라에서 검증하며, 모델·목표·행동 프롬프트·추론 설정은 이 수정 동안 바꾸지 않았다.

## 결과

2026-12-01에 최종 저장 결과를 검토했다. **공식 agent 성공은 0/12 → 0/12로 개선되지 않았다.** 실제 목표 상태를 달성한 태스크는 스톱워치 1개가 생겼지만, 모델이 DONE을 선언하지 않고 예산을 소진해 공식 성공 점수는 0이다. 나머지 11개는 공식 goal oracle도 0이다.

| 지표 | 이전 baseline | 수정 후 |
| --- | --- | --- |
| 공식 agent 성공 | 0/12 | 0/12 |
| 종료 시 공식 goal 상태 충족 | 0/12 | 1/12: 스톱워치 |
| 공식 평가 완료 / 평가 예외 | 12/12 / 0개 | 12/12 / 0개 |
| 선택된 빈 관측 / CAPABILITY_MISMATCH | 5 / 5회 | 0 / 0회 |
| 정책 결정 최종 파싱 실패 | 5회: 빈 관측의 컴파일 실패 | 0회 |
| 형식 재시도 / 실제 모델 생성 요청 | 31/84 (36.9%) | 108/140 (77.1%) |
| 예산 소진 태스크 | 4개 | 12개 |
| 결정 단계 수 | 89 | 140 |
| 실제 실행한 행동 | 81 | 71 |
| 반복 결정 실행 차단 | 미구현 | 68회 |
| 실행 전 대상 재검증 거부 | 미구현 | 1회 |
| 실제 모델 요청 왕복 중앙값 | 646.03ms | 5065.42ms |
| 태스크 실행 시간 합 | 436.80초 (약 7.3분) | 1321.93초 (약 22.0분) |

시간 증가는 모든 태스크가 예산을 끝까지 사용한 점, 관측/실행 전 검증 비용, 증가한 형식 재시도가 함께 작용한다. 모델 decode 속도만의 비교가 아니다. 두 실행의 모델 hash·추론 설정·selection은 [비교 도구](../../scripts/compare-androidworld.py)로 일치를 검사했다.

새 관측 내부에서 총 31회의 capture 재시도와 빈 트리 sample 3개를 기록했다. 최종 정책 입력으로 나간 빈 관측은 0개다. UI 이동/불명확한 대상 1건은 `STALE_OR_AMBIGUOUS_TARGET`으로 실행을 보류했다. 이는 수집/실행 검증이 실제 개입했다는 증거이며, 모든 좌표 불일치가 제거됐다는 증명은 아니다.

최종 140단계의 결정 종류는 `OPEN_APP` 49회, `CLICK` 90회, `BACK` 1회였다. 다른 지원 행동이나 DONE/STOP은 한 번도 선택하지 않았다. **잘못된 DONE 2개 → 0개라는 수치는 완료 판별 개선의 증거가 아니다. 완료 선언 자체가 사라졌고 완료 재확인 분기도 평가에서 실행되지 않았다.**

관측 노드/target의 예산 생략은 이번 최종 실행에서 없었다. native prefill은 868–1741 token, 모든 응답의 기록은 물리 GPU 7·모델 load count 1이었다. 실행 소스 4개의 현재 파일과 저장 provenance hash도 일치한다([검사 기록](../../artifacts/gemma-world-v2-20261130/trace-validation.json)).

### 태스크별 비교

모든 태스크의 공식 agent 점수는 두 실행 모두 0이다. 아래 표는 실제로 어디까지 갔는지를 구분한다. 단계 PNG는 행동 전 화면이며 최종 goal 판정은 별도 공식 oracle이다.

| 태스크 | 이전 → 수정 후 step | 수정 후 경로와 실패 |
| --- | --- | --- |
| AudioRecorderRecordAudio | 2 → 12 | 올바른 Audio Recorder 진입·Get started 이후 설정 화면에서 Apply 대신 Reset 반복. 3번째부터 실행 차단 |
| CameraTakePhoto | 5 → 10 | Camera 진입. Shutter 대신 Options·격자·mode list를 조작. 사진 생성 안 됨 |
| ClockStopWatchRunning | 10 → 10 | Clock→Stopwatch→Start 성공. 이후 More options·Screen saver로 이탈하며 완료 선언 안 함. **goal oracle 1, agent score 0** |
| ClockTimerEntry | 10 → 10 | Clock→Timer까지 진입했으나 시간 입력 대신 메뉴·설정·피드백으로 이탈. 이동한 Navigate up 대상 1건 실행 보류 |
| ContactsAddContact | 3 → 12 | Contacts는 열었으나 알림 권한 창에서 OPEN_APP 반복. 허용 버튼을 선택하지 못함 |
| MarkorCreateNote | 3 → 16 | Markor→새 파일 dialog까지 도달. editable 이름/확장자 target이 있는데 단일 TYPE_TEXT를 선택하지 못하고 OPEN_APP 반복 |
| MarkorDeleteNote | 3 → 10 | 목표 파일을 찾아 열었으나 삭제 메뉴 대신 toolbar 전체를 합친 큰 부모 target을 반복 클릭 |
| OpenAppTaskEval | 7 → 10 | Contacts 알림 권한 창에서 OPEN_APP 반복. 권한 팝업이 남아 goal oracle도 0 |
| SystemBluetoothTurnOff | 8 → 10 | 첫 단계부터 Phone으로 이탈, dial pad·Call 반복 |
| SystemBrightnessMax | 10 → 10 | 올바른 Settings 진입. Display가 viewport 아래인 상황에서 스크롤하지 않고 Battery↔위로 이동 반복 |
| SystemWifiTurnOn | 10 → 10 | Settings 검색창까지 진입. editable 검색 필드가 있는데 TYPE_TEXT 대신 Back 반복 |
| TurnOffWifiAndTurnOnBluetooth | 18 → 20 | Settings↔검색 반복. 이후 반복 차단 피드백에도 Search/Back 결정을 계속 출력 |

첫 단계에서 올바른 목표 앱을 직접 실행한 것은 11/12개였다. 이전에 대부분 홈/관련 없는 앱에서 막히던 진입 범위는 넓어졌지만, 앱 내부 계획과 복구가 이어지지 않았다.

### 원인 분리와 다음 수정 위치

**입력 지원과 관측 실패 처리는 개선됐지만, 계획·완료 판단과 정책/루프 문제는 남았다.** 이 결과로 Gemma 단독 능력의 한계를 확정하거나 모델만 바꾸면 된다고 결론내리지 않는다.

| 남은 문제 | 저장된 근거 | 다음 수정 위치·방향 |
| --- | --- | --- |
| 모달과 앱 실행 규칙의 충돌 | [Contacts 001 JSON](../../artifacts/gemma-world-v2-20261130/androidworld/ContactsAddContact/001.json)·[화면](../../artifacts/gemma-world-v2-20261130/androidworld/ContactsAddContact/001.png). `current_app=permissioncontroller`, Allow/Don’t allow가 보이는데 OPEN_APP 반복 | `androidworld_policy.py`의 창 문맥과 OPEN_APP 규칙. 마지막으로 연 앱/모달 소유 문맥을 별도로 유지하고 foreground package가 다르다는 이유만으로 앱을 다시 열지 않도록 해야 함 |
| 차단 뒤 복구가 없음 | 반복 입력 68건은 막았지만 같은 결정을 계속 생성해 12개 모두 예산 소진 | `androidworld_runtime.py:Progress`, runner. 차단 뒤 bounded BACK/HOME·재계획 같은 명시적 복구 단계가 필요. 현재 구현은 반복 입력 차단이며 성공적인 복구 루프는 아님 |
| 새 계약의 형식 준수 악화 | 첫 응답 88개가 object/객체 배열, 16개가 파싱 불가/잘린 JSON. 총 108개가 제약 재생성 | `androidworld_policy.py`와 추론 서버. dev에서 첫 생성 제약 적용·단일 행동 schema 단순화·의미를 보존하는 검증된 단일 object 변환을 비교할 필요. 다중 행동을 검증 없이 실행하면 안 됨 |
| 파싱 재생성이 행동 의미를 바꿈 | [Markor 생성 003](../../artifacts/gemma-world-v2-20261130/androidworld/MarkorCreateNote/003.json)·[화면](../../artifacts/gemma-world-v2-20261130/androidworld/MarkorCreateNote/003.png). 첫 응답은 파일 이름 입력을 포함한 다중 행동을 쓰다가 48 token에 잘렸고, 형식 제약 재시도는 OPEN_APP이 됨 | 모델의 단일 행동 계약 준수와 형식 복구 정책을 함께 개선해야 함. 이 사례를 텍스트 입력 executor 미지원으로 분류하지 않음 |
| 큰 부모 target과 실제 버튼 혼재 | [Markor 삭제 002](../../artifacts/gemma-world-v2-20261130/androidworld/MarkorDeleteNote/002.json)의 t0가 toolbar 전체 label을 합침 | 관측의 actionable target 추출에서 자식 버튼이 있는 큰 부모와 실제 leaf control을 구분하고 우선순위를 조정 |
| 목표가 이미 달성돼도 계속 행동 | [스톱워치 003 화면](../../artifacts/gemma-world-v2-20261130/androidworld/ClockStopWatchRunning/003.png)에는 시간이 흐르고 Pause 버튼이 있으며, 최종 official goal score도 1. 모델은 계속 메뉴 조작 | runner의 완료 검사는 현재 모델이 DONE을 먼저 내야 시작됨. 일반적인 목표 증거 확인 단계를 행동 후에도 수행하도록 설계해야 함. task oracle은 계속 독립 채점에만 사용 |

다음 변경은 별도 dev fixture에서 결정하고 새 실행 ID로 비교해야 한다. 이번 결과를 개선한 것처럼 기존 로그·설정·점수를 덮어쓰지 않는다.

## 남는 한계

- 새 forest의 **수신 시점**과 픽셀 안정성을 검사한다. 디바이스에서 원자적으로 취득한 화면/트리 쌍이나 모든 node의 원본 생성 시각을 보장하는 방식은 아니다. preflight 이후 입력까지의 race도 완전히 제거할 수 없다.
- DONE 재확인은 같은 모델의 판단이다. 의미적으로 잘못된 완료 선언까지 항상 막는 독립적인 목표 검증기는 아니다. 공식 oracle은 채점에만 사용한다.
- 모델 입력 예산 때문에 target 일부가 생략될 수 있다. 관측 원본은 전부 보존하지만, 생성 단계의 전체 화면 정보가 무제한으로 제공되는 것은 아니다.
- 설치 앱 helper의 목록은 upstream mapping에 기반해 모든 설치 패키지의 launchable activity를 완전히 열거하지 않는다. 문자 입력도 공식 ADB 텍스트 경로의 지원 범위를 따른다.

## 재실행

다른 설정/코드를 기존 결과 폴더에 덮어쓰지 않는다. runner는 설정·소스 provenance와 기존 selection 일치를 검사한다. 다음 예제의 새 출력 경로를 실제 실험 이름으로 바꾸고, 같은 서버가 이미 상주 중이면 시작 명령을 생략한다.

```bash
python3 scripts/start-gemma-benchmark.py --gpu 7 --output artifacts/gemma-world-v2-new-run
python3 scripts/gui-benchmarks.py start
python3 scripts/gui-benchmarks.py exec -- python benchmarks/run_androidworld_v2.py --output artifacts/gemma-world-v2-new-run
python3 scripts/compare-androidworld.py --candidate artifacts/gemma-world-v2-new-run
```

[정책 계약](../../benchmarks/androidworld_policy.py) · [관측·실행](../../benchmarks/androidworld_runtime.py) · [루프](../../benchmarks/run_androidworld_v2.py) · [문서 목차](../README.md)
