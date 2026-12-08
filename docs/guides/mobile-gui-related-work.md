# Research related to Android and mobile GUI automation

Survey date: **2026-12-06**. Android and mobile benchmarks and GUI and mobile-use agents are classified against CausalityFlinger’s three research questions.

[Fifty-seven individual reviews and a classification index](../../related_work/README.md), written after reading the paper texts, are provided alongside this guide. Each review records the version read, the method, and an interpretation of the evaluation conditions and metrics.

1. How well do current agents perform real mobile tasks?
2. Which added observation, history, and execution information improves performance?
3. Where in the Android input and GUI stack can that information be obtained?

The core comparison targets are **UI information representation, app knowledge and usage history, and post-action verification**. The idea of providing app memory or usage history already exists in AutoDroid, MobileGPT, AppAgent, and others. This project’s research candidate is to show, by controlled experiment, **what additional value system evidence about input delivery, app handling, and frame progress has relative to existing observations and history**. This is a research hypothesis; it does not mean novelty or a performance improvement has been confirmed.

Years are mainly the year of first public release, and a confirmed venue is marked separately. Sizes in the tables below are for the stated paper version. Papers, official projects, and official Android documents were preferred. This is not a list that performed a systematic review of the whole bibliography or a code audit of every implementation.

## 1. Classification criteria

Benchmarks and agents must be classified on different axes. Several classifications can apply to one study at the same time.

| Subject | Classification axis | Distinction |
| --- | --- | --- |
| Benchmark | Evaluation unit | UI understanding and grounding / next action from a recorded state / full goal achievement of a real execution |
| Benchmark | Environment | Static data / real Android emulator / physical device / a simulator that imitates a mobile UI |
| Benchmark | Success judgment | Match to a reference action / required state or checkpoint / DB, file, or setting value / human or VLM judgment |
| Benchmark | Difficulty and generalization | Single app / several apps / a new app / device, language, or UI change / popups and ambiguous instructions |
| Agent | Current observation | screenshot / OCR and icons / accessibility and XML / a combination of two observations / system execution information |
| Agent | Past information | None / action history / screen history / demonstration / app transition graph / reusable procedure |
| Agent | Decision making | Direct generation of the next action / planner and grounder separated / cooperation of several roles / code generation / verification of candidate actions |
| Agent | Learning and deployment | prompting / SFT / RL / cloud / on-device / device and cloud cooperation |
| Agent | Action authority | Coordinates, keys, and text / accessibility element action / launching an app / combined use of API, MCP, and CLI |

**Grounding accuracy, offline action accuracy, and online task success are different measurements.** In particular, the low-level condition, which gives step-by-step instructions for the correct answer, is separated from the high-level condition, which gives only the user goal. AndroidControl supports this distinction explicitly. [AndroidControl paper](https://arxiv.org/abs/2406.03679)

## 2. Android and mobile benchmarks

### 2.1 UI understanding and grounding

| Study | Year and scope | Information provided and evaluation | Role in this project |
| --- | --- | --- | --- |
| [Rico](https://doi.org/10.1145/3126594.3126651) | 2017, Android UI corpus | Screens, view hierarchies, and interaction material. Data originally for GUI design research | Background material for structure and pixel representations. Not interpreted as a full-task success-rate benchmark |
| [ScreenSpot / SeeClick](https://arxiv.org/abs/2401.10935) | 2024, mobile, desktop, and web | Grounding that finds a location from a screenshot and an element instruction | A check that separates a wrong plan from a wrong click location. The mobile portion is tallied separately |
| [ScreenSpot-Pro](https://arxiv.org/abs/2504.07981) | 2025, professional high-resolution GUI | Finding fine elements across 23 apps, 5 industries, and 3 OSes | Reference for high-resolution grounding. Not classified as an Android-centered benchmark |
| [AMEX](https://arxiv.org/abs/2407.17490) | 2024, 110 apps and more than 104K screenshots | Element location, functional descriptions of screens and elements, and multi-step actions | The effect of adding a functional description beyond coordinates, and comparison of complex action prediction |

### 2.2 Datasets that predict an action from a recorded screen

| Study | Scale and scope | Information and main features | Evaluation interpretation and use |
| --- | --- | --- | --- |
| [MoTIF](https://arxiv.org/abs/2104.08560) | 2021, mobile app tasks | Includes impossible instructions and follow-up questions, not only feasible instructions | Study of the information needed for task feasibility and ambiguity |
| [Android in the Wild, AITW](https://papers.nips.cc/paper/2023/hash/bbbb6308b402fe909c39dd29950c32e0-Abstract-Datasets_and_Benchmarks.html) | 2023, about 715K episodes, 30K unique instructions, Android 10–13, 8 devices | Human screen and action demonstrations. Device, OS, and task variation | Large-scale action learning and generalization. Matching the action on a reference screen does not guarantee real execution success |
| [AndroidControl](https://arxiv.org/abs/2406.03679) | 2024, 15,283 demonstrations, 833 apps | Screenshot, accessibility tree, high-level goal, and step-level low-level instructions. [Official data description](https://github.com/google-research/google-research/tree/master/android_control) | The core offline baseline of the current repository. Well suited to separating planning load from grounding load, and pixel from tree conditions |
| [Android in the Zoo, AITZ](https://arxiv.org/abs/2403.02713) | 2024, 18,643 screen-action pairs | CoAT annotation that expresses the thought of the previous action, the current screen, and the next action | Comparison of the effect of screen description, history, and reasoning annotation. Distinguish generated descriptions from real system observations |
| [GUI Odyssey / GUIOdyssey](https://openaccess.thecvf.com/content/ICCV2025/papers/Lu_GUIOdyssey_A_Comprehensive_Dataset_for_Cross-App_GUI_Navigation_on_Mobile_ICCV_2025_paper.pdf) | First released 2024; ICCV 2025 version has 8,334 episodes, 212 apps, and 15.3 steps on average | Actions that move across several apps, and semantic annotation of screens and history | Study of keeping information between apps and of memory for long tasks. The early arXiv’s 7,735 episodes and 201 apps are not mixed with this version |
| [Mobile-Bench-v2](https://arxiv.org/abs/2505.11891) | 2025 | Offline multi-path evaluation, popup and ad noise, and ambiguous instructions and Q&A | Complements the limit of a single reference path. The v2 in the name does not mean it is an online Android benchmark |

These datasets are suited to evaluating **which action should be chosen in the state given now**. Whether input was delivered after the action, when the screen was updated, and whether recovery from a wrong state happens require a real execution environment.

### 2.3 Benchmarks that execute on real Android

| Study | Release and scale | Environment and evaluation | Strengths, limits, and fit for the project |
| --- | --- | --- | --- |
| [AndroidWorld](https://arxiv.org/abs/2405.14573) | 2024, 116 tasks, 20 apps | Android 13 emulator, parameterized initialization and goals, judgment based on system state | The main baseline for a reproducible full-task success rate. Screenshot and accessibility tree supported. A fixed set of apps and OS, and a limited task distribution |
| [AndroidLab](https://arxiv.org/abs/2410.24024) | 2024, 138 tasks, 9 apps | A fixed AVD and an action space shared by text and multimodal agents | Suited to comparing observation modality and models. Limited number of apps and environmental diversity |
| [SPA-Bench](https://arxiv.org/abs/2410.15164) | 2024 / ICLR 2025, 340 tasks | English and Chinese, single app and several apps, integrated execution and automatic judgment of several agents | Compares termination errors, time, and cost as well as success. Error of external apps and of the evaluator must be managed. [Official setup](https://ai-agents-2030.github.io/SPA-Bench/) |
| [LlamaTouch](https://arxiv.org/abs/2404.16054) | 2024 / UIST 2024, 496 tasks | Real mobile execution, essential-state annotation of screenshots and trees, and multi-stage matching | Accepts a path that reached the required state even if it differs from the reference action. Annotation cost and judgment scope exist |
| [MobileAgentBench](https://arxiv.org/abs/2406.08184) | 2024, 100 tasks, 10 open-source apps | Tasks by difficulty and automatic evaluation | A relatively small automatic execution and evaluation baseline. Separate from Mobile-Bench |
| [AndroidArena](https://arxiv.org/abs/2402.06596) | 2024 / KDD 2024 | Cooperation across apps and user constraints; evaluation that considers non-unique correct answers | A basis for classifying understanding, reasoning, exploration, and reflection failures |
| [B-MoCA](https://arxiv.org/abs/2404.16660v3) | 2024; the 2025 v3 has 131 everyday tasks | Randomization of device configuration such as UI layout and language | Checks whether added information is valid only for a particular layout or language. Distinguished from the early version’s 60 tasks |

AndroidWorld’s environment provides both a screenshot and an accessibility tree, and M3A uses before-and-after screen comparison and reflection. The claim that **“existing work does not look at the result after an action” is therefore inaccurate.** To differentiate, the difference between a result estimated from the screen and execution evidence obtained directly from the input and render layers must be validated. [AndroidWorld §3.2, §4.1, and Appendix C](https://arxiv.org/html/2405.14573v5)

### 2.4 Benchmarks that extend realism, generalization, and tool use

| Study | Release and scale | Additional capability evaluated | Points to watch when using it |
| --- | --- | --- | --- |
| [Mobile-Bench](https://aclanthology.org/2024.acl-long.478/) | ACL 2024, 832 entries, 103 APIs | Combined GUI and API use, single-app and multi-app planning, and CheckPoint evaluation | Authority must be aligned with an agent that can perform only GUI actions |
| [MobileWorld](https://arxiv.org/abs/2512.19432) | 2025, 201 tasks, 20 apps | Long tasks, cooperation across apps, dialogue with the user, and MCP tools. Judgment with controllable apps and a backend | Distinguish the full benchmark from the GUI-only subset. Do not leak evaluator DB access as agent input |
| [MobileSafetyBench](https://arxiv.org/abs/2410.17520) | 2024, 2026 revision | Side effects, misuse, indirect prompt injection, and similar cases | Reference for evaluating forbidden changes and instruction following separately from success |
| [VenusBench-Mobile](https://arxiv.org/abs/2604.06182) | 2026 | Tasks centered on user intent, failure diagnosis by capability, and environmental change | Directly related work for diagnosing how perception and memory affect failure |
| [AndroidDaily](https://arxiv.org/abs/2605.27761) | 2026, 350 tasks, 94 apps | Real closed apps, and GRADE evaluation that uses criteria observable from outside | Useful when extending to commercial apps. A VLM-based judgment is not equated with a deterministic DB-based correct answer |
| [AnyAppBench](https://arxiv.org/abs/2609.34139) | 2026, 100 templates, 52 apps, 520 task–app pairs | The goal is fixed and the task moves to a different app with the same function | Separates memorizing an app from understanding a goal. Reports that providing subgoals alone does not close the generalization gap |

MobileWorld controls evaluation with open-source replacement apps and backend access. AndroidDaily judges from external guidance and a visual execution trace because the internal state of closed apps is hard to read. The two methods are different choices between reproducibility and realism. [MobileWorld](https://arxiv.org/abs/2512.19432), [AndroidDaily](https://arxiv.org/abs/2605.27761)

### 2.5 Environment construction and large-scale learning infrastructure

| Study | Character | Relation to the project |
| --- | --- | --- |
| [AndroidEnv](https://arxiv.org/abs/2105.13231) | 2021, an RL platform and touch interface based on the Android emulator | Foundational work on the execution environment. Distinguish it from AndroidWorld’s task set |
| [Mobile-Env](https://github.com/X-LANCE/Mobile-Env) | 2024, a toolkit for building a controllable and reproducible Android GUI benchmark | Reference for intermediate instructions, reward, and how to reproduce dynamic content |
| [MobileGym](https://arxiv.org/abs/2605.26114v3) | 2026, a browser-hosted mobile environment, 416 task templates, 28 apps | Deterministic evaluation and parallel RL with structured JSON state. Study of the real Android input and render stack is still required separately |
| [MobileGym++ / OpenMobile-2](https://arxiv.org/abs/2610.14157) | 2026, an environment that imitates commercial apps, an Android environment, and combined use of GUI and app-native tools | A design reference for comparing GUI-only and combined tool use on the same task suite |

A high score on a UI that only looks mobile does not mean that real Android input delivery, window transitions, and rendering delay have been solved. Simulator performance and physical-device performance must be separated.

## 3. GUI agents and mobile-use agents

### 3.1 The line that uses demonstrations and app memory

| Study | Year and venue | Observation and added information | Core method and comparison meaning |
| --- | --- | --- | --- |
| [SUGILITE](https://www.cs.cmu.edu/~NatProg/papers/p6038-li-Sugilite-CHI2017.pdf) | CHI 2017 | Natural language, user demonstration, and the Android accessibility UI hierarchy | Generalization by turning a demonstration into parameterized automation. Early directly related work on reusing usage history |
| [AutoDroid](https://arxiv.org/abs/2308.15272) | 2023 / MobiCom 2024 | A concise UI representation plus a UI Transition Graph and app memory obtained by exploration | Provides per-app knowledge and simulated tasks. A required comparison target for information-addition ablations |
| [MobileGPT](https://arxiv.org/abs/2312.03003) | 2023 / MobiCom 2024 | An HTML representation of the accessibility tree plus hierarchical app memory of screens, subtasks, and actions | explore–select–derive–recall. Knowledge collection through a user-usage monitor and exploration, and procedure reuse |
| [AppAgent](https://arxiv.org/abs/2312.13771) | 2023 / CHI 2025 | Screenshot plus numbered marks based on XML elements, plus knowledge documents from exploration and human demonstration | Exploration and demonstration stages separated from the execution stage. Must not be classified as a pure screenshot-only baseline |
| [AutoDroid-V2](https://arxiv.org/abs/2412.18116) | 2024 / MobiSys 2025 | Per-app fine-grained API documents and synthetic task samples | An on-device SLM generates a multi-step script and an interpreter executes it. Added information and execution structure change together |
| [Mobile-Agent-E](https://arxiv.org/abs/2501.11733) | 2025 | Visual observation and execution history plus long-term memory Tips and Shortcuts | manager, perceptor, operator, reflector, and notetaker; reuse of past experience |

**The closest prior work is AutoDroid, MobileGPT, AppAgent, and Mobile-Agent-E.** The scope “store a usage trace and provide it to the next task,” by itself, is not a sufficient difference from them. The information to compare must be defined by separating UI-level procedural memory from observation of the OS execution path.

AutoDroid’s DroidTask is introduced as 158 tasks and 13 apps, but the completion rate in paper §6 is the criterion of matching every action in the reference UI sequence. That 71.3% must not be compared directly with AndroidWorld’s real final-state success rate. [AutoDroid §5–§6](https://arxiv.org/html/2308.15272)

### 3.2 The line that combines observation, planning, and reflection with a general model

| Study | Year | Observation and added information | Main classification |
| --- | --- | --- | --- |
| [Mobile-Agent](https://arxiv.org/abs/2401.16158) | 2024 | Text and icons identified from a screenshot with OCR and visual tools | Vision-centric perception, planning, and execution; an approach that reduces dependence on XML |
| [Mobile-Agent-v2](https://arxiv.org/abs/2406.01014) | 2024 | Visual observation, history, and per-role memory | A cooperative framework that separates planning, decision, and reflection |
| [M3A / T3A](https://arxiv.org/html/2405.14573v5) | 2024 | M3A uses screenshot, SoM, accessibility elements, and reflection; the text variant uses an accessibility representation | A baseline for comparing pixels, structure, and reflection in the same environment |
| [MobileUse, MadeAgents](https://arxiv.org/abs/2507.16853) | 2025 / NeurIPS 2025 | The current screen, a progress summary, reflection when needed, and knowledge from prior exploration | Error detection and recovery across several time ranges, from an action up to the whole task. [Venue version](https://proceedings.neurips.cc/paper_files/paper/2025/hash/3994410d63ec68ce9a66011a34c9a2c4-Abstract-Conference.html) |
| [Agent S2](https://arxiv.org/abs/2504.00906) | 2025 | Hierarchical planning according to the observation plus a specialist grounding model | A generalist–specialist composition. A general GUI framework also evaluated by transfer to AndroidWorld |
| [Minitap mobile-use](https://arxiv.org/abs/2602.07787v2) | 2026 | State capture, subgoal tracking, rechecking input text, and goal verification from device evidence | An operations framework that combines several LLM roles with deterministic nodes |

**MadeAgents’ MobileUse and Minitap’s mobile-use are separate projects.** Papers, scores, and implementations are not merged under the same name. [MadeAgents paper](https://arxiv.org/abs/2507.16853), [Minitap paper](https://arxiv.org/abs/2602.07787v2)

### 3.3 GUI-specialized models and the learning-centered line

| Study | First release | Main contribution | Role when comparing |
| --- | --- | --- | --- |
| [CogAgent](https://arxiv.org/abs/2312.08914) | 2023 | High-resolution screenshot understanding and GUI navigation | An early specialized model that uses visual observation directly |
| [SeeClick](https://arxiv.org/abs/2401.10935) | 2024 | Screenshot-only GUI grounding pretraining | A baseline that finds, as coordinates, the target element specified by the planner |
| [UGround](https://arxiv.org/abs/2410.05243) | 2024 | Large-scale visual grounding data and models across platforms | Separates the effect of locating by swapping the grounder |
| [OS-Atlas](https://arxiv.org/abs/2410.23218) | 2024 | A cross-platform grounding and action model, and data | Comparison of generalization to unseen UIs |
| [ShowUI](https://arxiv.org/abs/2411.17465) | 2024 | A 2B VLA, visual-token selection, and screen and action history | A baseline for efficiency and history representation of a small visual model |
| [AutoGLM](https://arxiv.org/abs/2411.00820) | 2024 | An intermediate interface that separates planning from grounding, and environment learning | A reference for separating the effect of information representation from policy learning |
| [UI-TARS](https://arxiv.org/abs/2501.12326) | 2025 | A native agent that takes a screenshot and generates actions and explicit reasoning | A strong visual-agent baseline. Model size, version, and step budget must be fixed |
| [InfiGUI-R1](https://arxiv.org/abs/2504.14239) | 2025 | Reasoning distillation plus RL for subgoals and error recovery | The source of the public AndroidControl evaluation protocol used by the current repository |
| [AgentCPM-GUI](https://arxiv.org/abs/2506.01391) | 2025 | An 8B mobile agent, grounding, SFT, GRPO, and a compact action space | A direction that improves mobile execution with a small model and limited output |
| [Ferret-UI](https://arxiv.org/abs/2404.05719) / [Ferret-UI 2](https://arxiv.org/abs/2410.18967) | 2024 | Referring, grounding, and UI reasoning, extended to several platforms | An example that distinguishes a UI-understanding model from a full-task execution agent |
| [Ferret-UI Lite](https://arxiv.org/abs/2509.26539) | 2025 | A 3B end-to-end agent, data composition, visual tools, and RL | A baseline for seeing the effect of visual information at on-device scale |
| [GUI-Owl / Mobile-Agent-v3](https://arxiv.org/abs/2508.15144) | 2025 | A trained foundation model and an agent framework that uses it | An example that separates single-model performance from framework effect |
| [GUI-Owl-1.5 / Mobile-Agent-v3.5](https://arxiv.org/abs/2602.16855) | 2026 | Models of several sizes, and RL for tools, memory, and multiple platforms | A candidate for comparing whether the information effect holds from small models to large models |
| [MAI-UI](https://arxiv.org/abs/2512.22047) | 2025 | User dialogue, MCP, device and cloud cooperation, and online RL | The effect of execution authority and user information beyond GUI-only |
| [Qwen-UI-Agent](https://arxiv.org/abs/2607.28227) | 2026 | A real-device runtime, integrated GUI and CLI, and long-task learning | A reference for recent mobile-use performance and expanded authority. Separated from GUI-only results |
| [OpenMobile-2](https://arxiv.org/abs/2610.14157) | 2026 | A public learning environment and recipe, combining GUI and app-native tools | A candidate for comparing the effect of environment, training data, and tool access |

SFT/RL and screenshot-only are not opposing classifications. The former classifies **how the policy was learned**, and the latter classifies **what is observed at execution time**. Also, if the model receives past screens as input, it uses temporal information even when it is screenshot-based.

### 3.4 The line that verifies candidate actions, and execution tools

| Study or project | Character | Relation to this project |
| --- | --- | --- |
| [V-Droid](https://doi.org/10.1145/3795866.3796681) | 2025 preprint / MobiCom 2026, a verifier-centered agent in which an LLM scores candidate actions | A direction that reduces the cost of generating a long action sentence every time. Scoring candidates and verifying real input success are different problems |
| [Droidrun](https://droidrun.ai/) | A public mobile-automation framework and device-connection layer | An engineering comparison target for connecting a real agent. A specific backbone and release must be fixed for evaluation |
| [Minitap mobile-use implementation](https://github.com/minitap-ai/mobile-use) | Android and iOS automation software with a selectable model | Comparison of accessibility-based UI use and operational verification. Per the official README, physical iOS is not a supported target and the iOS simulator is supported |

V-Droid’s venue paper distinguishes **decision 0.7 seconds and step 4.3 seconds**. A reporting method is needed that does not mix model-judgment latency with the full latency that includes observation and action. [V-Droid venue PDF](https://chrisplus.me/assets/pdf/mobicom26-vdroid.pdf)

## 4. How to interpret current performance

The following are **examples of author-reported numbers**, not a ranking table re-evaluated under identical conditions. They do not cover every result of the latest models.

| Source and version | Reported result | Meaning and constraint |
| --- | --- | --- |
| [AndroidWorld paper](https://arxiv.org/abs/2405.14573v5) | Best agent in the original paper, 30.6% | A result from when the environment was released. It should not be cited as the 2026 level |
| [UI-TARS original paper](https://arxiv.org/abs/2501.12326) | AndroidWorld 46.6% | A 2025 native visual agent example. Attributed to the original paper’s model configuration and budget |
| [MobileUse](https://arxiv.org/abs/2507.16853) | AndroidWorld 62.9%, AndroidLab 44.2% | Even the same framework produces different results depending on the environment |
| [Ferret-UI Lite](https://arxiv.org/abs/2509.26539) | 3B, AndroidWorld 28.0% | Deployment and information research on a small model is kept distinct from large cloud-agent numbers |
| [MAI-UI](https://arxiv.org/abs/2512.22047) | AndroidWorld 76.7%, MobileWorld 41.7% | An improvement on a simpler benchmark does not mean the same success rate on a more complex task |
| [Minitap v2, 2026-11-16](https://arxiv.org/abs/2602.07787v2) | pass@3 100.0%, mean success rate 98.0%, and pass^3 94.0% on 3 held-out seeds | Distinguish success at least once, the mean, and success on every run. The 100% in the title is not used as a single-attempt success rate |
| [Qwen-UI-Agent, 2026-07](https://arxiv.org/abs/2607.28227) | MobileWorld **GUI-only subset** 82.1% (50-step), MobileWorld-Real 92.2%, AndroidDaily 97.5% | A recent author-reported example. On physical devices, env_error is excluded from the denominator and a VLM judge is used. The harness and allowed authority of each evaluation, including GUI, CLI, and batch action, must be checked |

Research question 1 is therefore better made concrete as **how often which types of task fail, under a fixed model, information, authority, and budget**, rather than as “what is the current success rate in percent.”

An experimental result records at least the model checkpoint and inference settings, the screen and tree input scope, the action kinds, whether prior exploration, demonstration, or memory was used, the task and seed, the app and Android version, the step, time, and retry budget, and the success-judgment method. pass@1 and pass@k are reported separately, and mean performance of one run is separated from reliability across repeated runs.

## 5. Information that can be provided from the Android input and GUI stack

The following is **a classification that connects information obtainable from official APIs and traces to the project’s research candidates**. Expected effects in the table are hypotheses to validate. A general app, an AccessibilityService, ADB and test, and system-instrumentation privileges are not treated as the same thing.

| Information kind | Android source | Form provided to the agent | Hypothesis to validate, and limits |
| --- | --- | --- | --- |
| Visual information of the screen | screenshot, screen capture | The current screen, changed regions, and a relevant crop | Useful for reading canvas and icons. Pixel data alone cannot guarantee that an element can actually receive input |
| Meaning, state, and actions of an element | AccessibilityNodeInfo, accessibility hierarchy | text, description, bounds, checked, selected, enabled, scrollable, and the action list | Makes location, switch state, and possible actions explicit. Depends on the app’s accessibility implementation and on node updates |
| Temporal information of UI change | AccessibilityEvent | Click, text, scroll, and window-change events, and the difference before and after an observation | A candidate for finding an appropriate observation time rather than a fixed sleep. An event is not proof that the goal is complete |
| Window, focus, and overlap | AccessibilityWindowInfo, WindowManager and SurfaceFlinger traces | The active window, input focus, IME, dialog, touchable region, and overlap information | Diagnosis of input that went to another window and of occluded elements. Extra permissions and version dependence |
| Input delivery and response | input trace, InputDispatcher/InputTransport instrumentation | The target window, event ID, delivery and response, and drop or cancel evidence | Distinguishes whether the input entered the real path. An ACK does not mean the user goal was achieved |
| In-app UI handling | View dispatch, click, and text change; framework and app instrumentation | Dispatch and handling results connected to the input | Distinguishes mere delivery from UI-handler handling. Take care with apps and custom rendering outside the observation scope |
| Frame progress and display | Choreographer/HWUI, FrameTimeline, BufferQueue, SurfaceFlinger and fences | Frame submission, latch, supported present, and a delay summary after the action | A candidate for the problem of judging a stale screen again and for reducing unnecessary waiting. Display and task success are different facts |
| Past usage experience | Session traces that connect the observations above | Related procedures, subgoals, failure and recovery, and the difference from the current state | A check of the additional value that execution evidence provides relative to UI memory such as MobileGPT and AutoDroid |
| Internal state of the task result | App DB, files, setting values, and the backend | Success judgment by an independent evaluator | In principle placed on the evaluation channel. If it is given to the agent, state it as a separate privileged-observation condition |

Official sources: [AccessibilityNodeInfo](https://developer.android.com/reference/android/view/accessibility/AccessibilityNodeInfo), [AccessibilityService](https://developer.android.com/guide/topics/ui/accessibility/service), [Winscope input and SF trace collection](https://source.android.com/docs/core/graphics/winscope/capture/adb), [SurfaceFlinger state and input regions](https://source.android.com/docs/core/graphics/winscope/analyze/sf), [graphics architecture](https://source.android.com/docs/core/graphics/architecture), [Perfetto FrameTimeline](https://perfetto.dev/docs/data-sources/frametimeline).

Android already has input, window, and render traces and a UI-stability API. **It should not be assumed that every signal must be newly instrumented, or that existing tools have no waiting or change detection.** For example, UI Automator provides a wait for a window update and a stability check of the tree and, optionally, of the image. Comparison must be against such baselines. [UiDevice](https://developer.android.com/reference/androidx/test/uiautomator/UiDevice), [UiObject2Ext](https://developer.android.com/reference/androidx/test/uiautomator/UiObject2Ext)

The current repository’s [GUI instrumentation](gui-tracing.md) and [evidence contract](../interfaces/evidence-and-storage.md) distinguish implemented logs from the target interface. Information experiments also treat **input delivery → app handling → frame submission → display → goal achievement** as separate facts. Unobserved is not the same as failure, and an unsupported present fence is not recorded as actual display by substituting tree stability for it.

## 6. Comparison design for this project

### 6.1 Evaluation combinations to use first

| Purpose | Preferred target | Reason |
| --- | --- | --- |
| Current full-task performance | AndroidWorld | Can be connected to an official run and aggregation environment that is already prepared |
| Comparison of observation information and instruction level | AndroidControl high/low | Separates the effect of screenshot, accessibility, and step-level instructions |
| Long tasks and several apps | MobileWorld or SPA-Bench | Checks the range outside single-app-centered results |
| A new device, UI, or language | B-MoCA | Checks whether the information effect holds under environmental change |
| A new app for the same goal | AnyAppBench | Checks the difference between per-app memory and knowledge that crosses apps |
| Accepting a different correct path | LlamaTouch | Reviews whether mismatch with the reference action is a real failure |
| Extension to closed real apps | AndroidDaily | Checks realism when judgment uses external observation |

This is a proposal for execution priority, not a result of installing or running additional benchmarks. The current repository’s actual protocols are in the [reference benchmark protocol](reference-benchmark-protocol.md) and the [accessibility input comparison](androidcontrol-accessibility-comparison.md).

AndroidWorld’s official Android 13 environment and an instrumented AOSP or physical-device environment are different evaluation conditions. If the OS was changed for instrumentation, mark that separately from the official result, and where possible design a paired comparison that only turns instrumentation on and off on the same OS and apps.

### 6.2 Ablations that separate the effect of information

| Condition | Information provided | Effect to separate |
| --- | --- | --- |
| V | screenshot + goal | Visual baseline |
| S | accessibility representation + goal | Structure and meaning baseline. A text-only model can also be compared |
| V+S | screenshot + accessibility | Complementarity of the two modalities |
| +H | the same base + past screens, actions, and a progress summary | The effect of ordinary history |
| +M | the same base + related app memory and demonstration procedures | The knowledge effect of the AutoDroid/MobileGPT kind |
| +E | the same base + accessibility events and UI delta | The effect of time and change information at the level of a public API |
| +W | the same base + window, input focus, and IME state | The effect of diagnosing the wrong window or input target |
| +I | the same base + input delivery, response, and app-handling evidence | The effect of execution facts that are ambiguous from screen observation alone |
| +R | the same base + frame progress and observation-time evidence | The effect on asynchronous UI and the stale-observation problem |
| +C | the same base + a related-trace summary that includes the input–UI–frame connection | The effect of connected information beyond simple history and memory |

The `+` on each row does not necessarily mean accumulation onto the row above. First add each piece of information one at a time on a common base, and then confirm combinations that help. V and S are compared on a model that can process the same input, and a text-only model is placed on a separate track.

If the model, the action space, the maximum number of steps, and the recovery policy are changed at the same time as information is added, the effect of the information itself is hard to know. In particular, condition R separates **the effect of telling the agent the signal** from **the effect of the runner waiting more appropriately**. Condition M separates the cost of prior exploration from apps seen for the first time and apps already learned, and does not insert the evaluation task’s correct path in advance.

To control the effect of a related-trace summary growing long, consider as contrast conditions ordinary history with the same token budget, an unrelated past trace, and a trace whose connection relations are shuffled. A claim that connection information is useful distinguishes a connection confirmed by a native ID, a candidate connection, and a case that is only close in time. An observed connection alone does not prove causality in the sense of the task.

### 6.3 Measurements to report

- **Performance:** full-goal success rate, success rate by task type, pass@1, pass@k, and repeat reliability, and per-seed variance and confidence intervals.
- **Failure:** goal or plan error, screen understanding, element grounding, the wrong window or focus, input not delivered or cancelled, observation timing, history loss, recovery failure, and a wrong completion declaration.
- **Efficiency:** total wall-clock time, model decision time, observation, action, and wait time, calls, tokens, and cost, and on-device resources.
- **System cost:** trace collection and summary latency and overhead, event loss and coverage, and observation freshness.
- **Judgment quality:** agreement between an independent evaluator and the agent’s completion declaration, a human-validation sample of VLM judgments, and whether several correct paths are accepted.

## 7. Studies to read first, and how to place them in the paper

| Priority group | Studies | Question to read for |
| --- | --- | --- |
| Foundation of evaluation | AndroidWorld, AndroidControl, LlamaTouch | How is the correct next action distinguished from real goal achievement? |
| Closest information and memory studies | AutoDroid, MobileGPT, AppAgent, Mobile-Agent-E | What is recorded, summarized, and retrieved, and what information is provided on a new task? |
| Observation after execution, and recovery | M3A/T3A, MobileUse, Minitap | On what evidence are action success, failure, completion, and retry decided? |
| Small models and policy learning | AutoDroid-V2, InfiGUI-R1, AgentCPM-GUI, Ferret-UI Lite | How is the effect of added information separated from the effect of model learning and code execution? |
| Extension of realism and generalization | MobileWorld, AndroidDaily, VenusBench-Mobile, AnyAppBench | What information becomes insufficient outside a fixed environment? |
| Recent extensions | GUI-Owl-1.5, MAI-UI, Qwen-UI-Agent, OpenMobile-2 | What authority and information do tools beyond the GUI, user dialogue, and large-scale environment learning add? |

The Related Work text can be organized as **(1) differences among mobile evaluations and evaluators, (2) vision-based and structure-based GUI agents, (3) app knowledge, demonstrations, and long-term memory, (4) execution verification, temporal information, and Android system observation**. [OS Agents, ACL 2025](https://aclanthology.org/2025.acl-long.369/) is a useful background survey alongside this.

A research claim that is sound at the current stage is: **“distinguish the kinds of information provided to a mobile GUI agent, and measure where additional observation of the Android execution path improves planning, grounding, synchronization, recovery, or completion judgment.”** The claims “memory is provided for the first time,” “the result is checked for the first time,” and “confirming what is shown on screen tells us the task succeeded” do not fit this survey.
