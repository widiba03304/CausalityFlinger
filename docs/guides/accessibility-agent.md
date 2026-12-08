# LLM agent that uses accessibility elements

This is the Bridge 0.2 path added on 2026-11-26. It supplies the real UI elements of the active window, obtained by the accessibility service, to the model and executes the element ID the model selects, without modifying the target app's source, adding a dedicated SDK, or inserting test-only contentDescription values.
The [previous coordinate single-tap demonstration](live-llm-demo.md) is an earlier record of the development path.

## Execution path

`App → Bridge AccessibilityService → observe(elements, window, PNG) → Agent/OpenRouter → CLICK_ELEMENT(element_id) → Bridge revalidation and coordinate calculation → actual touch → new observe`

The agent receives each node's ID, parent, text/description/class/resource, bounds, active/clickable/editable/selected state, and supported actions.
The LLM response is a single object: `{"action":"CLICK_ELEMENT","element_id":"an ID present in the observation"}`.
Coordinates, arbitrary tools, unknown IDs, and click targets that are invisible or inactive are excluded from the model response contract.
Immediately before execution, Bridge re-inspects the current node and window and keeps the existing cursor movement, press, and ripple.

UiAutomation is not used on the real observation path. The development instrumentation runner only coordinates the user request and the model call;
accessibility lookup, node retention, and ID resolution live in the real Bridge service. Other privileged Agent clients use the same AIDL.
A user-facing always-on AgentService, a general-purpose goal verifier, and historical trace search are still separate follow-up work.

## Connection, build, and verification

```bash
bash scripts/build-automation-bridge.sh
bash scripts/build-agent-sdk.sh
# On the dedicated emulator-5556, preserve the existing accessibility service entry and enable Bridge
python3 scripts/enable-bridge-accessibility.py
# Node observation, ID/window/state changes, interruption/consumption/eviction, and a real element click in the Settings app
python3 scripts/test-automation-bridge.py --sdk --accessibility-only --animations
# Run both the existing input and visualization regressions and the new accessibility checks
python3 scripts/test-automation-bridge.py --sdk --animations
# With the saved OpenRouter key, operate and record the unmodified Android Settings app twice
python3 scripts/run-cloud-tap-demo.py --elements
```

In a normal physical deployment, the service must be enabled in accessibility settings. The connection tool above is for the dedicated development AVD.
If the test tool force-restarts the Bridge APK, Android may mark the accessibility connection as crashed.
Test initialization reconnects only a Bridge entry that is already enabled. Existing checks that use UiAutomation
specify FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES so they do not suppress the real service.
The LLM demonstration under the Agent UID does not connect UiAutomation at all.

## Real LLM demonstration

The target is `com.android.settings`, which is included in the original system image. The source and APK are not changed.
During setup, ADB opens the Settings home screen, then the following two goals are each performed as an independent new observation.

1. Open the Network & internet menu → confirm the Internet item in the new accessibility observation.
2. Return to the Settings home screen with the on-screen back button → confirm the Connected devices item.

At each step the model returns a new element ID. Bridge calculates the coordinates and does not insert fallback coordinates.
Recording starts after the wait for the first inference, and the second inference runs inside the recording.
The runner has no test-app-only probe_* markers and does not call getRootInActiveWindow.
The goal-confirmation strings are acceptance criteria for the development demonstration; they do not read in-app functions or resource implementations.

- [Final demonstration result, model responses, and input counts](../../artifacts/accessibility-agent/validation.json)
- [Demonstration video](../../artifacts/accessibility-agent/demo.mp4)
- [Runner](../../system_app/tests/src/com/causalityflinger/agent/AccessibilityAgentDemo.java)
- [Inference client](../../system_app/src/com/causalityflinger/agent/OpenRouterTapClient.java)
- [API, limits, errors, and permission contract](../interfaces/accessibility.md)

Before-and-after tree JSON and screenshots are stored in artifacts/accessibility-agent/accessibility-demo.
On the Settings home screen, the LinearLayout the model selected had empty text of its own, but the model selected that row after seeing `Network & internet` and the summary text linked through the parent/child relationship.
The second selection was the ImageButton whose description is `Navigate up`. In both steps the model response contained only the element ID.

Final verification: all **44** Bridge device tests, **24** Agent settings and inference tests, and **36** host tests passed.
The 11 checks added to Bridge cover real tree collection, element clicks without coordinates, ID range, consumption/duplicates, window/node changes, collection limits, service interruption, cancellation, deadlines, observation eviction, and operation of unmodified Settings.
Both steps of the real cloud call succeeded, and each step's new observation confirmed the expected on-screen elements. The product APK hash matches between the demonstration and the full regression.

- [Full Bridge checks](../../artifacts/automation-bridge/device-validation.json)
- [Accessibility integration verification record](../../artifacts/accessibility-bridge/validation.json)
- [Agent check output](../../artifacts/accessibility-agent/device-tests.log)
- [Host check output](../../artifacts/accessibility-agent/host-tests.log)

The key uses the existing Agent Keystore/AES-GCM store and is not placed in source, logs, or the model prompt.
The tree is collected only from the active window of apps allowed for the current session. Because the PNG is a capture of the current display, the status bar, the IME, and other windows may be included.
The current demonstration was verified on a single-app screen. A crop/occlusion policy that limits the general multi-window transfer scope is additional work.
On-screen text cannot expand the execution tools or the allowed packages.
