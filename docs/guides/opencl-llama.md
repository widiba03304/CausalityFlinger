# Pixel Mali OpenCL 백엔드

상태: 연산 검증은 통과했지만 모델 결정에 약 73–77초가 걸렸고 전체 GUI 작업은 시간 안에 완료하지 못했다. 사용자 지정에 따라 현재 기본 경로는 [Gemma 4 E2B IT / 공식 LiteRT-LM](on-device-gemma4.md)이다. 이 문서는 보존한 커스텀 llama.cpp 구현의 기록이다.

[문서 목록](../README.md) · [온디바이스 모델 설치](on-device-llama.md) · [추론 계약](../interfaces/inference.md)

## 구현 범위

현재 llama.cpp 고정 revision의 upstream OpenCL 코드는 Adreno/Intel GPU를 대상으로 한다.
Pixel 8 Pro의 Mali-G715에는 프로젝트의 `CausalityMaliOpenCL` ggml accelerator를 연결한다.
GPU API는 실제 기기의 공개 `libOpenCL.so`이며 CPU OpenCL 장치를 선택하지 않는다.
`CL_DEVICE_TYPE_GPU`로 얻은 Mali 장치에서 실제 커널을 실행하고 결과를 사용한다.

- GPU: Q8_0/F16/F32의 정적 모델 행렬곱. Q/K/V projection, attention output projection, FFN gate/up/down, 최종 logits projection.
- CPU: 동적 attention/KV 연산, 정규화, RoPE, 활성화, 토큰화·샘플링, JSON 검증.
- GPU 초기화/계산 실패 때 전체 추론을 CPU로 바꾸지 않는다. 현재 요청에 실제 GPU 행렬 계산이 없으면 OPENCL_NOT_USED로 실패한다.
- 접근성 텍스트 모델이며 스크린샷/VLM/NPU 기능은 포함하지 않는다.

이 구현은 전체 연산을 GPU에 상주시킨 fused backend가 아니다. CPU/GPU 사이 활성화 전송과 동기화 비용이 있고,
OpenCL을 사용했다는 사실만으로 기존 CPU 경로보다 빠르다고 주장하지 않는다. 실측은 아래 보고서에 기록한다.

## ggml 연결

[네이티브 구현](../../system_app/native/mali_opencl.cpp)은 ggml backend API v3의 ACCEL 장치로 등록한다.
llama.cpp는 이 장치를 CPU보다 먼저 초기화하고 지원되는 행렬 연산을 여기에 배치한다.
모델의 원본 GGUF는 mmap/표준 host layout을 유지한다. `n_gpu_layers=0`은 이 원본 메모리 배치를 위한 설정이며,
실제 행렬 실행은 등록된 accelerator의 graph_compute에서 OpenCL로 수행한다. GPU 실행 여부는 레이어 설정값 대신 커널 카운터/시간으로 검증한다.
CPU repack buffer는 사용하지 않아 GGUF Q8_0 block(half scale + int8 32개)의 표준 배치를 유지한다.

GPU 가중치는 텐서별로 한 번 업로드하고 작업 내 후속 토큰/요청에서 캐시한다.
입력·출력 scratch buffer도 크기가 충분하면 재사용한다. 큰 행렬은 16×16 tile, Q8 matvec는 8행 단위 작업 그룹을 사용한다.
동적 KV view는 전체 stride 범위를 매번 업로드하는 비용을 피하도록 CPU에 배치한다.
빈 그래프 노드와 COMPUTE flag가 없는 노드는 실행하지 않는다.
네이티브/NDK/AOSP 캐시는 삭제하지 않는다. 모델 파일도 다시 내려받을 필요가 없다.

## 권한과 프로세스

일반 `isolated_app`은 AOSP 정책상 GPU 접근이 금지된다. 현재 AOSP 16 이미지의
`OnDeviceSandboxedInferenceService` 바인딩 action을 앱 비공개 명시적 서비스 Intent에 넣어
`isolated_compute_app` 도메인으로 실행한다. AIDL은 프로젝트의 ILocalLlama이며 플랫폼 ODIS Binder 계약을 구현한 서비스라고 주장하지 않는다.
OnDeviceIntelligenceManager의 시스템 서비스/기본 provider 설정은 바꾸지 않는다.

실기기에서 격리 UID, `u:r:isolated_compute_app:…` 도메인과 INTERNET/AUTOMATE_UI 권한 부재를 검사한다.
서비스는 exported=false이며 원래 앱 UID만 수락한다. GPU 모델 프로세스가 키·GUI 입력 권한을 갖지 않는다.
SELinux 허용 규칙 추가, permissive 전환, root 추론, vendor 드라이버 복사는 하지 않는다.
기존 vendor public library 목록에 있는 libOpenCL.so를 manifest의 uses-native-library로 선언해 로드한다.

## 인터페이스·측정값

ILocalLlama.capabilities()에는 `compute_engine=OpenCL`, `opencl_required=true`, `cpu_auxiliary_ops=true`,
실제 UID/권한/SELinux domain이 포함된다.
개발용 openclProbe()는 같은 격리 서비스에서 GPU 장치를 열고 행렬 정확도·캐시·빈 그래프 검사를 한다.
동시 활성 요청이 있으면 BUSY를 반환한다.

실제 모델 응답 영수증에는 다음 값을 남긴다. 프롬프트·모델 내부 비교 문구·토큰 원문은 기록하지 않는다.

| 필드 | 의미 |
| --- | --- |
| runtime.gpu_matmul_calls_this_inference | 현재 모델 판단에서 실행한 GPU 행렬곱 수, 0이면 실행 실패 |
| runtime.compute.gpu_matmul_calls | 작업 내 누적 실제 OpenCL 커널 실행 수 |
| gpu_q8_matmul_calls | 실제 Q8 모델 행렬곱 수 |
| gpu_kernel_time_ns | OpenCL profiling event의 START/END로 측정한 누적 GPU 실행 시간 |
| gpu_uploaded_bytes | 가중치·활성화 전송 누적 크기 |
| gpu_weight_cache_hits | 이미 올린 가중치의 재사용 횟수 |
| gpu_cached_weight_bytes | 현재 작업의 캐시된 GPU 가중치 크기 |

`CausalityOpenCL` 진단 로그에는 계산 횟수·GPU 시간·캐시 크기와 오류 코드만 남긴다.
시간 제한/취소는 실행기 및 CPU/GPU 작업 경계에서 검사한다. 이미 제출한 단일 OpenCL 커널을 즉시 취소한다고 보장하지 않는다.

## 빌드와 재현

```bash
bash scripts/build-agent-sdk.sh
python3 scripts/test-opencl-llama-pixel.py --install-apks --mode all
```

기존 Qwen3-1.7B-Q8_0 GGUF를 사용한다. 처음 설치라면 [온디바이스 설치 도구](../../scripts/install-local-llama-pixel.py)를 먼저 사용한다.
Khronos OpenCL-Headers도 [lock 파일](../../config/llama-cpp.json)에 revision과 라이선스를 고정한다.
표준 vendor OpenCL을 dlopen하므로 별도 ICD loader나 vendor binary를 APK에 복제하지 않는다.
ARM64 AOSP용 Soong 의존성에는 libdl을 포함하고, JNI 출력 스테이징은 기존 sync 도구를 사용한다.

- [GPU 정확도·격리 검사](../../artifacts/opencl-llama/opencl.json)
- [실제 모델 GPU dispatch 검사](../../artifacts/opencl-llama/probe.json)
- [취소 검사](../../artifacts/opencl-llama/cancel.json)
- [기기 검사](../../artifacts/opencl-llama/device-tests.log)
- [전체 검증 보고서](../../artifacts/opencl-llama/validation.json)

## 근거

- [고정 llama.cpp upstream OpenCL 문서](https://github.com/ggml-org/llama.cpp/blob/15fcfc7357f8de73671d39e7d8c594e1beb3052d/docs/backend/OPENCL.md)
- [고정 Khronos OpenCL Headers](https://github.com/KhronosGroup/OpenCL-Headers/tree/82f60316cc142e7b21dc1d8983b26de18858fbd9)
- [AOSP 서비스 도메인 선택](../../aosp/android-16.0.0_r4/frameworks/base/services/core/java/com/android/server/am/ActiveServices.java)
- [AOSP compute isolation의 GPU 허용 정책](../../aosp/android-16.0.0_r4/system/sepolicy/private/isolated_compute_app.te)
