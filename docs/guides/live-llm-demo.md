# OpenRouter single-click demonstration

The currently recommended path is the [accessibility element-ID demonstration](accessibility-agent.md). What follows is the record of the earlier coordinate-based single-click path.

This is a development instrumentation runner added on 2026-11-26. It is not a general-user task screen and it is not a resident AgentService.
Using a key and selected model already stored encrypted in the existing settings app, it connects **the real Agent UID → cloud inference → Bridge TAP → native result check**.

## Demonstration flow

1. The development runner opens the test app. Launching the app is demonstration setup and is not counted as a model action.
2. It binds to the Bridge with the Agent app UID and opens a session whose allowed package is restricted to the single test app.
3. It receives a cursor-free PNG from the Bridge and scales it to a 672×1496 image. It also builds the active UI element names and image-coordinate bounds for the current screen.
4. It sends `openai/gpt-4.1-mini` the goal “Press the Open dialog button once to open the dialog,” together with the observation.
5. The model returns one `{"action":"TAP","x":...,"y":...}`. Supported fields, integers, and the image range are checked, then the point is converted to display coordinates.
6. The test oracle checks that the model’s point lies inside the requested native button. On failure it does not inject input and does not correct the coordinates.
7. Recording starts, and those model coordinates are passed to the Bridge unchanged. A real DOWN/UP and the ActionVisualizer run.
8. A new accessibility observation confirms the target package, the `Probe dialog` title, and the `Window focus probe` message, and a new capture is saved.
9. The session is closed, which completes cursor exit.

If the Bridge returns UNAVAILABLE immediately after the click, capture alone is retried at 100 ms intervals, up to 12 times.
The click is not replayed. If a clean capture is still unavailable, a separate development screenshot for human review is saved and
distinguished as `after_capture` versus `after_bridge_capture_error`. That fallback image is not treated as a clean observation for the model.

UI elements are read with the instrumentation UiAutomation. This path does not mean a product UI_TREE service is implemented.
Button names and positions are collected from the live UI at run time; fixed click coordinates and fallback coordinates on failure are not inserted.
In an early call that used only a screenshot, the model coordinates fell outside the button and were rejected before input. The path was then changed to also pass UI element information.

## Running

```bash
bash scripts/build-agent-sdk.sh
# When the key is already stored encrypted in the settings app
python3 scripts/run-cloud-tap-demo.py
# When passing a new key: type it after the preparation message; it is not echoed in the terminal.
python3 scripts/run-cloud-tap-demo.py --key-stdin
```

The key is not written to command-line arguments, source, environment files, or logs.
A key received on standard input is briefly delivered to the device’s Agent-only cache with the owner UID and mode 0600, and the runner deletes it as soon as it has been read.
It is then encrypted and stored in the existing Android Keystore/AES-GCM store. The key is not placed in images or in the model prompt.
After the model’s image support is confirmed in the current catalog, it is saved as the settings app’s selected model.
What is passed to the model is the test app’s screen and UI element information.

The build uses the existing framework headers, SDK, and platform signature. Changes are synced into the AOSP tree, but the full system image and build cache are not regenerated.
An updated system-app APK may be installed under `/data/app` on the development device, and the underlying system app and UID are preserved.

## Code and evidence

- [Single-click inference client](../../system_app/src/com/causalityflinger/agent/OpenRouterTapClient.java)
- [Demonstration runner under the real Agent UID](../../system_app/tests/src/com/causalityflinger/agent/CloudTapDemo.java)
- [Development build](../../scripts/build-agent-sdk.sh), [secret input, device run, and recording tool](../../scripts/run-cloud-tap-demo.py)
- [Model coordinates, real input, and goal-check result](../../artifacts/llm-tap-demo/validation.json)
- [Demonstration video](../../artifacts/llm-tap-demo/demo.mp4)
- [22 settings and inference checks](../../artifacts/llm-tap-demo/device-tests.log), [36 host tests](../../artifacts/llm-tap-demo/host-tests.log)

The existing 33 Bridge device tests and these 22 Agent tests cover different scopes.
The inference tests use a mock network to check invalid actions, coordinates, responses, HTTP errors, and capability and permission handling; the demonstration separately calls the real OpenRouter.
The result JSON records the model and completion ID, tokens and cost, coordinates, Agent UID, real input count, and goal check for the final successful call.
That usage is the value for that call; it is not a total cost that sums earlier calls made during development.

In the final run the model returned image coordinates `(336, 1337)`, which were converted to real screen coordinates `(673, 2675)` and delivered as 2 events, DOWN and UP.
Inference took 2,339 ms, and the native dialog title, message, and package were confirmed.
For UNAVAILABLE on the first capture after the click, capture alone was retried once, and the final result was `after_capture=bridge_clean`, including a cursor-free capture.

The direct inference request format follows OpenRouter’s [Chat Completions](https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request),
[image input](https://openrouter.ai/docs/guides/overview/multimodal/image-understanding), and
[structured responses](https://openrouter.ai/docs/guides/features/structured-outputs).

## Remaining scope

Multi-step planning, general goal verification, an observation registry, a product UI tree, text input, past-trace search, and a user-facing run and stop screen are follow-up work.
The model does not receive a Bridge handle. This runner allows only a single tap in the test app.
The wait between the first call and the start of recording is limited to 30 seconds, and input is rejected if the session expires or the window or screen geometry changes.
A Bridge session left behind by an abnormal exit can block a new session for up to 180 seconds. A running session is not cleared arbitrarily, and input is not replayed.
The full list of gaps follows the [connectivity review](llm-agent-readiness.md); the current input support range follows the [Bridge guide](cursor-visualization.md).
