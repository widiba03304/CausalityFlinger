package com.causalityflinger.bridge;

import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.MotionEvent;
import com.causalityflinger.bridge.api.ActionRequest;

/**
 * ActionType → MotionEvent/KeyEvent sequence. Source of truth for DOWN/MOVE/UP timing.
 *
 * <p>Shapes: POINTER_HOLD (TAP/LONG_PRESS/CLICK_ELEMENT), POINTER_SWIPE (SWIPE), KEY_STROKE
 * (KEY/BACK).
 */
final class InputPlayback {
  private InputPlayback() {}

  static final class Outcome {
    int injectedEvents;
    boolean downActive;
    float lastX;
    float lastY;
    long downTime;
  }

  interface Guard {
    void check() throws Exception;
  }

  interface Progress {
    void onDownAccepted(float x, float y) throws Exception;

    void onMoveAccepted(float x, float y) throws Exception;
  }

  static void run(
      ActionKind kind,
      ActionRequest r,
      PlatformAdapter platform,
      int targetUid,
      Outcome out,
      Guard guard,
      Progress progress)
      throws Exception {
    out.downTime = SystemClock.uptimeMillis();
    out.lastX = r.x;
    out.lastY = r.y;
    int keyCode = kind.keyCode(r);
    boolean key = kind.isKey();

    boolean injected =
        key
            ? platform.key(KeyEvent.ACTION_DOWN, keyCode, out.downTime, targetUid)
            : platform.motion(MotionEvent.ACTION_DOWN, r.x, r.y, out.downTime, targetUid);
    if (!injected) {
      throw new AutomationBridgeService.Failure("EXECUTION_UNKNOWN");
    }
    out.downActive = true;
    out.injectedEvents++;
    progress.onDownAccepted(r.x, r.y);

    int duration = key ? 50 : r.durationMs;
    long end = SystemClock.uptimeMillis() + duration;
    while (SystemClock.uptimeMillis() < end) {
      guard.check();
      if (kind.shape() == ActionKind.Shape.POINTER_SWIPE) {
        float progressFraction =
            Math.min(1, (SystemClock.uptimeMillis() - out.downTime) / (float) duration);
        float x = r.x + (r.x2 - r.x) * progressFraction;
        float y = r.y + (r.y2 - r.y) * progressFraction;
        if (!platform.motion(MotionEvent.ACTION_MOVE, x, y, out.downTime, targetUid)) {
          throw new AutomationBridgeService.Failure("EXECUTION_UNKNOWN");
        }
        out.injectedEvents++;
        out.lastX = x;
        out.lastY = y;
        progress.onMoveAccepted(x, y);
      }
      SystemClock.sleep(Math.min(16, Math.max(1, end - SystemClock.uptimeMillis())));
    }

    boolean up =
        key
            ? platform.key(KeyEvent.ACTION_UP, keyCode, out.downTime, targetUid)
            : platform.motion(
                MotionEvent.ACTION_UP,
                kind.shape() == ActionKind.Shape.POINTER_SWIPE ? r.x2 : r.x,
                kind.shape() == ActionKind.Shape.POINTER_SWIPE ? r.y2 : r.y,
                out.downTime,
                targetUid);
    if (!up) {
      throw new AutomationBridgeService.Failure("EXECUTION_UNKNOWN");
    }
    out.downActive = false;
    out.injectedEvents++;
  }
}
