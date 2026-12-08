# Reviews of Android and Mobile GUI Automation Papers

As of: **2026-12-06**. For the **54 distinct papers** in the [previously surveyed related-work list](../docs/guides/mobile-gui-related-work.md), this directory organizes **57 reviews** in total: 27 from a benchmark perspective and 30 from an agent perspective. SeeClick/ScreenSpot, AndroidWorld/M3A·T3A, and OpenMobile-2/MobileGym++ cover the same paper from two perspectives. This count is the scope of that survey list; it is not the number of papers in the field as a whole.

Each review is organized into the six sections `Summary / Motivation / Problem / Challenges / Solutions / Evaluation`. Reviews were written from the methods and experiments in the source text, and from the tables and appendices needed for interpretation, and they name the original link together with the arXiv version or published PDF that was read. Where a conference version and a revised version differ in data scale or conditions, figures are attributed to the corresponding version. Numbers are those reported by the paper authors; they are not measurements re-run in this project.

This project's interests are (1) current execution performance, (2) the effect of additional information, and (3) where that information comes from inside the Android input/GUI stack. The reviews include the differences in observed information, memory, action authority, and evaluation judgment that matter for those interests, and the points that can be connected to experiments.

## Benchmarks: Classification by What Is Measured

Different units of measurement are not combined into one success-rate leaderboard. A single paper may propose a corpus, an environment, an evaluator, and an agent together.

| Category | Primary unit of measurement | Reviews |
| --- | --- | --- |
| UI corpus and grounding | region, text, and element location | [Rico](benchmarks/rico.md), [ScreenSpot](benchmarks/screenspot.md), [ScreenSpot-Pro](benchmarks/screenspot_pro.md), [AMEX](benchmarks/amex.md) |
| Static trajectories and action prediction | next-action and path match on a given screen | [MoTIF](benchmarks/motif.md), [AITW](benchmarks/aitw.md), [AndroidControl](benchmarks/androidcontrol.md), [AITZ](benchmarks/aitz.md), [GUIOdyssey](benchmarks/gui_odyssey.md), [Mobile-Bench-v2](benchmarks/mobile_bench_v2.md) |
| Live Android execution and state verification | execution outcome and task completion | [AndroidWorld](benchmarks/androidworld.md), [AndroidLab](benchmarks/androidlab.md), [SPA-Bench](benchmarks/spa_bench.md), [LlamaTouch](benchmarks/llamatouch.md), [MobileAgentBench](benchmarks/mobileagentbench.md), [AndroidArena](benchmarks/androidarena.md), [B-MoCA](benchmarks/b_moca.md) |
| Composite tasks, authority, safety, and generalization | cross-app, tools, user dialogue, and variability | [Mobile-Bench](benchmarks/mobile_bench.md), [MobileWorld](benchmarks/mobileworld.md), [MobileSafetyBench](benchmarks/mobilesafetybench.md), [VenusBench-Mobile](benchmarks/venusbench_mobile.md), [AndroidDaily](benchmarks/androiddaily.md), [AnyAppBench](benchmarks/anyappbench.md) |
| Android environment construction | interaction and reward interfaces on a real OS | [AndroidEnv](benchmarks/androidenv.md), [Mobile-Env](benchmarks/mobile_env.md) |
| Browser-based mobile simulation | success, side effects, and RL from structural state | [MobileGym](benchmarks/mobilegym.md), [MobileGym++](benchmarks/mobilegym_plus_plus.md) |

ScreenSpot-Pro is primarily research on professional desktop GUI grounding. Rico is a design corpus. The MobileGym family does not run a real Android OS. Whether an environment is a direct evaluation setting for Android input delivery, focus, and frame instrumentation must therefore be judged separately.

### Evaluation materials proposed inside agent papers

The items below are covered in the review of the original paper, and are not double-counted as if they were separate papers.

| Evaluation material | Original-paper review | Conditions to keep in mind |
| --- | --- | --- |
| DroidTask | [AutoDroid](gui_agents/autodroid.md), [AutoDroid-V2](gui_agents/autodroid_v2.md) | Difference between full action match on the original paper's reference screens and the later judgment of real-trajectory subsequences |
| MobileGPT dataset | [MobileGPT](gui_agents/mobilegpt.md) | First execution versus re-execution with changed arguments; whether memory was repaired |
| AppAgent's own task set | [AppAgent](gui_agents/appagent.md) | Keep the quantitative set of 45 tasks separate from the subjective Lightroom evaluation |
| Mobile-Eval / the 88 instructions in v2 | [Mobile-Agent](gui_agents/mobile_agent.md), [Mobile-Agent-v2](gui_agents/mobile_agent_v2.md) | The instruction set and the difficulty differ |
| Mobile-Eval-E | [Mobile-Agent-E](gui_agents/mobile_agent_e.md) | Human-rubric satisfaction and experience updates that include future tasks |
| CAGUI | [AgentCPM-GUI](gui_agents/agentcpm_gui.md) | Grounding, and offline action TM/EM |
| ScreenSpot-V2 | [OS-Atlas](gui_agents/os_atlas.md) | A revision that corrects annotations of the original ScreenSpot |
| MobileWorld-Real | [Qwen-UI-Agent](gui_agents/qwen_ui_agent.md) | 409 tasks / 104 apps; a denominator that excludes VLM-judge cases and env_error |

## GUI agents: Classification by structure, observation, and learning

The groupings below follow the representative contribution and are not an exclusive taxonomy. Screenshot-only is an execution-time observation and RL is a training method, so both can apply at once.

| Primary contribution | Reviews | Additional information or structure used |
| --- | --- | --- |
| Demonstrations, app knowledge, and reusable procedures | [SUGILITE](gui_agents/sugilite.md), [AutoDroid](gui_agents/autodroid.md), [MobileGPT](gui_agents/mobilegpt.md), [AppAgent](gui_agents/appagent.md), [AutoDroid-V2](gui_agents/autodroid_v2.md) | Accessibility attributes and events, demonstrations, app-transition and function documents, subtasks, code |
| Role separation and post-execution reflection | [Mobile-Agent](gui_agents/mobile_agent.md), [Mobile-Agent-v2](gui_agents/mobile_agent_v2.md), [Mobile-Agent-E](gui_agents/mobile_agent_e.md), [M3A·T3A](gui_agents/m3a_t3a.md), [MobileUse](gui_agents/mobileuse.md), [Agent S2](gui_agents/agent_s2.md), [Minitap mobile-use](gui_agents/minitap_mobile_use.md) | OCR and icons, screens before and after, progress and memory, input read-back and tool results |
| Visual grounding and action-based models | [CogAgent](gui_agents/cogagent.md), [SeeClick](gui_agents/seeclick.md), [UGround](gui_agents/uground.md), [OS-Atlas](gui_agents/os_atlas.md), [ShowUI](gui_agents/showui.md) | High resolution, referring expressions, visual history, and a unified action space; some are combined with a planner |
| Planning, reasoning, and policy learning | [AutoGLM](gui_agents/autoglm.md), [UI-TARS](gui_agents/ui_tars.md), [InfiGUI-R1](gui_agents/infigui_r1.md), [AgentCPM-GUI](gui_agents/agentcpm_gui.md) | Intermediate interfaces, thought, subgoal and recovery supervision, RL |
| Extension from UI understanding to execution | [Ferret-UI](gui_agents/ferret_ui.md), [Ferret-UI 2](gui_agents/ferret_ui_2.md), [Ferret-UI Lite](gui_agents/ferret_ui_lite.md) | Region referring, grounding, AnyRes, and zoom; the first two papers are perception-centered |
| Multi-platform, tool, and environment expansion | [Mobile-Agent-v3 / GUI-Owl](gui_agents/mobile_agent_v3.md), [v3.5 / GUI-Owl-1.5](gui_agents/mobile_agent_v3_5.md), [MAI-UI](gui_agents/mai_ui.md), [Qwen-UI-Agent](gui_agents/qwen_ui_agent.md), [OpenMobile-2](gui_agents/openmobile_2.md) | Models and frameworks, memory, user responses, MCP, CLI, and app-native tools, and real-device experience |
| Candidate-action verification | [V-Droid](gui_agents/v_droid.md) | Candidates are enumerated from accessibility XML and scored in advance by a verifier |

MobileUse and Minitap mobile-use are separate lines of work. GUI-Owl and Mobile-Agent-v3 refer to a model and a framework respectively, so their scores are kept distinct. Droidrun was treated as a software reference in the earlier survey; because a separate source paper could not be confirmed from that list, it is not included in the paper-review count.

## Connecting to this project's information-provision experiments

| Experimental axis | Related prior work | What to separate in this project |
| --- | --- | --- |
| Representation of the current screen | AndroidControl, AMEX, Ferret-UI, CogAgent | On the same model and screen, the contribution of the screenshot, OCR, the VH, and state attributes |
| App functions and paths that reach them | AutoDroid, AppAgent, AutoDroid-V2 | Information content and preparation cost of prior exploration, documents, and hints about future screens |
| Past experience and state maintenance | MobileGPT, Mobile-Agent-E, ShowUI, GUI-Owl | Action history, screen history, summaries, factual memory, and re-execution versus first execution |
| Effect immediately after an action | SUGILITE, M3A, MobileUse, Minitap | Change inferred from the screen, accessibility events, and read-back of the input string |
| Execution evidence observed by the system | AndroidEnv's asynchrony problem and existing reflection methods | Additional effect of input delivery and cancellation, target window and focus, app handling, and frame timing |
| External knowledge and extra control channels | Mobile-Bench, MAI-UI, Qwen-UI-Agent, OpenMobile-2 | A condition that adds only observations, and a condition that also expands action authority through an API or CLI |
| Outcome evaluation | AndroidWorld, LlamaTouch, Mobile-Env, MobileGym | Separate the information the agent knows from the database, state, and ground truth that only the evaluator can access |

The system-observed execution evidence in the table above is a research hypothesis this project will test. It does not establish a deficiency in prior work, and it does not mean that the effect of a new signal has been demonstrated. For the permission-level breakdown of Android information sources, also consult [prior survey §5](../docs/guides/mobile-gui-related-work.md#5-information-that-can-be-provided-from-the-android-input-and-gui-stack).

## Distinctions to keep when reading evaluation numbers

- **Grounding / offline step accuracy / online task SR**: These are different units. AndroidControl High, when evaluated on a given screen, is not success over a whole episode.
- **pass@1 / pass@k / pass^k**: These distinguish a single run, at least one success among several runs, and success on every run. Minitap's 100% is pass@3 in the revised version.
- **Additional information / additional action authority**: Reading a view hierarchy or events, and directly changing state through an API or CLI, are different experiments.
- **Model / framework / evaluator**: Roles differ even within the same family of names. LlamaTouch's roughly 79% is evaluator accuracy on the subset of successful executions.
- **First run / prior exploration / demonstration / re-execution / human repair**: MobileGPT's repaired warm start is not compared directly with autonomous execution of a new task.
- **Full set / subset / denominator / budget**: Qwen-UI-Agent's 82.1% on MobileWorld is the 50-step result on the GUI-only subset. Exclusion of env_error, per-task retries, and time budgets are recorded as well.
- **Original paper / latest revision / later models**: A 2024 baseline is not treated as the current best result, and data scale and scores from different versions are not mixed.
