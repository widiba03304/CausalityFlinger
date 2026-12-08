package com.causalityflinger.agent;

import com.causalityflinger.bridge.api.*;
import java.io.IOException;
import java.util.Arrays;

/** Converts a validated scroll-container decision into a bounded, visible finger swipe. */
final class ScrollAction {
  static boolean isScroll(String action) {
    return "SCROLL_DOWN".equals(action) || "SCROLL_UP".equals(action);
  }

  static boolean supports(UiElement node, String action) {
    return isScroll(action)
        && node.visible
        && node.enabled
        && node.scrollable
        && node.actions != null
        && Arrays.asList(node.actions)
            .contains("SCROLL_DOWN".equals(action) ? "SCROLL_FORWARD" : "SCROLL_BACKWARD");
  }

  static void configure(
      ActionRequest request, UiElement node, ForegroundState screen, String action)
      throws IOException {
    if (!supports(node, action)) throw new IOException("SCROLL_UNAVAILABLE");
    int left = Math.max(1, node.left), right = Math.min(screen.width - 2, node.right - 1);
    int top = Math.max(1, node.top), bottom = Math.min(screen.height - 2, node.bottom - 1);
    if (right - left < 40 || bottom - top < 120) throw new IOException("SCROLL_UNAVAILABLE");
    request.type = "SWIPE";
    request.displayId = screen.displayId;
    request.durationMs = 420;
    request.x = request.x2 = left + (right - left) * 0.5f;
    float upper = top + (bottom - top) * 0.22f, lower = top + (bottom - top) * 0.78f;
    request.y = "SCROLL_DOWN".equals(action) ? lower : upper;
    request.y2 = "SCROLL_DOWN".equals(action) ? upper : lower;
  }
}
