package com.causalityflinger.bridge;

import android.accessibilityservice.AccessibilityService;
import android.content.Intent;
import android.view.accessibility.AccessibilityEvent;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

/** OS-bound accessibility connection; no networking or model execution. */
public final class BridgeAccessibilityService extends AccessibilityService {
  private static volatile BridgeAccessibilityService connected;
  private final ConcurrentHashMap<Integer, AtomicLong> revisions = new ConcurrentHashMap<>();

  static BridgeAccessibilityService connected() {
    return connected;
  }

  long revision(int window) {
    AtomicLong value = revisions.get(window);
    return value == null ? 0 : value.get();
  }

  @Override
  protected void onServiceConnected() {
    connected = this;
  }

  @Override
  public void onAccessibilityEvent(AccessibilityEvent event) {
    if (event.getWindowId() >= 0)
      revisions.computeIfAbsent(event.getWindowId(), key -> new AtomicLong()).incrementAndGet();
    if (revisions.size() > 256) revisions.clear();
  }

  @Override
  public void onInterrupt() {}

  @Override
  public boolean onUnbind(Intent intent) {
    if (connected == this) connected = null;
    return super.onUnbind(intent);
  }

  @Override
  public void onDestroy() {
    if (connected == this) connected = null;
    super.onDestroy();
  }
}
