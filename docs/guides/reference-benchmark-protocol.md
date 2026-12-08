# 공개 레퍼런스 벤치마크 평가

현재 실행: [전체 10조건 진행 보고서](../../artifacts/reference-protocol-20261203/report.md). 기존 [자체 프로토콜 실행](../../artifacts/vision-matrix-v2-20261203/)은 원본 파일과 실행 소스를 보존하고 종료했다. 두 실행의 예측을 섞지 않는다.

## 선택한 기준과 논문에 쓸 수 있는 주장

| 평가 | 실행 기준 | 보고할 때의 표현 |
| --- | --- | --- |
| AndroidWorld | 공식 commit의 `suite_utils.run`과 `process_episodes` 직접 호출 | 공식 AndroidWorld 환경·실행기·평가기에서 자체 에이전트를 평가 |
| AndroidControl | InfiGUI-R1 논문 저자가 공개한 전처리 test set과 평가 함수 그대로 사용 | AndroidControl을 InfiGUI-R1 공개 평가 프로토콜로 평가 |

**AndroidControl 원본 논문의 비공개 SeqIO 프로토콜과 완전히 동일하다고 주장하지 않는다.** Google 공개 TFRecord에는 원논문에서 종료 단계 생성에 사용하는 에피소드 성공/불가능 상태가 없다. 공식 저장소의 공개 내용도 README와 이미지이며 해당 SeqIO 전처리·scorer는 제공되지 않는다. 사용자가 추가 자료가 없으면 재현 가능한 기준을 정하도록 요청하여, 공개 데이터와 평가 코드가 함께 있는 InfiGUI-R1을 선택했다. 종료 정답을 임의로 만들지 않는다.

[원본 AndroidControl 논문 C.2/D.1/D.3](https://arxiv.org/html/2406.03679v1) · [Google 공개 데이터 설명](https://github.com/google-research/google-research/tree/master/android_control) · [InfiGUI-R1 논문](https://arxiv.org/abs/2504.14239) · [저자의 평가 안내](https://github.com/InfiXAI/InfiGUI-R1/blob/a4fca17809a4395ba1fe08d481bb82c790ea7236/eval/android_control/README.md)

## AndroidWorld

- 공식 AndroidWorld commit: `55ddaf5edc6f6c25673aed343907d5b9dca66f84`.
- Pixel 6 / Android 13 API 33, 기존 검증된 공식 앱과 앱 초기화 snapshot을 사용한다.
- 전체 116개 태스크, suite seed 30, 태스크당 인스턴스 1개. 공식 suite에서 생성한 원래 constructor 파라미터를 재사용하며 기존 예측은 재사용하지 않는다.
- 각 태스크의 공식 complexity 기반 행동 예산과 `start_on_home_screen`을 공식 실행기가 적용한다.
- 태스크 초기화, episode runner, oracle 평가, 성공 선언 조건, teardown, checkpoint 저장은 `suite_utils.run`이 수행한다. `IncrementalCheckpointer`의 원본 `.pkl.gz`도 저장한다.
- 모든 worker의 공식 metadata를 모아 `suite_utils.process_episodes`로 집계한다. 평가기 예외는 공식 NaN/제외 처리대로 두고 오류 수와 유효 trial 수를 함께 기록한다. 평가기 오류가 남으면 전체 유효 평가 완료로 취급하지 않는다.
- 화면·접근성 관측과 행동 정책은 자체 에이전트다. 이 에이전트의 성능을 공식 M3A 재현이나 모델 가중치만의 성능이라고 부르지 않는다. 모델의 완료 선언 즉시 종료하며 추가 완료 verifier는 없다.

에뮬레이터 4개를 독립 컨테이너에서 구동한다. CUDA 모델은 3개, LiteRT 모델은 1개를 사용한다. 태스크별 잠금으로 중복을 막고 공식 결과 전체를 합산한다. 동일 태스크에서 여러 시도 중 성공한 결과를 선택하지 않는다. 종료되지 못한 인프라 시도는 별도 보존한다.

[공식 실행·집계 코드](https://github.com/google-research/android_world/blob/55ddaf5edc6f6c25673aed343907d5b9dca66f84/android_world/suite_utils.py) · [프로젝트 연결 코드](../../benchmarks/run_world_reference.py)

## AndroidControl 공개 프로토콜

같은 테스트·모델·채점 함수에 접근성 정보만 추가한 조건은 [AndroidControl 접근성 입력 비교](androidcontrol-accessibility-comparison.md)에 기록한다.

- 참조 구현: InfiGUI-R1 commit `a4fca17809a4395ba1fe08d481bb82c790ea7236`.
- 저자가 배포한 [전처리 test set](https://huggingface.co/datasets/Reallm-Labs/android_control_test), revision `92bf0d54e371474bff2a94dd93f087ec6940b54d`.
- 배포 archive SHA256: `731037cf4f7e9a9f75ddf8cb58b4041e24118b785aaa4651d6d479d066d0f061`.
- 전체 test 1,543개 에피소드와 high/low 각각 8,444개 단계를 사용한다. 공식 Google test episode ID 집합과도 일치함을 확인했다. 임의 샘플링하지 않는다.
- 원본 Google forest에서 목표 bbox를 추정하는 자체 scorer를 제거하고, 배포 데이터의 `step_check_pams`를 평가에만 사용한다. 이 정답은 모델 요청에 포함되지 않는다.
- 입력은 screenshot only다. low-level에도 전체 goal을 함께 넣고, high/low 모두 저자가 제공한 이전 행동 전체를 사용한다. 현재 단계 정답을 history에 넣지 않는다. 참조 모델의 tool 설명과 action schema를 사용하며, 모델별 API 연결은 tool arguments JSON을 반환하도록 한다.
- 공개 reference의 raw 행동 공간을 따른다. `type`은 활성 입력 필드에 입력하는 행동이며, 임의로 클릭·Enter를 합치지 않는다. 원본 Google 논문의 fused type/terminate 전처리는 이 공개 프로토콜의 일부가 아니므로 추가하지 않는다.
- 저자가 배포한 `evaluate_android_control_action`을 수정 없이 호출한다. Type Match, Full Step SR, Grounding을 기록한다. 숫자 이름이 exact인 upstream 변수도 실제로는 아래의 relaxed 규칙을 포함한다.

[수정하지 않은 평가 함수](https://github.com/InfiXAI/InfiGUI-R1/blob/a4fca17809a4395ba1fe08d481bb82c790ea7236/eval/android_control/evaluate_android_control.py)의 규칙은 다음과 같다.

| 항목 | 공개 레퍼런스 규칙 |
| --- | --- |
| 클릭/길게 누르기 | 제공된 candidate bbox를 1.2배 확장해 포함 여부 검사. 또는 기준 좌표와 거리가 긴 변의 4% 이내인지 검사 |
| 텍스트/앱 이름 | 소문자화·양끝 공백 제거 후 부분 문자열 포함 여부 |
| 스와이프 | 시작·끝 좌표로 방향을 판단해 정답 방향과 비교 |
| 시스템 버튼·wait | 참조 함수의 버튼 및 행동 타입 규칙 적용 |
| 잘못된 출력 | 전체 단계 분모에 남겨 실패로 기록. Grounding의 분모는 upstream 코드의 parse 성공 시 click 집계 규칙을 유지 |

이 규칙은 엄격한 문자 일치나 실제 앱 실행 성공과 다르다. 큰 parent bbox나 부분 문자열 허용으로 점수가 높아질 수 있다. 점수를 읽을 때 해당 허용 오차를 공개해야 하며, 자체 stricter matcher로 바꾼 점수를 같은 이름으로 보고하지 않는다.

이미지 크기·좌표는 각 모델의 입력 변환과 함께 기록한다. 모델은 원래 선언한 화면 좌표를 출력하고, 참조 함수에서 pred/GT 모두 같은 기준으로 정규화한다. 원본 이미지 크기가 배포 metadata와 다른 경우 저자 코드와 같이 선언 크기로 resize한 뒤 입력한다. 모든 inference에서 실제 PNG 바이트와 해시를 기록한다.

## 공통 실행 조건과 한계

10조건: Gemma 4 E2B(전체 5.1B), Qwen3.5 0.8B/2B/4B 각각 Q4_K_M/Q6_K/Q8_0. 전체 파라미터 8B 초과 모델은 허용하지 않는다. 가중치·projector·모델 설정은 [설정 파일](../../config/gui-benchmark-standard.json)에 고정한다.

추론 GPU는 물리 6·7만 사용한다. Vulkan은 GPU 7만 노출한 전용 컨테이너에서 실행한다. emulator에는 NVIDIA 장치를 노출하지 않는다. 모델은 계속 메모리에 유지한다. generation은 context 8,192, 출력 256, temperature 0, top-k 1, top-p 1, seed 0, thinking off, constrained JSON이다. 이는 우리 에이전트의 조건이며 InfiGUI-R1 원래 모델·thinking·출력 길이 설정의 재현을 주장하지 않는다. GPU runtime의 자체 image-token limit과 image resize를 기록한다. 공개 프로토콜의 전체 history는 자르지 않으며 context 초과나 형식 오류는 실패로 남긴다.

과거 test 일부를 구현 점검에 쓴 이력을 공개한다. 한 seed의 결과로 모든 태스크 파라미터에서의 성능을 일반화하지 않는다. 다른 논문의 숫자와 비교할 때 데이터·metric뿐 아니라 screenshot/접근성 입력, prompting, reasoning, generation 조건을 함께 명시한다. 병렬 실행의 wall time은 독립 추론 지연시간 비교로 사용하지 않는다.

## 재현

```bash
python3 scripts/prepare-standard-reference.py
python3 scripts/gui-benchmarks.py exec -- python benchmarks/prepare_reference_control.py
python3 scripts/run-standard-matrix.py
python3 scripts/report-full-matrix.py --watch --config config/gui-benchmark-standard.json
```

처음 World suite를 연결하는 준비 과정은 실행 폴더 `common/world-ready.json`과 원래 공식 parameter pickle/manifest를 고정한다. 현재 실행에는 이미 검증된 캐시가 연결되어 있다. source/data/vendor SHA를 실행 전 검사하고 코드·설정을 `provenance/`에 보존한다. 이전 custom 결과는 [보존 검증](../../artifacts/reference-protocol-20261203/previous-run/preservation-verification.json)에 기록한다.

ADB 연결 장애 후에는 정상 채점된 World 결과와 Control 예측을 그대로 읽어 이어서 실행한다. ADB가 기기를 찾지 못해 채점하지 못한 World 시도의 로그와 공식 체크포인트는 `androidworld/transport-attempts/`에 옮겨 보존하고 해당 태스크를 다시 실행한다. 정상 채점 건수와 평가 오류 건수는 진행 보고서에 따로 표시한다.

2026-12-04 복구의 `--resume-adb-recovery` 옵션은 기존 실행에서 실행기와 복구 도구의 변경만 승인한다. 이전 실행기의 소스와 해시는 `adb-recovery/original-provenance/`에 남긴다. 평가 데이터, 모델 설정, 공식 실행 및 채점 코드는 동일하다. [기존 결과 보존 확인](../../artifacts/reference-protocol-20261203/adb-recovery/preservation-verification.json)

이후 `--resume-world-recovery`는 접근성 트리를 받지 못해 에피소드 초기화가 중단된 경우와 `SimpleSmsReplyMostRecent`의 받은편지함이 비어 초기화가 실패한 경우도 재시도한다. 각 태스크의 공식 초기화 전에만 에뮬레이터의 Wi-Fi 연결을 확인하고, 연결이 끊긴 경우 기존 테스트 네트워크에 다시 붙인다. 실행 중인 태스크의 Wi-Fi·비행기 모드나 SMS 데이터는 복구 도구가 바꾸지 않는다. 정상 채점된 태스크의 재시도는 포함하지 않는다. 이전 실행 코드와 보존 확인은 `world-recovery/`에 남긴다.

같은 복구 중 Gemma의 LiteRT가 GPU 접근을 잃은 시각 이후 저장된 AndroidControl 호출 9,430건을 확인했다. 해당 호출은 전부 런타임 예외로 끝났으며, 파일과 해시는 `world-recovery/gemma-device-loss/`에 보존한다. GPU 7 전용 컨테이너를 재기동한 뒤 장애 전 예측 4,290건과 동일한 프로토콜에서 나머지 단계를 평가한다.

[문서 목록](../README.md) · [이전 자체 평가 조건](full-benchmark-matrix.md)
