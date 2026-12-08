# Android와 모바일 GUI 자동화 관련 연구

조사 기준일: **2026-12-06**. Android·mobile 벤치마크와 GUI/mobile-use 에이전트를, CausalityFlinger의 세 연구 질문에 맞춰 분류한다.

논문 본문을 읽고 정리한 [개별 리뷰 57개와 분류 인덱스](../../related_work/README.md)를 함께 제공한다. 각 리뷰에 읽은 판본, 방법, 평가 조건과 지표의 해석을 기록했다.

1. 현재 에이전트는 실제 모바일 작업을 얼마나 잘 수행하는가?
2. 어떤 관찰·이력·실행 정보를 추가하면 성능이 개선되는가?
3. 그 정보를 Android input/GUI stack의 어디에서 얻을 수 있는가?

핵심 비교 대상은 **UI 정보 표현, 앱 지식과 사용 이력, 행동 후 검증**이다. 앱 메모리나 사용 이력을 제공하는 발상은 AutoDroid·MobileGPT·AppAgent 등에 이미 존재한다. 이 프로젝트의 연구 후보는 **기존 관찰과 이력에 비해 입력 전달·앱 처리·프레임 진행에 관한 시스템 근거가 어떤 추가 가치를 갖는지**를 통제 실험으로 밝히는 것이다. 이는 연구 가설이며 신규성이나 성능 개선이 확인됐다는 뜻은 아니다.

연도는 주로 최초 공개 연도이며, 확인한 학회는 별도로 표시한다. 아래 표의 규모는 명시한 논문 버전 기준이다. 논문·공식 프로젝트·Android 공식 문서를 우선 사용했다. 전체 서지의 체계적 문헌고찰이나 모든 구현의 코드 감사까지 수행한 목록은 아니다.

## 1. 분류 기준

벤치마크와 에이전트는 서로 다른 축으로 분류해야 한다. 한 연구에는 여러 분류가 동시에 적용될 수 있다.

| 대상 | 분류 축 | 구분 |
| --- | --- | --- |
| 벤치마크 | 평가 단위 | UI 이해·grounding / 기록된 상태에서 다음 행동 / 실제 실행의 전체 목표 달성 |
| 벤치마크 | 환경 | 정적 데이터 / 실제 Android 에뮬레이터 / 실기기 / 모바일 UI를 모사한 시뮬레이터 |
| 벤치마크 | 성공 판정 | 참조 행동 일치 / 필수 상태·checkpoint / DB·파일·설정값 / 사람·VLM 판정 |
| 벤치마크 | 난도와 일반화 | 단일 앱 / 여러 앱 / 새 앱 / 기기·언어·UI 변화 / 팝업·모호한 지시 |
| 에이전트 | 현재 관찰 | screenshot / OCR·아이콘 / 접근성·XML / 두 관찰의 결합 / 시스템 실행 정보 |
| 에이전트 | 과거 정보 | 없음 / 행동 이력 / 화면 이력 / 시연 / 앱 전이 그래프 / 재사용 가능한 절차 |
| 에이전트 | 의사결정 | 다음 행동 직접 생성 / planner와 grounder 분리 / 여러 역할의 협력 / 코드 생성 / 후보 행동 검증 |
| 에이전트 | 학습·배포 | prompting / SFT / RL / 클라우드 / 온디바이스 / 기기·클라우드 협업 |
| 에이전트 | 행동 권한 | 좌표·키·텍스트 / 접근성 요소 action / 앱 실행 / API·MCP·CLI 병용 |

**Grounding accuracy, offline action accuracy, online task success는 서로 다른 측정값이다.** 특히 정답의 단계별 지시를 주는 low-level 조건과 사용자 목표만 주는 high-level 조건을 분리한다. AndroidControl은 이 구분을 명시적으로 지원한다. [AndroidControl 논문](https://arxiv.org/abs/2406.03679)

## 2. Android와 모바일 벤치마크

### 2.1 UI 이해와 grounding

| 연구 | 연도·범위 | 제공 정보와 평가 | 이 프로젝트에서의 역할 |
| --- | --- | --- | --- |
| [Rico](https://doi.org/10.1145/3126594.3126651) | 2017, Android UI corpus | 화면·view hierarchy·상호작용 자료. 원래 GUI 설계 연구용 데이터 | 구조·픽셀 표현의 배경 자료. 전체 작업 성공률 벤치마크로 해석하지 않음 |
| [ScreenSpot / SeeClick](https://arxiv.org/abs/2401.10935) | 2024, mobile·desktop·web | screenshot과 요소 지시로 위치를 찾는 grounding | 잘못된 계획과 잘못된 클릭 위치를 분리하는 검사. 모바일 부분을 따로 집계 |
| [ScreenSpot-Pro](https://arxiv.org/abs/2504.07981) | 2025, 전문 고해상도 GUI | 23개 앱·5개 산업·3개 OS의 세밀한 요소 찾기 | 고해상도 grounding 참고용. Android 중심 벤치마크로 분류하지 않음 |
| [AMEX](https://arxiv.org/abs/2407.17490) | 2024, 110개 앱·104K 이상 screenshot | 요소 위치, 화면·요소의 기능 설명, 여러 단계 행동 | 좌표 외에 기능 설명을 추가하는 효과와 복잡한 행동 예측 비교 |

### 2.2 기록된 화면에서 행동을 예측하는 데이터셋

| 연구 | 규모·범위 | 정보와 주요 특징 | 평가 해석과 활용 |
| --- | --- | --- | --- |
| [MoTIF](https://arxiv.org/abs/2104.08560) | 2021, 모바일 앱 작업 | 수행 가능한 지시뿐 아니라 불가능한 지시와 후속 질문 포함 | 작업의 실행 가능성·모호성에 필요한 정보 연구 |
| [Android in the Wild, AITW](https://papers.nips.cc/paper/2023/hash/bbbb6308b402fe909c39dd29950c32e0-Abstract-Datasets_and_Benchmarks.html) | 2023, 약 715K episode·30K 고유 지시·Android 10–13·8개 기기 | 사람의 화면·행동 시연. 기기·OS·작업 변화 | 대규모 행동 학습·일반화. 참조 화면의 행동 일치가 실제 실행 성공을 보장하지 않음 |
| [AndroidControl](https://arxiv.org/abs/2406.03679) | 2024, 15,283개 시연·833개 앱 | screenshot·접근성 트리·고수준 목표·단계별 저수준 지시. [공식 데이터 설명](https://github.com/google-research/google-research/tree/master/android_control) | 현재 저장소의 핵심 offline 기준. planning 부담과 grounding 부담, 픽셀·트리 조건을 나누기 좋음 |
| [Android in the Zoo, AITZ](https://arxiv.org/abs/2403.02713) | 2024, 18,643 screen-action pair | 이전 행동·현재 화면·다음 행동의 생각을 표현하는 CoAT annotation | 화면 설명·이력·추론 annotation의 효과 비교. 생성된 설명과 실제 시스템 관측을 구분 |
| [GUI Odyssey / GUIOdyssey](https://openaccess.thecvf.com/content/ICCV2025/papers/Lu_GUIOdyssey_A_Comprehensive_Dataset_for_Cross-App_GUI_Navigation_on_Mobile_ICCV_2025_paper.pdf) | 최초 2024, ICCV 2025판 8,334 episode·212개 앱·평균 15.3단계 | 여러 앱을 오가는 행동과 화면·이력에 관한 semantic annotation | 앱 사이 정보 유지와 긴 작업의 메모리 연구. 초기 arXiv의 7,735 episode·201개 앱과 버전을 섞지 않음 |
| [Mobile-Bench-v2](https://arxiv.org/abs/2505.11891) | 2025 | offline 다중 경로 평가, 팝업·광고 noise, 모호한 지시와 Q&A | 한 가지 참조 경로의 한계를 보완. 이름의 v2가 online Android benchmark임을 뜻하지 않음 |

이 데이터셋들은 **지금 주어진 상태에서 어떤 행동을 골라야 하는가**를 평가하는 데 적합하다. 반면 행동 후 입력이 전달됐는지, 화면이 언제 갱신됐는지, 잘못된 상태에서 복구하는지는 실제 실행 환경이 필요하다.

### 2.3 실제 Android에서 실행하는 벤치마크

| 연구 | 공개·규모 | 환경과 평가 | 장점·제약 및 프로젝트 적합성 |
| --- | --- | --- | --- |
| [AndroidWorld](https://arxiv.org/abs/2405.14573) | 2024, 116개 task·20개 앱 | Android 13 에뮬레이터, 매개변수화한 초기화·목표, 시스템 상태 기반 판정 | 재현 가능한 전체 작업 성공률의 주 기준. screenshot·접근성 트리 지원. 고정 앱·OS와 제한된 업무 분포 |
| [AndroidLab](https://arxiv.org/abs/2410.24024) | 2024, 138개 task·9개 앱 | 고정 AVD, text와 multimodal agent에 공통 행동 공간 | 관찰 modality와 모델 비교에 적합. 앱 수와 환경 다양성의 한계 |
| [SPA-Bench](https://arxiv.org/abs/2410.15164) | 2024 / ICLR 2025, 340개 task | 영어·중국어, 단일 앱과 여러 앱, 여러 agent의 통합 실행·자동 판정 | 성공뿐 아니라 종료 오류·시간·비용을 비교. 외부 앱과 평가기의 오차 관리 필요. [공식 구성](https://ai-agents-2030.github.io/SPA-Bench/) |
| [LlamaTouch](https://arxiv.org/abs/2404.16054) | 2024 / UIST 2024, 496개 task | 실제 모바일 실행, screenshot·트리의 필수 상태 annotation과 다단계 matching | 참조 행동과 달라도 필요한 상태에 도달한 경로를 인정. annotation 비용·판정 범위가 있음 |
| [MobileAgentBench](https://arxiv.org/abs/2406.08184) | 2024, 100개 task·10개 오픈소스 앱 | 난도별 작업과 자동 평가 | 비교적 작은 자동 실행·평가 기준. Mobile-Bench와 별개 |
| [AndroidArena](https://arxiv.org/abs/2402.06596) | 2024 / KDD 2024 | 앱 간 협력·사용자 제약, 비유일한 정답을 고려한 평가 | understanding·reasoning·exploration·reflection 실패 분류의 근거 |
| [B-MoCA](https://arxiv.org/abs/2404.16660v3) | 2024, 2025 v3는 131개 일상 task | UI 배치·언어 등 기기 구성 randomization | 추가 정보가 특정 배치나 언어에만 유효한지 검사. 초기판의 60개와 구분 |

AndroidWorld의 환경은 screenshot과 접근성 트리를 모두 제공하며, M3A는 화면 전후 비교와 reflection을 사용한다. 따라서 **“기존 연구는 행동 후 결과를 보지 않는다”는 설명은 부정확하다.** 차별화하려면 화면으로 추정한 결과와 input/render 계층에서 직접 얻은 실행 근거의 차이를 검증해야 한다. [AndroidWorld §3.2·§4.1·Appendix C](https://arxiv.org/html/2405.14573v5)

### 2.4 현실성·일반화·도구 사용을 확장하는 벤치마크

| 연구 | 공개·규모 | 추가로 평가하는 능력 | 활용 시 주의할 점 |
| --- | --- | --- | --- |
| [Mobile-Bench](https://aclanthology.org/2024.acl-long.478/) | ACL 2024, 832개 entry·103개 API | GUI와 API 병용, 단일·다중 앱 계획, CheckPoint 평가 | GUI 행동만 가능한 agent와 권한을 맞춰야 함 |
| [MobileWorld](https://arxiv.org/abs/2512.19432) | 2025, 201개 task·20개 앱 | 긴 작업·앱 간 협력·사용자와 대화·MCP 도구. 통제 가능한 앱·백엔드로 판정 | 전체 benchmark와 GUI-only subset을 구별. 평가용 DB 접근을 agent 입력으로 누출하지 않음 |
| [MobileSafetyBench](https://arxiv.org/abs/2410.17520) | 2024, 2026 개정판 | 부작용·오용·간접 prompt injection 등 | 성공 여부와 별도로 금지된 변경·지시 준수 평가에 참고 |
| [VenusBench-Mobile](https://arxiv.org/abs/2604.06182) | 2026 | 사용자 의도 중심 작업, 능력별 실패 진단, 환경 변화 | perception·memory가 실패에 미치는 영향을 진단하는 직접 관련 연구 |
| [AndroidDaily](https://arxiv.org/abs/2605.27761) | 2026, 350개 task·94개 앱 | 실제 폐쇄형 앱, 외부에서 관찰 가능한 기준을 쓰는 GRADE 평가 | 상용 앱으로 확장할 때 유용. VLM 기반 판정을 DB 기반의 결정적 정답과 동일시하지 않음 |
| [AnyAppBench](https://arxiv.org/abs/2609.34139) | 2026, 100개 template·52개 앱·520개 task–app pair | 목표를 고정하고 같은 기능의 다른 앱으로 이동 | 앱 암기와 목표 이해를 분리. sub-goal 제공만으로 일반화 격차가 해소되지 않음을 보고 |

MobileWorld는 오픈소스 대체 앱과 백엔드 접근으로 평가를 통제한다. AndroidDaily는 폐쇄형 앱의 내부 상태를 읽기 어려워 외부 지침과 시각적 실행 궤적으로 판단한다. 두 방식은 재현성과 현실성의 서로 다른 선택이다. [MobileWorld](https://arxiv.org/abs/2512.19432), [AndroidDaily](https://arxiv.org/abs/2605.27761)

### 2.5 환경 구축과 대규모 학습 인프라

| 연구 | 성격 | 프로젝트와의 관계 |
| --- | --- | --- |
| [AndroidEnv](https://arxiv.org/abs/2105.13231) | 2021, Android emulator 기반 RL 플랫폼·터치 인터페이스 | 실행 환경의 기반 연구. 그 자체와 AndroidWorld의 작업 집합을 구분 |
| [Mobile-Env](https://github.com/X-LANCE/Mobile-Env) | 2024, 통제·재현 가능한 Android GUI benchmark 구축 toolkit | 중간 지시·보상과 동적 콘텐츠의 재현 방법 참고 |
| [MobileGym](https://arxiv.org/abs/2605.26114v3) | 2026, browser-hosted 모바일 환경, 416개 task template·28개 앱 | 구조화한 JSON 상태로 결정적 평가·병렬 RL. 실제 Android input/render stack 연구는 별도 필요 |
| [MobileGym++ / OpenMobile-2](https://arxiv.org/abs/2610.14157) | 2026, 상용 앱을 모사한 환경·Android 환경·GUI와 app-native tool 병용 | GUI-only와 도구 병용을 같은 task suite에서 비교하는 설계 참고 |

모바일처럼 보이는 UI에서 높은 점수를 받았다는 사실만으로 실제 Android 입력 전달·창 전환·렌더링 지연을 해결했다고 볼 수는 없다. 시뮬레이터와 실제 기기 성능을 분리해야 한다.

## 3. GUI agent와 mobile-use agent

### 3.1 시연과 앱 메모리를 사용하는 계열

| 연구 | 연도·학회 | 관찰과 추가 정보 | 핵심 방식과 비교 의미 |
| --- | --- | --- | --- |
| [SUGILITE](https://www.cs.cmu.edu/~NatProg/papers/p6038-li-Sugilite-CHI2017.pdf) | CHI 2017 | 자연어·사용자 시연·Android 접근성 UI hierarchy | 시연을 변수화한 자동화로 일반화. 사용 이력 재활용의 초기 직접 관련 연구 |
| [AutoDroid](https://arxiv.org/abs/2308.15272) | 2023 / MobiCom 2024 | 간결한 UI 표현 + 탐색으로 얻은 UI Transition Graph와 앱 메모리 | 앱별 지식과 simulated task를 제공. 정보 추가 ablation의 필수 비교 대상 |
| [MobileGPT](https://arxiv.org/abs/2312.03003) | 2023 / MobiCom 2024 | 접근성 트리의 HTML 표현 + 화면·sub-task·행동의 계층형 앱 메모리 | explore–select–derive–recall. 사용자 사용 모니터와 탐색을 통한 지식 수집, 절차 재사용 |
| [AppAgent](https://arxiv.org/abs/2312.13771) | 2023 / CHI 2025 | screenshot + XML 요소 기반 번호 표시 + 탐색·사람 시연의 지식 문서 | 탐색/시연 단계와 실행 단계 분리. 순수 screenshot-only 기준으로 분류하면 안 됨 |
| [AutoDroid-V2](https://arxiv.org/abs/2412.18116) | 2024 / MobiSys 2025 | 앱별 fine-grained API 문서와 합성 task sample | 온디바이스 SLM이 여러 단계 스크립트를 생성하고 interpreter가 실행. 추가 정보와 실행 구조가 함께 바뀜 |
| [Mobile-Agent-E](https://arxiv.org/abs/2501.11733) | 2025 | 시각 관찰·실행 이력 + 장기 메모리 Tips와 Shortcuts | manager·perceptor·operator·reflector·notetaker, 과거 경험의 재사용 |

**가장 가까운 선행연구는 AutoDroid·MobileGPT·AppAgent·Mobile-Agent-E이다.** “사용 trace를 저장해 다음 task에 제공한다”는 범위만으로는 이들과의 차이가 충분하지 않다. 비교할 정보는 UI 수준의 절차 기억과 OS 실행 경로의 관측을 나눠 정의해야 한다.

AutoDroid의 DroidTask는 158개 task·13개 앱으로 소개되지만, 논문 §6의 completion rate는 참조 UI sequence에서 모든 행동을 맞히는 기준이다. 그 71.3%를 AndroidWorld의 실제 최종 상태 성공률과 직접 비교하면 안 된다. [AutoDroid §5–§6](https://arxiv.org/html/2308.15272)

### 3.2 범용 모델에 관찰·계획·reflection을 결합하는 계열

| 연구 | 연도 | 관찰·추가 정보 | 주요 분류 |
| --- | --- | --- | --- |
| [Mobile-Agent](https://arxiv.org/abs/2401.16158) | 2024 | screenshot에서 OCR·시각 도구로 텍스트와 아이콘 파악 | vision-centric perception·계획·실행, XML 의존을 줄인 접근 |
| [Mobile-Agent-v2](https://arxiv.org/abs/2406.01014) | 2024 | 시각 관찰·이력·역할별 메모리 | planning·decision·reflection을 나누는 협력 framework |
| [M3A / T3A](https://arxiv.org/html/2405.14573v5) | 2024 | M3A는 screenshot·SoM·접근성 요소·reflection, text variant는 접근성 표현 | 동일 환경에서 픽셀·구조·reflection을 비교할 기준 |
| [MobileUse, MadeAgents](https://arxiv.org/abs/2507.16853) | 2025 / NeurIPS 2025 | 현재 화면·진행 요약·필요시 reflection·사전 탐색 지식 | 행동부터 전체 task까지 여러 시간 범위의 오류 탐지·복구. [학회판](https://proceedings.neurips.cc/paper_files/paper/2025/hash/3994410d63ec68ce9a66011a34c9a2c4-Abstract-Conference.html) |
| [Agent S2](https://arxiv.org/abs/2504.00906) | 2025 | 관찰에 따른 계층적 계획 + 전문 grounding 모델 | generalist–specialist 구성. AndroidWorld로도 전이 평가한 범용 GUI framework |
| [Minitap mobile-use](https://arxiv.org/abs/2602.07787v2) | 2026 | 상태 capture·sub-goal 추적·입력 텍스트 재확인·기기 근거로 목표 검증 | 여러 LLM 역할과 결정적 노드를 결합한 운영 framework |

**MadeAgents의 MobileUse와 Minitap의 mobile-use는 별개 프로젝트다.** 같은 이름으로 논문·점수·구현을 합치지 않는다. [MadeAgents 논문](https://arxiv.org/abs/2507.16853), [Minitap 논문](https://arxiv.org/abs/2602.07787v2)

### 3.3 GUI 특화 모델과 학습 중심 계열

| 연구 | 최초 공개 | 주된 기여 | 비교할 때의 역할 |
| --- | --- | --- | --- |
| [CogAgent](https://arxiv.org/abs/2312.08914) | 2023 | 고해상도 screenshot 이해·GUI navigation | 시각 관찰을 직접 사용하는 초기 특화 모델 |
| [SeeClick](https://arxiv.org/abs/2401.10935) | 2024 | screenshot-only GUI grounding 사전학습 | planner가 지정한 목표 요소를 좌표로 찾는 기준 |
| [UGround](https://arxiv.org/abs/2410.05243) | 2024 | 다양한 플랫폼의 대규모 시각 grounding 데이터·모델 | grounder를 교체해 위치 찾기의 영향 분리 |
| [OS-Atlas](https://arxiv.org/abs/2410.23218) | 2024 | cross-platform grounding·action 모델과 데이터 | 보지 못한 UI로의 일반화 비교 |
| [ShowUI](https://arxiv.org/abs/2411.17465) | 2024 | 2B VLA, visual token 선택·화면/행동 이력 | 작은 시각 모델의 효율·이력 표현 기준 |
| [AutoGLM](https://arxiv.org/abs/2411.00820) | 2024 | 계획과 grounding을 나누는 intermediate interface·환경 학습 | 정보 표현과 정책 학습의 영향을 구분할 참고 |
| [UI-TARS](https://arxiv.org/abs/2501.12326) | 2025 | screenshot을 입력으로 행동·명시적 추론을 생성하는 native agent | 강한 시각 agent baseline. 모델 크기·버전·step budget 고정 필요 |
| [InfiGUI-R1](https://arxiv.org/abs/2504.14239) | 2025 | reasoning distillation + sub-goal·오류 복구 RL | 현재 저장소가 쓰는 AndroidControl 공개 평가 프로토콜의 출처 |
| [AgentCPM-GUI](https://arxiv.org/abs/2506.01391) | 2025 | 8B 모바일 agent, grounding·SFT·GRPO·간결한 행동 공간 | 작은 모델과 제한된 출력으로 모바일 실행을 개선하는 방향 |
| [Ferret-UI](https://arxiv.org/abs/2404.05719) / [Ferret-UI 2](https://arxiv.org/abs/2410.18967) | 2024 | referring·grounding·UI reasoning, 여러 플랫폼으로 확장 | UI 이해 모델과 전체 작업 실행 agent를 구분하는 사례 |
| [Ferret-UI Lite](https://arxiv.org/abs/2509.26539) | 2025 | 3B end-to-end agent, 데이터 구성·visual tool·RL | 온디바이스 규모에서 시각 정보의 효과를 볼 기준 |
| [GUI-Owl / Mobile-Agent-v3](https://arxiv.org/abs/2508.15144) | 2025 | 학습된 foundation model과 이를 사용하는 agent framework | 단일 모델 성능과 framework 효과를 분리할 사례 |
| [GUI-Owl-1.5 / Mobile-Agent-v3.5](https://arxiv.org/abs/2602.16855) | 2026 | 여러 크기의 모델, 도구·메모리·다중 플랫폼 RL | 작은 모델부터 큰 모델까지 정보 효과가 유지되는지 비교할 후보 |
| [MAI-UI](https://arxiv.org/abs/2512.22047) | 2025 | 사용자 대화·MCP·기기/클라우드 협업·online RL | GUI-only를 넘는 실행 권한·사용자 정보의 효과 |
| [Qwen-UI-Agent](https://arxiv.org/abs/2607.28227) | 2026 | 실제 기기 runtime, GUI·CLI 통합, 긴 작업 학습 | 최근 mobile-use 성능과 권한 확장의 참고. GUI-only 결과와 분리 |
| [OpenMobile-2](https://arxiv.org/abs/2610.14157) | 2026 | 공개 학습 환경·recipe, GUI와 app-native tool 결합 | 환경·학습 데이터·도구 접근의 효과를 비교할 후보 |

SFT/RL과 screenshot-only는 서로 대립하는 분류가 아니다. 전자는 **정책을 어떻게 학습했는지**, 후자는 **실행 시 무엇을 관측하는지**에 대한 분류다. 또한 모델이 과거 화면을 입력받으면 screenshot 기반이어도 시간 정보는 사용한다.

### 3.4 후보 행동을 검증하는 계열과 실행 도구

| 연구·프로젝트 | 성격 | 이 프로젝트와의 관계 |
| --- | --- | --- |
| [V-Droid](https://doi.org/10.1145/3795866.3796681) | 2025 preprint / MobiCom 2026, LLM이 후보 행동을 평가하는 verifier 중심 agent | 매번 긴 행동 문장을 생성하는 비용을 줄이는 방향. 후보 평가와 실제 입력 성공 검증은 다른 문제 |
| [Droidrun](https://droidrun.ai/) | 공개 모바일 자동화 framework·기기 연결 계층 | 실제 agent를 연결하는 engineering 비교 대상. 특정 backbone·release를 고정해 평가해야 함 |
| [Minitap mobile-use 구현](https://github.com/minitap-ai/mobile-use) | 모델 선택이 가능한 Android·iOS 자동화 software | 접근성 기반 UI 활용과 운영 검증의 비교. 공식 README 기준 실물 iOS는 지원 대상이 아니고 iOS simulator를 지원 |

V-Droid의 학회 논문은 **decision 0.7초와 step 4.3초**를 구별한다. 모델 판단 지연과 관찰·행동을 포함한 전체 지연을 섞지 않는 보고 방식이 필요하다. [V-Droid 학회 PDF](https://chrisplus.me/assets/pdf/mobicom26-vdroid.pdf)

## 4. 현재 성능을 해석하는 방법

다음은 **저자 보고 수치의 사례**이며 동일 조건으로 재평가한 순위표가 아니다. 최신 모델의 모든 결과를 망라하지 않는다.

| 출처·버전 | 보고 결과 | 의미·제약 |
| --- | --- | --- |
| [AndroidWorld 논문](https://arxiv.org/abs/2405.14573v5) | 원 논문의 best agent 30.6% | 환경 공개 당시 결과. 2026년 현 수준으로 인용하면 안 됨 |
| [UI-TARS 원 논문](https://arxiv.org/abs/2501.12326) | AndroidWorld 46.6% | 2025 native visual agent 사례. 원 논문의 모델 구성과 예산에 귀속 |
| [MobileUse](https://arxiv.org/abs/2507.16853) | AndroidWorld 62.9%, AndroidLab 44.2% | 같은 framework라도 환경에 따라 결과가 달라짐 |
| [Ferret-UI Lite](https://arxiv.org/abs/2509.26539) | 3B, AndroidWorld 28.0% | 작은 모델의 배포·정보 연구를 큰 클라우드 agent 수치와 구분 |
| [MAI-UI](https://arxiv.org/abs/2512.22047) | AndroidWorld 76.7%, MobileWorld 41.7% | 단순 benchmark의 개선이 더 복잡한 작업의 동일 성공률을 뜻하지 않음 |
| [Minitap v2, 2026-11-16](https://arxiv.org/abs/2602.07787v2) | held-out 3개 seed에서 pass@3 100.0%, 평균 성공률 98.0%, pass^3 94.0% | 적어도 한 번 성공·평균·모두 성공을 구분. 제목의 100%를 단일 시도 성공률로 쓰지 않음 |
| [Qwen-UI-Agent, 2026-07](https://arxiv.org/abs/2607.28227) | MobileWorld **GUI-only subset** 82.1% (50-step), MobileWorld-Real 92.2%, AndroidDaily 97.5% | 최근 저자 보고 사례. 실기기는 env_error를 분모에서 제외하고 VLM judge 사용. GUI·CLI·batch action 등 평가별 harness와 허용 권한 확인 필요 |

따라서 연구 질문 1은 “현재 성공률은 몇 %인가”보다 **고정한 모델·정보·권한·예산에서, 어떤 유형의 작업이 얼마나 자주 실패하는가**로 구체화하는 편이 좋다.

실험 결과에는 최소한 모델 checkpoint와 추론 설정, 화면·트리 입력 범위, 행동 종류, 사전 탐색·시연·메모리 여부, task/seed, 앱·Android 버전, step·시간·재시도 예산, 성공 판정 방식을 기록한다. pass@1과 pass@k를 별도로 보고하고, 한 번의 평균 성능과 반복 실행의 신뢰도를 나눠 본다.

## 5. Android input와 GUI stack에서 제공할 정보

다음은 **공식 API·trace로 얻을 수 있는 정보와 프로젝트의 연구 후보를 연결한 분류**다. 표의 기대 효과는 검증할 가설이다. 일반 앱·AccessibilityService·ADB/test·시스템 계측 권한을 동일한 것으로 취급하지 않는다.

| 정보 종류 | Android의 정보원 | agent에 제공할 형태 | 검증할 가설·한계 |
| --- | --- | --- | --- |
| 화면의 시각 정보 | screenshot, 화면 capture | 현재 화면·변화 영역·관련 crop | canvas·아이콘을 읽는 데 유용. 요소의 실제 입력 가능성을 픽셀만으로 보장하지 못함 |
| 요소의 의미·상태·행동 | AccessibilityNodeInfo, 접근성 hierarchy | text·description·bounds·checked·selected·enabled·scrollable·action list | 위치·스위치 상태·가능한 행동을 명확하게 함. 앱의 접근성 구현과 노드 갱신에 의존 |
| UI 변화의 시간 정보 | AccessibilityEvent | 클릭·텍스트·스크롤·창 변화 event와 관측 전후 차이 | 고정 sleep보다 적절한 관측 시점을 찾을 후보. event가 목표 완료 증명은 아님 |
| 창·포커스·겹침 | AccessibilityWindowInfo, WindowManager·SurfaceFlinger trace | 활성 창·입력 focus·IME·dialog·touchable region·겹침 정보 | 다른 창으로 간 입력과 가려진 요소 진단. 추가 권한·버전 의존 |
| 입력 전달·응답 | input trace, InputDispatcher/InputTransport 계측 | 대상 window·event ID·전달/응답·drop/cancel 근거 | 입력이 실제 경로에 들어갔는지 구분. ACK는 사용자 목표 달성을 뜻하지 않음 |
| 앱 내부 UI 처리 | View dispatch·click·text change, 프레임워크/앱 계측 | 입력과 연결된 dispatch·처리 결과 | 단순 전달과 UI handler 처리 구분. 관측 범위 밖의 앱·custom rendering에 유의 |
| 프레임 진행·표시 | Choreographer/HWUI, FrameTimeline, BufferQueue, SurfaceFlinger·fence | 해당 행동 뒤 frame 제출·latch·지원되는 present·지연 요약 | 오래된 화면을 다시 판단하는 문제와 불필요한 대기 감소 후보. 표시와 업무 성공은 다른 사실 |
| 과거의 사용 경험 | 위 관측들을 연결한 세션 trace | 관련 절차·sub-goal·실패와 복구·현재 상태와의 차이 | MobileGPT·AutoDroid 등의 UI 메모리에 비해 실행 근거가 주는 추가 가치 검사 |
| 업무 결과의 내부 상태 | 앱 DB·파일·설정값·백엔드 | 독립 evaluator의 성공 판정 | 원칙적으로 평가 채널에 둠. agent에 주려면 별도 privileged observation 조건으로 명시 |

공식 근거: [AccessibilityNodeInfo](https://developer.android.com/reference/android/view/accessibility/AccessibilityNodeInfo), [AccessibilityService](https://developer.android.com/guide/topics/ui/accessibility/service), [Winscope input·SF trace 수집](https://source.android.com/docs/core/graphics/winscope/capture/adb), [SurfaceFlinger 상태·입력 영역](https://source.android.com/docs/core/graphics/winscope/analyze/sf), [graphics architecture](https://source.android.com/docs/core/graphics/architecture), [Perfetto FrameTimeline](https://perfetto.dev/docs/data-sources/frametimeline).

Android에는 이미 input·window·render trace와 UI 안정화 API가 존재한다. **모든 신호를 새로 계측해야 한다거나, 기존 도구에는 대기·변화 감지가 없다고 가정하면 안 된다.** 예를 들어 UI Automator는 window update 대기와 트리·선택적으로 이미지의 안정화 검사를 제공한다. 이런 기준과 비교해야 한다. [UiDevice](https://developer.android.com/reference/androidx/test/uiautomator/UiDevice), [UiObject2Ext](https://developer.android.com/reference/androidx/test/uiautomator/UiObject2Ext)

현재 저장소의 [GUI 계측](gui-tracing.md)과 [증거 계약](../interfaces/evidence-and-storage.md)은 구현된 로그와 목표 인터페이스를 구분한다. 정보 실험에서도 **입력 전달 → 앱 처리 → 프레임 제출 → 표시 → 목표 달성**을 각각 다른 사실로 다룬다. 미관측은 실패와 같지 않으며, 지원되지 않는 present fence를 트리 안정화로 대체해 실제 표시라고 기록하지 않는다.

## 6. 이 프로젝트의 비교 설계

### 6.1 우선 사용할 평가 조합

| 목적 | 우선 대상 | 이유 |
| --- | --- | --- |
| 현재 전체 수행 성능 | AndroidWorld | 이미 준비된 공식 실행·집계 환경과 연결 가능 |
| 관찰 정보와 지시 수준 비교 | AndroidControl high/low | screenshot·접근성·단계별 지시의 영향을 분리 |
| 긴 작업·여러 앱 | MobileWorld 또는 SPA-Bench | 단일 앱 중심 결과의 바깥 범위 확인 |
| 새 기기·UI·언어 | B-MoCA | 정보 효과가 환경 변화에도 유지되는지 검사 |
| 같은 목표의 새 앱 | AnyAppBench | 앱별 메모리와 앱을 넘는 지식의 차이 검사 |
| 다른 올바른 경로의 인정 | LlamaTouch | 참조 행동 불일치가 실제 실패인지 검토 |
| 폐쇄형 실제 앱 확장 | AndroidDaily | 외부 관측으로 판정할 때의 현실성 확인 |

이는 실행 우선순위 제안이며 추가 벤치마크를 설치하거나 실행한 결과가 아니다. 현재 저장소의 실제 프로토콜은 [reference benchmark protocol](reference-benchmark-protocol.md), [접근성 입력 비교](androidcontrol-accessibility-comparison.md)에 있다.

AndroidWorld의 공식 Android 13 환경과 계측된 AOSP/실기기 환경은 서로 다른 평가 조건이다. 계측을 위해 OS를 바꿨다면 공식 결과와 별도로 표시하고, 가능하면 동일 OS·앱에 계측만 켜고 끄는 paired 비교를 설계한다.

### 6.2 정보의 효과를 분리하는 ablation

| 조건 | 제공하는 정보 | 분리하려는 효과 |
| --- | --- | --- |
| V | screenshot + 목표 | 시각 기준 |
| S | 접근성 표현 + 목표 | 구조·의미 기준. text-only 모델도 비교 가능 |
| V+S | screenshot + 접근성 | 두 modality의 상보성 |
| +H | 동일 base + 과거 화면·행동·진행 요약 | 일반적인 history 효과 |
| +M | 동일 base + 관련 앱 메모리·시연 절차 | AutoDroid/MobileGPT류 지식 효과 |
| +E | 동일 base + 접근성 event·UI delta | 공개 API 수준의 시간·변화 정보 효과 |
| +W | 동일 base + 창·입력 focus·IME 상태 | 잘못된 창·입력 대상 진단 효과 |
| +I | 동일 base + 입력 전달·응답·앱 처리 근거 | 화면 관찰만으로 모호한 실행 사실의 효과 |
| +R | 동일 base + frame 진행·관측 시점 근거 | 비동기 UI와 stale observation 문제의 효과 |
| +C | 동일 base + 입력–UI–frame 연결을 포함한 관련 trace 요약 | 단순 history/memory 이상의 연결 정보 효과 |

각 행의 `+`는 반드시 위 행에 누적한다는 의미가 아니다. 먼저 공통 base에서 각 정보를 하나씩 추가하고, 도움이 되는 조합을 확인한다. V와 S는 같은 입력을 처리할 수 있는 모델에서 비교하고, text-only 모델은 별도의 track으로 둔다.

정보를 추가하며 모델·행동 공간·최대 단계·복구 정책까지 동시에 바꾸면 정보 자체의 효과를 알기 어렵다. 특히 R 조건은 **agent에 신호를 알려주는 효과**와 **실행기가 더 적절히 기다리는 효과**를 나눠 비교한다. M 조건은 사전 탐색 비용과 처음 보는 앱/이미 학습한 앱을 분리하고, 평가 task의 정답 경로를 미리 넣지 않는다.

관련 trace 요약이 길어지는 효과를 통제하려면 같은 token 예산의 일반 history, 무관한 과거 trace, 연결 관계를 섞은 trace를 대조 조건으로 고려한다. 연결 정보가 유용하다는 주장에는 native ID로 확인한 연결·후보 연결·시간상 가까움만 있는 경우를 구별한다. 관찰된 연결만으로 업무 의미의 인과성이 증명되는 것은 아니다.

### 6.3 보고할 측정값

- **성능:** 전체 목표 성공률, task 유형별 성공률, pass@1·pass@k·반복 신뢰도, seed별 분산과 신뢰구간.
- **실패:** 목표/계획 오류, 화면 이해, 요소 grounding, 잘못된 창·focus, 입력 미전달·취소, 관측 시점, history 손실, 복구 실패, 잘못된 완료 선언.
- **효율:** 전체 wall-clock 시간, 모델 판단 시간, 관찰·행동·대기 시간, 호출·token·비용, 온디바이스 자원.
- **시스템 비용:** trace 수집·요약 지연과 오버헤드, event 손실·coverage, 관측의 신선도.
- **판정 품질:** 독립 evaluator와 agent의 완료 선언 일치, VLM 판정의 사람 검증 표본, 여러 올바른 경로 인정 여부.

## 7. 우선 정독할 연구와 논문에서의 배치

| 우선 묶음 | 연구 | 읽을 질문 |
| --- | --- | --- |
| 평가의 기반 | AndroidWorld, AndroidControl, LlamaTouch | 다음 행동의 정답과 실제 목표 달성을 어떻게 구분하는가? |
| 가장 가까운 정보·메모리 연구 | AutoDroid, MobileGPT, AppAgent, Mobile-Agent-E | 무엇을 기록·요약·검색하고, 새 task에서 어떤 정보를 제공하는가? |
| 실행 후 관찰과 복구 | M3A/T3A, MobileUse, Minitap | 어떤 근거로 행동 성공·실패·완료·재시도를 결정하는가? |
| 작은 모델과 정책 학습 | AutoDroid-V2, InfiGUI-R1, AgentCPM-GUI, Ferret-UI Lite | 추가 정보의 효과를 모델 학습·코드 실행 효과와 어떻게 분리하는가? |
| 실제성·일반화 확장 | MobileWorld, AndroidDaily, VenusBench-Mobile, AnyAppBench | 고정 환경 밖에서 부족해지는 정보는 무엇인가? |
| 최근 확장 | GUI-Owl-1.5, MAI-UI, Qwen-UI-Agent, OpenMobile-2 | GUI 외 도구·사용자 대화·대규모 환경 학습이 어떤 권한과 정보를 추가하는가? |

Related Work 본문은 **① 모바일 평가와 평가기의 차이 ② 시각·구조 기반 GUI agent ③ 앱 지식·시연·장기 메모리 ④ 실행 검증·시간 정보·Android 시스템 관측**으로 구성할 수 있다. 배경 서베이로 [OS Agents, ACL 2025](https://aclanthology.org/2025.acl-long.369/)를 함께 참고한다.

현재 단계에서 타당한 연구 주장은 **“모바일 GUI agent에 제공되는 정보의 종류를 구분하고, Android 실행 경로의 추가 관측이 계획·grounding·동기화·복구·완료 판정 중 어디를 개선하는지 측정한다”**이다. “처음으로 메모리를 제공한다”, “처음으로 결과를 확인한다”, “화면 표시를 확인하면 task 성공을 안다”는 주장은 이 조사와 맞지 않는다.
