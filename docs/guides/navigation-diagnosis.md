# GUI automation failure diagnosis · 2026-11-30

Real failure records were compared with the current runner code, and a read-only comparison that gives the same Gemma model synthetic screens was run.
The diagnosis is performed without executing input. Passing unit checks is kept distinct from the model’s goal-achievement accuracy.

## Failure paths confirmed

The final real request was “Accessibility → Audio adjustment → turn on Mono audio.”
The real behavior was `System → Language & region → repeated down/up scrolls → STEP_LIMIT`.
The path diverged from the first action, and the following six scrolls were executed normally by the Bridge.
On another request, Accessibility was actually found and opened, and the run then went further into Accessibility Menu.
On an earlier two-goal request, Screen timeout, already changed to 2 minutes, was opened again repeatedly.

- [Final real failure, per-step results](../../artifacts/litert-scroll/final-demo/validation.json)
- [Completion failure after Accessibility was found](../../artifacts/litert-scroll/open-accessibility/validation.json)
- [Repetition between two goals](../../artifacts/litert-complex-demo/attempt-2/validation.json)

## Comparison inference

On the same pinned Gemma 4 E2B IT / LiteRT-LM 0.18.1 / GPU, eight synthetic scenes are judged under three settings.
The comparison is the product default path, always-on regex constrained decoding, and a thinking budget of 32 tokens.
Each scene is one run per setting; this is not a broad accuracy benchmark. Further validation of order, device, and representation variants is required.
Raw inputs and outputs were stored only as synthetic data. The product app’s private prompt was not added to ordinary logs.

| Setting | Synthetic correct | Decision median |
| --- | ---: | ---: |
| Current default · one grammar retry on error | 6/8 | 1.556 s |
| Always-on grammar constraint | 6/8 | 5.653 s |
| Default + 32 thinking tokens | 5/8 | 7.392 s |

| Synthetic scene and correct condition | Default | Always-on grammar constraint | Thinking 32 |
| --- | --- | --- | --- |
| System absent → search downward | Pass | Pass | Pass |
| System visible, no history → click | Pass | Pass | Pass |
| Same System visible, scroll history added → click | **Fail** | **Fail** | Pass |
| System visible, short goal → click | Pass | Pass | Pass |
| Compound path, first menu absent → search | Pass | Pass | **Fail** |
| Compound path, first menu visible → click | Pass | Pass | Pass |
| Accessibility already open → DONE | **Fail** | **Fail** | **Fail** |
| 2-minute setting complete, a goal remains → move up | Pass | Pass | **Fail** |

On the same screen and the same goal, adding scroll history made both the default and the always-on constraint scroll again instead of clicking.
Comparing the compiled JSON confirmed that the only keys that changed were `recent_actions` and `completed_input_labels_not_success_proof`, a copy of those labels.
This is narrow evidence that the history representation harms the choice. A repeated experiment that fully reversed the test order was not run,
so every history error is not explained by this one phenomenon, and the model’s internal mechanism is not established.

The scenes the always-on grammar constraint got right and wrong were the same as the default setting. This semantic error was not solved by grammar enforcement alone.
Thinking 32 fixed the scroll-history scene, but newly failed on searching for the first menu of a compound path and on moving on after the first subgoal was complete.
Overall correctness fell from 6 to 5 relative to the default, and the median rose from about 1.56 s to 7.39 s.
The current data do not support a change that turns thinking on unconditionally.

Every decision uses a new Conversation, and the model Engine is reused. Product settings were not changed; only the diagnostic test APK was refreshed.


The key pair is a scene with no history and a scene that inserts the immediately previous SCROLL_DOWN history,
on the same goal, the same visible System button, and the same scrollable directions.
The history contains `visible_content_changed=true`. That must not be used to mean that scrolling should continue next.

## Where a fix is needed

| Priority | Structure and failure confirmed | Fix target and direction |
| --- | --- | --- |
| P0 | Only the full request and the action-label history are passed again every time. There is no explicit current subgoal or confirmed completed step | Add task state to `PromptExecutionService`. Own the current subgoal and the completion evidence, and pass the LLM a prompt centered on this step’s goal |
| P0 | After a scroll, only a screen-change boolean is passed. It does not mean a new item was found or an existing item was revisited | Clean up duplicate history in `LocalPrompt` and distinguish items visible before and after, new items, and previously seen items. Express history as completion facts and transition evidence, and do not leave it as a repeated example of past commands |
| P0 | Any screen change is treated as progress, so an up↔down loop is reset every time | Track visits and actions per page, viewport, and current subgoal in `PromptExecutionService` and a separate progress tracker. If A→B→A or the same action on the same state is detected, return, replan, or fail explicitly instead of repeating the opposite direction |
| P0 | A valid button ID on the current screen is executed. Whether it relates to the goal path is not checked | When an explicit path or subgoal exists, add a semantic check of whether the current candidate matches and of uncertainty. If it is ambiguous, observe or replan, and do not hardcode app-specific strings |
| P1 | Receiving DONE ends the loop. A general GoalVerifier is unimplemented | Check the new observation against the subgoal’s termination conditions. Distinguish opening a page from changing a value, and mark complete only conditions that were confirmed |
| P1 | A node’s role, hierarchy, and checkable information are abbreviated. Every menu is given already_selected=false/UNCHECKED | Keep the needed meaning in `ElementRegistry`, `UiElement`, and `LocalPrompt`: heading, pane title, checkable, role, group, and so on. Do not mark a menu that is not a value as unchecked |
| P1 | Title candidates depend on a resource suffix and the first four non-action texts | Extract title and page candidates separately and pass their source, confidence, and navigation path. Do not arbitrarily settle a screen that has no title |
| P2 | Instructions and output were shortened and thinking tokens are off. Semantic accuracy per model and representation is not validated enough | Judge the real quality and time of grammar constraints and thinking from the comparison results below. Do not assume the problem is solved by a longer instruction or by turning thinking on alone |

Presence and absence of the structures above were confirmed in the code. How much each improvement raises the success rate requires a separate regression experiment.
In particular, it is not yet shown that missing role and hierarchy in the observation is the direct cause of this specific first click.

## Concrete limits of the current code

`LocalPrompt` merges a click target and its child text into one string, and temporary aliases are assigned anew on every observation.
Temporary IDs being valid only for the current observation is a sound safety design. Those IDs must not be used as permanent IDs in visit history.
Progress tracking needs a separate stable signature, such as page, role, label, and position or scroll span.

History is duplicated into `completed_input_labels_not_success_proof` and `recent_actions`.
A click does not carry a structured result of which page or value it led to,
and only a scroll records `visible_content_changed` for the whole observation.
State management is therefore needed that does not confuse “the click event completed” with “the current subgoal was achieved.”

`ObservationReconciler.sameScreen()` compares whether structure, text, geometry, and selection state are entirely the same.
That is useful for revalidating an observation before executing input, but it is not a sufficient metric of goal progress or of whether exploration is finished.
A change in some text or position also looks like a screen change, and returning to a previous viewport is not remembered separately.

A format-error retry turns grammar constraints on for the same observation and the same goal. A valid but wrong menu selection, or
a valid but unnecessary scroll, passes the format check, so this path cannot fix a semantic error.
Grammar constraints also only limit JSON and the allowed targets and directions; they do not guarantee relevance to the goal.

## Actions not to prioritize, and points that are still unclear

The final real run had model load count 1, a cache hit on every step, and the GPU device open.
All eight input commands were also COMPLETED by the Bridge. Prefill in the current record is 937–1149 tokens, and the configured context is 2048.
There is no evidence that a model not loaded, a failed scroll delivery, or a reported context overflow explains this failure.
That fact alone does not exclude every possibility of GPU numeric error or every omitted input.

The limit of 8 is the point at which the run stopped after a wrong first click and repetition. Raising only the limit can lengthen exploration of a wrong path.
Moving to G3 or an NPU, or optimizing decode speed, is not supported as the priority fix for the menu-selection and progress-memory problem observed now.
Some apps will need a screenshot, but on the synthetic scenes the model misjudged even when the needed button was explicit in the text.
There is therefore also no conclusion yet that adding a screenshot fixes this error.

At diagnosis time, the full raw input and output of the real request were not preserved in the product log.
The cause was narrowed with the current per-step execution results and the synthetic fixture; the internal reason the first wrong token of the real request was produced cannot be explained.
In a development-only, explicit test mode, a record is needed that links, per request ID, a bounded observation, the compiled model input, the raw response, the validation result,
the execution result, and the next observation. Personal screen contents do not need to be stored indiscriminately in the product’s default log.

## Code locations

- [Full-goal repetition, current execution loop, click-result history, scroll change, and DONE handling](../../system_app/src/com/causalityflinger/agent/PromptExecutionService.java)
- [Input abbreviation, duplicate history, and current-target checks](../../system_app/src/com/causalityflinger/agent/LocalPrompt.java)
- [Observation equality comparison](../../system_app/src/com/causalityflinger/agent/ObservationReconciler.java)
- [One constrained retry on a format error](../../system_app/src/com/causalityflinger/agent/LocalDecisionBackend.java)
- [Conversation and thinking settings in the inference service](../../system_app/src/com/causalityflinger/agent/LiteRtService.java)
- [State and role fields of the current UI DTO](../../automation_bridge/api/com/causalityflinger/bridge/api/UiElement.aidl)

## Acceptance criteria after the fix

1. A screen without the item → scroll; the next screen where the same item is visible → click. Pass both with and without scroll history.
2. The current page is the requested page → confirm completion without clicking an additional submenu.
3. The first settings change is confirmed by observation → proceed to the next subgoal without setting it again.
4. A repeated viewport and up-down oscillation → detect and recover, or fail with an explanation, before the 8 actions are exhausted.
5. Compare always-on grammar constraints, conditional retry, and thinking budget by quality and total latency, and do not manufacture a success rate by dropping failed scenes.
6. Independently validate results on real Korean and English compound requests and on holdouts in other menus and other apps. Do not pass a case because the model said DONE.

```bash
bash scripts/build-agent-sdk.sh
# Do not change the Agent/Inference APKs; install only the diagnostic test APK.
python3 scripts/diagnose-navigation-pixel.py --install-tests
```

- [Full synthetic input, output, and correctness judgments](../../artifacts/navigation-diagnosis/report.json)
- [Per-setting diagnostic summary](../../artifacts/navigation-diagnosis/summary.json)
- [Current scroll implementation and device checks](scroll-search.md)
- [Resident model](resident-model.md) · [Inference contract](../interfaces/inference.md) · [Document index](../README.md)
