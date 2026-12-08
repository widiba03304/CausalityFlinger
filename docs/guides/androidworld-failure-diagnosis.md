# AndroidWorld 0/12 원인 분석 · 2026-11-30

현재 결과는 **앱 내부 조작용 compact 정책을 홈에서 시작하는 AndroidWorld에 연결한 시스템 전체의 실패**다. Gemma의 판단 오류도 확인됐지만, 행동 범위 부족·화면/트리 불일치·복구 없는 루프가 함께 작용하므로 이를 Gemma 단독 성능으로 해석할 수 없다. 원인별 성공률 손실 비율은 이 실행만으로 분리할 수 없다.

유효 실행의 12개 결과, 89개 단계 JSON, 대표 화면을 대조했다. 기존 점수·프롬프트·모델·실행 코드는 바꾸거나 재실행하지 않았다. PNG는 해당 단계의 **행동 전** 화면이다. 다음 PNG도 다음 의사결정 시점의 화면이며, 입력 직후 화면과 동일하다고 가정하지 않는다.

- [공식 판정 12개](../../artifacts/gemma-baseline-20261130/androidworld/summary.json)
- [단계별 집계·좌표 검사·시각적 근거](../../artifacts/gemma-baseline-20261130/diagnosis/trace-audit.json)
- [실제로 실행한 runner 원본](../../artifacts/gemma-baseline-20261130/provenance/executed-runner.py)
- [평가 조건과 범위](gemma-benchmark-results.md) · [문서 목차](../README.md)

## 원인 분류

| 구분 | 로그·화면에서 확인한 사실 | 판단과 수정 방향 |
| --- | --- | --- |
| 행동 범위·평가 범위 | 12개 모두 Launcher 시작. 첫 프롬프트에 목표 앱 아이콘이 없고 `allowed_scroll_decisions=[]`. 클릭·일부 세로 스크롤·DONE/STOP만 제공 | 가장 먼저 만나는 공통 병목. `OPEN_APP`, `BACK`, `HOME`, `WAIT`, `TYPE_TEXT`, 일반 제스처를 정책부터 실행까지 연결해야 한다. 홈의 앱 서랍 제스처는 접근성 목록 스크롤과 구분한다 |
| 관측의 위치 일관성 | 밝기 007에서 Preferences를 선택해 기록된 bbox 중심 (540,576)을 클릭. 같은 단계 PNG의 그 위치는 Languages이고, 다음 PNG는 Languages 페이지 | 요소 ID→기록 bbox 계산은 맞아도 실제 의도한 요소를 누른다는 보장이 깨졌다. 화면/트리 freshness와 실행 직전 대상 재검증이 필요 |
| 관측의 의미 손실 | 전화 앱+키보드 관측에서 키보드의 Settings가 일반 `Settings` target으로 전달됨. 이후 Gboard 설정으로 이탈 | target에 소유 package·window 종류·앱/IME 구분·role·페이지 문맥을 보존. 키보드 설정을 시스템 설정과 구분 |
| 빈 관측·종료 처리 | 5단계에서 선택된 관측의 `source_nodes=0`, `CAPABILITY_MISMATCH`. LLM 생성 전에 실패하고 runner가 곧바로 episode 종료 | 빈 관측을 일시 로딩/수집 실패/지원 불가로 분류하고 제한된 재수집·대기·복구를 수행. 곧바로 태스크 종료하면 안 됨 |
| 진행·반복 관리 | 66개 검사 가능한 클릭 전이 중 28개에서 다음 선택 트리가 동일. 첫 클릭 후 11개 태스크에서 다음 관측도 홈 | 동일 트리 자체가 입력 실패의 증거는 아니지만, 변화 없는 상황을 무작정 다시 클릭하는 구조. 클릭 결과·앱 변경·페이지 변경·지연 전환을 이력과 제어 로직에서 처리 |
| 모델의 의미 판단 | 시계→Phone, 연락처/Markor→Gmail. Bluetooth는 Gboard Clipboard에서 DONE, 연락처 열기는 Dialer 검색에서 DONE | 실제 판단 실패. 현재 앱·목표·하위 목표·완료 증거를 비교하도록 평가해야 함. 행동 범위와 관측을 고친 뒤 동일 조건의 모델 비교로 분리 |
| 모델의 출력 형식 | 생성이 이루어진 84단계 중 31단계에서 형식 재시도. 예: `["t0"]` → 제약 재시도 `["CLICK","t0"]` | 출력 계약 준수도 약함. 31개 모두 파싱 가능한 결정으로 복구돼 이번 종료의 직접 원인은 아님. 첫 생성부터 제약 적용 여부를 별도 비교하되 잘못된 목표 판단까지 해결하지는 못함 |
| 실행·평가 기반 | 69개 클릭 모두 선택 ID의 기록 bbox 중심과 실행 좌표가 일치. 공식 goal 판정은 12개 모두 0 | 전역 좌표 변환 오류나 단순 채점 누락으로 설명되지 않음. 입력 ACK·실제 수신·최신 bbox는 별도 검증 필요 |

이 분류는 서로 겹친다. 예를 들어 잘못된 앱 선택은 모델 오류이고, 그 앱의 시작 화면에서 빈 트리를 즉시 종료하는 것은 관측/루프 오류다. 5개 빈 관측 태스크가 대기만 추가하면 성공한다는 뜻은 아니다.

## 태스크별 실제 경로

| 태스크 | step/budget | 실제 경로·마지막 화면 | 종료 원인 |
| --- | --- | --- | --- |
| AudioRecorderRecordAudio | 2/12 | 홈→Phone. [001 화면](../../artifacts/gemma-baseline-20261130/androidworld/AudioRecorderRecordAudio/001.png)은 전화 앱 로고, 트리는 0개 | 잘못된 앱 선택 후 빈 관측으로 즉시 중단 |
| CameraTakePhoto | 5/10 | Photos 두 번→Search→Sign in to back up. [004 화면](../../artifacts/gemma-baseline-20261130/androidworld/CameraTakePhoto/004.png)은 백업 안내가 그려져 있으나 트리는 0개 | 카메라 대신 Photos로 이탈 후 관측/복구 실패 |
| ClockStopWatchRunning | 10/10 | Phone→Contacts→검색→권한 허용→[전화 앱 검색+키보드](../../artifacts/gemma-baseline-20261130/androidworld/ClockStopWatchRunning/009.png) | Clock에 도달하지 못하고 예산 소진 |
| ClockTimerEntry | 10/10 | Phone→Create new contact→빈 연락처 Save 반복→폼 스크롤. [009 화면](../../artifacts/gemma-baseline-20261130/androidworld/ClockTimerEntry/009.png)은 연락처 작성 | 목표와 무관한 경로에서 예산 소진 |
| ContactsAddContact | 3/12 | Gmail 두 번→[Gmail 시작 화면](../../artifacts/gemma-baseline-20261130/androidworld/ContactsAddContact/002.png), 트리 0개 | 잘못된 앱 선택 후 빈 관측으로 중단 |
| MarkorCreateNote | 3/16 | Gmail 두 번→[Gmail 시작 화면](../../artifacts/gemma-baseline-20261130/androidworld/MarkorCreateNote/002.png), 트리 0개 | Markor 미진입, 빈 관측으로 중단 |
| MarkorDeleteNote | 3/10 | Gmail 두 번→[흰 전환 화면](../../artifacts/gemma-baseline-20261130/androidworld/MarkorDeleteNote/002.png), 트리 0개 | Markor 미진입, 빈 관측으로 중단 |
| OpenAppTaskEval | 7/10 | Phone→검색→[Dialer 검색+키보드](../../artifacts/gemma-baseline-20261130/androidworld/OpenAppTaskEval/006.png)에서 DONE | 독립 Contacts 앱을 열지 않고 완료 선언 |
| SystemBluetoothTurnOff | 8/10 | Phone→검색→키보드 Settings→Gboard Clipboard→권한 거부→[Clipboard](../../artifacts/gemma-baseline-20261130/androidworld/SystemBluetoothTurnOff/007.png)에서 DONE | 설정 문맥 혼동·잘못된 완료 선언 |
| SystemBrightnessMax | 10/10 | 키보드 Settings→위아래 스크롤→Preferences 선택, 실제 Languages 진입→언어 클릭 | 잘못된 앱 문맥 + bbox/화면 불일치 + 예산 소진 |
| SystemWifiTurnOn | 10/10 | 키보드 Settings→위아래 스크롤 반복→[Gboard Advanced 선택](../../artifacts/gemma-baseline-20261130/androidworld/SystemWifiTurnOn/009.png) | 시스템 설정 미진입, 반복으로 예산 소진 |
| TurnOffWifiAndTurnOnBluetooth | 18/20 | Gboard Clipboard 스위치 반복→Advanced→Delete learned words and data→[삭제 확인창](../../artifacts/gemma-baseline-20261130/androidworld/TurnOffWifiAndTurnOnBluetooth/017.png)에서 STOP | 목표와 무관한 경로·설정 변경·복구 실패. 실제 삭제 완료 증거는 없음 |

종료 분류는 **빈 관측 중단 5개 + 예산 소진 4개 + DONE 2개 + STOP 1개 = 12개**다. 태스크 초기화 예외로 제외된 사례는 없다.

## 화면/트리 불일치의 구체적 근거

밝기 태스크 [007 JSON](../../artifacts/gemma-baseline-20261130/androidworld/SystemBrightnessMax/007.json)에서 모델 출력은 `["CLICK","t3"]`, t3의 label은 `Preferences`, 요소는 `w0n8`이다.

- 기록된 클릭 영역: `[left=0, top=500, right=1080, bottom=652]`.
- 실행 좌표: `(540,576)`. 계산은 기록된 영역의 정확한 중심이다.
- [같은 007 PNG](../../artifacts/gemma-baseline-20261130/androidworld/SystemBrightnessMax/007.png)에는 Languages가 이 높이에 있고 Preferences 글자는 약 y=800에 있다. 트리에 기록된 Preferences 텍스트 영역은 y=542–610이다.
- [008 PNG](../../artifacts/gemma-baseline-20261130/androidworld/SystemBrightnessMax/008.png)는 Languages 페이지다. 의도와 다른 메뉴가 실제로 열렸다는 후속 증거다.

따라서 모델이 Preferences를 골랐다는 이유만으로 Languages 진입까지 모델 탓으로 돌릴 수 없다. 다만 Preferences 자체도 밝기 목표와 무관하므로 모델의 경로 선택 오류 역시 남는다.

상류 컨트롤러는 픽셀이 들어 있는 timestep에 별도로 얻은 접근성 forest를 추가한다([controller](../../benchmarks/vendor/android_world/android_world/env/android_world_controller.py)). 안정화는 트리가 여러 차례 같은지만 비교한다([interface](../../benchmarks/vendor/android_world/android_world/env/interface.py)). Java 호스트 어댑터는 별도 검증 없이 `consistency="COHERENT"`를 부여한다([BenchmarkPrompt](../../benchmarks/java/com/causalityflinger/agent/BenchmarkPrompt.java)). 이 경로에는 화면·트리·입력의 동일 generation 보장이 없다.

픽셀과 트리의 수집 시차, 스크롤/접힌 툴바 애니메이션, 접근성 캐시 갱신 중 어느 지점이 이 불일치를 만들었는지는 저장된 시각/원본 forest만으로 확정할 수 없다. 원본 forest와 수집 시각을 저장하지 않았으므로 상류 수집 문제와 window 선택 문제의 정확한 비중도 미확정이다.

빈 관측 5개 중 4개는 로고/흰 전환 화면이지만 **Photos 004는 실제 안내 UI가 보인다**. 모든 빈 관측을 단순 로딩으로 단정하면 이 사례를 놓친다. 창별 노드 수·active/focused 상태·선택/제외 이유를 기록해야 한다.

## 무엇을 어디부터 고칠 것인가

| 우선순위 | 수정 위치 | 구체적인 변경 | 확인 기준 |
| --- | --- | --- | --- |
| P0: 관측 일관성 | [gemma_policy.py](../../benchmarks/gemma_policy.py), [호스트 Java DTO 변환](../../benchmarks/java/com/causalityflinger/agent/BenchmarkPrompt.java), runner 관측/실행 경계 | 원본 forest·창 metadata·frame/tree 수집시각·관측 generation을 저장. `COHERENT`를 검증 결과로만 지정. 입력 직전 앱/창/요소 fingerprint·bbox를 재검증하고 변경됐으면 다시 관측·계획 | 모델 없는 스크롤→대상 클릭 검사에서 화면의 의도한 항목이 열림. 오래된 bbox로 실행하지 않고 명시적으로 재관측 |
| P0: 행동 계약 확장 | [LocalPrompt.java](../../system_app/src/com/causalityflinger/agent/LocalPrompt.java), [StepDecision.java](../../system_app/src/com/causalityflinger/agent/StepDecision.java), [runner](../../benchmarks/run_gemma_benchmarks.py) | `OPEN_APP`, `BACK`, `HOME`, `WAIT`, `TYPE_TEXT`, 일반 swipe/drag·range 조작을 schema·parser·capability·executor 전체에 연결. 앱 목록은 실행 환경에서 얻고 목표/정답 oracle에서 가져오지 않음 | 홈→목표 앱→문자 입력→뒤로 복구를 스크립트로 검증. 벤치마크의 정상 JSONAction 범위와 정책 범위를 명시 |
| P0: 빈 관측 복구 | LocalPrompt의 capability 검사, runner의 `done=True` 기본값 | 일시적 빈 관측은 bounded 재수집/WAIT로 처리. 수집 실패·모델 오류·지원 불가·DONE/STOP을 구분. 대기/재시도 예산·소요 시간도 기록 | 시작 화면 한 번으로 episode가 끝나지 않고, 지속 실패 때만 분류된 사유로 종료 |
| P1: 관측 의미 보존 | gemma_policy의 active/IME 병합과 LocalPrompt의 targets 생성 | target별 owner package/window/role, editable·checkable·range 상태와 계층·페이지 문맥을 보존. 일반 버튼에 CHECKED/UNCHECKED를 무조건 적용하는 표현도 구분 | Gboard Settings가 시스템 Settings로 오인되지 않음. 현재 modal/IME가 앱 목록과 구분됨 |
| P1: 진행·완료 검증 | runner 및 이후 제품 PromptExecutionService | 클릭도 전후 변화·입력 ACK·앱/창 변경을 기록. 같은 상태/행동 반복과 상하 왕복 감지, 다른 경로로 복구. DONE에 관측 가능한 완료 근거를 요구 | 잘못된 앱에서 DONE하면 근거 부족을 표시하고 복구. 공식 oracle은 독립 채점에만 쓰고 agent에 정답으로 주지 않음 |
| P2: 모델/형식 비교 | [추론 서버](../../benchmarks/serve_gemma_nvidia.py), 별도 train/dev 실험 설정 | 첫 생성 제약 on/off, 같은 관측/행동 범위에서 Gemma와 다른 모델을 각각 비교. 모델별 계획/grounding/완료/형식 오류를 분리 | 동일 조건 비교로 모델 효과를 측정. 이번 12개 결과를 프롬프트 튜닝용으로 반복 소비하지 않음 |

제품은 현재 앱 안에서의 조작을 중심으로 구현돼 있다. 호스트 benchmark runner는 제품 Bridge/PromptExecutionService를 실행하지 않는다. 따라서 위에서 확인된 호스트의 `COHERENT` 표기나 대기 처리 문제가 실물 Bridge에도 동일하게 존재한다고 단정하지 않는다. 행동 확장은 Java 정책과 제품 실행 경로에도 각각 연결해야 실물에서 쓸 수 있다.

연락처/노트 작성에는 안정적인 텍스트 입력이, 밝기에는 slider/range 조작이 필요하다. 그러나 이 실행은 해당 목표 화면까지 도달하지 못했으므로 이 기능들이 각 태스크의 실제 첫 실패 원인이었다고 주장하지 않는다. 타이머는 숫자 키패드 클릭으로도 입력 가능한 구현이 있으므로 TYPE_TEXT 부재만으로 불가능하다고 단정하지 않는다.

## 원인에서 제외하거나 아직 단정할 수 없는 것

- 89개 관측의 node truncation은 0회, 프롬프트 target 생략도 0개였다. 이번 실패를 128 node 제한 탓으로 설명할 근거는 없다. 반면 target별 의미 metadata를 버리는 문제는 실제 Settings 혼동과 연결된다.
- 5개 `CAPABILITY_MISMATCH`는 모델 생성 이전의 관측/정책 컴파일 단계다. 나머지 84단계는 최종 파싱에 성공했다. 유효 World 로그에는 추론 OOM/timeout/kernel 예외가 보이지 않는다. 양자화·GPU 속도가 0점의 직접 원인이라는 근거는 없다.
- 프롬프트 prefill 길이는 기록된 생성 기준 672–1746 token이었다(최대 context 2048, 출력 48). context 초과 오류는 관찰하지 못했다.
- 전체 69개 클릭에서 alias→기록 bbox 중심→실행 좌표가 일치한다. 이것은 계산 검증이지 최신 화면에서 목표 요소가 입력을 받았다는 검증은 아니다. 단계별 입력 ACK/수신 로그가 없어 모든 잘못된 탭의 세부 원인을 소급 확정할 수 없다.
- 앞선 무효 진단 시도의 regex provider/스냅샷 문제는 유효 실행 전에 수정됐고 이 점수에 포함되지 않았다. 외부 실행 래퍼의 종료 코드 143은 12개 공식 평가와 completed 요약 저장 뒤 발생해 0/12의 원인으로 볼 근거가 없다.
- 공식 goal 점수 자체가 12개 모두 0이다. DONE 채점 규칙을 바꾸거나 step budget만 늘리는 것으로 성공 결과가 생기지 않는다.

## 모델과 시스템을 분리해 검증하는 순서

1. train/dev 또는 별도 합성 fixture에서 모델 없이 앱 실행·대기·스크롤 후 요소 클릭·문자 입력·뒤로·slider를 검증한다. 입력 전달과 관측 일관성을 먼저 확인한다.
2. 같은 Gemma를 유지하고 행동 범위, 관측 metadata, 복구 루프를 각각 분리해 비교한다. 홈 시작/공식 채점 조건을 유지한다. 앱을 미리 열어 주는 실험은 앱 내부 조작 진단으로 별도 표기한다.
3. 정리된 동일 인터페이스에서 모델을 비교한다. 완료 판정과 형식 오류를 별도 지표로 남긴다. 공식 task oracle/정답 데이터는 모델 입력에 넣지 않는다.
4. 새 실험 출력 경로·설정·seed를 고정하고 원래 baseline을 보존한다. 학습/개발 세트에서 설계를 정한 뒤 고정 평가 세트로 최종 확인한다.
