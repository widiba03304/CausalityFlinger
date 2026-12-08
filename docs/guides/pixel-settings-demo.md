# 28-step settings-control demo on Pixel 8 Pro

This is a video of operating the unmodified Android Settings app on Android 16 GSI on a physical Pixel 8 Pro.
This run is a **development controller that follows a fixed scenario** and does not call a cloud LLM.
Live observations use AutomationBridge’s AccessibilityService and cursor-free screen capture,
and each click passes the element ID from a new observation to the Bridge. The target app’s source was neither read nor modified.

- [Video with per-step Korean subtitles](../../artifacts/pixel-settings-journey/demo.mp4)
- [Original phone recording](../../artifacts/pixel-settings-journey/raw.mp4)
- [Device response, behavior, and settings-restore validation](../../artifacts/pixel-settings-journey/validation.json)
- [Bridge action log](../../artifacts/pixel-settings-journey/bridge-actions.log)

## Recorded flow

| Step | Actual action |
| --- | --- |
| 1–3 | Display settings → dark mode → font and display size screen |
| 4–8 | Increase font size by two steps → horizontal swipe on the preview → restore font size |
| 9–11 | Increase display-element size → restore size → back |
| 12–17 | Change screen timeout from 10 minutes to 2 minutes → restore it to 10 minutes |
| 18–22 | Scroll the display and settings lists → System → Languages and regions screen |
| 23–28 | Move back and scroll in reverse → restore the screen theme → Settings home |

The sequence is 17 CLICK_ELEMENT, 4 SWIPE, and 7 BACK actions. The controller does not specify click coordinates;
the Bridge recomputes them by rechecking the current position of the real accessibility element. SWIPE runs inside a safe region of the current screen
through the existing Bridge input and visualization path. The recording includes the real cursor, press, swipe, and ripple.
The video is about 2 minutes 12 seconds and was not speed-changed. Korean subtitles were placed in an extra band below the phone video.

## Change and restore validation

The font-size increase and the screen-timeout change were confirmed against the device’s real setting values.
At the end, font scale 1.0, display density 360, screen timeout 600000 ms, and the light theme were restored.
After the reverse UI operations, the initial setting keys and default-value state are matched again and compared.
The Font size Quick Settings tile that the font-size UI added automatically during rehearsal was removed with SystemUI’s set-tiles command.
Android’s internal auto-add history was left in place so the tile would not be added again immediately.

When the screen theme, font size, or display density changes, the Bridge cancels the existing session. The controller does not repeat completed input;
it explicitly opens a new session in the same app scope and observes the screen again. This path was confirmed 8 times.
While a toast is temporarily the active accessibility window, the controller waits until the next element is visible again.
Invalid or stale elements are not replaced with arbitrary coordinates, and input whose injection result is uncertain is not replayed.

## Reproduction

```bash
bash scripts/build-agent-sdk.sh
python3 scripts/pixel-settings-journey.py run
```

Use only the USB host of the existing ssh minjaekim connection and serial 38031FDJG005TQ.
The script installs only the development Agent test APK. It does not replace the product Agent, Bridge, or Settings APKs, or the AOSP build output.
The real control path is SettingsJourneyDemo under the Agent UID → AutomationBridge.
Host ADB tools are used for preparation, recording, result collection, and restore.

[On-device installation and validation](android16-gsi.md) · [Accessibility API](../interfaces/accessibility.md) · [Documentation guide](../README.md)
