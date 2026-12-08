> 이 문서의 명령은 저장소 루트에서 실행합니다. 기존 환경·실행 기록을 옮긴 운영 가이드이며, 새 서비스 인터페이스의 구현 완료를 뜻하지 않습니다.

## GUI 및 입력 계층의 입출력 로그

`android-15.0.0_r1` 소스에 `CausalityGUI` 태그로 켜고 끌 수 있는 로그를 추가했습니다.
20개 계층의 55개 경계를 계측합니다. 전체 경계 목록은 `instrumentation/probes.json`,
소스 변경은 `instrumentation/patches/`의 5개 저장소별 패치에 있습니다.

| 계층 | 기록하는 경계 및 연결 정보 |
| --- | --- |
| InputReader | Linux 원시 이벤트 배치(type/code/value), 정규화한 터치·키 이벤트 ID |
| InputDispatcher | 원시/주입 입력, 실제 대상 PID·창·패키지·좌표, 앱 응답, 포커스·폐기 사유, 분할 이벤트의 부모/자식 ID |
| InputReceiver | 앱 측 수신·처리 완료, 입력의 실제 GPU 완료·표시 시간 보고 |
| ViewRoot | 입력 대기·전달·완료, 앱·창·좌표·포커스, 화면 배치/그리기 순회 |
| View | 실제 View의 터치 처리, 클릭·길게 누르기, resource/class/instance/위치·상태 |
| InputConnection | 조합·확정·삭제 API의 길이·커서 인자와 실제 반환값. 텍스트 내용은 제외 |
| TextView | 텍스트 변경 통지의 View ID, 길이와 변경 범위. 텍스트 내용은 제외 |
| Choreographer | 프레임 콜백 실행과 vsync ID |
| HWUI | 입력 ID → vsync/Surface 프레임, 그리기 생략 사유, 실제 swap 여부, 비동기 GPU 통계 |
| Skia | RenderNode 목록의 그리기 |
| Surface | 화면 버퍼 제출과 프레임 번호 |
| BufferQueue | 버퍼 제출·획득; 큐 ID와 프레임 번호 |
| SurfaceControl | 버퍼 설정과 트랜잭션 제출; 버퍼·프레임·트랜잭션 ID |
| SurfaceFlinger | 트랜잭션·병합 ID, 실제 latch 버퍼, 합성 결정, present fence의 지원·유효·완료 상태 |
| RenderEngine | 합성할 버퍼 목록과 GPU 작업 제출 결과/fence |
| WindowManager | 창 크기 재협상과 화면 배치 트랜잭션 |
| WMShell | 태스크 등장과 정보 변경 |
| SystemUI | 알림 패널의 터치 전달과 자식 화면 그리기 |
| Launcher | 홈 화면의 터치 전달과 그리기 |
| Settings | 설정 홈 및 하위 Activity의 터치 전달 |

각 경계에서 `phase=IN`과 `phase=OUT`을 같은 `span`으로 기록합니다.
관련 값은 `phase=DATA`에 추가됩니다. 공통 필드는 `schema`, `layer`, `op`,
`mono_ns`, `pid`, `tid`, `id_kind`, `id`, `aux`, `out_known`, `out_id`,
`result_known`, `result`, `duration_ns`입니다. `id_kind`에 따라 ID의 의미가 달라집니다.
`result_known=0`은 결과를 명시적으로 기록하지 않은 경로이며 성공으로 해석하지 않습니다.
Java의 음수 입력 ID와 네이티브의 양수 입력 ID는 같은 32비트 값을 뜻할 수 있습니다.
분석기는 이 차이를 정규화합니다.

기본값은 로그 꺼짐입니다. 켰을 때는 원시 키 코드와 터치 좌표도 남습니다.
별도 테스트 에뮬레이터에서 로그를 켜고 보는 명령은 다음과 같습니다.

```bash
docker exec causality-aosp-trace adb -s emulator-5556 shell setprop log.tag.CausalityGUI D
docker exec causality-aosp-trace adb -s emulator-5556 logcat -v threadtime -s CausalityGUI:I '*:S'
# 로그 끄기
docker exec causality-aosp-trace adb -s emulator-5556 shell setprop log.tag.CausalityGUI S
```

로그를 켠 상태의 시간에는 로그 기록 비용이 포함됩니다. `RenderEngine OUT`은 CPU의
GPU 작업 제출 경계이고, GPU 완료나 디스플레이 표시 완료를 뜻하지 않습니다.
GPU 완료 시각은 `HWUI.surfaceStats`의 `gpu_completed_known=1`, 표시 완료 시각은
`SurfaceFlinger.presentFence`의 `present_time_known=1` 또는 실제
`InputReceiver.reportTimeline` 보고로 구분합니다. 미지원·pending 값을 완료 시각으로
해석하지 않습니다. 화면 픽셀 전체는 프레임워크 로그에 기록하지 않습니다.

### 빌드와 재현 테스트

이미 계측된 현재 소스는 기존 증분 빌드 명령을 그대로 사용합니다. `clean`은 실행하지 않습니다.

```bash
bash scripts/start-aosp-build.sh emulator
# artifacts/aosp-build-status.json이 complete / returncode 0이 된 뒤:
bash scripts/start-trace-emulator.sh
# 최초 한 번, 테스트 앱 빌드
docker run --rm -v "$PWD:/workspaces/CausalityFlinger" -w /workspaces/CausalityFlinger \
  "$(cat aosp-cache/builder-image.txt)" bash scripts/build-trace-probe.sh
# 호스트에서 실행. 자체 ADB 서버의 emulator-5556만 사용합니다.
python3 scripts/test-gui-trace.py
```

테스트 에뮬레이터 `causality-aosp-trace`는 Pixel 8 Pro 화면 크기와 밀도를 사용합니다.
성공한 빌드 이미지를 `aosp-runtime/images/`로 복사한 뒤 읽기 전용으로 연결하고,
빌드 출력도 읽기 전용으로 연결합니다. 사용자 데이터는 `aosp-runtime/data/`에 분리됩니다.
빌드 진행 중이거나 소스보다 오래된 이미지이면 시작을 거부합니다.
실행 중인 기존 Google APIs 에뮬레이터와는 별도입니다.
코드 재빌드 후에는 `docker stop causality-aosp-trace`로 테스트 에뮬레이터를 멈춘 뒤
시작 스크립트를 다시 실행해 새 이미지를 복사합니다. 테스트는 소스 해시와 성공한
빌드 기록을 비교해 이전 이미지에 대한 실행을 거부합니다.

테스트는 장치의 실제 입력 축 범위를 조사하고 `sendevent`로 Linux 입력 장치에
터치·키를 넣습니다. 별도로 `adb shell input tap/swipe`도 실행해 InputReader를 우회하는
주입 경로와 실패 결과를 검사합니다. 두 입력 경로를 구분합니다.
네이티브 View 앱의 화면 카운터 변화, 홈·알림 패널·설정 조작, 각 계층의 IN/OUT 쌍,
입력 ID의 앱 전달/처리 응답, 입력 → HWUI 프레임, 트랜잭션 및 버퍼 연결을 검사합니다.
합성 경로를 확실히 실행하기 위해 테스트 동안 해당 AVD에서만 클라이언트 합성을
강제하고 종료 시 해제합니다. 로그는 테스트 후 꺼집니다.

결과는 `artifacts/gui-trace/`에 남습니다.

- `report.json`: 통과 여부, 계층/작업별 IN/OUT 쌍 수, ID 연결, 관측하지 못한 경계
- `metadata.json`: 실제 빌드 fingerprint, 입력 장치, 화면 카운터, 로그 토글 및 프로세스 상태
- `logcat.txt`: 분석에 사용한 원본 구조화 로그
- `layers/*.log`: 20개 계층별로 나눈 원본 로그
- `image-provenance.json`: 성공한 빌드 기록과 계측 소스 SHA-256
- `probe.png`, `launcher.png`, `systemui.png`, `settings.png`: 테스트 화면
- `crash-log.txt`, `emulator.log`: 오류 확인 자료
- `surfaceflinger.txt`: 실제 합성 서비스의 기능/설정 덤프
- `pipeline-report.json`: 같은 입력의 성공 swap → 트랜잭션 → latch 버퍼 → RenderEngine 연결
- `agent-feedback-report.json`: 행동별 입력·렌더링·UI 후조건 및 실패 사례 검사
- `actions/ACTION_ID/`: 행동별 원본 로그, 전후 PNG/XML/포커스, `feedback.json`

캡처를 켜고 끄는 시점에 걸친 미완성 쌍은 별도로 보고하고 통과 수에 포함하지 않습니다.
한 작업의 실행 로그가 있다는 사실만으로 다른 작업까지 검증했다고 처리하지 않으며,
실행되지 않은 경계는 `operations_not_observed`에 나열합니다.

```bash
python3 scripts/analyze-gui-trace.py artifacts/gui-trace/logcat.txt \
  --metadata artifacts/gui-trace/metadata.json --output artifacts/gui-trace/scope-report.json
python3 scripts/analyze-gui-pipeline.py artifacts/gui-trace/logcat.txt \
  --output artifacts/gui-trace/pipeline-report.json
python3 -m unittest discover -s tests -p 'test_gui*.py' -v
python3 scripts/export-gui-patches.py
python3 scripts/instrument-gui.py --verify
```

수정 전의 깨끗한 **동일 태그**에 다시 적용할 때는 저장소별 패치를 적용하거나
`python3 scripts/instrument-gui.py`를 한 번 실행합니다. 이 스크립트는 고정된 소스 경로를
사용하며, 패치 체크섬·기준 Git commit·전체 저장소의 적용 가능 여부를 먼저 검사합니다.
기존 수정과 충돌하거나 이미 계측된 소스이면 적용을 거부합니다.
다른 Android 태그나 실물용 빌드에는 해당 버전의 코드에 맞춰 이식·재검증해야 합니다.

### 1차 GUI 검증 기록

38개 경계였던 첫 계측 이미지를 별도 에뮬레이터에서 부팅한 뒤 실행 테스트를 통과했습니다.
이 버전의 원본 기록은 `artifacts/gui-trace-v1/`에 보존했습니다.
빌드 출력과 홈 캐시의 설정을 유지했으며 `clean`은 실행하지 않았습니다.

| 검사 | 결과 |
| --- | --- |
| 계층별 IN/OUT 관측 | 17/17개 계층 |
| 계측 경계 실행 | 38개 중 37개 |
| 수집한 로그 | 15,802행, IN/OUT 6,223쌍 |
| 짝 없는 IN/OUT, 잘못된 시간값 | 모두 0건 |
| 원시 터치·키 → 앱 → 처리 응답 | 입력 ID 연결 통과 |
| 실제 화면 카운터 | 시작 0 → 터치 1 → 키 입력 2 |
| 입력 ID → HWUI vsync ID | 연결 확인 |
| SurfaceControl → SurfaceFlinger | 트랜잭션 ID 641개 연결 |
| BufferQueue 제출 → 획득 | 큐 ID/프레임 번호 464개 연결 |
| 기본 꺼짐 / 다시 끄기 | 두 경우 모두 새 로그 0건 |
| 시스템 프로세스 재시작 / 충돌 | 모두 0건 |
| 로그 도우미·분석기 테스트 | 8개 통과 |

이 에뮬레이터는 `PresentFences=false`로 보고합니다.
따라서 `InputReceiver.reportTimeline` 경계는 실행 로그가 없으며 **실제 화면 표시 완료
시각은 미검증**입니다. 해당 경계가 실행됐다고 처리하거나 CPU 작업 제출 시각을
표시 완료 시각으로 바꾸어 기록하지 않습니다. 이 제한은 `report.json`과
`surfaceflinger.txt`에서 확인할 수 있습니다.

계측 빌드 후에도 기존 캐시 표본인 네이티브 오브젝트 500개와 Java JAR 100개의
크기·수정 시각·inode가 모두 유지됐습니다. 기록은
`artifacts/gui-trace/cache-preservation.json`에 있습니다.
테스트가 끝난 에뮬레이터는 실행 중이며, 상세 로그는 꺼 둔 상태입니다.

### 에이전트용 단계별 보강

`instrumentation/pipeline-audit.json`은 입력 생성부터 결과 관찰까지 30단계를 소스와
대조한 감사표입니다. 소스 검토와 실제 실행 검증을 구분하며, 커널/하드웨어·toolkit별
가상 요소·실제 표시 완료 등 남은 한계도 단계마다 명시합니다.

`scripts/gui-agent-feedback.py`는 행동마다 독립적인 `action_id`를 부여하고 같은 기기
단조 시계의 BEGIN/END 표식과 입력 종류·좌표·디스플레이를 대조합니다. Android 전체에
action ID를 전달하는 기능은 아니며, 외부 동시 입력을 완전히 배제할 수 없습니다.
자체 수집기의 동작은 기기별 잠금으로 직렬화하고 모호하거나 누락된 후보를 보고합니다.

```bash
python3 scripts/gui-agent-feedback.py tap --x 672 --y 1496 \
  --expected-package com.example.guitraceprobe --expected-content-desc counter=3
```

피드백은 입력 도착·ACK·처리 여부, 그리기 시도, 실제 성공 swap, 전후 화면/접근성 변화,
포커스 변화와 명시한 UI 후조건을 별개 필드로 제공합니다. text와 content-desc를 함께
요청하면 같은 패키지의 같은 요소에서 둘 다 일치해야 합니다. 기본 디스플레이만
관찰하며 다른 디스플레이에 보낸 입력을 기본 화면으로 성공 판정하지 않습니다.
후속 접근성 트리 두 표본이 같다는 사실은 앱의 백그라운드 작업 완료를 뜻하지 않습니다.

테스트 앱의 Apply 버튼은 실제 EditText의 public InputConnection API를 직접 호출해
조합·확정·삭제를 검사합니다. 실행 중인 소프트 키보드 서비스의 IPC를 검증했다고
해석하면 안 됩니다. 프레임워크의 View 로그도 super를 호출하지 않는 커스텀 View,
Compose 가상 요소, WebView DOM, Flutter 위젯의 의미상 타깃을 모두 식별하지는 않습니다.


### 2차 실제 검증 결과: 에이전트 피드백

2026-11-23 실행에서 AOSP 빌드와 실행 검증을 통과했습니다.
20/20개 계층, 55개 경계 중 53개에서 43,167행과 IN/OUT 14,187쌍을 수집했습니다.
짝 없는 IN/OUT과 잘못된 시간값은 0건입니다. 도우미·분석기 검사 27개와
행동별 검사 12개가 통과했고 시스템 프로세스 재시작·충돌은 0건입니다.

동일 입력 15개를 앱 수신/응답 → HWUI 성공 swap → SurfaceControl/SF 트랜잭션 →
실제 latch 버퍼 → 해당 합성의 RenderEngine 입력까지 연결했습니다.
이 15개는 앱 버퍼 acquire/GPU 통계 시각도 확인됐습니다. 실제 디스플레이 완료는
`PresentFences=false`여서 확인하지 못했습니다. 두 완료 개념은 별도로 보고합니다.

다음 표의 관측 여부는 각 경계의 실행 근거이며, 모든 조건·모든 오류 분기 또는
모든 경계가 동일한 터치 한 번에서 실행됐다는 뜻은 아닙니다.
동일 입력 연결은 `pipeline-report.json`, 행동별 결과는 `agent-feedback-report.json`,
아래 30단계의 결과는 `step-by-step-report.json`에 있습니다.

| 순서 | 점검한 단계 | 이번 실행 근거 |
| --- | --- | --- |
| 1 | 에이전트 명령과 관찰 구간 | 실행 확인 |
| 2 | ADB/API 입력 주입 | 로그 발생 확인 |
| 3 | 물리 센서·커널 입력과 evdev 진입 | 가상 evdev 경계 확인; 실물 센서·IRQ 미계측 |
| 4 | InputReader 원시 배치와 정규화 | 로그 발생 확인 |
| 5 | 정책 처리·폐기 | 로그 발생 확인 |
| 6 | 여러 대상에 대한 포인터 분할과 ID 변경 | 소스·빌드 확인; 이번 실행 미관측 |
| 7 | 입력 대상 창의 실제 포커스 | 로그 발생 확인 |
| 8 | 선택한 채널과 대상에 실제 발행 | 로그 발생 확인 |
| 9 | 앱 채널 수신·처리 완료 응답 | 로그 발생 확인 |
| 10 | ViewRoot 입력 대기·전달 | 로그 발생 확인 |
| 11 | 실제 base View 터치 대상 | 로그 발생 확인 |
| 12 | 클릭·롱클릭의 의미 경계 | 로그 발생 확인 |
| 13 | 텍스트 입력·조합·삭제 | public API 직접 호출 확인; 실제 IME 서비스 IPC 미검증 |
| 14 | TextView 내용 변경 통지 | 로그 발생 확인 |
| 15 | UI 관찰과 접근성 의미 상태 | 실행 확인 |
| 16 | 창·태스크 및 시스템 앱 분기 | 로그 발생 확인 |
| 17 | 화면 갱신 순회와 프레임 스케줄링 | 로그 발생 확인 |
| 18 | HWUI 상태 동기화·그리기 가능 여부 | 로그 발생 확인 |
| 19 | HWUI·Skia 실제 그리기 | 로그 발생 확인 |
| 20 | swap/queue CPU 제출 결과 | 로그 발생 확인 |
| 21 | Surface와 BufferQueue 생산·소비 | 로그 발생 확인 |
| 22 | SurfaceControl 버퍼 설정과 트랜잭션 | 로그 발생 확인 |
| 23 | SurfaceFlinger 트랜잭션 수신 | 로그 발생 확인 |
| 24 | SurfaceFlinger 실제 latch 선택 | 로그 발생 확인 |
| 25 | SurfaceFlinger commit 및 CPU 합성 | 로그 발생 확인 |
| 26 | RenderEngine GPU 작업 제출 | 로그 발생 확인 |
| 27 | HWUI SurfaceStats GPU/acquire 콜백 | 비동기 GPU/acquire 통계 시각 확인 |
| 28 | 입력 지연 timeline 보고 | 환경 미지원으로 미관측 |
| 29 | HWC present fence 관측 | 지원 여부·fence 상태 확인; 실제 표시 완료 시각 미지원 |
| 30 | 스크린샷·후조건으로 자동화 결과 검증 | 실행 확인 |

대화상자 열기/닫기에서는 실제 포커스 변경과 기대한 UI 상태를 함께 확인했습니다.
입력이 처리되고 버퍼가 제출돼도 잘못된 UI 후조건은 `false`, 존재하지 않는
디스플레이의 입력은 미도달/실패로 보고했습니다. 여러 창에 걸친 포인터 분할은
부모/자식 ID 계측과 분석기 검사를 추가했지만 이번 단일 포인터 실행에서는
해당 C++ 분기가 호출되지 않았습니다.

네이티브 오브젝트 500개와 Java JAR 100개 캐시 표본은 새 빌드·실행 이후에도
크기·수정 시각·inode가 모두 유지됐고 빌드 환경 설정도 같습니다.
새 이미지와 현재 소스 해시가 일치하며, 테스트 에뮬레이터의 빌드 출력은 읽기 전용입니다.
상세 로그는 테스트 후 꺼 둡니다.

```bash
python3 scripts/report-gui-audit.py
```
