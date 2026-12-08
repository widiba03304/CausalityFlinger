# Requesting with a double press of the power button

A quick double press of the power or lock button opens the Agent prompt window instead of the camera.
The current implementation is a **modal overlay of PromptOverlayService**, not an Activity screen. It keeps the original app’s task and Activity and shows only the input window above them.
After a prompt is entered and the send arrow is pressed, the modal disappears, and the screen of the app that was in use is observed as an accessibility tree and an image and passed to the selected model.
The current execution scope is **at most eight actions in the same app**. Gemma compact supports element-ID clicks and vertical scroll; other adapters keep the existing click path. See the [scroll-search guide](scroll-search.md). After each action the new screen and accessibility tree are read, and the model chooses the next click or DONE/STOP. This is not a full AgentService that performs an independent BACK command, free text input, or past-trace search.

## User actions

- Double-press the power button: show the translucent prompt modal at the bottom. If it is already open, reuse the same window and preserve the text being typed.
- Send arrow: disabled on empty input, and only an explicitly entered request is sent. If the key or model is not configured, show guidance and do not send.
- Close, outside area, or back: close the window. The model is not called automatically.
- While processing: a notification is shown, and a stop button is provided in the input window if it is opened again. After stop, a late model response does not send a new click.
- Completion: report that the action was accepted and that a follow-up screen was observed. There is still no general verifier that judges a general user goal fully achieved.

Prompts are limited to 2,000 characters and are not stored in Activity state or autocomplete data. Closing the window clears the input.
The recent run result the app stores contains status, model, action/element/observation IDs, and the accepted event count; it does not contain the raw request or the API key.
Only one request may be in progress. After an app-process restart, the task is not rerun automatically.

## Button connection

The existing Android 15 AOSP double-press detection, screen wake, and emergency-gesture path are used.
Only SystemUI’s `config_cameraGesturePackage` is connected, by a platform-signed overlay, to `com.causalityflinger.agent.powerentry`.
This APK’s PowerEntryActivity sends PromptOverlayService.SHOW and then finishes immediately when SystemUI passes `camera_launch_source=1` (POWER_DOUBLE_TAP). The entry Activity is Theme.NoDisplay and does not show an Activity screen to the user.
Other camera-gesture sources are forwarded to the real camera app that is installed. The camera app’s launcher entry is not changed.
The emergency gesture is not turned off, and the secure lock is not bypassed. On a locked device, a normal unlock is required for input and automation.

SystemUI internally calls the double-press gesture the camera gesture. Even if that log name remains, the screen that actually opens is the Agent.
A separate KEYCODE_SLEEP was not connected to the double press. The policies for a single press, a long press, and the five-press emergency handling are unchanged.
The five-press emergency gesture is not tested by actually triggering it.

Using the ordinary `config_doublePressOnPowerTargetActivity` is another method, but it is not used because, in the current AOSP, the emergency-gesture path handles the second input first.
The Android framework overlay setting used during that review is not included in the final APK.

## Components and interfaces

| Component | Interface and responsibility |
| --- | --- |
| CausalityAgentPowerShortcut | SystemUI resource overlay. A default static overlay in the product image; an enableable dynamic overlay for the development APK |
| CausalityAgentPowerEntry | A dedicated entry Activity protected by signature AUTOMATE_UI. Reads the SystemUI source and forwards to the Agent or the original camera |
| PromptOverlayService | SHOW/HIDE entry protected by a signature permission. Owns the focusable TYPE_APPLICATION_OVERLAY modal, input, keyboard, close, and fade |
| PromptActivity | A previous NoDisplay compatibility entry for notifications and development tools. Forwards only SHOW to the modal service and exits; no UI |
| PromptExecutionService | exported=false, a specialUse foreground service only while a user request is active. Validates the goal string of RUN and executes at most 8 actions |
| Agent → AutomationBridge | Existing 0.2 AIDL for session, observe, CLICK_ELEMENT, and closeSession. The target is limited to the one original app after the window is closed |
| Inference | OpenRouterTapClient.inferStep, using the selected image-capable model and the encrypted key. Returns CLICK_ELEMENT and the current element ID, or DONE/STOP with an empty ID |

The SHOW/HIDE actions are `com.causalityflinger.agent.SHOW_PROMPT` and `com.causalityflinger.agent.HIDE_PROMPT`. There is no path that accepts request text from outside and runs it automatically.
The modal is shown, even under Settings’ ordinary overlay-hide policy, by SYSTEM_ALERT_WINDOW and the platform signature’s INTERNAL_SYSTEM_WINDOW permission, and it does not bypass the lock screen.
On send, the keyboard is hidden and RUN is sent after the 160 ms exit and window removal finish. On screen off, a pending send is discarded and the window is removed immediately.

The RUN/STOP actions are `com.causalityflinger.agent.RUN_PROMPT` and `com.causalityflinger.agent.STOP_PROMPT`.
The goal of RUN is at most 2,000 characters, excluding the empty string. The foreground notification provides progress and a cancel PendingIntent.
The execution budget is 240 seconds, and cancellation and the deadline are checked for the session, the observation, and the moment immediately before execution. Cancellation of the network itself is not guaranteed immediately, but input after the response is blocked.
Cancellation during CLICK_ELEMENT is delivered by closing the Bridge session. Input that has already been accepted is not rolled back.
After completion, a new accessibility observation is collected and the session is closed. An uncertain or failed click is not retried automatically.

## Development installation and reproduction

```bash
bash scripts/build-agent-sdk.sh
# After refreshing Agent/Tests with the existing SDK development install procedure:
python3 scripts/configure-power-prompt.py
python3 scripts/enable-bridge-accessibility.py
# Open the window with a real double press of the power key and record
python3 scripts/test-power-prompt.py
# With the stored key: type a request in the window → real LLM → Bridge → confirm the unmodified Settings app
python3 scripts/test-power-prompt.py --live
```

The configure tool installs and enables the signed entry APK and the SystemUI overlay on the dedicated emulator-5556.
It removes the existing development-review `power_button_double_press` override and turns camera-gesture detection on so the entry router can be used.
`emergency_gesture_enabled` is not changed. Notification permission, so request status can be shown, and the SYSTEM_ALERT_WINDOW app op, so the modal can be shown, are also allowed.
On a physical device, the APK and overlay must be included in that ARM64 product, and accessibility, notification, and lock state must be validated separately.
Only the development APK is incrementally built; the full system image and the AOSP output cache are not wiped.

- [Real-request demonstration result](../../artifacts/power-prompt/live-validation.json)
- [Window-to-execution video](../../artifacts/power-prompt/demo.mp4)
- [Input-window image](../../artifacts/power-prompt/prompt.png)
- [Settings, inference, and prompt checks](../../artifacts/power-prompt/device-tests.log)
- [Host checks](../../artifacts/power-prompt/host-tests.log)
- [Modal overlay](../../system_app/src/com/causalityflinger/agent/PromptOverlayService.java), [request runner](../../system_app/src/com/causalityflinger/agent/PromptExecutionService.java)
- [Entry router](../../system_app/power_entry/src/com/causalityflinger/agent/power/PowerEntryActivity.java), [overlay](../../system_app/power_shortcut/res/values/config.xml)
- [Accessibility execution contract](../interfaces/accessibility.md), [earlier development element demonstration](accessibility-agent.md)

## Modal design and validation

The panel uses a dark glass look informed by Siri, a thin cyan/blue/lilac/pink border, and a soft glow.
Only a small light mark, the Agent label, and close at the top, plus a large input area and a circular send arrow, remain.
Visual assets are drawn with Android Canvas/Shader. Nothing blinks repeatedly, and no fake voice-input state is created.
On devices that do not support background blur, the translucent panel and scrim remain.

The entrance fade is 220 ms, the panel move is 260 ms, and the exit is 160 ms. The system setting that removes animations is respected.
The bottom position is computed from keyboard and system-bar insets, and the position is updated even while the IME animation is in progress.
The same SHOW does not create a duplicate window and preserves the text being typed.

On emulator-5556 with the final development APK installed, **30** settings/inference/modal device checks and **36** host checks passed.
The modal checks confirm that the original task is kept, window focus and fade completion, explicit send, the input limit,
duplicate calls, close, and placement above the real keyboard. Screen-off handling also checks the current interactive state, so that
a late screen-off broadcast from the first press of a power double-press does not close a new modal.

A real power-key double press → input → send → OpenRouter → accessibility element selection → real tap → new-screen observation also passed.
It opened ‘Network & internet’ in the unmodified Settings app and checked the Internet item on that screen.
This validates the demonstration’s specific goal; it is not a general goal verifier inside the runner itself.
The new modal version was checked by updating the development APK without a reboot, and physical Pixel validation is not included.

- [Final modal validation report](../../artifacts/prompt-modal/validation.json)
- [Current modal screen](../../artifacts/prompt-modal/portrait.png)
- [Real request-execution video](../../artifacts/prompt-modal/demo.mp4)
- [Previous Activity-version result](../../artifacts/prompt-modal/before/validation.json)


## Real cloud-request demonstration on Pixel 8 Pro

On the current physical device, the path was confirmed: double-press power → enter and send a prompt → a decision by GPT-4.1 mini from the screen and accessibility observation → three element clicks → selection of a 2-minute screen timeout.
Four real model responses were used (3 clicks and 1 DONE), and the development validator separately checked the real setting value of 120000 ms.
The original video is 26.494 seconds, with no editing, subtitles, or speed change. After filming, the previous 10-minute setting was restored.

- [Original recording](../../artifacts/pixel-prompt-demo/raw.mp4)
- [Real execution and validation result](../../artifacts/pixel-prompt-demo/validation.json)
- [Recording tool](../../scripts/pixel-prompt-demo.py)
- [Physical-device development connection tool](../../scripts/configure-pixel-prompt-demo.py)

Prompt entry and send in the development demonstration are performed by the test through the UI. Fixed coordinates and a preselected button list are not used to choose the next action.
Because the phone had no internet connection, a USB CONNECT tunnel to the PC’s loopback was used only during the demonstration. HTTPS is kept through to official OpenRouter, and the key and request body are not left in the tunnel log.
The user-approved key from the existing emulator was briefly delivered as an app-private file by a dedicated test tool and then deleted, and re-encrypted and stored in the phone’s Android Keystore.
This tunnel and credential tool is for development instrumentation only; it is not the product service’s communication setting or an external API.

The reproduction order is: build the SDK APK → `python3 scripts/configure-pixel-prompt-demo.py` → `python3 scripts/pixel-prompt-demo.py`.
The original is also copied to `Downloads/Pixel8Pro-prompt-demo.mp4` on the USB PC. If the initial screen timeout is already 2 minutes, a real change cannot be proved, so recording is refused.
