# GUI benchmark 실행 환경

AndroidWorld와 AndroidControl을 현재 프로젝트와 분리된 데이터·에뮬레이터 환경으로 준비한다.
실물 Pixel/AOSP 이미지나 기존 빌드 캐시를 재설치하지 않는다.

후속 [Gemma 실제 벤치마크 결과](gemma-benchmark-results.md)에서는 서버 GPU 7에서 모델을 연결해 고정 부분집합을 평가했다.
이 문서의 아래 설치 검증 결과는 모델 연결 이전 환경 검사 기록이다.

## 구성

| 구성 | 위치·설정 |
| --- | --- |
| AndroidWorld upstream | `benchmarks/vendor/android_world`, commit `55ddaf5edc6f6c25673aed343907d5b9dca66f84` |
| Python | `benchmarks/.venv`, CPython 3.11.14 |
| 의존성 고정 | `benchmarks/requirements.lock` |
| 공식 데이터 객체 고정 | `config/androidcontrol-objects.json` — GCS generation·크기·MD5·CRC32C |
| 실행 컨테이너 | `causality-androidworld`, KVM 장치·CPU 8개·메모리 12GiB, 호스트 포트 공개 없음 |
| 기준 AVD | `AndroidWorldAvd`, Pixel 6 / Android 13 API 33 / Google APIs x86_64 / image revision 17 |
| AVD·SDK 이미지·앱 캐시 | `benchmarks/runtime/` |
| AndroidControl | `benchmarks/data/androidcontrol` → `config/gui-benchmarks.json`의 dataset_cache |
| 현재 데이터 캐시 | `/var/tmp/causalityflinger-benchmarks-1024/androidcontrol` |
| 결과 | `artifacts/gui-benchmarks/` |

설치 도구는 Docker·KVM과 `config/gui-benchmarks.json`에 지정한 현재 서버의 로컬 SDK 빌더 이미지를 전제로 한다.
새 서버에서는 이 이미지와 `/dev/kvm`을 먼저 준비해야 한다.
Python은 프로젝트 전용이며 호스트 기본 Python을 교체하지 않는다.
상위 의존성 목록 외에 필요한 Pillow·Matplotlib과 컨테이너의 OpenCV/미디어 라이브러리도 setup에 포함한다.
AndroidControl의 대용량 파일은 여유가 있는 별도 파일시스템의 캐시에 저장한다.
이 위치는 재다운로드 가능한 캐시이므로 보관 정책에 맞게 config에서 변경할 수 있다.
코드·재현 설정과 캐시/가상환경/외부 vendor는 `benchmarks/.gitignore`로 구분한다.

## 설치·재현

```bash
# 프로젝트 루트에서, 컨테이너·의존성·SDK·AVD·공식 앱 초기화·동작 검증
python3 scripts/setup-gui-benchmarks.py

# 공식 데이터 20개 shard 전체. 중단 시 같은 명령으로 이어받는다.
python3 scripts/gui-benchmarks.py exec -- python scripts/download-androidcontrol.py --workers 8 --engine aria2

# 또는 새 환경을 구성하면서 데이터도 함께 받기
python3 scripts/setup-gui-benchmarks.py --download-shards 20
```

기존 정상 setup 결과가 있으면 앱 초기화를 반복하지 않는다.
벤치마크 앱을 새로 초기화해야 할 때만 `--reset-apps`를 사용한다.
이는 전용 에뮬레이터의 앱 데이터에 적용되며 실물 휴대전화를 대상으로 하지 않는다.
컨테이너 이름은 프로젝트 label을 확인한 뒤 사용하며, 다른 컨테이너를 교체하지 않는다.

공식 앱 snapshot 경로 `/data/data/android_world/snapshots`가 재부팅 뒤 사라지는 현상을 후속 평가에서 확인했다.
setup은 이제 앱 24개의 snapshot을 `benchmarks/runtime/app-snapshots.tar`와 SHA-256 manifest로 호스트에 보관한다.
`gui-benchmarks.py start`는 API 33 확인 후 필요한 snapshot을 공식 경로에 복원한다.
실제 평가기는 누락된 snapshot이 있으면 채점을 시작하기 전에 중단한다.
기존 캐시가 없고 snapshot이 빠졌다면 한 번 `--reset-apps`로 초기화해 캐시를 만든다.

다운로더는 공식 객체 generation·크기·MD5와 split 파일을 저장하고 각 완료 파일의 무결성을 확인한다.
설정에 고정한 generation을 명시해 받으므로 나중에 같은 이름의 객체가 바뀌어도 자동으로 다른 버전과 섞지 않는다.
`.part`를 이어받고, 캐시 lock으로 동시에 두 다운로드가 같은 파일에 쓰지 않도록 한다.
전용 컨테이너의 aria2는 파일당 최대 4개 연결로 받은 부분을 유지하면서 나머지 구간을 병렬로 받는다.
분할 다운로드의 `.part.aria2` 제어 파일을 보존해야 한다. 미완료 파일의 논리적 크기는 진행률이 아니다.
호스트에서도 `python3 scripts/download-androidcontrol.py --workers 12`로 실행할 수 있지만,
aria2로 시작한 미완료 파일은 같은 aria2 방식으로 재개해야 한다.
전체 캐시에 필요한 공간 외에 10GiB 여유를 확인한다. 일부만 필요하면 `--shards 1`처럼 지정할 수 있다.
확인되지 않은 `.part` 파일은 평가 입력으로 사용하지 않는다.

## 시작·상태·종료

```bash
python3 scripts/gui-benchmarks.py start
python3 scripts/gui-benchmarks.py status
python3 scripts/gui-benchmarks.py stop
```

모든 AndroidWorld 명령은 이 컨테이너 안에서 실행한다.
컨테이너 내부의 `emulator-5554`와 gRPC 8554를 사용하므로 기존 서버 ADB 및 SSH 경유 Pixel과 분리된다.
초기화 도구는 API 33임을 확인한 뒤 실행한다. 호스트 포트를 공개하거나 개인 SSH 키를 컨테이너에 넣지 않는다.

```bash
python3 scripts/gui-benchmarks.py exec -- adb devices -l
python3 scripts/gui-benchmarks.py exec -- python -c \
  'from android_world import registry; print(len(registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)))'
```

## AndroidWorld 동작 검증

```bash
python3 scripts/gui-benchmarks.py exec -- python benchmarks/androidworld_smoke.py
```

이 검사는 **고정 시나리오를 사용하는 환경 검증**이며 LLM/agent 성능 점수가 아니다.
공식 접근성·스크린샷 경로를 읽고 `ClockStopWatchRunning`을 초기화한다.
시작 전 공식 evaluator가 실패(0)로, 실제로 Stopwatch/Start를 누른 뒤 성공(1)으로 판정하는지 확인한다.
입력 후 접근성 관측이 반영되기까지 최대 12초 동안 같은 공식 evaluator를 다시 읽는다. 추가 클릭으로 결과를 바꾸거나 evaluator 자체를 수정하지 않는다.
검사 후 태스크 teardown을 호출한다. 외부 유료 모델 API는 호출하지 않는다.

첫 환경 구성에서는 `--setup-apps`로 공식 setup 대상 24개 앱을 설치·초기화한다.
현재 image revision 17은 Contacts의 `Don’t allow` 버튼이 곡선 아포스트로피를 사용해 upstream의 직선 아포스트로피 검색과 다르다.
upstream 소스를 바꾸지 않고 `benchmarks/androidworld_app_checks.py`가 공식 ADB 도구와 동기 UI dump로 이 권한 창을 마무리한다.
Contacts 검색/추가 화면, OpenTracks 녹화 화면과 위치·Bluetooth·알림 권한을 확인하고 공식 앱 snapshot을 갱신한다.
초기화용 UI dump 중에는 공식 접근성 forwarder 앱을 잠시 중지하고, 완료 후 다시 활성화·연결한 뒤 agent I/O를 검사한다.
UIAutomation이 접근성 서비스를 일시 해제할 때 upstream forwarder의 polling thread가 null service context로 종료되는 충돌을 피하기 위한 순서다.
일반 benchmark 관측은 공식 접근성 forwarder 경로를 사용한다.
이 추가 검사는 `--check-bootstrap`으로 앱 전체를 재설치하지 않고 다시 수행할 수 있다.
앱 데이터 snapshot과 고정 날짜 등은 공식 코드의 동작이다. 이 setup을 현재 Pixel에 실행하지 않는다.
설치 여부와 특정 태스크의 smoke 통과가 모든 태스크의 호환성이나 agent 성공률을 뜻하지는 않는다.

기존 `run.py`의 제공 agent는 외부 모델 예제다. 현재 Pixel Gemma를 연결하는 agent 어댑터와
텍스트 입력/앱 실행 등의 제품 행동 범위 확장은 [적용 가능성 문서](gui-benchmark-feasibility.md)에 정리한 별도 작업이다.
모델 연결 전 환경 검증 결과를 우리 Gemma의 AndroidWorld 점수라고 보고하지 않는다.

## AndroidControl 읽기·내보내기

```bash
# 검증이 끝난 shard에서 공식 test split 5개 episode 파싱
benchmarks/.venv/bin/python benchmarks/androidcontrol_tools.py inspect \
  --split test --episodes 5

# 컨테이너에서도 같은 전용 환경·캐시로 실행 가능
python3 scripts/gui-benchmarks.py exec -- python benchmarks/androidcontrol_tools.py inspect \
  --split validation --episodes 5

# 고수준 지시 평가 입력 내보내기
benchmarks/.venv/bin/python benchmarks/androidcontrol_tools.py export \
  --split test --episodes 5 --instruction-level high \
  --output artifacts/gui-benchmarks/androidcontrol/test-inputs.jsonl
```

`high`는 전체 goal만 현재 instruction으로 제공하고, `low`는 공식 step instruction을 사용한다.
고수준 평가에 저수준 정답 지시를 섞지 않는다.
과거 행동은 데이터의 정답 이력이며 `ground_truth_teacher_forced`로 명시한다.
스크린샷/트리/행동/단계 지시 수와 이미지 크기를 검증한다.

내보낸 입력 JSONL에는 현재 정답 행동을 넣지 않는다. 정답은 별도 `*.labels.jsonl`로 저장한다.
현재 스크린샷은 옆의 `*.screenshots/<episode>/<step>.png`에 저장하며 입력의 `screenshot_path`는 JSONL 디렉터리 기준 상대 경로다.
과거 정답 행동과 현재 정답 label의 차이를 구분하여 평가 코드를 작성해야 한다.
좌표·요소의 동등성 규칙은 [원 논문](https://arxiv.org/html/2406.03679v1#A4.SS3)을 따라 별도로 연결해야 한다.
단순 입력 파싱 통과를 모델의 다음 행동 정확도나 실제 작업 성공률로 해석하지 않는다.
공식 split을 유지하며 test 표본을 보고 프롬프트를 반복 조정하는 누출을 피한다.

## 설치 검증 결과

2026-11-30 검증 완료. 기존 설치를 재사용하는 setup 재실행과 전용 컨테이너·AVD 완전 재시작을 확인했다.

| 검사 | 결과 |
| --- | --- |
| AndroidWorld | pinned upstream의 공식 태스크 116개 로드, setup 대상 앱 24개 설치 확인 |
| 실제 I/O | 접근성 요소·1080×2400 PNG 관측, `ClockStopWatchRunning` 공식 evaluator 0→1 통과 |
| 초기화·재시작 | Contacts/OpenTracks 초기 화면·권한·snapshot 확인, 재시작 후 동일 smoke 통과 |
| AndroidControl 전체 | 공식 shard 20개, 49,930,232,975 bytes(약 46.50GiB), 다운로드 시 MD5 검증 완료 |
| 공식 split | train 13,603 / validation 137 / test 1,543 episode, 서로 겹치지 않음 |
| 파싱 표본 | test 5 episode/25 step, validation 5/13, train 저수준 2/7 통과 |
| 내보내기 | 고수준 test 25 step·저수준 train 7 step, PNG 연결·현재 정답 파일 분리 확인 |
| 의존성 | Python 패키지 121개 호환성 검사 통과, requirements lock 보존 |

설치 중 Contacts 버튼 표기와 UIAutomation/forwarder 충돌을 발견해 setup 순서를 보완했고, 수정 후 setup 재실행과 재시작 검사를 통과했다.
실물 Pixel 및 기존 AOSP 빌드 캐시는 유지했다. 외부 모델 API는 호출하지 않았다.
**이 설치 검증 시점에는 Gemma 성능 평가를 실행하지 않았다.** 후속 부분집합 평가는 [실측 결과](gemma-benchmark-results.md)에 있으며, 전체 116개 태스크 suite는 미실행이다.

최종 설치 증거를 다시 확인하려면, setup·재시작·표본 파싱/내보내기 결과가 있는 상태에서 다음 명령을 쓴다.

```bash
python3 scripts/validate-gui-benchmarks.py
```

이 명령은 데이터의 고정 버전·크기·다운로드 MD5 영수증, split 겹침, 입력/정답 분리, 설치 앱·공식 smoke 기록,
현재 API·태스크 registry·의존성을 확인해 전체 설치 기록을 만든다. 데이터 20개 파일을 매번 다시 해시하거나 모델 점수를 계산하지 않는다.

- [전체 설치·검증 기록](../../artifacts/gui-benchmarks/validation.json)
- [AndroidWorld 환경 smoke](../../artifacts/gui-benchmarks/androidworld/validation.json)
- [AndroidControl 파싱 검사](../../artifacts/gui-benchmarks/androidcontrol/test-validation.json)
- [적용 가능성·남은 agent 연결](gui-benchmark-feasibility.md)
- [현재 agent 실패 진단](navigation-diagnosis.md) · [문서 목차](../README.md)
