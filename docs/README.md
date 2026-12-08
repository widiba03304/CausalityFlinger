# 문서 안내

Android GUI agent의 클라우드 우선·온디바이스 전환 설계와 기존 AOSP 개발 가이드입니다.
v1 문서는 목표 계약이며, [OpenRouter 설정 앱](guides/agent-settings.md)과 [Bridge 0.2 실행·표시·접근성](guides/cursor-visualization.md)는 구현되어 있습니다. 현재 구현과의 차이는 [검증·구현 순서](validation-and-rollout.md)를 참조하세요.

| 문서 | 내용 |
| --- | --- |
| [아키텍처](architecture.md) | 컴포넌트 책임·프로세스·통신 연결표 |
| [설정 앱 인터페이스](interfaces/settings.md) | OpenRouter 키·모델 설정의 현재 구현 |
| [공통 규격](interfaces/common.md) | 버전·ID·시계·오류·직렬화·중복 요청 |
| [태스크 제어](interfaces/control.md) | Controller와 AgentService의 제출·조회·취소·상태 |
| [관측·행동·목표](interfaces/automation.md) | 세션·UI/이미지 관측·행동·목표 검증 |
| [agent 동작 시각화](interfaces/action-visualization.md) | 클릭·스와이프 오버레이, 실행 단계, trace 연결·관측 분리 |
| [Bridge 현재 구현 API](interfaces/bridge-runtime.md) | 0.2 AIDL·실제 입력·원장·표시·캡처·접근성 지원 범위 |
| [접근성 요소 관측·클릭](interfaces/accessibility.md) | 실제 AccessibilityService·관측 lease·요소 ID 검증·커서 연결 |
| [Android 바인딩](interfaces/android-bindings.md) | 서비스/AIDL 이름·권한·FD·플랫폼 어댑터 |
| [추론 백엔드](interfaces/inference.md) | 클라우드/로컬 공통 입력·결정·capability |
| [클라우드 API](interfaces/cloud.md) | Gateway HTTP·인증·업로드·추론 job |
| [계측·이벤트·저장](interfaces/evidence-and-storage.md) | 증거 의미·구독·원장 소유권·보존 |
| [수명주기·복구](interfaces/lifecycle.md) | 부팅·정상 루프·예산·장애·재연결 |
| [검증·구현 순서](validation-and-rollout.md) | 현재 구현 대응·수락 기준·이행 단계 |
| [JSON Schema](schemas/interface-v1.schema.json) / [예제 목록](examples/manifest.json) | 기계 판독 DTO와 합성 요청·응답 예제 |

| 운영 가이드 | 내용 |
| --- | --- |
| [전원 버튼 프롬프트](guides/power-prompt.md) | 현재 앱 위의 서비스 모달·키보드·두 번 누르기·단일 요소 조작·설치·검증 |
| [에이전트 설정 앱](guides/agent-settings.md) | OpenRouter 키·모델 선택·시스템 앱 빌드 |
| [Bridge 실행·기기 테스트](guides/cursor-visualization.md) | 별도 APK 빌드·커서 누름/드래그·앱/시스템 화면 지원 범위·검증·녹화 |
| [행동 검증표](guides/action-test-matrix.md) | 커서 이동·실제 수신·버튼·키·스크롤·실패/복구의 테스트 범위와 근거 |
| [LLM 조작 연결 점검](guides/llm-agent-readiness.md) | 실제 Agent 실행 루프에 부족한 부분·권한/관측 연결 문제·최소 구현 순서 |
| [접근성 요소를 사용하는 LLM](guides/accessibility-agent.md) | 수정하지 않은 설정 앱의 요소 ID 선택·실제 입력·새 트리 확인·녹화 |
| [OpenRouter 실제 단일 클릭 시연](guides/live-llm-demo.md) | 실제 Agent UID에서 이미지/UI 관측→모델 좌표→Bridge 탭→대화상자 확인·녹화 |
| [개발 환경](guides/development.md) | 컨테이너·에뮬레이터·샘플 실행 |
| [AOSP 빌드](guides/aosp-build.md) | 소스·증분 빌드·캐시 보존·기존 검증 기록 |
| [Pixel 실물](guides/pixel-device.md) | 실물용 이미지·드라이버·플래시 절차 |
| [GUI 계측](guides/gui-tracing.md) | 현재 로그·수집·피드백·단계별 검증 기록 |
| [Flutter 샘플](guides/flutter-sample.md) | 샘플 목적과 Flutter 참고 문서 |

문서 본문은 이 docs/ 아래에서 관리하고, 프로젝트가 관리하는 README는 문서 링크를 제공하는 안내로 유지합니다.
외부 AOSP/SDK/벤치마크 vendor 소스와 캐시·생성물에 포함된 README는 이 정책의 편집 대상에서 제외합니다.

- [Android 16 ARM64 GSI·기존 펌웨어 유지·계측 이식·빌드/복구 상태](guides/android16-gsi.md)

- [Gemma 4 E2B IT · LiteRT-LM · 별도 추론 앱 · 설치/검증](guides/on-device-gemma4.md)
- [llama.cpp 온디바이스 백엔드·모델 설치·권한 경계·검증](guides/on-device-llama.md)

- [Pixel Mali OpenCL GPU 백엔드·권한 경계·검증](guides/opencl-llama.md)

- [Pixel LiteRT 성능 비교·구간별 지연·MTP/CPU·완료 판단 제한](guides/litert-performance.md)

- [서비스 시작 시 모델 로드·요청 사이 메모리 유지·부팅 시작·검증](guides/resident-model.md)

- [화면 밖 항목 찾기·스크롤 지시·실행·응답 검증 재시도](guides/scroll-search.md)

- [GUI 자동화 실패 진단·24개 비교·수정 우선순위](guides/navigation-diagnosis.md)

- [AndroidWorld·AndroidControl 적용 가능성·환경 점검·필요 어댑터](guides/gui-benchmark-feasibility.md)
- [AndroidWorld·AndroidControl 설치 환경·실행 명령·검증 결과](guides/gui-benchmarks.md)
- [서버 GPU 6·7번 제한·실행 방법](guides/gpu-policy.md)
- [Gemma 실제 벤치마크·고정 표본·실패·프롬프트/응답 기록](guides/gemma-benchmark-results.md)
- [AndroidWorld 0/12 원인 분석·화면/트리 불일치·행동 범위·실행 루프·수정 우선순위](guides/androidworld-failure-diagnosis.md)
- [Gemma 유지·AndroidWorld 관측/행동/루프 수정과 동일 12개 재평가](guides/androidworld-v2-results.md)
- [Gemma 유지·단일 행동 계약·모달·실제 복구·완료 증거 검증 수정과 재평가](guides/androidworld-v3-results.md)

- [스크린샷+접근성 · Gemma/Qwen3.5 ≤8B 전체 벤치마크 — 범위·방법·진행률](guides/full-benchmark-matrix.md)

- [현재 평가: AndroidWorld 공식 실행·집계 / AndroidControl InfiGUI-R1 공개 프로토콜](guides/reference-benchmark-protocol.md)
- [AndroidControl 스크린샷 기준과 접근성 입력 조건 비교](guides/androidcontrol-accessibility-comparison.md)
- [Android·모바일 GUI 벤치마크와 에이전트 관련 연구·분류·정보 ablation](guides/mobile-gui-related-work.md)
- [논문별 리뷰 57개·벤치마크/에이전트 분류 인덱스](../related_work/README.md)
