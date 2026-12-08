# Android·모바일 GUI 자동화 논문 리뷰

기준일: **2026-12-06**. [앞서 조사한 관련 연구 목록](../docs/guides/mobile-gui-related-work.md)의 **서로 다른 논문 54편**을 대상으로, benchmark 관점 27개와 agent 관점 30개, 총 **57개 리뷰**를 정리했다. SeeClick/ScreenSpot, AndroidWorld/M3A·T3A, OpenMobile-2/MobileGym++는 같은 논문을 두 관점에서 다룬다. 이 수는 해당 조사 목록의 범위이며 분야 전체의 논문 수를 뜻하지 않는다.

각 리뷰는 `Summary / Motivation / Problem / Challenges / Solutions / Evaluation` 여섯 절로 구성한다. 원문 본문의 방법·실험과 해석에 필요한 표·부록을 기준으로 작성했으며, 원문 링크와 읽은 arXiv 판본 또는 출판 PDF를 명시했다. 학회판과 개정판의 데이터 규모·조건이 다르면 해당 판본에 귀속했다. 수치는 논문 저자의 보고이며 이 프로젝트에서 재실행한 측정값이 아니다.

이 프로젝트의 관심은 (1) 현재 실행 성능, (2) 추가 정보의 효과, (3) 그 정보의 Android input/GUI stack 내 출처다. 리뷰에는 이를 위한 관측 정보·기억·행동 권한·평가 판정의 차이와 실험에 연결할 지점을 포함했다.

## Benchmarks: 평가 대상에 따른 분류

서로 다른 측정 단위를 같은 성공률 순위표로 합치지 않는다. 하나의 논문이 코퍼스·환경·평가기·agent를 함께 제안할 수 있다.

| 분류 | 주요 측정 단위 | 리뷰 |
| --- | --- | --- |
| UI 코퍼스·grounding | 영역·텍스트·요소 위치 | [Rico](benchmarks/rico.md), [ScreenSpot](benchmarks/screenspot.md), [ScreenSpot-Pro](benchmarks/screenspot_pro.md), [AMEX](benchmarks/amex.md) |
| 정적 궤적·행동 예측 | 주어진 화면에서 다음 행동·경로 일치 | [MoTIF](benchmarks/motif.md), [AITW](benchmarks/aitw.md), [AndroidControl](benchmarks/androidcontrol.md), [AITZ](benchmarks/aitz.md), [GUIOdyssey](benchmarks/gui_odyssey.md), [Mobile-Bench-v2](benchmarks/mobile_bench_v2.md) |
| 실제 Android 실행·상태 검증 | 실행 결과와 task completion | [AndroidWorld](benchmarks/androidworld.md), [AndroidLab](benchmarks/androidlab.md), [SPA-Bench](benchmarks/spa_bench.md), [LlamaTouch](benchmarks/llamatouch.md), [MobileAgentBench](benchmarks/mobileagentbench.md), [AndroidArena](benchmarks/androidarena.md), [B-MoCA](benchmarks/b_moca.md) |
| 복합 업무·권한·안전·일반화 | cross-app, 도구, 사용자 대화, 변동성 | [Mobile-Bench](benchmarks/mobile_bench.md), [MobileWorld](benchmarks/mobileworld.md), [MobileSafetyBench](benchmarks/mobilesafetybench.md), [VenusBench-Mobile](benchmarks/venusbench_mobile.md), [AndroidDaily](benchmarks/androiddaily.md), [AnyAppBench](benchmarks/anyappbench.md) |
| Android 환경 구축 | 실제 OS에서 interaction/reward 인터페이스 | [AndroidEnv](benchmarks/androidenv.md), [Mobile-Env](benchmarks/mobile_env.md) |
| 브라우저 모바일 시뮬레이션 | 구조적 상태 기반 성공·부작용·RL | [MobileGym](benchmarks/mobilegym.md), [MobileGym++](benchmarks/mobilegym_plus_plus.md) |

ScreenSpot-Pro는 주로 전문 desktop GUI grounding 연구다. Rico는 설계 코퍼스다. MobileGym 계열은 실제 Android OS를 실행하지 않는다. 따라서 Android input 전달·focus·frame 계측의 직접 평가 환경인지 별도로 판단해야 한다.

### 에이전트 논문 안에서 제안된 평가 자료

다음은 별도 논문인 것처럼 중복 집계하지 않고 해당 원 논문 리뷰에서 다룬다.

| 평가 자료 | 원 논문 리뷰 | 해석할 조건 |
| --- | --- | --- |
| DroidTask | [AutoDroid](gui_agents/autodroid.md), [AutoDroid-V2](gui_agents/autodroid_v2.md) | 원 논문의 참조 화면 전체 행동 일치와 후속 실제 궤적 subsequence 판정 차이 |
| MobileGPT dataset | [MobileGPT](gui_agents/mobilegpt.md) | 처음 수행과 인자를 바꾼 재실행; 수리된 메모리 여부 |
| AppAgent 자체 task set | [AppAgent](gui_agents/appagent.md) | 정량 45개 task와 Lightroom 주관 평가 분리 |
| Mobile-Eval / v2의 88개 지시 | [Mobile-Agent](gui_agents/mobile_agent.md), [Mobile-Agent-v2](gui_agents/mobile_agent_v2.md) | 지시 집합과 난도가 다름 |
| Mobile-Eval-E | [Mobile-Agent-E](gui_agents/mobile_agent_e.md) | 인간 rubric 만족도·미래 task를 포함한 경험 갱신 |
| CAGUI | [AgentCPM-GUI](gui_agents/agentcpm_gui.md) | grounding과 offline 행동 TM/EM |
| ScreenSpot-V2 | [OS-Atlas](gui_agents/os_atlas.md) | 원 ScreenSpot의 annotation 수정판 |
| MobileWorld-Real | [Qwen-UI-Agent](gui_agents/qwen_ui_agent.md) | 409개 task/104개 앱; VLM judge와 env_error 제외 분모 |

## GUI agents: 구조·관측·학습에 따른 분류

아래는 대표 기여에 따른 묶음이며 배타적 분류가 아니다. 예를 들어 screenshot-only는 실행 관측, RL은 학습 방법이므로 동시에 적용된다.

| 주요 기여 | 리뷰 | 추가로 쓰는 정보 또는 구조 |
| --- | --- | --- |
| 시연·앱 지식·재사용 절차 | [SUGILITE](gui_agents/sugilite.md), [AutoDroid](gui_agents/autodroid.md), [MobileGPT](gui_agents/mobilegpt.md), [AppAgent](gui_agents/appagent.md), [AutoDroid-V2](gui_agents/autodroid_v2.md) | 접근성 속성·이벤트, 시연, 앱 전이·기능 문서, 하위 업무, 코드 |
| 역할 분리·실행 후 반성 | [Mobile-Agent](gui_agents/mobile_agent.md), [Mobile-Agent-v2](gui_agents/mobile_agent_v2.md), [Mobile-Agent-E](gui_agents/mobile_agent_e.md), [M3A·T3A](gui_agents/m3a_t3a.md), [MobileUse](gui_agents/mobileuse.md), [Agent S2](gui_agents/agent_s2.md), [Minitap mobile-use](gui_agents/minitap_mobile_use.md) | OCR·icon, 화면 전후, 진행·메모리, 입력 read-back·도구 결과 |
| 시각 grounding·행동 기반 모델 | [CogAgent](gui_agents/cogagent.md), [SeeClick](gui_agents/seeclick.md), [UGround](gui_agents/uground.md), [OS-Atlas](gui_agents/os_atlas.md), [ShowUI](gui_agents/showui.md) | 고해상도·지칭문·시각 이력·통일 action; 일부는 planner와 결합 |
| 계획·추론·정책 학습 | [AutoGLM](gui_agents/autoglm.md), [UI-TARS](gui_agents/ui_tars.md), [InfiGUI-R1](gui_agents/infigui_r1.md), [AgentCPM-GUI](gui_agents/agentcpm_gui.md) | intermediate interface, thought, subgoal·복구 supervision, RL |
| UI 이해에서 실행으로 확장 | [Ferret-UI](gui_agents/ferret_ui.md), [Ferret-UI 2](gui_agents/ferret_ui_2.md), [Ferret-UI Lite](gui_agents/ferret_ui_lite.md) | region referring·grounding·AnyRes·zoom; 앞의 두 편은 perception 중심 |
| 다중 플랫폼·도구·환경 확장 | [Mobile-Agent-v3 / GUI-Owl](gui_agents/mobile_agent_v3.md), [v3.5 / GUI-Owl-1.5](gui_agents/mobile_agent_v3_5.md), [MAI-UI](gui_agents/mai_ui.md), [Qwen-UI-Agent](gui_agents/qwen_ui_agent.md), [OpenMobile-2](gui_agents/openmobile_2.md) | 모델과 framework, 기억, 사용자 응답, MCP·CLI·app-native tool, 실기기 경험 |
| 후보 행동 검증 | [V-Droid](gui_agents/v_droid.md) | 접근성 XML로 후보를 열거하고 verifier로 사전 점수화 |

MobileUse와 Minitap mobile-use는 별개 연구다. GUI-Owl과 Mobile-Agent-v3도 각각 모델과 프레임워크를 가리키므로 점수를 구분한다. Droidrun은 기존 조사에서 소프트웨어 참고 항목으로 다뤘으며, 해당 목록에서 별도 원 논문을 확인하지 못해 논문 리뷰 수에 포함하지 않았다.

## 프로젝트의 정보 제공 실험에 연결하기

| 실험 축 | 관련 선행 연구 | 프로젝트에서 분리할 것 |
| --- | --- | --- |
| 현재 화면의 정보 표현 | AndroidControl, AMEX, Ferret-UI, CogAgent | 같은 모델·화면에서 screenshot, OCR, VH 및 상태 속성의 기여 |
| 앱의 기능·도달 경로 | AutoDroid, AppAgent, AutoDroid-V2 | 사전 탐색·문서·미래 화면 힌트의 정보량과 준비 비용 |
| 과거 경험과 상태 유지 | MobileGPT, Mobile-Agent-E, ShowUI, GUI-Owl | 행동 이력, 화면 이력, 요약, 사실 메모리, 재실행과 첫 실행 |
| 행동 직후의 효과 | SUGILITE, M3A, MobileUse, Minitap | 화면으로 추론한 변화, 접근성 이벤트, 입력 문자열 read-back |
| 시스템이 관측한 실행 근거 | AndroidEnv의 비동기 문제와 기존 반성 방법 | 입력 전달/취소, 대상 window·focus, 앱 처리, frame 시점의 추가 효과 |
| 외부 지식·추가 제어 채널 | Mobile-Bench, MAI-UI, Qwen-UI-Agent, OpenMobile-2 | 관측 정보만 추가한 조건과 API·CLI로 행동 권한까지 확대한 조건 |
| 결과 평가 | AndroidWorld, LlamaTouch, Mobile-Env, MobileGym | agent가 아는 정보와 evaluator만 접근하는 DB·상태·정답을 분리 |

위 표의 시스템 실행 근거는 이 프로젝트가 검증할 연구 가설이다. 기존 연구의 부족을 확정하거나 새 신호의 효과가 입증됐다는 뜻은 아니다. Android 정보원의 권한별 구분은 [기존 조사 §5](../docs/guides/mobile-gui-related-work.md#5-android-input와-gui-stack에서-제공할-정보)를 함께 참고한다.

## 평가 수치를 읽을 때 유지할 구분

- **Grounding / offline step accuracy / online task SR**: 서로 다른 단위다. AndroidControl High도 주어진 화면에서 평가하는 경우 전체 episode 성공이 아니다.
- **pass@1 / pass@k / pass^k**: 단일 실행, 여러 번 중 한 번 이상, 매번 성공을 구분한다. Minitap의 100%는 개정판의 pass@3다.
- **추가 정보 / 추가 행동 권한**: VH·event를 읽는 것과 API·CLI로 상태를 직접 바꾸는 것은 서로 다른 실험이다.
- **모델 / 프레임워크 / 평가기**: 동일한 이름 계열이라도 역할이 다르다. LlamaTouch의 약 79%는 성공 실행 부분집합에 대한 평가기 정확도다.
- **첫 실행 / 사전 탐색 / 시연 / 재실행 / 사람 수리**: MobileGPT의 수리된 warm-start와 새 task의 자율 실행을 직접 비교하지 않는다.
- **전체 / subset / 분모 / budget**: Qwen-UI-Agent의 MobileWorld 82.1%는 GUI-only subset의 50-step 결과다. env_error 제외, task별 재시도와 시간 예산도 기록한다.
- **원 논문 / 최신 개정 / 후속 모델**: 2024년 baseline을 현재 최고 성능으로 쓰지 않고, 서로 다른 판본의 데이터 규모와 점수를 섞지 않는다.
