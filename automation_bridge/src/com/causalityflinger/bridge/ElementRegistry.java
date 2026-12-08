package com.causalityflinger.bridge;

import android.graphics.Rect;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import com.causalityflinger.bridge.api.*;
import java.util.*;

/** Worker-owned, bounded observation leases. Node handles never leave the Bridge. */
final class ElementRegistry {
  static final long TTL_MS = 30000;

  static final class Problem extends Exception {
    final String code;

    Problem(String code) {
      super(code);
      this.code = code;
    }
  }

  static final class Entry {
    final AccessibilityNodeInfo node;
    final String fingerprint;
    final UiElement element;

    Entry(AccessibilityNodeInfo node, UiElement element, ForegroundState f) {
      this.node = new AccessibilityNodeInfo(node);
      this.element = element;
      fingerprint = fingerprint(node, f);
    }
  }

  static final class Snapshot {
    final int owner;
    final String session, id;
    final ForegroundState foreground;
    final int windowId;
    final BridgeAccessibilityService service;
    final long revision, expires, start;
    final LinkedHashMap<String, Entry> entries = new LinkedHashMap<>();
    boolean truncated;
    int visited;

    Snapshot(
        int owner,
        String session,
        String id,
        ForegroundState foreground,
        BridgeAccessibilityService service,
        int window,
        long revision,
        long expires) {
      this.owner = owner;
      this.session = session;
      this.id = id;
      this.foreground = foreground;
      this.service = service;
      windowId = window;
      this.revision = revision;
      this.expires = expires;
      start = System.nanoTime();
    }

    void release() {
      for (Entry e : entries.values()) e.node.recycle();
      entries.clear();
    }
  }

  private final LinkedHashMap<String, Snapshot> snapshots = new LinkedHashMap<>();

  private static String text(CharSequence value) {
    if (value == null) return "";
    String s = value.toString();
    return s.length() > 128 ? s.substring(0, 128) : s;
  }

  private static boolean click(AccessibilityNodeInfo node) {
    for (AccessibilityNodeInfo.AccessibilityAction action : node.getActionList())
      if (action.getId() == AccessibilityNodeInfo.ACTION_CLICK) return true;
    return false;
  }

  private static String[] actions(AccessibilityNodeInfo node) {
    ArrayList<String> names = new ArrayList<>();
    for (AccessibilityNodeInfo.AccessibilityAction action : node.getActionList()) {
      int id = action.getId();
      if (id == AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_UP.getId())
        names.add("SCROLL_UP");
      else if (id == AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_DOWN.getId())
        names.add("SCROLL_DOWN");
      else if (id == AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_LEFT.getId())
        names.add("SCROLL_LEFT");
      else if (id == AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_RIGHT.getId())
        names.add("SCROLL_RIGHT");
      else
        switch (id) {
          case AccessibilityNodeInfo.ACTION_CLICK:
            names.add("CLICK");
            break;
          case AccessibilityNodeInfo.ACTION_LONG_CLICK:
            names.add("LONG_CLICK");
            break;
          case AccessibilityNodeInfo.ACTION_SET_TEXT:
            names.add("SET_TEXT");
            break;
          case AccessibilityNodeInfo.ACTION_SCROLL_FORWARD:
            names.add("SCROLL_FORWARD");
            break;
          case AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD:
            names.add("SCROLL_BACKWARD");
            break;
          case AccessibilityNodeInfo.ACTION_FOCUS:
            names.add("FOCUS");
            break;
          default:
            break;
        }
    }
    return names.toArray(new String[0]);
  }

  private static UiElement element(AccessibilityNodeInfo node, ForegroundState foreground) {
    UiElement e = new UiElement();
    e.packageName = text(node.getPackageName());
    e.className = text(node.getClassName());
    e.password = node.isPassword();
    e.text = e.password ? "" : text(node.getText());
    e.contentDescription = e.password ? "" : text(node.getContentDescription());
    e.resourceId = text(node.getViewIdResourceName());
    e.visible = node.isVisibleToUser();
    e.enabled = node.isEnabled();
    e.clickable = node.isClickable();
    e.longClickable = node.isLongClickable();
    e.editable = node.isEditable();
    e.scrollable = node.isScrollable();
    e.selected = node.isSelected();
    e.checked = node.isChecked();
    e.actions = actions(node);
    e.checkable = node.isCheckable();
    e.hint = e.password ? "" : text(node.getHintText());
    Rect bounds = new Rect();
    node.getBoundsInScreen(bounds);
    if (!bounds.intersect(0, 0, foreground.width, foreground.height)) bounds.setEmpty();
    e.left = bounds.left;
    e.top = bounds.top;
    e.right = bounds.right;
    e.bottom = bounds.bottom;
    return e;
  }

  private static String fingerprint(AccessibilityNodeInfo node, ForegroundState foreground) {
    UiElement e = element(node, foreground);
    return node.getSourceNodeId()
        + "|"
        + node.getWindowId()
        + "|"
        + new org.json.JSONArray(
                Arrays.asList(
                    e.packageName,
                    e.className,
                    e.resourceId,
                    e.text,
                    e.contentDescription,
                    e.left,
                    e.top,
                    e.right,
                    e.bottom,
                    e.enabled,
                    e.visible,
                    e.clickable,
                    e.editable,
                    e.selected,
                    e.checked,
                    e.password,
                    Arrays.toString(e.actions)))
            .toString();
  }

  static AccessibilityNodeInfo root(BridgeAccessibilityService service, ForegroundState f)
      throws Problem {
    if (service == null || service != BridgeAccessibilityService.connected())
      throw new Problem("ACCESSIBILITY_UNAVAILABLE");
    AccessibilityNodeInfo root = service.getRootInActiveWindow();
    if (root == null) throw new Problem("ACCESSIBILITY_UNAVAILABLE");
    if (!f.packageName.contentEquals(root.getPackageName() == null ? "" : root.getPackageName())) {
      root.recycle();
      throw new Problem("TARGET_CHANGED");
    }
    return root;
  }

  Snapshot collect(
      int owner, String session, String observation, ForegroundState f, int maxNodes, long expires)
      throws Problem {
    prune();
    if (snapshots.containsKey(observation)) throw new Problem("IDEMPOTENCY_CONFLICT");
    BridgeAccessibilityService service = BridgeAccessibilityService.connected();
    AccessibilityNodeInfo root = root(service, f);
    Snapshot snapshot =
        new Snapshot(
            owner,
            session,
            observation,
            f,
            service,
            root.getWindowId(),
            service.revision(root.getWindowId()),
            Math.min(expires, SystemClock.elapsedRealtime() + TTL_MS));
    try {
      walk(root, "", snapshot, maxNodes, new int[] {512});
      return snapshot;
    } catch (RuntimeException e) {
      snapshot.release();
      throw e;
    } finally {
      root.recycle();
    }
  }

  private void walk(
      AccessibilityNodeInfo node, String parent, Snapshot snapshot, int limit, int[] budget) {
    if (node == null) return;
    if (budget[0]-- <= 0 || snapshot.entries.size() >= limit) {
      snapshot.truncated = true;
      return;
    }
    snapshot.visited++;
    UiElement e = element(node, snapshot.foreground);
    String next = parent;
    if (snapshot.foreground.packageName.equals(e.packageName)
        && e.visible
        && e.right > e.left
        && e.bottom > e.top) {
      e.elementId = "e-" + UUID.randomUUID().toString();
      e.parentId = parent;
      next = e.elementId;
      snapshot.entries.put(e.elementId, new Entry(node, e, snapshot.foreground));
      if (!e.password
          && ((node.getText() != null && node.getText().length() > 128)
              || (node.getContentDescription() != null
                  && node.getContentDescription().length() > 128))) snapshot.truncated = true;
    }
    for (int i = 0; i < node.getChildCount(); i++) {
      AccessibilityNodeInfo child = node.getChild(i);
      if (child != null) {
        try {
          walk(child, next, snapshot, limit, budget);
        } finally {
          child.recycle();
        }
      }
      if (budget[0] <= 0 || snapshot.entries.size() >= limit) {
        if (i < node.getChildCount() - 1) snapshot.truncated = true;
        break;
      }
    }
  }

  void commit(Snapshot snapshot) throws Problem {
    prune();
    if (snapshot.service != BridgeAccessibilityService.connected()
        || SystemClock.elapsedRealtime() >= snapshot.expires)
      throw new Problem("STALE_OBSERVATION");
    while (snapshots.size() >= 4) {
      String first = snapshots.keySet().iterator().next();
      snapshots.remove(first).release();
    }
    snapshots.put(snapshot.id, snapshot);
  }

  static boolean same(ForegroundState a, ForegroundState b) {
    return a.packageName.equals(b.packageName)
        && a.uid == b.uid
        && a.taskId == b.taskId
        && a.userId == b.userId
        && a.bootCount == b.bootCount
        && a.displayId == b.displayId
        && a.width == b.width
        && a.height == b.height
        && a.rotation == b.rotation;
  }

  static void verifySnapshot(Snapshot snapshot, ForegroundState current) throws Problem {
    if (!same(snapshot.foreground, current)) throw new Problem("STALE_OBSERVATION");
    AccessibilityNodeInfo root = root(snapshot.service, current);
    try {
      if (root.getWindowId() != snapshot.windowId
          || snapshot.service.revision(snapshot.windowId) != snapshot.revision)
        throw new Problem("STALE_OBSERVATION");
    } finally {
      root.recycle();
    }
  }

  float[] resolve(int owner, ActionRequest request, ForegroundState current) throws Problem {
    prune();
    Snapshot snapshot = snapshots.get(request.observationId);
    if (snapshot == null
        || snapshot.owner != owner
        || !snapshot.session.equals(request.sessionId)
        || !same(snapshot.foreground, current)
        || snapshot.service != BridgeAccessibilityService.connected())
      throw new Problem("STALE_OBSERVATION");
    Entry entry = snapshot.entries.get(request.elementId);
    if (entry == null) throw new Problem("STALE_ELEMENT");
    AccessibilityNodeInfo root = root(snapshot.service, current);
    try {
      if (root.getWindowId() != snapshot.windowId) throw new Problem("STALE_OBSERVATION");
    } finally {
      root.recycle();
    }
    AccessibilityNodeInfo node = entry.node;
    if (!node.refresh() || !entry.fingerprint.equals(fingerprint(node, current)))
      throw new Problem("STALE_ELEMENT");
    if (!node.isEnabled() || !node.isVisibleToUser() || !click(node))
      throw new Problem("INVALID_ARGUMENT");
    Rect bounds = new Rect();
    node.getBoundsInScreen(bounds);
    if (!bounds.intersect(0, 0, current.width, current.height) || bounds.isEmpty())
      throw new Problem("STALE_ELEMENT");
    float x = bounds.exactCenterX(), y = bounds.exactCenterY();
    List<AccessibilityWindowInfo> windows = snapshot.service.getWindows();
    int layer = Integer.MIN_VALUE;
    Rect windowBounds = new Rect();
    for (AccessibilityWindowInfo window : windows)
      if (window.getId() == snapshot.windowId) {
        layer = window.getLayer();
        window.getBoundsInScreen(windowBounds);
        break;
      }
    if (layer == Integer.MIN_VALUE || !windowBounds.contains((int) x, (int) y))
      throw new Problem("STALE_ELEMENT");
    for (AccessibilityWindowInfo window : windows)
      if (window.getId() != snapshot.windowId && window.getLayer() > layer) {
        CharSequence title = window.getTitle();
        if (title != null && title.toString().startsWith(ActionVisualizer.TITLE)) continue;
        Rect other = new Rect();
        window.getBoundsInScreen(other);
        if (other.contains((int) x, (int) y)) throw new Problem("STALE_ELEMENT");
      }
    return new float[] {x, y};
  }

  void invalidate(String session) {
    Iterator<Snapshot> iterator = snapshots.values().iterator();
    while (iterator.hasNext()) {
      Snapshot s = iterator.next();
      if (s.session.equals(session)) {
        s.release();
        iterator.remove();
      }
    }
  }

  private void prune() {
    long now = SystemClock.elapsedRealtime();
    Iterator<Snapshot> iterator = snapshots.values().iterator();
    while (iterator.hasNext()) {
      Snapshot s = iterator.next();
      if (now >= s.expires || s.service != BridgeAccessibilityService.connected()) {
        s.release();
        iterator.remove();
      }
    }
  }

  void clear() {
    for (Snapshot s : snapshots.values()) s.release();
    snapshots.clear();
  }
}
