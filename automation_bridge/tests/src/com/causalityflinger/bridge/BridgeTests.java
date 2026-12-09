package com.causalityflinger.bridge;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.IBinder;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.test.InstrumentationTestCase;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import com.causalityflinger.bridge.api.*;
import java.io.File;
import java.io.FileOutputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONArray;
import org.json.JSONObject;

/** Real cross-process Binder, global input and compositor tests against another app UID. */
public final class BridgeTests extends InstrumentationTestCase {
  private static final String PROBE = "com.example.guitraceprobe";
  private IAutomationBridge bridge;
  private String sessionId;
  private ForegroundState foreground;
  private boolean overlayVisibleDuringLastCapture;
  private final JSONArray actionEvidence = new JSONArray();
  private final AtomicReference<IAutomationBridge> connection = new AtomicReference<>();
  private final ServiceConnection service =
      new ServiceConnection() {
        public void onServiceConnected(ComponentName n, IBinder b) {
          connection.set(IAutomationBridge.Stub.asInterface(b));
        }

        public void onServiceDisconnected(ComponentName n) {
          connection.set(null);
        }
      };

  static final class Callback extends IBridgeListener.Stub {
    final CountDownLatch done = new CountDownLatch(1);
    volatile SessionResult session;
    volatile ActionResult action;
    volatile BridgeError error;
    volatile CaptureResult capture;

    public void onSession(SessionResult value) {
      session = value;
      done.countDown();
    }

    public void onAccepted(ActionResult value) {}

    public void onCompleted(ActionResult value) {
      action = value;
      done.countDown();
    }

    public void onFailed(BridgeError value) {
      error = value;
      done.countDown();
    }

    public void onCapture(CaptureResult value) {
      capture = value;
      done.countDown();
    }

    public void onClosed(String value) {
      done.countDown();
    }

    void await() throws Exception {
      assertTrue("Bridge callback timed out", done.await(15, TimeUnit.SECONDS));
    }
  }

  private void shell(String command) throws Exception {
    try (ParcelFileDescriptor fd =
            getInstrumentation()
                .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                .executeShellCommand(command);
        java.io.InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(fd)) {
      byte[] buffer = new byte[1024];
      while (in.read(buffer) != -1) {}
    }
  }

  private void awaitBridge() throws Exception {
    long end = SystemClock.uptimeMillis() + 15000;
    while (SystemClock.uptimeMillis() < end) {
      IAutomationBridge candidate = connection.get();
      if (candidate != null && candidate.asBinder().isBinderAlive()) {
        bridge = candidate;
        return;
      }
      SystemClock.sleep(25);
    }
    fail("Bridge did not bind");
  }

  protected void setUp() throws Exception {
    super.setUp();
    shell("am start -S -W -n " + PROBE + "/.ProbeActivity");
    Intent intent =
        new Intent()
            .setComponent(
                new ComponentName(
                    "com.causalityflinger.bridge",
                    "com.causalityflinger.bridge.AutomationBridgeService"));
    assertTrue(
        getInstrumentation()
            .getTargetContext()
            .bindService(intent, service, Context.BIND_AUTO_CREATE));
    awaitBridge();
    long end = SystemClock.uptimeMillis() + 5000;
    do {
      try {
        foreground = bridge.getForegroundState();
        if (PROBE.equals(foreground.packageName)) break;
      } catch (Exception ignored) {
      }
      SystemClock.sleep(50);
    } while (SystemClock.uptimeMillis() < end);
    assertEquals(PROBE, foreground.packageName);
    sessionId = "s-" + System.nanoTime();
    open(60000);
    assertEquals(0, counter());
  }

  protected void tearDown() throws Exception {
    try {
      if (actionEvidence.length() > 0) {
        File dir = new File(getInstrumentation().getTargetContext().getFilesDir(), "evidence");
        dir.mkdirs();
        try (FileOutputStream stream =
            new FileOutputStream(new File(dir, "actions-" + getName() + ".json"))) {
          stream.write(
              new JSONObject()
                  .put("test", getName())
                  .put("recorded_at_epoch_ms", System.currentTimeMillis())
                  .put("actions", actionEvidence)
                  .toString(2)
                  .getBytes("UTF-8"));
        }
      }
      if (bridge != null && bridge.asBinder().isBinderAlive()) {
        Callback cb = new Callback();
        bridge.closeSession(sessionId, cb);
        cb.await();
      }
    } finally {
      getInstrumentation().getTargetContext().unbindService(service);
      super.tearDown();
    }
  }

  private void open(int timeout, String... packages) throws Exception {
    SessionRequest r = new SessionRequest();
    r.requestId = "open-" + System.nanoTime();
    r.taskId = "task-" + sessionId;
    r.sessionId = sessionId;
    r.allowedPackages = packages.length == 0 ? new String[] {PROBE} : packages;
    r.timeoutMs = timeout;
    Callback cb = new Callback();
    bridge.openSession(r, cb);
    cb.await();
    assertNull("open failed: " + (cb.error == null ? "" : cb.error.code), cb.error);
    assertNotNull(cb.session);
  }

  private void foreground(String expected) throws Exception {
    long end = SystemClock.uptimeMillis() + 5000;
    int previous = -1;
    while (SystemClock.uptimeMillis() < end) {
      ForegroundState f = bridge.getForegroundState();
      if (expected.equals(f.packageName) && f.taskId == previous) {
        foreground = f;
        return;
      }
      previous = expected.equals(f.packageName) ? f.taskId : -1;
      SystemClock.sleep(75);
    }
    fail("Foreground did not settle: " + expected);
  }

  private ActionRequest request(String type) {
    ActionRequest r = new ActionRequest();
    r.requestId = "r-" + System.nanoTime();
    r.actionId = "a-" + System.nanoTime();
    r.sessionId = sessionId;
    r.observationId = "obs-" + System.nanoTime();
    r.expectedPackage = foreground.packageName;
    r.expectedTaskId = foreground.taskId;
    r.width = foreground.width;
    r.height = foreground.height;
    r.rotation = foreground.rotation;
    r.x = r.width * .35f;
    r.y = r.height * .47f;
    r.x2 = r.width * .72f;
    r.y2 = r.height * .60f;
    r.type = type;
    r.durationMs = 80;
    return r;
  }

  private void record(ActionRequest r, ActionResult result) throws Exception {
    actionEvidence.put(
        new JSONObject()
            .put("action_id", r.actionId)
            .put("type", r.type)
            .put("duration_ms", r.durationMs)
            .put("key_code", r.keyCode)
            .put("x", Float.toString(r.x))
            .put("y", Float.toString(r.y))
            .put("x2", Float.toString(r.x2))
            .put("y2", Float.toString(r.y2))
            .put("state", result.state)
            .put("error", result.errorCode)
            .put("injected_events", result.injectedEvents));
  }

  private ActionResult execute(ActionRequest r) throws Exception {
    Callback cb = new Callback();
    bridge.submitAction(r, cb);
    cb.await();
    assertNull("action failed: " + (cb.error == null ? "" : cb.error.code), cb.error);
    assertNotNull(cb.action);
    record(r, cb.action);
    return cb.action;
  }

  private static AccessibilityNodeInfo findNode(AccessibilityNodeInfo root, String description) {
    if (root == null) return null;
    CharSequence d = root.getContentDescription();
    if (d != null
        && (description.endsWith("=")
            ? d.toString().startsWith(description)
            : d.toString().equals(description))) return root;
    for (int i = 0; i < root.getChildCount(); i++) {
      AccessibilityNodeInfo n = findNode(root.getChild(i), description);
      if (n != null) return n;
    }
    return null;
  }

  private AccessibilityNodeInfo node(String description) throws Exception {
    long end = SystemClock.uptimeMillis() + 4000;
    do {
      AccessibilityNodeInfo n =
          findNode(
              getInstrumentation()
                  .getUiAutomation(
                      android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                  .getRootInActiveWindow(),
              description);
      if (n != null && n.refresh()) return n;
      SystemClock.sleep(30);
    } while (SystemClock.uptimeMillis() < end);
    fail("Missing native node: " + description);
    return null;
  }

  private Bundle receipt() throws Exception {
    return new Bundle(node("counter=").getExtras());
  }

  private Bundle receivedUps(int expected) throws Exception {
    long end = SystemClock.uptimeMillis() + 3000;
    Bundle b;
    do {
      b = receipt();
      if (b.getInt("probe_ups") == expected) return b;
      SystemClock.sleep(20);
    } while (SystemClock.uptimeMillis() < end);
    fail("Target did not receive UP " + expected + ": " + b);
    return b;
  }

  private void status(String text) throws Exception {
    long end = SystemClock.uptimeMillis() + 4000;
    do {
      if (text.contentEquals(node("probe_status").getText())) return;
      SystemClock.sleep(30);
    } while (SystemClock.uptimeMillis() < end);
    fail("Native status did not become " + text);
  }

  private void nativeText(String text) throws Exception {
    long end = SystemClock.uptimeMillis() + 4000;
    do {
      AccessibilityNodeInfo root =
          getInstrumentation()
              .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
              .getRootInActiveWindow();
      if (root != null && !root.findAccessibilityNodeInfosByText(text).isEmpty()) return;
      SystemClock.sleep(30);
    } while (SystemClock.uptimeMillis() < end);
    fail("Native window text missing: " + text);
  }

  private ActionRequest atNode(String type, String description) throws Exception {
    Rect bounds = new Rect(), previous = new Rect();
    long stable = 0, end = SystemClock.uptimeMillis() + 5000;
    // Window entry animations can move screen bounds after Activity launch.
    // Coordinate tests must sample a settled target before the cursor approaches.
    do {
      node(description).getBoundsInScreen(bounds);
      long now = SystemClock.uptimeMillis();
      if (!bounds.isEmpty()
          && bounds.left >= 0
          && bounds.top >= 0
          && bounds.right <= foreground.width
          && bounds.bottom <= foreground.height
          && bounds.equals(previous)) {
        if (stable == 0) stable = now;
        if (now - stable >= 150) {
          ActionRequest r = request(type);
          r.x = bounds.exactCenterX();
          r.y = bounds.exactCenterY();
          return r;
        }
      } else stable = 0;
      previous.set(bounds);
      SystemClock.sleep(30);
    } while (SystemClock.uptimeMillis() < end);
    fail("Native target bounds did not settle: " + description);
    return null;
  }

  private VisualizationState moving(ActionRequest r, float fromX, float fromY) throws Exception {
    long end = SystemClock.uptimeMillis() + 4000;
    while (SystemClock.uptimeMillis() < end) {
      VisualizationState v = bridge.getVisualizationState();
      if (r.actionId.equals(v.actionId)
          && "APPROACHING".equals(v.phase)
          && v.approachStartedMonotonicNs > 0
          && Math.hypot(v.x - fromX, v.y - fromY) > 8) return v;
      SystemClock.sleep(5);
    }
    fail("No intermediate unpressed approach");
    return null;
  }

  private int counterNode(AccessibilityNodeInfo node) {
    if (node == null) return -1;
    CharSequence d = node.getContentDescription();
    if (d != null && d.toString().startsWith("counter="))
      return Integer.parseInt(d.toString().substring(8));
    for (int i = 0; i < node.getChildCount(); i++) {
      int n = counterNode(node.getChild(i));
      if (n >= 0) return n;
    }
    return -1;
  }

  private int counter() {
    int value = -1;
    long end = SystemClock.uptimeMillis() + 2000;
    while (value < 0 && SystemClock.uptimeMillis() < end) {
      value =
          counterNode(
              getInstrumentation()
                  .getUiAutomation(
                      android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                  .getRootInActiveWindow());
      if (value < 0) SystemClock.sleep(25);
    }
    return value;
  }

  private void expectCounter(int expected) {
    long end = SystemClock.uptimeMillis() + 2000;
    int value;
    do {
      value = counter();
      if (value == expected) return;
      SystemClock.sleep(25);
    } while (SystemClock.uptimeMillis() < end);
    assertEquals(expected, value);
  }

  private Bitmap capture(boolean include, String name) throws Exception {
    CaptureRequest r = new CaptureRequest();
    r.requestId = "capture-" + System.nanoTime();
    r.sessionId = sessionId;
    r.observationId = "obs-" + System.nanoTime();
    r.includeVisualization = include;
    Callback cb = new Callback();
    bridge.capture(r, cb);
    cb.await();
    assertNull("capture failed: " + (cb.error == null ? "" : cb.error.code), cb.error);
    assertNotNull(cb.capture);
    assertEquals(!include, cb.capture.overlayExcluded);
    overlayVisibleDuringLastCapture = cb.capture.overlayVisibleDuringCapture;
    Bitmap bitmap;
    try (java.io.InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(cb.capture.png)) {
      bitmap = BitmapFactory.decodeStream(in);
    }
    assertNotNull(bitmap);
    File dir = new File(getInstrumentation().getTargetContext().getFilesDir(), "evidence");
    dir.mkdirs();
    try (FileOutputStream out = new FileOutputStream(new File(dir, name + ".png"))) {
      bitmap.compress(Bitmap.CompressFormat.PNG, 100, out);
    }
    return bitmap;
  }

  private void drawn(String action) throws Exception {
    long end = SystemClock.uptimeMillis() + 1000;
    while (SystemClock.uptimeMillis() < end) {
      VisualizationState s = bridge.getVisualizationState();
      if (s.visible
          && action.equals(s.actionId)
          && s.lastDrawMonotonicNs > 0
          && s.inputMonotonicNs > 0) return;
      SystemClock.sleep(10);
    }
    fail("Marker not drawn");
  }

  private VisualizationState previewed(ActionRequest r) throws Exception {
    long end = SystemClock.uptimeMillis() + 3000;
    while (SystemClock.uptimeMillis() < end) {
      VisualizationState s = bridge.getVisualizationState();
      if (r.actionId.equals(s.actionId)
          && "PREVIEW".equals(s.phase)
          && s.previewCommittedMonotonicNs > 0) return s;
      SystemClock.sleep(5);
    }
    fail("No committed pre-click hover");
    return null;
  }

  private boolean rippleAt(Bitmap shot, float x, float y) {
    float d = getInstrumentation().getTargetContext().getResources().getDisplayMetrics().density;
    for (int radius = 7; radius <= 37; radius++)
      for (int angle = 0; angle < 360; angle += 6) {
        int px = Math.round(x + (float) Math.cos(Math.toRadians(angle)) * radius * d),
            py = Math.round(y + (float) Math.sin(Math.toRadians(angle)) * radius * d);
        if (px < 0 || py < 0 || px >= shot.getWidth() || py >= shot.getHeight()) continue;
        int c = shot.getPixel(px, py);
        // A fine antialiased wave is dimmer than the former wide opaque rings;
        // the fixture background remains below this red threshold (84).
        if (android.graphics.Color.red(c) > 105
            && android.graphics.Color.green(c) > 185
            && android.graphics.Color.blue(c) > 165) return true;
      }
    return false;
  }

  static boolean cursorAt(Bitmap shot, float x, float y, float density) {
    int sx = x + 24 * density > shot.getWidth() ? -1 : 1,
        sy = y + 32 * density > shot.getHeight() ? -1 : 1;
    int fx = Math.round(x + sx * 6 * density), fy = Math.round(y + sy * 11 * density);
    if (fx < 0 || fy < 0 || fx >= shot.getWidth() || fy >= shot.getHeight()) return false;
    int fill = shot.getPixel(fx, fy);
    boolean ink =
        android.graphics.Color.red(fill) < 125
            && android.graphics.Color.green(fill) < 160
            && android.graphics.Color.blue(fill) < 160;
    if (!ink) return false;
    // Pair the restored slate body with its fine bright rim at the pinned nose.
    for (int iy = 0; iy <= 5; iy++)
      for (int ix = -1; ix <= 4; ix++) {
        int bx = Math.round(x + sx * ix * .4f * density),
            by = Math.round(y + sy * iy * .5f * density);
        if (bx < 0 || by < 0 || bx >= shot.getWidth() || by >= shot.getHeight()) continue;
        int border = shot.getPixel(bx, by);
        if (android.graphics.Color.red(border) > 100
            && android.graphics.Color.green(border) > 165
            && android.graphics.Color.blue(border) > 150
            && android.graphics.Color.green(border) > android.graphics.Color.green(fill) + 35)
          return true;
      }
    return false;
  }

  private boolean cursorAt(Bitmap shot, float x, float y) {
    return cursorAt(
        shot,
        x,
        y,
        getInstrumentation().getTargetContext().getResources().getDisplayMetrics().density);
  }

  private Bitmap actualMarker(float x, float y) throws Exception {
    return actualMarker(x, y, 350);
  }

  private Bitmap actualMarker(float x, float y, int settlingMs) throws Exception {
    // The probe deliberately emits settling frames; avoid saturating readback while they latch.
    SystemClock.sleep(settlingMs);
    long end = SystemClock.uptimeMillis() + 5000;
    Bitmap last = null;
    while (SystemClock.uptimeMillis() < end) {
      Bitmap shot =
          getInstrumentation()
              .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
              .takeScreenshot();
      if (shot != null && cursorAt(shot, x, y)) return shot;
      if (last != null) last.recycle();
      last = shot;
      SystemClock.sleep(120);
    }
    if (last != null) save(last, "missing-marker");
    File diagnostic =
        new File(getInstrumentation().getTargetContext().getFilesDir(), "evidence/windows.txt");
    try (ParcelFileDescriptor descriptor =
            getInstrumentation()
                .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                .executeShellCommand("dumpsys window windows");
        java.io.InputStream input = new ParcelFileDescriptor.AutoCloseInputStream(descriptor);
        FileOutputStream output = new FileOutputStream(diagnostic)) {
      byte[] bytes = new byte[8192];
      int count;
      while ((count = input.read(bytes)) != -1) output.write(bytes, 0, count);
    }
    VisualizationState state = bridge.getVisualizationState();
    fail(
        "Marker not visible on physical screen at injected coordinate; phase="
            + state.phase
            + ", visible="
            + state.visible
            + ", xy="
            + x
            + ","
            + y);
    return null;
  }

  private VisualizationState released(ActionRequest r) throws Exception {
    // Input completion and main-thread visual application are deliberately asynchronous.
    long end = SystemClock.uptimeMillis() + 3000;
    VisualizationState s;
    do {
      s = bridge.getVisualizationState();
      if (r.actionId.equals(s.actionId) && "INPUT_FINISHED".equals(s.phase) && !s.pressed) return s;
      SystemClock.sleep(10);
    } while (SystemClock.uptimeMillis() < end);
    fail("Cursor did not apply release: phase=" + s.phase + ", action=" + s.actionId);
    return s;
  }

  private void save(Bitmap image, String name) throws Exception {
    File dir = new File(getInstrumentation().getTargetContext().getFilesDir(), "evidence");
    dir.mkdirs();
    try (FileOutputStream output = new FileOutputStream(new File(dir, name + ".png"))) {
      image.compress(Bitmap.CompressFormat.PNG, 100, output);
    }
  }

  public void testTapOverlayAtActualCoordinatesAndCleanCapture() throws Exception {
    ActionRequest r = request("TAP");
    ActionResult result = execute(r);
    assertEquals("COMPLETED", result.state);
    assertEquals(2, result.injectedEvents);
    drawn(r.actionId);
    VisualizationState v = released(r);
    assertTrue(v.previewCommittedMonotonicNs > 0);
    assertTrue(
        "Input preceded the visible hover dwell",
        result.startedMonotonicNs - v.previewCommittedMonotonicNs
            >= AutomationBridgeService.PREVIEW_DWELL_MS * 1_000_000L);
    assertTrue("No release ripple", v.lastRippleMonotonicNs >= v.previewCommittedMonotonicNs);
    Bitmap human = actualMarker(r.x, r.y), clean = capture(false, "tap-clean");
    assertTrue(
        "Overlay was not visible during screenshot readback", overlayVisibleDuringLastCapture);
    save(human, "tap-visible");
    assertTrue("Marker not at injected logical coordinate", cursorAt(human, r.x, r.y));
    assertFalse("Overlay leaked into model capture", cursorAt(clean, r.x, r.y));
    expectCounter(1);
    assertEquals(PROBE, bridge.getForegroundState().packageName);
  }

  public void testCancelDuringPreviewNeverInjects() throws Exception {
    ActionRequest r = request("TAP");
    Callback action = new Callback();
    bridge.submitAction(r, action);
    VisualizationState v = previewed(r);
    assertFalse(v.pressed);
    assertEquals(0L, v.inputMonotonicNs);
    assertEquals(0L, v.lastRippleMonotonicNs);
    Callback close = new Callback();
    bridge.closeSession(sessionId, close);
    Callback duplicateClose = new Callback();
    bridge.closeSession(sessionId, duplicateClose);
    duplicateClose.await();
    assertFalse(
        "Repeated close completed before the visual exit", bridge.getVisualizationState().visible);
    action.await();
    close.await();
    assertNotNull(action.action);
    assertEquals("CANCELLED", action.action.state);
    assertEquals(0, action.action.injectedEvents);
    expectCounter(0);
    assertEquals(0, bridge.getVisualizationState().rippleCount);
  }

  public void testRippleStaysAtPreviousClickAndIsExcludedFromCapture() throws Exception {
    ActionRequest first = request("TAP");
    assertEquals("COMPLETED", execute(first).state);
    released(first);
    ActionRequest next = request("LONG_PRESS");
    next.durationMs = 1800;
    next.stepIndex = 2;
    next.x = next.width * .72f;
    next.y = next.height * .60f;
    Callback cb = new Callback();
    bridge.submitAction(next, cb);
    moving(next, first.x, first.y);
    // Observe the old ripple while the unpressed cursor is traveling, rather
    // than requiring a fixed-duration wave to outlive destination settling.
    Bitmap human =
        getInstrumentation()
            .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
            .takeScreenshot();
    assertNotNull(human);
    save(human, "ripple-previous-click");
    assertTrue(
        "Old click ripple moved with the cursor or disappeared", rippleAt(human, first.x, first.y));
    cb.await();
    assertNotNull(cb.action);
    assertEquals("COMPLETED", cb.action.state);
    VisualizationState v = released(next);
    assertEquals(next.x, v.rippleX, 1f);
    assertEquals(next.y, v.rippleY, 1f);
    assertTrue(v.rippleCount >= 1);
    Bitmap clean = capture(false, "ripple-clean");
    assertFalse("Ripple leaked into model capture", rippleAt(clean, first.x, first.y));
    assertFalse("Latest ripple leaked into model capture", rippleAt(clean, next.x, next.y));
    assertFalse("Cursor leaked into model capture", cursorAt(clean, next.x, next.y));
    expectCounter(2);
  }

  public void testApproachHasIntermediateUnpressedPositionsBeforeClick() throws Exception {
    ActionRequest first = request("TAP");
    first.x = first.width * .18f;
    first.y = first.height * .43f;
    execute(first);
    released(first);
    expectCounter(1);
    ActionRequest next = request("TAP");
    next.x = next.width * .82f;
    next.y = first.y;
    Callback cb = new Callback();
    bridge.submitAction(next, cb);
    int samples = 0;
    float last = first.x;
    long end = SystemClock.uptimeMillis() + 8000;
    while (cb.done.getCount() != 0 && SystemClock.uptimeMillis() < end) {
      VisualizationState v = bridge.getVisualizationState();
      if (next.actionId.equals(v.actionId) && "APPROACHING".equals(v.phase)) {
        assertFalse(v.pressed);
        assertEquals(0L, v.inputMonotonicNs);
        assertEquals(0L, v.previewCommittedMonotonicNs);
        assertTrue("Approach moved backward", v.x >= last - .5f);
        assertEquals(first.y, v.y, 1f);
        if (v.x > last + 1 && v.x < next.x - 2) {
          samples++;
          last = v.x;
        }
      }
      SystemClock.sleep(8);
    }
    cb.await();
    assertNotNull(cb.action);
    record(next, cb.action);
    assertEquals("COMPLETED", cb.action.state);
    assertTrue("Cursor teleported", samples >= 2);
    VisualizationState v = released(next);
    assertTrue(v.arrivalMonotonicNs > v.approachStartedMonotonicNs);
    assertTrue(
        cb.action.startedMonotonicNs - v.previewCommittedMonotonicNs
            >= AutomationBridgeService.PREVIEW_DWELL_MS * 1_000_000L);
    Bundle b = receivedUps(2);
    assertEquals(2, b.getInt("probe_downs"));
    assertEquals(0, b.getInt("probe_moves"));
    assertEquals(next.x, b.getFloat("probe_up_x"), 1f);
    save(actualMarker(next.x, next.y), "approach-arrived");
    expectCounter(2);
  }

  public void testCancelDuringApproachNeverTouches() throws Exception {
    ActionRequest first = request("TAP");
    execute(first);
    released(first);
    ActionRequest next = request("TAP");
    next.x = next.width * .9f;
    next.y = next.height * .3f;
    Callback cb = new Callback();
    bridge.submitAction(next, cb);
    moving(next, first.x, first.y);
    Callback closed = new Callback();
    bridge.closeSession(sessionId, closed);
    cb.await();
    closed.await();
    record(next, cb.action);
    assertEquals("CANCELLED", cb.action.state);
    assertEquals(0, cb.action.injectedEvents);
    expectCounter(1);
    assertEquals(1, receipt().getInt("probe_downs"));
  }

  public void testApproachDeadlineNeverTouches() throws Exception {
    ActionRequest first = request("TAP");
    execute(first);
    released(first);
    ActionRequest next = request("TAP");
    next.x = next.width * .9f;
    next.timeoutMs = 50;
    ActionResult r = execute(next);
    assertEquals("DEADLINE_EXCEEDED", r.errorCode);
    assertEquals(0, r.injectedEvents);
    expectCounter(1);
    assertEquals(1, receipt().getInt("probe_downs"));
  }

  public void testTargetChangeDuringApproachNeverTouchesWrongApp() throws Exception {
    ActionRequest first = request("TAP");
    execute(first);
    released(first);
    ActionRequest next = request("TAP");
    next.x = next.width * .9f;
    Callback cb = new Callback();
    bridge.submitAction(next, cb);
    long end = SystemClock.uptimeMillis() + 3000;
    while (SystemClock.uptimeMillis() < end) {
      VisualizationState v = bridge.getVisualizationState();
      if (next.actionId.equals(v.actionId) && "APPROACHING".equals(v.phase)) break;
      SystemClock.sleep(5);
    }
    shell("am start -W -n com.android.settings/.Settings");
    cb.await();
    assertNotNull(cb.action);
    record(next, cb.action);
    assertEquals("TARGET_CHANGED", cb.action.errorCode);
    assertEquals(0, cb.action.injectedEvents);
    shell("am start -W --activity-single-top -n " + PROBE + "/.ProbeActivity");
    foreground(PROBE);
    expectCounter(1);
  }

  public void testAnimationDisabledStillClicksAtDestination() throws Exception {
    ActionRequest first = request("TAP");
    execute(first);
    released(first);
    String old =
        android.provider.Settings.Global.getString(
            getInstrumentation().getTargetContext().getContentResolver(),
            "animator_duration_scale");
    try {
      shell("settings put global animator_duration_scale 0");
      SystemClock.sleep(250);
      ActionRequest next = request("TAP");
      next.x = next.width * .8f;
      execute(next);
      VisualizationState v = released(next);
      assertEquals(0L, v.approachStartedMonotonicNs);
      assertEquals(next.x, v.x, 1f);
      expectCounter(2);
      save(actualMarker(next.x, next.y), "reduced-motion-destination");
    } finally {
      // Deleting an absent setting can preserve the current effective 0 scale.
      shell(
          "settings put global animator_duration_scale "
              + (old == null ? "1" : Float.toString(Float.parseFloat(old))));
      SystemClock.sleep(250);
      if (old == null) shell("settings delete global animator_duration_scale");
    }
  }

  public void testTapLocationsDurationsAndRepeatedSamePoint() throws Exception {
    float[][] points = {
      {.03f, .09f},
      {.97f, .09f},
      {.97f, .70f},
      {.03f, .70f},
      {.5f, .43f},
      {.5f, .43f},
      {.5f, .43f},
      {.25f, .6f},
      {.75f, .6f}
    };
    for (int i = 0; i < points.length; i++) {
      ActionRequest r = request("TAP");
      r.x = r.width * points[i][0];
      r.y = r.height * points[i][1];
      r.durationMs = new int[] {1, 80, 250}[i % 3];
      assertEquals("COMPLETED", execute(r).state);
      Bundle b = receivedUps(i + 1);
      assertEquals(r.x, b.getFloat("probe_down_x"), 1f);
      assertEquals(r.y, b.getFloat("probe_up_y"), 1f);
      assertEquals(i + 1, b.getInt("probe_downs"));
      VisualizationState v = released(r);
      if (i == 5 || i == 6)
        assertEquals("Same-point tap invented travel", 0L, v.approachStartedMonotonicNs);
    }
    expectCounter(points.length);
  }

  public void testLongPressDurationBoundariesReachApp() throws Exception {
    int[] durations = {500, 1000, 2000};
    for (int i = 0; i < durations.length; i++) {
      ActionRequest r = request("LONG_PRESS");
      r.durationMs = durations[i];
      r.x = r.width * (.3f + i * .2f);
      assertEquals("COMPLETED", execute(r).state);
      Bundle b = receivedUps(i + 1);
      assertTrue(
          "Hold released too early",
          b.getLong("probe_up_ms") - b.getLong("probe_down_ms") >= durations[i]);
    }
    expectCounter(3);
  }

  public void testSwipeEightDirectionsAndTinyGestureReachApp() throws Exception {
    float[][] directions = {
      {1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {-1, -1}, {1, -1}, {-1, 1}, {.005f, 0}
    };
    for (int i = 0; i < directions.length; i++) {
      ActionRequest r = request("SWIPE");
      r.x = r.width * .5f;
      r.y = r.height * .45f;
      r.x2 = r.x + directions[i][0] * r.width * .25f;
      r.y2 = r.y + directions[i][1] * r.height * .15f;
      r.durationMs = i == 8 ? 1 : 400;
      int moves = receipt().getInt("probe_moves");
      assertEquals("COMPLETED", execute(r).state);
      Bundle b = receivedUps(i + 1);
      assertEquals(r.x2, b.getFloat("probe_up_x"), 1f);
      assertEquals(r.y2, b.getFloat("probe_up_y"), 1f);
      if (i < 8) assertTrue("Target received no moves", b.getInt("probe_moves") > moves);
      VisualizationState v = released(r);
      assertEquals(r.x2, v.x, 1f);
      assertEquals(r.y2, v.y, 1f);
    }
    expectCounter(directions.length);
  }

  public void testAllNonBackWhitelistedKeysReachApp() throws Exception {
    int[] codes = {19, 20, 21, 22, 23, 61, 66, 67, 111, 112, 122, 123};
    for (int i = 0; i < codes.length; i++) {
      ActionRequest r = request("KEY");
      r.keyCode = codes[i];
      assertEquals("COMPLETED", execute(r).state);
      long end = SystemClock.uptimeMillis() + 3000;
      Bundle b;
      do {
        b = receipt();
        if (b.getInt("probe_key_ups") == i + 1) break;
        SystemClock.sleep(20);
      } while (SystemClock.uptimeMillis() < end);
      assertEquals(codes[i], b.getInt("probe_key_down_code"));
      assertEquals(codes[i], b.getInt("probe_key_up_code"));
      assertEquals(i + 1, b.getInt("probe_key_ups"));
    }
    assertFalse("Keys invented a cursor", bridge.getVisualizationState().visible);
    assertEquals(0, receipt().getInt("probe_downs"));
  }

  public void testNativeButtonLongClickDialogAndBack() throws Exception {
    ActionRequest tap = atNode("TAP", "probe_apply");
    execute(tap);
    status("applied");
    assertEquals("agent", node("probe_editor").getText().toString());
    ActionRequest hold = atNode("LONG_PRESS", "probe_apply");
    hold.durationMs = 900;
    execute(hold);
    status("long_clicked");
    execute(atNode("TAP", "probe_dialog"));
    nativeText("Probe dialog");
    assertEquals("COMPLETED", execute(request("BACK")).state);
    status("dialog_closed");
  }

  public void testNativeTextEditingKeys() throws Exception {
    execute(atNode("TAP", "probe_apply"));
    status("applied");
    int[] codes = {21, 22, 122, 112, 123, 67};
    String[] text = {"agent", "agent", "agent", "gent", "gent", "gen"};
    int[] selection = {4, 5, 0, 0, 4, 3};
    for (int i = 0; i < codes.length; i++) {
      ActionRequest r = request("KEY");
      r.keyCode = codes[i];
      execute(r);
      long end = SystemClock.uptimeMillis() + 3000;
      AccessibilityNodeInfo editor;
      do {
        editor = node("probe_editor");
        if (text[i].contentEquals(editor.getText())
            && editor.getTextSelectionStart() == selection[i]) break;
        SystemClock.sleep(30);
      } while (SystemClock.uptimeMillis() < end);
      assertEquals(text[i], editor.getText().toString());
      assertEquals(selection[i], editor.getTextSelectionStart());
    }
  }

  private int scrollOffset() throws Exception {
    return Integer.parseInt(
        node("scroll_offset=")
            .getContentDescription()
            .toString()
            .substring("scroll_offset=".length()));
  }

  private void scrollChanged(int threshold, boolean above) throws Exception {
    long end = SystemClock.uptimeMillis() + 4000;
    do {
      int value = scrollOffset();
      if (above ? value > threshold : value < threshold) return;
      SystemClock.sleep(30);
    } while (SystemClock.uptimeMillis() < end);
    fail("Native scroll offset did not cross " + threshold);
  }

  private int stableScroll() throws Exception {
    long end = SystemClock.uptimeMillis() + 5000;
    int last = -1, same = 0;
    do {
      int value = scrollOffset();
      if (value == last) same++;
      else same = 0;
      last = value;
      if (same >= 3) return value;
      SystemClock.sleep(100);
    } while (SystemClock.uptimeMillis() < end);
    return last;
  }

  private void actualScroll(boolean horizontal) throws Exception {
    // UiAutomation executes argv directly (not via a shell); quotes would
    // become part of the component name, and '$' needs no shell escaping.
    shell("am start -W -n " + PROBE + "/.ProbeActivity$ScrollScreen --ez horizontal " + horizontal);
    foreground(PROBE);
    node("scroll_surface");
    ActionRequest forward = request("SWIPE");
    forward.x = forward.width * (horizontal ? .8f : .5f);
    forward.y = forward.height * (horizontal ? .5f : .70f);
    forward.x2 = forward.width * (horizontal ? .2f : .5f);
    forward.y2 = forward.height * (horizontal ? .5f : .32f);
    forward.durationMs = 650;
    execute(forward);
    scrollChanged(100, true);
    int moved = stableScroll();
    assertTrue("Native content did not scroll", moved > 100);
    ActionRequest back = request("SWIPE");
    back.x = forward.x2;
    back.y = forward.y2;
    back.x2 = forward.x;
    back.y2 = forward.y;
    back.durationMs = 650;
    execute(back);
    scrollChanged(moved - 50, false);
    assertTrue("Reverse gesture did not reverse content", stableScroll() < moved);
    assertEquals("COMPLETED", execute(request("BACK")).state);
    node("probe_editor");
  }

  public void testActualVerticalScrollingAndBackNavigation() throws Exception {
    actualScroll(false);
  }

  public void testActualHorizontalScrollingAndBackNavigation() throws Exception {
    actualScroll(true);
  }

  public void testUnsupportedAndInvalidActionsNeverTouch() throws Exception {
    for (String type : new String[] {"TYPE_TEXT", "PINCH", "SCROLL", "DRAG", "DOUBLE_TAP"}) {
      ActionResult r = execute(request(type));
      assertEquals("UNSUPPORTED", r.errorCode);
      assertEquals(0, r.injectedEvents);
    }
    for (int i = 0; i < 15; i++) {
      ActionRequest r = request("TAP");
      String error = "INVALID_ARGUMENT";
      switch (i) {
        case 0:
          r.durationMs = 0;
          break;
        case 1:
          r.durationMs = 251;
          break;
        case 2:
          r.type = "LONG_PRESS";
          r.durationMs = 499;
          break;
        case 3:
          r.type = "LONG_PRESS";
          r.durationMs = 2001;
          break;
        case 4:
          r.type = "SWIPE";
          r.durationMs = 0;
          break;
        case 5:
          r.type = "SWIPE";
          r.durationMs = 2001;
          break;
        case 6:
          r.x = Float.NaN;
          break;
        case 7:
          r.y = Float.POSITIVE_INFINITY;
          break;
        case 8:
          r.x = r.width;
          break;
        case 9:
          r.y = r.height;
          break;
        case 10:
          r.type = "SWIPE";
          r.x2 = -1;
          break;
        case 11:
          r.timeoutMs = 0;
          break;
        case 12:
          r.stepIndex = 0;
          break;
        case 13:
          r.type = "KEY";
          r.keyCode = 3;
          error = "UNSUPPORTED";
          break;
        case 14:
          r.displayId = 1;
          break;
      }
      ActionResult result = execute(r);
      assertEquals(error, result.errorCode);
      assertEquals(0, result.injectedEvents);
    }
    expectCounter(0);
    assertEquals(0, receipt().getInt("probe_downs"));
  }

  public void testDuplicateDoesNotClickAgainAndPayloadConflictRejected() throws Exception {
    ActionRequest r = request("TAP");
    assertEquals("COMPLETED", execute(r).state);
    expectCounter(1);
    long seq = bridge.getVisualizationState().seq;
    assertEquals("COMPLETED", execute(r).state);
    expectCounter(1);
    assertEquals(seq, bridge.getVisualizationState().seq);
    r.x += 50;
    Callback conflict = new Callback();
    bridge.submitAction(r, conflict);
    conflict.await();
    assertNotNull(conflict.error);
    assertEquals("IDEMPOTENCY_CONFLICT", conflict.error.code);
    expectCounter(1);
  }

  public void testMarkerMovesWithoutWaitingForPreviousHide() throws Exception {
    ActionRequest first = request("TAP");
    assertEquals("COMPLETED", execute(first).state);
    drawn(first.actionId);
    SystemClock.sleep(1100);
    ActionRequest next = request("TAP");
    next.x = foreground.width * .87f;
    next.y = foreground.height * .72f;
    next.stepIndex = 2;
    assertEquals("COMPLETED", execute(next).state);
    drawn(next.actionId);
    SystemClock.sleep(500);
    Bitmap shot = actualMarker(next.x, next.y);
    save(shot, "replaced-marker");
    assertFalse("Old action remains on screen", cursorAt(shot, first.x, first.y));
    assertEquals(next.actionId, bridge.getVisualizationState().actionId);
    expectCounter(2);
  }

  public void testInvalidCoordinatesAndStaleDisplayNeverInject() throws Exception {
    ActionRequest r = request("TAP");
    r.x = -1;
    ActionResult rejected = execute(r);
    assertEquals("REJECTED", rejected.state);
    assertEquals("INVALID_ARGUMENT", rejected.errorCode);
    assertEquals(0, rejected.injectedEvents);
    r = request("TAP");
    r.width++;
    assertEquals("STALE_OBSERVATION", execute(r).errorCode);
    expectCounter(0);
  }

  public void testWrongTargetAndUnsupportedElementClickNeverInject() throws Exception {
    ActionRequest r = request("TAP");
    r.expectedTaskId++;
    assertEquals("TARGET_CHANGED", execute(r).errorCode);
    r = request("CLICK_ELEMENT");
    assertEquals("INVALID_ARGUMENT", execute(r).errorCode);
    expectCounter(0);
  }

  public void testSwipeCursorFollowsAcceptedMovesAndReleasesAtEndpoint() throws Exception {
    ActionRequest r = request("SWIPE");
    r.durationMs = 1800;
    Callback cb = new Callback();
    bridge.submitAction(r, cb);
    long end = SystemClock.uptimeMillis() + 2100;
    float last = r.x;
    int samples = 0;
    while (SystemClock.uptimeMillis() < end && cb.done.getCount() != 0) {
      VisualizationState v = bridge.getVisualizationState();
      if (r.actionId.equals(v.actionId)
          && v.pressed
          && v.x > r.x + (r.x2 - r.x) * .1f
          && v.x < r.x + (r.x2 - r.x) * .9f) {
        assertTrue("Cursor moved backwards", v.x >= last - .5f);
        assertEquals(r.y + (r.y2 - r.y) * (v.x - r.x) / (r.x2 - r.x), v.y, 2f);
        if (v.x > last + 1) {
          samples++;
          last = v.x;
        }
      }
      SystemClock.sleep(25);
    }
    cb.await();
    assertNotNull(cb.action);
    assertEquals("COMPLETED", cb.action.state);
    assertTrue(cb.action.injectedEvents > 2);
    assertTrue("Missing intermediate pressed cursor positions", samples >= 2);
    VisualizationState v = released(r);
    assertEquals(r.x2, v.x, 1f);
    assertEquals(r.y2, v.y, 1f);
    Bitmap image = actualMarker(r.x2, r.y2);
    save(image, "swipe-visible");
    assertFalse(
        "A static path is still drawn", cursorAt(image, (r.x + r.x2) / 2, (r.y + r.y2) / 2));
    expectCounter(1);
  }

  public void testLongPressAndKeyInput() throws Exception {
    ActionRequest r = request("LONG_PRESS");
    r.durationMs = 1800;
    Callback cb = new Callback();
    bridge.submitAction(r, cb);
    drawn(r.actionId);
    assertTrue("Cursor never entered pressed state", bridge.getVisualizationState().pressed);
    Bitmap pressed = actualMarker(r.x, r.y);
    boolean heldDuringCapture = bridge.getVisualizationState().pressed;
    save(pressed, "hold-pressed");
    assertTrue("Pressed screenshot arrived after release", heldDuringCapture);
    cb.await();
    assertEquals("COMPLETED", cb.action.state);
    expectCounter(1);
    released(r);
    capture(true, "hold-visible");
    String pointerAction = r.actionId;
    r = request("KEY");
    r.keyCode = 20;
    assertEquals("COMPLETED", execute(r).state);
    expectCounter(2);
    assertEquals(
        "A key invented a screen click", pointerAction, bridge.getVisualizationState().actionId);
  }

  public void testCursorAcrossSettingsAndLauncherWithWallpaperTargetLimit() throws Exception {
    Callback closed = new Callback();
    bridge.closeSession(sessionId, closed);
    closed.await();
    sessionId = "apps-" + System.nanoTime();
    open(60000, PROBE, "com.android.launcher3", "com.android.settings");
    // Task focus can precede an input-ready window, and earlier tests may
    // leave Settings in a subpage. Start the public main screen and wait for it.
    shell("am start -S -W -n com.android.settings/.Settings");
    foreground("com.android.settings");
    nativeText("Network & internet");
    getInstrumentation()
        .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
        .waitForIdle(150, 5000);
    ActionRequest settings = request("TAP");
    settings.x = settings.width * .9f;
    settings.y = settings.height * .3f;
    ActionResult result = execute(settings);
    assertEquals(result.errorCode, "COMPLETED", result.state);
    save(actualMarker(settings.x, settings.y), "settings-cursor");
    shell("am start -W -n com.android.launcher3/.uioverrides.QuickstepLauncher");
    foreground("com.android.launcher3");
    save(actualMarker(settings.x, settings.y), "launcher-cursor");
    ActionRequest launcher = request("TAP");
    launcher.x = settings.x;
    launcher.y = settings.y;
    result = execute(launcher);
    assertEquals("Wallpaper routing has a different UID", "TARGET_CHANGED", result.errorCode);
    assertEquals("EXECUTION_UNKNOWN", result.state);
    assertEquals(0, result.injectedEvents);
    VisualizationState failed = bridge.getVisualizationState();
    assertEquals(launcher.actionId, failed.actionId);
    assertFalse("Failed input invented a press", failed.pressed);
    assertEquals(0L, failed.inputMonotonicNs);
  }

  public void testPrivilegedCursorOnHideOverlayAndSecureWindows() throws Exception {
    Callback closed = new Callback();
    bridge.closeSession(sessionId, closed);
    closed.await();
    sessionId = "policy-" + System.nanoTime();
    open(60000, PROBE, "com.causalityflinger.untrusted");
    for (String mode : new String[] {"hide", "secure"}) {
      shell(
          "am start -S -W -n com.causalityflinger.untrusted/.OverlayPolicyActivity --es mode "
              + mode);
      foreground("com.causalityflinger.untrusted");
      ActionRequest r = request("TAP");
      ActionResult result = execute(r);
      assertEquals(result.errorCode, "COMPLETED", result.state);
      Bitmap human = actualMarker(r.x, r.y);
      save(human, mode + "-cursor");
      if ("secure".equals(mode)) {
        Bitmap clean = capture(false, "secure-clean");
        int pixel = clean.getPixel(Math.round(r.x), Math.round(r.y));
        assertTrue(
            "Secure pixels were captured",
            android.graphics.Color.red(pixel) < 12
                && android.graphics.Color.green(pixel) < 12
                && android.graphics.Color.blue(pixel) < 12);
        assertFalse(cursorAt(clean, r.x, r.y));
      }
    }
  }

  public void testCursorAboveKeyboardButAppTargetedInputDoesNotTapKeyboard() throws Exception {
    Callback closed = new Callback();
    bridge.closeSession(sessionId, closed);
    closed.await();
    sessionId = "ime-" + System.nanoTime();
    open(60000, PROBE, "com.causalityflinger.untrusted");
    android.app.UiAutomation ui =
        getInstrumentation()
            .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES);
    android.accessibilityservice.AccessibilityServiceInfo info = ui.getServiceInfo();
    int oldFlags = info.flags;
    info.flags |=
        android.accessibilityservice.AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
    ui.setServiceInfo(info);
    try {
      shell(
          "am start -S -W -n com.causalityflinger.untrusted/.OverlayPolicyActivity --es mode"
              + " keyboard");
      foreground("com.causalityflinger.untrusted");
      ActionRequest r = request("TAP");
      r.x = r.width * .5f;
      r.y = r.height * .8f;
      long hiddenEnd = SystemClock.uptimeMillis() + 5000;
      boolean covered;
      do {
        covered = false;
        for (android.view.accessibility.AccessibilityWindowInfo w : ui.getWindows())
          if (w.getType() == android.view.accessibility.AccessibilityWindowInfo.TYPE_INPUT_METHOD)
            covered = true;
        if (covered) SystemClock.sleep(50);
      } while (covered && SystemClock.uptimeMillis() < hiddenEnd);
      assertFalse("Keyboard appeared before the fixture's first click", covered);
      ActionResult result = execute(r);
      assertEquals(result.errorCode, "COMPLETED", result.state);
      long end = SystemClock.uptimeMillis() + 6000;
      boolean keyboard = false;
      while (SystemClock.uptimeMillis() < end && !keyboard) {
        for (android.view.accessibility.AccessibilityWindowInfo w : ui.getWindows()) {
          android.graphics.Rect rect = new android.graphics.Rect();
          w.getBoundsInScreen(rect);
          if (w.getType() == android.view.accessibility.AccessibilityWindowInfo.TYPE_INPUT_METHOD
              && rect.contains(Math.round(r.x), Math.round(r.y))) keyboard = true;
        }
        if (!keyboard) SystemClock.sleep(50);
      }
      assertTrue("Keyboard did not cover the cursor coordinate", keyboard);
      Bitmap image = actualMarker(r.x, r.y);
      save(image, "keyboard-cursor");
      ActionRequest denied = request("TAP");
      denied.x = r.x;
      denied.y = r.y;
      result = execute(denied);
      assertEquals("EXECUTION_UNKNOWN", result.state);
      assertEquals("TARGET_CHANGED", result.errorCode);
      assertEquals(0, result.injectedEvents);
      VisualizationState failed = bridge.getVisualizationState();
      assertEquals(denied.actionId, failed.actionId);
      assertFalse("Failed keyboard input invented a press", failed.pressed);
      assertEquals(0L, failed.inputMonotonicNs);
    } finally {
      info.flags = oldFlags;
      ui.setServiceInfo(info);
      shell("input keyevent 4");
    }
  }

  public void testCancelMidGestureCleansUpAndRejectsNewInput() throws Exception {
    ActionRequest r = request("SWIPE");
    r.durationMs = 1800;
    Callback action = new Callback();
    bridge.submitAction(r, action);
    drawn(r.actionId);
    Callback close = new Callback();
    bridge.closeSession(sessionId, close);
    action.await();
    close.await();
    assertNotNull(action.action);
    assertEquals("CANCELLED", action.action.state);
    assertTrue(action.action.injectedEvents > 0);
    expectCounter(0);
    Callback after = new Callback();
    bridge.submitAction(request("TAP"), after);
    after.await();
    assertEquals("CANCELLED", after.error.code);
    long end = SystemClock.uptimeMillis() + 1000;
    while (bridge.getVisualizationState().visible && SystemClock.uptimeMillis() < end)
      SystemClock.sleep(10);
    assertFalse(bridge.getVisualizationState().visible);
  }

  public void testExternalTouchDoesNotShowAgentMarker() throws Exception {
    long t = SystemClock.uptimeMillis();
    MotionEvent down =
        MotionEvent.obtain(
            t, t, MotionEvent.ACTION_DOWN, foreground.width * .5f, foreground.height * .45f, 0);
    down.setSource(InputDevice.SOURCE_TOUCHSCREEN);
    MotionEvent up =
        MotionEvent.obtain(
            t, t + 40, MotionEvent.ACTION_UP, foreground.width * .5f, foreground.height * .45f, 0);
    up.setSource(InputDevice.SOURCE_TOUCHSCREEN);
    assertTrue(
        getInstrumentation()
            .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
            .injectInputEvent(down, true));
    assertTrue(
        getInstrumentation()
            .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
            .injectInputEvent(up, true));
    down.recycle();
    up.recycle();
    expectCounter(1);
    assertFalse(bridge.getVisualizationState().visible);
  }

  public void testSessionExpiryAndUnsupportedDisplay() throws Exception {
    Callback close = new Callback();
    bridge.closeSession(sessionId, close);
    close.await();
    sessionId = "expire-" + System.nanoTime();
    open(1000);
    SystemClock.sleep(1150);
    Callback cb = new Callback();
    bridge.submitAction(request("TAP"), cb);
    cb.await();
    assertEquals("EXPIRED", cb.error.code);
    expectCounter(0);
  }

  public void testCompletedActionSurvivesBridgeProcessRestart() throws Exception {
    ActionRequest r = request("TAP");
    assertEquals("COMPLETED", execute(r).state);
    expectCounter(1);
    int pid = bridge.getProtocolInfo().servicePid;
    assertTrue(pid != android.os.Process.myPid());
    android.os.Process.killProcess(pid);
    SystemClock.sleep(100);
    awaitBridge();
    open(60000);
    assertEquals("COMPLETED", bridge.getAction(sessionId, r.actionId).state);
    assertEquals("COMPLETED", execute(r).state);
    expectCounter(1);
    assertFalse(bridge.getVisualizationState().visible);
  }

  public void testUncertainGestureIsNotReplayedAfterProcessRestart() throws Exception {
    ActionRequest r = request("LONG_PRESS");
    r.durationMs = 2000;
    Callback cb = new Callback();
    bridge.submitAction(r, cb);
    drawn(r.actionId);
    android.os.Process.killProcess(bridge.getProtocolInfo().servicePid);
    SystemClock.sleep(100);
    awaitBridge();
    open(60000);
    // Test cleanup for the orphaned pointer; this is not an agent replay or an UP/click.
    long t = SystemClock.uptimeMillis();
    MotionEvent cancel = MotionEvent.obtain(t, t, MotionEvent.ACTION_CANCEL, r.x, r.y, 0);
    cancel.setSource(InputDevice.SOURCE_TOUCHSCREEN);
    getInstrumentation()
        .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
        .injectInputEvent(cancel, true);
    cancel.recycle();
    assertEquals("EXECUTION_UNKNOWN", bridge.getAction(sessionId, r.actionId).state);
    assertEquals("EXECUTION_UNKNOWN", execute(r).state);
    expectCounter(0);
    assertFalse(bridge.getVisualizationState().visible);
  }

  public void testNonPlatformApplicationCannotBind() throws Exception {
    shell("am start -S -W -n com.causalityflinger.untrusted/.DeniedActivity");
    long end = SystemClock.uptimeMillis() + 3000;
    boolean denied = false;
    while (SystemClock.uptimeMillis() < end) {
      AccessibilityNodeInfo root =
          getInstrumentation()
              .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
              .getRootInActiveWindow();
      if (root != null
          && !root.findAccessibilityNodeInfosByText("Bridge access denied").isEmpty()) {
        denied = true;
        break;
      }
      SystemClock.sleep(50);
    }
    assertTrue("An unsigned application was not explicitly denied", denied);
  }

  public void testCaptureAndProtocolCapabilities() throws Exception {
    BridgeInfo info = bridge.getProtocolInfo();
    assertEquals("0.2", info.protocolVersion);
    assertTrue(info.capturesExcludeOverlay);
    assertTrue(java.util.Arrays.asList(info.supportedActions).contains("TAP"));
    assertTrue(java.util.Arrays.asList(info.supportedActions).contains("CLICK_ELEMENT"));
    assertNotNull(capture(false, "initial-clean"));
  }

  private static final class ObservationReply extends IObservationListener.Stub {
    final CountDownLatch done = new CountDownLatch(1);
    UiObservation observation;
    BridgeError error;

    public void onObservation(UiObservation value) {
      observation = value;
      done.countDown();
    }

    public void onFailed(BridgeError value) {
      error = value;
      done.countDown();
    }
  }

  private void accessibilityConnected() throws Exception {
    // Instrumentation force-stops its target APK at startup. Reconnect only
    // this already-enabled test service if Android marked that stop as a crash.
    if (!bridge.getProtocolInfo().accessibilityConnected) {
      String configured = shellText("settings get secure enabled_accessibility_services");
      assertTrue(
          "Enable Bridge accessibility before testing",
          configured.contains("com.causalityflinger.bridge/"));
      java.util.ArrayList<String> keep = new java.util.ArrayList<>();
      for (String value : configured.split(":"))
        if (!value.startsWith("com.causalityflinger.bridge/")) keep.add(value);
      if (keep.isEmpty()) shell("settings delete secure enabled_accessibility_services");
      else shell("settings put secure enabled_accessibility_services " + String.join(":", keep));
      shell("settings put secure enabled_accessibility_services " + configured);
      shell("settings put secure accessibility_enabled 1");
    }
    long end = SystemClock.uptimeMillis() + 10000;
    while (!bridge.getProtocolInfo().accessibilityConnected && SystemClock.uptimeMillis() < end)
      SystemClock.sleep(50);
    assertTrue(
        "Accessibility service disconnected", bridge.getProtocolInfo().accessibilityConnected);
  }

  private UiObservation observeElements(int max) throws Exception {
    accessibilityConnected();
    for (int attempt = 0; attempt < 20; attempt++) {
      ObservationRequest r = new ObservationRequest();
      r.requestId = "observe-" + System.nanoTime();
      r.sessionId = sessionId;
      r.observationId = "obs-" + System.nanoTime();
      r.maxNodes = max;
      ObservationReply cb = new ObservationReply();
      bridge.observe(r, cb);
      assertTrue(cb.done.await(15, TimeUnit.SECONDS));
      if (cb.observation != null) {
        assertTrue(cb.observation.overlayExcluded);
        assertEquals("COHERENT", cb.observation.consistency);
        cb.observation.png.close();
        return cb.observation;
      }
      if (cb.error == null
          || !java.util.Arrays.asList(
                  "STALE_OBSERVATION",
                  "UNAVAILABLE",
                  "ACCESSIBILITY_UNAVAILABLE",
                  "TARGET_CHANGED",
                  "DEADLINE_EXCEEDED")
              .contains(cb.error.code))
        fail("Observation failed: " + (cb.error == null ? "none" : cb.error.code));
      SystemClock.sleep(100);
    }
    throw new Exception("Observation did not settle");
  }

  private UiElement element(UiObservation observation, String label) {
    for (UiElement e : observation.elements)
      if (label.equalsIgnoreCase(e.text) || label.equalsIgnoreCase(e.contentDescription)) return e;
    fail("Missing observed element: " + label);
    return null;
  }

  private ActionRequest elementRequest(UiObservation observation, UiElement element) {
    ActionRequest r = request("CLICK_ELEMENT");
    r.observationId = observation.observationId;
    r.elementId = element.elementId;
    return r;
  }

  public void testAccessibilityTreeAndElementTapUsesRealNodes() throws Exception {
    UiObservation snapshot = observeElements(128);
    assertTrue(snapshot.elements.length > 3);
    assertEquals(PROBE, snapshot.foreground.packageName);
    UiElement apply = element(snapshot, "APPLY INPUTCONNECTION");
    assertTrue(apply.enabled && apply.visible);
    assertTrue(java.util.Arrays.asList(apply.actions).contains("CLICK"));
    for (UiElement e : snapshot.elements) assertEquals(PROBE, e.packageName);
    ActionRequest r = elementRequest(snapshot, apply);
    r.x = Float.NaN;
    r.y = Float.POSITIVE_INFINITY;
    ActionResult result = execute(r);
    assertEquals("COMPLETED", result.state);
    assertTrue(result.elementResolved);
    assertEquals(apply.elementId, result.elementId);
    assertEquals((apply.left + apply.right) / 2f, result.resolvedX, 1f);
    assertEquals((apply.top + apply.bottom) / 2f, result.resolvedY, 1f);
    assertEquals("applied", element(observeElements(128), "applied").text);
  }

  public void testAccessibilityElementIdsAreObservationScoped() throws Exception {
    UiObservation first = observeElements(128), second = observeElements(128);
    UiElement a = element(first, "APPLY INPUTCONNECTION"),
        b = element(second, "APPLY INPUTCONNECTION");
    assertFalse(a.elementId.equals(b.elementId));
    ActionRequest r = elementRequest(second, a);
    ActionResult rejected = execute(r);
    assertEquals("STALE_ELEMENT", rejected.errorCode);
    assertEquals(0, rejected.injectedEvents);
    r = elementRequest(first, a);
    r.observationId = "invented-observation";
    assertEquals("STALE_OBSERVATION", execute(r).errorCode);
    expectCounter(0);
  }

  public void testAccessibilityConsumedObservationNeverReplays() throws Exception {
    UiObservation snapshot = observeElements(128);
    UiElement e = element(snapshot, "APPLY INPUTCONNECTION");
    ActionRequest r = elementRequest(snapshot, e);
    ActionResult first = execute(r);
    assertEquals("COMPLETED", first.state);
    long seq = bridge.getVisualizationState().seq;
    ActionResult same = execute(r);
    assertEquals(first.startedMonotonicNs, same.startedMonotonicNs);
    assertEquals(seq, bridge.getVisualizationState().seq);
    ActionResult stale = execute(elementRequest(snapshot, e));
    assertEquals("STALE_OBSERVATION", stale.errorCode);
    assertEquals(0, stale.injectedEvents);
    ActionResult stored = bridge.getAction(sessionId, r.actionId);
    assertEquals(e.elementId, stored.elementId);
    assertEquals(first.resolvedY, stored.resolvedY, 0f);
  }

  public void testAccessibilityOldWindowIsRejected() throws Exception {
    UiObservation before = observeElements(128);
    ActionRequest old = elementRequest(before, element(before, "APPLY INPUTCONNECTION"));
    assertTrue(node("probe_dialog").performAction(AccessibilityNodeInfo.ACTION_CLICK));
    nativeText("Probe dialog");
    ActionResult result = execute(old);
    assertEquals("STALE_OBSERVATION", result.errorCode);
    assertEquals(0, result.injectedEvents);
  }

  public void testAccessibilityChangedElementIsRejected() throws Exception {
    UiObservation before = observeElements(128);
    UiElement editor = null;
    for (UiElement e : before.elements)
      if (e.editable) {
        editor = e;
        break;
      }
    assertNotNull(editor);
    assertTrue(node("probe_apply").performAction(AccessibilityNodeInfo.ACTION_CLICK));
    status("applied");
    ActionResult result = execute(elementRequest(before, editor));
    assertEquals("STALE_ELEMENT", result.errorCode);
    assertEquals(0, result.injectedEvents);
  }

  public void testAccessibilityTreeBoundAndNonClickable() throws Exception {
    UiObservation snapshot = observeElements(1);
    assertEquals(1, snapshot.elements.length);
    assertTrue(snapshot.truncated);
    ActionResult result = execute(elementRequest(snapshot, snapshot.elements[0]));
    assertEquals("INVALID_ARGUMENT", result.errorCode);
    assertEquals(0, result.injectedEvents);
  }

  public void testAccessibilitySettingsWorksWithoutAppMarkers() throws Exception {
    Callback closed = new Callback();
    bridge.closeSession(sessionId, closed);
    closed.await();
    sessionId = "settings-" + System.nanoTime();
    open(60000, PROBE, "com.android.settings");
    shell("am start -S -W -a android.settings.SETTINGS");
    foreground("com.android.settings");
    UiObservation snapshot = observeElements(128);
    UiElement e = element(snapshot, "Network & internet");
    java.util.HashMap<String, UiElement> all = new java.util.HashMap<>();
    for (UiElement n : snapshot.elements) all.put(n.elementId, n);
    while (e != null && !java.util.Arrays.asList(e.actions).contains("CLICK"))
      e = all.get(e.parentId);
    assertNotNull(e);
    assertEquals("COMPLETED", execute(elementRequest(snapshot, e)).state);
    boolean found = false;
    for (int i = 0; i < 10 && !found; i++) {
      UiObservation after = observeElements(128);
      for (UiElement n : after.elements) if ("Internet".equalsIgnoreCase(n.text)) found = true;
      SystemClock.sleep(80);
    }
    assertTrue("Settings did not navigate", found);
  }

  private String shellText(String command) throws Exception {
    try (ParcelFileDescriptor fd =
            getInstrumentation()
                .getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                .executeShellCommand(command);
        java.io.InputStream input = new ParcelFileDescriptor.AutoCloseInputStream(fd);
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream()) {
      byte[] data = new byte[1024];
      int n;
      while ((n = input.read(data)) != -1) out.write(data, 0, n);
      return out.toString("UTF-8").trim();
    }
  }

  public void testAccessibilityDisabledServiceFailsClosed() throws Exception {
    UiObservation before = observeElements(128);
    String previous = shellText("settings get secure enabled_accessibility_services");
    try {
      java.util.ArrayList<String> keep = new java.util.ArrayList<>();
      for (String value : previous.split(":"))
        if (!value.startsWith("com.causalityflinger.bridge/")) keep.add(value);
      if (keep.isEmpty()) shell("settings delete secure enabled_accessibility_services");
      else shell("settings put secure enabled_accessibility_services " + String.join(":", keep));
      long end = SystemClock.uptimeMillis() + 10000;
      while (bridge.getProtocolInfo().accessibilityConnected && SystemClock.uptimeMillis() < end)
        SystemClock.sleep(50);
      assertFalse(bridge.getProtocolInfo().accessibilityConnected);
      ObservationRequest r = new ObservationRequest();
      r.requestId = "disabled";
      r.sessionId = sessionId;
      r.observationId = "disabled-observation";
      ObservationReply cb = new ObservationReply();
      bridge.observe(r, cb);
      assertTrue(cb.done.await(15, TimeUnit.SECONDS));
      assertNotNull(cb.error);
      assertEquals("ACCESSIBILITY_UNAVAILABLE", cb.error.code);
      ActionResult result =
          execute(elementRequest(before, element(before, "APPLY INPUTCONNECTION")));
      assertEquals("STALE_OBSERVATION", result.errorCode);
      assertEquals(0, result.injectedEvents);
    } finally {
      if ("null".equals(previous)) shell("settings delete secure enabled_accessibility_services");
      else shell("settings put secure enabled_accessibility_services " + previous);
      accessibilityConnected();
    }
  }

  public void testAccessibilityCancellationDuringApproachNeverTouchesElement() throws Exception {
    ActionRequest first = request("TAP");
    execute(first);
    released(first);
    UiObservation before = observeElements(128);
    ActionRequest click = elementRequest(before, element(before, "APPLY INPUTCONNECTION"));
    Callback cb = new Callback();
    bridge.submitAction(click, cb);
    moving(click, first.x, first.y);
    Callback closed = new Callback();
    bridge.closeSession(sessionId, closed);
    closed.await();
    cb.await();
    assertEquals("CANCELLED", cb.action.state);
    assertEquals(0, cb.action.injectedEvents);
    expectCounter(1);
  }

  public void testAccessibilityObservationDeadlineAndLimits() throws Exception {
    accessibilityConnected();
    ObservationRequest r = new ObservationRequest();
    r.sessionId = sessionId;
    r.requestId = "deadline";
    r.observationId = "deadline-observation";
    r.timeoutMs = 1;
    ObservationReply cb = new ObservationReply();
    bridge.observe(r, cb);
    assertTrue(cb.done.await(15, TimeUnit.SECONDS));
    if (cb.observation != null) cb.observation.png.close();
    assertNotNull(cb.error);
    assertEquals("DEADLINE_EXCEEDED", cb.error.code);
    r.requestId = "limit";
    r.observationId = "limit-observation";
    r.timeoutMs = 10000;
    r.maxNodes = 129;
    cb = new ObservationReply();
    bridge.observe(r, cb);
    assertTrue(cb.done.await(15, TimeUnit.SECONDS));
    assertEquals("INVALID_ARGUMENT", cb.error.code);
    expectCounter(0);
  }

  public void testAccessibilityObservationEvictionInvalidatesOldHandles() throws Exception {
    UiObservation first = observeElements(128);
    UiElement e = element(first, "APPLY INPUTCONNECTION");
    for (int i = 0; i < 4; i++) observeElements(128);
    ActionResult result = execute(elementRequest(first, e));
    assertEquals("STALE_OBSERVATION", result.errorCode);
    assertEquals(0, result.injectedEvents);
  }

  /** Separate human recording driver; clean-capture conformance remains in the device suite. */
  public static final class Demo extends android.app.Instrumentation {
    private boolean showcase;

    public void onCreate(android.os.Bundle args) {
      super.onCreate(args);
      showcase = args != null && "true".equals(args.getString("showcase"));
      start();
    }

    private IAutomationBridge remote;

    public void onStart() {
      android.os.Bundle result = new android.os.Bundle();
      Context context = getTargetContext();
      String session = "demo-" + System.nanoTime();
      ServiceConnection bound =
          new ServiceConnection() {
            public void onServiceConnected(ComponentName n, IBinder b) {
              remote = IAutomationBridge.Stub.asInterface(b);
            }

            public void onServiceDisconnected(ComponentName n) {
              remote = null;
            }
          };
      try {
        try (ParcelFileDescriptor fd =
                getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                    .executeShellCommand("am start -S -W -n " + PROBE + "/.ProbeActivity");
            java.io.InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(fd)) {
          byte[] b = new byte[1024];
          while (in.read(b) != -1) {}
        }
        context.bindService(
            new Intent()
                .setComponent(
                    new ComponentName(
                        "com.causalityflinger.bridge",
                        "com.causalityflinger.bridge.AutomationBridgeService")),
            bound,
            Context.BIND_AUTO_CREATE);
        long wait = SystemClock.uptimeMillis() + 10000;
        while (remote == null && SystemClock.uptimeMillis() < wait) SystemClock.sleep(20);
        if (remote == null) throw new Exception("Bridge not connected");
        ForegroundState f = remote.getForegroundState();
        SessionRequest open = new SessionRequest();
        open.requestId = "open-" + session;
        open.sessionId = session;
        open.taskId = "task-" + session;
        open.allowedPackages = new String[] {PROBE};
        open.timeoutMs = 60000;
        Callback ready = new Callback();
        remote.openSession(open, ready);
        ready.await();
        if (ready.error != null) throw new Exception(ready.error.code);
        JSONArray demonstrated = new JSONArray();
        int steps = showcase ? 10 : 2;
        for (int step = 1; step <= steps; step++) {
          ActionRequest r = new ActionRequest();
          r.requestId = "request-" + step + "-" + session;
          r.actionId = "action-" + step + "-" + session;
          r.observationId = "observation-" + step + "-" + session;
          r.sessionId = session;
          r.expectedPackage = PROBE;
          r.expectedTaskId = f.taskId;
          r.width = f.width;
          r.height = f.height;
          r.rotation = f.rotation;
          r.stepIndex = step;
          r.type = "TAP";
          r.durationMs = 140;
          r.x = f.width * .24f;
          r.y = f.height * .47f;
          if (!showcase && step == 2) {
            r.type = "SWIPE";
            r.durationMs = 1000;
            r.x = f.width * .76f;
            r.y = f.height * .6f;
            r.x2 = f.width * .24f;
            r.y2 = r.y;
          }
          if (showcase)
            switch (step) {
              case 2:
                r.x = f.width * .76f;
                break;
              case 3:
                r.type = "LONG_PRESS";
                r.x = f.width * .76f;
                r.y = f.height * .6f;
                r.durationMs = 800;
                break;
              case 4:
                r.type = "SWIPE";
                r.y = f.height * .6f;
                r.x2 = f.width * .76f;
                r.y2 = r.y;
                r.durationMs = 700;
                break;
              case 5:
                r.type = "SWIPE";
                r.x = f.width * .76f;
                r.y = f.height * .6f;
                r.x2 = r.x;
                r.y2 = f.height * .47f;
                r.durationMs = 650;
                break;
              case 6:
                r.type = "SWIPE";
                r.x = f.width * .76f;
                r.x2 = f.width * .24f;
                r.y2 = f.height * .6f;
                r.durationMs = 750;
                break;
              case 7:
                r.type = "SWIPE";
                r.y = f.height * .6f;
                r.x2 = r.x;
                r.y2 = f.height * .47f;
                r.durationMs = 650;
                break;
              case 8:
                r.type = "KEY";
                r.keyCode = 20;
                break;
              case 9:
                AccessibilityNodeInfo button =
                    findNode(
                        getUiAutomation(
                                android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                            .getRootInActiveWindow(),
                        "probe_dialog");
                if (button == null) throw new Exception("Dialog fixture missing");
                Rect bounds = new Rect();
                button.getBoundsInScreen(bounds);
                r.x = bounds.exactCenterX();
                r.y = bounds.exactCenterY();
                break;
              case 10:
                r.type = "BACK";
                break;
            }
          Callback cb = new Callback();
          remote.submitAction(r, cb);
          cb.await();
          if (cb.error != null || cb.action == null || !"COMPLETED".equals(cb.action.state))
            throw new Exception("Input failed");
          demonstrated.put(
              new JSONObject()
                  .put("step", step)
                  .put("type", r.type)
                  .put("action_id", r.actionId)
                  .put("injected_events", cb.action.injectedEvents));
          if ("KEY".equals(r.type) || "BACK".equals(r.type)) {
            SystemClock.sleep(350);
            continue;
          }
          float x = "SWIPE".equals(r.type) ? r.x2 : r.x, y = "SWIPE".equals(r.type) ? r.y2 : r.y;
          Bitmap image = null;
          long end = SystemClock.uptimeMillis() + 5000;
          while (SystemClock.uptimeMillis() < end) {
            SystemClock.sleep(180);
            Bitmap shot =
                getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                    .takeScreenshot();
            if (shot != null) {
              int c = shot.getPixel(Math.round(x), Math.round(y));
              if (cursorAt(shot, x, y, context.getResources().getDisplayMetrics().density)) {
                image = shot;
                break;
              }
              shot.recycle();
            }
          }
          if (image == null)
            throw new Exception("Recorded marker missing at step " + step + " (" + r.type + ")");
          File dir = new File(context.getFilesDir(), "evidence");
          dir.mkdirs();
          try (FileOutputStream out =
              new FileOutputStream(
                  new File(dir, (showcase ? "showcase-" : "demo-") + step + ".png"))) {
            image.compress(Bitmap.CompressFormat.PNG, 100, out);
          }
          image.recycle();
          SystemClock.sleep(350);
        }
        File dir = new File(context.getFilesDir(), "evidence");
        dir.mkdirs();
        try (FileOutputStream out =
            new FileOutputStream(
                new File(dir, showcase ? "showcase-actions.json" : "demo-actions.json"))) {
          out.write(demonstrated.toString(2).getBytes("UTF-8"));
        }
        result.putString("status", "passed");
        result.putInt("steps", steps);
      } catch (Throwable error) {
        result.putString("status", "failed");
        result.putString("error", error.toString());
      } finally {
        try {
          if (remote != null) {
            Callback closed = new Callback();
            remote.closeSession(session, closed);
            closed.await();
          }
          context.unbindService(bound);
        } catch (Exception ignored) {
        }
      }
      finish(android.app.Activity.RESULT_OK, result);
    }
  }
}
