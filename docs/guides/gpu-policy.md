# 서버 GPU 사용 제한

이 프로젝트의 NVIDIA 연산은 **물리 GPU 6·7번만** 허용한다.
프로젝트가 관리하는 `scripts/*.py`, `scripts/*.sh`, `benchmarks/*.py` 진입점에 공통 제한을 적용한다.
다른 사용자의 프로세스나 서버 전체 드라이버 설정은 바꾸지 않는다.

| 실행 위치 | 제한 |
| --- | --- |
| 호스트 CUDA | 기본 `CUDA_VISIBLE_DEVICES=6,7`, `CUDA_DEVICE_ORDER=PCI_BUS_ID` |
| 허용 GPU 선택 | `CAUSALITY_GPU_DEVICES=6`, `7`, `6,7`만 허용; 다른 번호·중복은 실행 전에 오류 |
| NVIDIA 컨테이너 | 노출된 `/dev/nvidiaN`이 6·7의 부분집합인지 검사 |
| Vulkan 추론 | 호스트 직접 실행 거부. Docker `--gpus`로 물리 장치를 제한한 전용 컨테이너 사용 |

Vulkan은 `CUDA_VISIBLE_DEVICES`로 제한되지 않으므로 추론 컨테이너의 장치 노출도 별도로 제한한다.
현재 Gemma 컨테이너는 `DeviceIDs=["7"]`이며 `/dev/nvidia7`만 노출한다.
컨테이너 안에서 CUDA ordinal `0`으로 표시되더라도 호스트의 **물리 GPU 7번**이다.

```bash
# 기본: 물리 GPU 7번 한 장, 포그라운드에서 추론 서버 실행
# 이미 상주 중이면 이 명령은 생략한다.
python3 scripts/start-gemma-benchmark.py --gpu 7

# 다른 터미널: 실제 평가
python3 scripts/gui-benchmarks.py exec -- python benchmarks/run_gemma_benchmarks.py \
  --output artifacts/gemma-baseline-20261130

# 정책 검사: 잘못된 요청 거부·컨테이너 논리 번호 매핑·진입점 누락 검사
python3 -m unittest discover -s tests -p test_gpu_policy.py -v
```

현재 추론 서버는 GPU 7에 상주한다. 종료할 때는 전용 컨테이너만 `docker stop causality-gemma-benchmark`로 중지한다.
모델·컴파일·앱 snapshot 캐시는 호스트에 남는다. 정책 코드를 수정했으면 추론 서버도 다시 시작하고 새 평가 출력 디렉터리를 사용한다.

호스트에서 외부 `CUDA_VISIBLE_DEVICES=0`을 물려받아도 공통 진입점이 허용 GPU 값으로 덮어쓴다.
GPU를 선택할 때는 `CAUSALITY_GPU_DEVICES` 또는 위 시작 명령의 `--gpu`를 사용한다.
기존 AOSP·Android SDK·외부 라이브러리 소스의 실행 파일은 편집하지 않고 프로젝트 래퍼를 거친다.

- [실제 평가 결과](gemma-benchmark-results.md) · [벤치마크 설치](gui-benchmarks.md) · [문서 목차](../README.md)
