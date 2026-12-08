# Searching for off-screen items · Gemma scroll actions

The current Gemma 4/LiteRT compact path can choose a vertical scroll in addition to a click.
If the item the user requested is not in the current viewport, the instruction is to find it by scrolling, read the new screen, and then decide the next action.
The existing OpenRouter and llama.cpp click adapters were not extended in this change.

## Prompt and input

The core of the added instruction is:

> If the needed item is not currently visible, scroll to find it and check the new screen.
> For a scroll, output exactly one array that appears in allowed_scroll_decisions.
> Do not press a setting that is already finished.

The full instruction also includes the search and recovery rules below.

- If the user gives a menu path, follow that order. If the next menu is not visible, do not take a different path.
- Find items below with SCROLL_DOWN, and items that were passed above with SCROLL_UP.
- On the wrong page, return with the visible Navigate up button.
- Do not repeat a scroll that did not change the screen, or a click on a setting that is already complete.
- DONE only when every goal is complete. If a supported path or search remains, do not STOP immediately.

`targets` provides click aliases t0…, and `scroll_containers` provides scroll-region aliases s0… and the directions that can move.
`allowed_scroll_decisions` lists the output arrays currently allowed. Example:

```json
{
  "scroll_containers": [
    {"id":"s0","container_class":"android.widget.ScrollView","can_scroll_down":true,"can_scroll_up":false}
  ],
  "allowed_scroll_decisions": [["SCROLL_DOWN","s0"]]
}
```

Scroll regions are limited to those that are visible, enabled, and scrollable and that have a real accessibility SCROLL_FORWARD or SCROLL_BACKWARD action.
Regions that are small or off-screen are not used for execution, and at most four regions are included in the input.
So that page context is not lost, a toolbar title expressed as a contentDescription outside the click region is also passed.
`recent_actions` includes the action and `visible_content_changed` after a scroll.

## Execution and validation

`["SCROLL_DOWN","s0"]` and `["SCROLL_UP","s0"]` are converted to the real region ID of the current observation.
After checking full semantic and geometric agreement with the new observation, a 420 ms swipe is built on the central vertical span inside the region.
Searching for an item below moves the finger up; searching for an item above moves the finger down.
The existing Bridge SWIPE, session, app, task, and screen-size checks and ActionVisualizer are used. The LLM does not specify free coordinates.

After the action, the screen is observed again and whether meaning or position changed is recorded. Two scrolls with no change end the task with SCROLL_NO_PROGRESS.
The limits of the same app, at most 8 actions, and 240 seconds remain. Finding the goal or scroll success in every app is not guaranteed.
Horizontal scroll, free text input, and a general GoalVerifier were not added.

Default generation still has grammar constraints off. A LiteRT compact response that fails structure, command, alias, or direction checks is
**retried once with regex grammar constraints on, using the same deadline and observation**. Input is not executed from the failed response.
If the retry also fails, the task fails. This retry is not used for cancellation or a runtime error.
`format_retries` records the retry count, and `runtime.generation_constrained` records whether generation constraints were actually used.
A retry can add grammar-preparation time. This is not a feature that automatically corrects a well-formed but wrong menu selection.

## Validation results

On 2026-11-30 the final three SDK APKs were installed, and the SHA-256 of the files installed on the device was confirmed to match the build output.

| Check | Result |
| --- | --- |
| Device unit checks | 51 passed. Includes target and direction rejection, an in-region gesture, title contentDescription, new-ID comparison, and change feedback |
| Host checks | 60 passed |
| Model preparation at start, click/DONE, reuse between requests, cancellation, and recovery | Passed. This change does not unload the model on every request |
| Synthetic model decision | SCROLL_DOWN was selected on a screen where the item was absent. After the item was visible, SCROLL_DOWN was chosen again instead of CLICK, so the full check failed |
| Real scroll execution | In the final recording, 6 down and up scrolls, Bridge SWIPE completion, and a screen change were confirmed |
| Retry after a validation error | In the real run, format_retries=1 and generation_constrained=true were confirmed |
| Real compound goal | **Failed**. System was selected instead of Accessibility, then scrolling repeated until STEP_LIMIT |
| State restore | master_mono restored to its previous unspecified state, and screen_off_timeout restored to its previous value |

Passing checks on the execution path is not interpreted as the model succeeding at the goal.
In an earlier prompt version, hidden Accessibility was clicked after scrolling down, but completion judgment failed after entering that screen.
The mono-audio task on the final prompt version also failed and is not reported as success.
The new instruction text alone did not stabilize the model’s menu selection or completion judgment.

The first click in the final probe, including the format retry, was 7,474 ms, and DONE was 1,351 ms.
A grammar-constraint retry is slower than the always-fast path. Because new instructions, input, and the retry were added, the previous 1.48-second median is not used as the current latency guarantee.

Two unchanged screens are detected, but an alternation that moves up and down and changes the screen each time is not stopped by this check.
In that case the 8-action and 240-second limits still apply. Scroll is not guaranteed in every app, including horizontal lists and secure screens.

- [Original of the final real-task failure (70.3 seconds)](../../artifacts/litert-scroll/final-demo/raw.mp4)
- [Final device and model check breakdown](../../artifacts/litert-scroll/final-checks/suite-summary.json)
- [51 device checks](../../artifacts/litert-scroll/final-checks/device-tests.log)
- [Final system prompt text](../../artifacts/litert-scroll/system-prompt.txt)
- [Earlier prompt: scroll → Accessibility found → completion failure](../../artifacts/litert-scroll/open-accessibility/validation.json)

- [Validation report](../../artifacts/litert-scroll/validation.json)
- [Prompt in the current source](../../system_app/src/com/causalityflinger/agent/LocalPrompt.java)
- [Scroll conversion and direction checks](../../system_app/src/com/causalityflinger/agent/ScrollAction.java)
- [Inference contract](../interfaces/inference.md) · [Resident model](resident-model.md) · [Document index](../README.md)

As a follow-up, history presence, grammar constraints, and thinking budget were compared. See the [24 diagnostic results and fix priorities](navigation-diagnosis.md).
