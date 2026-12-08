package com.causalityflinger.bridge;

import android.app.KeyguardManager;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.Configuration;
import android.os.Binder;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.Process;
import android.os.RemoteException;
import android.os.SystemClock;
import android.os.UserHandle;
import android.view.KeyEvent;
import android.view.MotionEvent;
import com.causalityflinger.bridge.api.*;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONArray;
import org.json.JSONObject;

/** Bound-only privileged executor. No shell command, broadcast executor, model or networking. */
public final class AutomationBridgeService extends Service {
  static final long PREVIEW_DWELL_MS = 240;
  private static final String PERMISSION = "com.causalityflinger.permission.AUTOMATE_UI";
  private static final Set<String> ACTIONS =
      new HashSet<>(Arrays.asList("TAP", "LONG_PRESS", "SWIPE", "KEY", "BACK", "CLICK_ELEMENT"));
  private static final Set<Integer> KEYS =
      new HashSet<>(Arrays.asList(4, 19, 20, 21, 22, 23, 61, 66, 67, 111, 112, 122, 123));

  private HandlerThread thread;
  private Handler worker;
  private ActionLedger ledger;
  private PlatformAdapter platform;
  private ActionVisualizer visualizer;
  private final ElementRegistry elements = new ElementRegistry();
  private final Set<String> cancelled = ConcurrentHashMap.newKeySet();
  private volatile boolean stopping;
  private final AtomicInteger queued = new AtomicInteger();
  private volatile String activeSession;
  private volatile int activeOwner;
  private final BroadcastReceiver screenReceiver =
      new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent i) {
          cancelActive();
        }
      };

  @Override
  public void onCreate() {
    super.onCreate();
    ledger = new ActionLedger(this);
    platform = new PlatformAdapter(this);
    visualizer = new ActionVisualizer(this);
    thread = new HandlerThread("bridge-actions");
    thread.start();
    worker = new Handler(thread.getLooper());
    worker.post(() -> ledger.recover());
    IntentFilter filter = new IntentFilter(Intent.ACTION_SCREEN_OFF);
    filter.addAction(Intent.ACTION_USER_SWITCHED);
    registerReceiver(screenReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
  }

  @Override
  public IBinder onBind(Intent intent) {
    return binder;
  }

  private void clearCurrent(String session, int uid) {
    clearCurrent(session, uid, null);
  }

  private void clearCurrent(String session, int uid, Runnable completion) {
    elements.invalidate(session);
    if (session.equals(activeSession) && uid == activeOwner) {
      activeSession = null;
      visualizer.clear(completion);
    } else if (completion != null) {
      visualizer.afterHidden(session, completion);
    }
  }

  private void cancelActive() {
    String session = activeSession;
    int uid = activeOwner;
    if (session != null) {
      cancelled.add(uid + ":" + session);
      visualizer.clearImmediately();
      worker.post(
          () -> {
            ledger.closeSession(session, uid);
            clearCurrent(session, uid);
          });
    }
  }

  @Override
  public void onConfigurationChanged(Configuration config) {
    super.onConfigurationChanged(config);
    cancelActive();
  }

  @Override
  public void onDestroy() {
    stopping = true;
    unregisterReceiver(screenReceiver);
    visualizer.clearImmediately();
    worker.post(
        () -> {
          elements.clear();
          ledger.close();
        });
    thread.quitSafely();
    super.onDestroy();
  }

  private int caller() {
    enforceCallingOrSelfPermission(PERMISSION, "Bridge access requires signature permission");
    int uid = Binder.getCallingUid();
    if (UserHandle.getUserId(uid) != UserHandle.myUserId()) {
      throw new SecurityException("Wrong user");
    }
    if (uid == Process.myUid()) {
      return uid;
    }
    try {
      if (uid == getPackageManager().getPackageUid("com.causalityflinger.agent", 0)) {
        return uid;
      }
    } catch (Exception ignored) {
    }
    throw new SecurityException("Caller UID is not allowed");
  }

  private interface Reply {
    void run() throws RemoteException;
  }

  private void reply(Reply action) {
    try {
      action.run();
    } catch (RemoteException ignored) {
    }
  }

  private void error(IBridgeListener l, String request, String code) {
    BridgeError e = new BridgeError();
    e.requestId = request == null ? "" : request;
    e.code = code;
    e.message = code;
    reply(() -> l.onFailed(e));
  }

  private final IAutomationBridge.Stub binder =
      new IAutomationBridge.Stub() {
        @Override
        public BridgeInfo getProtocolInfo() {
          caller();
          BridgeInfo i = new BridgeInfo();
          i.protocolVersion = "0.2";
          i.servicePid = Process.myPid();
          i.supportedActions = ACTIONS.toArray(new String[0]);
          i.capturesExcludeOverlay = true;
          i.unsupportedActions =
              new String[] {"TYPE_TEXT", "PINCH", "DRAG", "DOUBLE_TAP", "SCROLL"};
          i.supportsUiTree = true;
          i.accessibilityConnected = BridgeAccessibilityService.connected() != null;
          return i;
        }

        @Override
        public ForegroundState getForegroundState() {
          caller();
          long token = Binder.clearCallingIdentity();
          try {
            return platform.foreground();
          } catch (Exception e) {
            android.util.Log.w("CausalityBridge", "Foreground unavailable", e);
            throw new IllegalStateException("Foreground unavailable");
          } finally {
            Binder.restoreCallingIdentity(token);
          }
        }

        @Override
        public void openSession(SessionRequest r, IBridgeListener l) {
          int uid = caller();
          if (l == null) {
            return;
          }
          worker.post(() -> open(r, l, uid));
        }

        @Override
        public void submitAction(ActionRequest r, IBridgeListener l) {
          int uid = caller();
          if (l == null) {
            return;
          }
          long submitted = SystemClock.elapsedRealtime();
          if (queued.incrementAndGet() > 32) {
            queued.decrementAndGet();
            error(l, r == null ? "" : r.requestId, "RESOURCE_EXHAUSTED");
            return;
          }
          worker.post(
              () -> {
                try {
                  execute(r, l, uid, submitted);
                } finally {
                  queued.decrementAndGet();
                }
              });
        }

        @Override
        public ActionResult getAction(String session, String id) {
          int uid = caller();
          try {
            return ledger.get(session, id, uid);
          } catch (Exception e) {
            throw new IllegalStateException("Action lookup unavailable");
          }
        }

        @Override
        public void closeSession(String session, IBridgeListener l) {
          int uid = caller();
          cancelled.add(uid + ":" + session);
          worker.post(
              () -> {
                try {
                  if (ledger.session(session, uid) == null) {
                    if (l != null) {
                      error(l, "", "NOT_FOUND");
                    }
                    return;
                  }
                  ledger.closeSession(session, uid);
                  // A client may unbind as soon as onClosed arrives. Finish the
                  // visual exit before acknowledging close, or service teardown
                  // cuts it off.
                  clearCurrent(
                      session,
                      uid,
                      () -> {
                        if (l != null) {
                          reply(() -> l.onClosed(session));
                        }
                      });
                } catch (Exception e) {
                  if (l != null) {
                    error(l, "", "INTERNAL");
                  }
                }
              });
        }

        @Override
        public void capture(CaptureRequest r, IBridgeListener l) {
          int uid = caller();
          if (l == null) {
            return;
          }
          worker.post(
              () -> {
                try {
                  if (r == null || !id(r.requestId) || !id(r.observationId)) {
                    throw new Failure("INVALID_ARGUMENT");
                  }
                  JSONObject current = session(r.sessionId, uid);
                  readyUser();
                  if (!Arrays.asList(jsonPackages(current.getString("packages")))
                      .contains(platform.foreground().packageName)) {
                    throw new Failure("PERMISSION_DENIED");
                  }
                  CaptureResult result = platform.capture(r, visualizer);
                  try {
                    reply(() -> l.onCapture(result));
                  } finally {
                    result.png.close();
                  }
                } catch (Failure e) {
                  error(l, r == null ? "" : r.requestId, e.code);
                } catch (Exception e) {
                  error(l, r == null ? "" : r.requestId, "UNAVAILABLE");
                }
              });
        }

        @Override
        public VisualizationState getVisualizationState() {
          caller();
          return visualizer.snapshot();
        }

        @Override
        public void observe(ObservationRequest r, IObservationListener listener) {
          int uid = caller();
          if (listener == null) {
            return;
          }
          long submitted = SystemClock.elapsedRealtime();
          if (queued.incrementAndGet() > 32) {
            queued.decrementAndGet();
            observationError(listener, r, "RESOURCE_EXHAUSTED");
            return;
          }
          worker.post(
              () -> {
                try {
                  observeNow(r, listener, uid, submitted);
                } finally {
                  queued.decrementAndGet();
                }
              });
        }
      };

  private void observationError(IObservationListener listener, ObservationRequest r, String code) {
    BridgeError error = new BridgeError();
    error.requestId = r == null ? "" : r.requestId;
    error.code = code;
    error.message = code;
    reply(() -> listener.onFailed(error));
  }

  private void observeNow(
      ObservationRequest r, IObservationListener listener, int uid, long submitted) {
    ElementRegistry.Snapshot snapshot = null;
    CaptureResult capture = null;
    boolean committed = false;
    try {
      if (r == null
          || !id(r.requestId)
          || !id(r.observationId)
          || r.maxNodes < 1
          || r.maxNodes > 128
          || r.timeoutMs < 1
          || r.timeoutMs > 10000) {
        throw new Failure("INVALID_ARGUMENT");
      }
      JSONObject s = session(r.sessionId, uid);
      readyUser();
      long deadline = Math.min(s.getLong("expiry"), submitted + r.timeoutMs);
      if (SystemClock.elapsedRealtime() >= deadline) {
        throw new Failure("DEADLINE_EXCEEDED");
      }
      ForegroundState foreground = platform.foreground();
      if (!Arrays.asList(jsonPackages(s.getString("packages"))).contains(foreground.packageName)) {
        throw new Failure("PERMISSION_DENIED");
      }
      snapshot =
          elements.collect(
              uid, r.sessionId, r.observationId, foreground, r.maxNodes, s.getLong("expiry"));
      CaptureRequest screenshot = new CaptureRequest();
      screenshot.requestId = r.requestId;
      screenshot.sessionId = r.sessionId;
      screenshot.observationId = r.observationId;
      capture = platform.capture(screenshot, visualizer);
      if (SystemClock.elapsedRealtime() >= deadline) {
        throw new Failure("DEADLINE_EXCEEDED");
      }
      ElementRegistry.verifySnapshot(snapshot, platform.foreground());
      readyUser();
      session(r.sessionId, uid);
      if (SystemClock.elapsedRealtime() >= deadline) {
        throw new Failure("DEADLINE_EXCEEDED");
      }
      if (capture.width != foreground.width || capture.height != foreground.height) {
        throw new Failure("STALE_OBSERVATION");
      }
      UiObservation result = new UiObservation();
      result.requestId = r.requestId;
      result.sessionId = r.sessionId;
      result.observationId = r.observationId;
      result.foreground = foreground;
      result.windowId = snapshot.windowId;
      result.captureStartMonotonicNs = snapshot.start;
      result.captureEndMonotonicNs = System.nanoTime();
      result.expiresAtElapsedMs = snapshot.expires;
      result.truncated = snapshot.truncated;
      result.visitedNodes = snapshot.visited;
      result.consistency = "COHERENT";
      result.overlayExcluded = capture.overlayExcluded;
      result.png = capture.png;
      result.elements =
          snapshot.entries.values().stream().map(entry -> entry.element).toArray(UiElement[]::new);
      elements.commit(snapshot);
      committed = true;
      reply(() -> listener.onObservation(result));
    } catch (ElementRegistry.Problem e) {
      observationError(listener, r, e.code);
    } catch (Failure e) {
      observationError(listener, r, e.code);
    } catch (Exception e) {
      android.util.Log.w(
          "CausalityBridge", "Observation unavailable (" + e.getClass().getSimpleName() + ")");
      observationError(listener, r, "UNAVAILABLE");
    } finally {
      if (capture != null) {
        try {
          capture.png.close();
        } catch (Exception ignored) {
        }
      }
      if (snapshot != null && !committed) {
        snapshot.release();
      }
    }
  }

  private static boolean id(String s) {
    return s != null && s.matches("[A-Za-z0-9][A-Za-z0-9._:-]{0,127}");
  }

  private static final class Failure extends Exception {
    final String code;

    Failure(String code) {
      this.code = code;
    }
  }

  private void readyUser() throws Failure {
    if (stopping
        || !getSystemService(PowerManager.class).isInteractive()
        || getSystemService(KeyguardManager.class).isKeyguardLocked()) {
      throw new Failure("USER_UNAVAILABLE");
    }
  }

  private JSONObject session(String id, int uid) throws Exception {
    JSONObject s = ledger.session(id, uid);
    if (s == null) {
      throw new Failure("NOT_FOUND");
    }
    if (s.getInt("boot") != platform.bootCount()
        || SystemClock.elapsedRealtime() >= s.getLong("expiry")) {
      throw new Failure("EXPIRED");
    }
    if (!"OPEN".equals(s.getString("state")) || cancelled.contains(uid + ":" + id)) {
      throw new Failure("CANCELLED");
    }
    return s;
  }

  private void open(SessionRequest r, IBridgeListener l, int uid) {
    try {
      if (r == null
          || !id(r.requestId)
          || !id(r.taskId)
          || !id(r.sessionId)
          || r.timeoutMs < 1000
          || r.timeoutMs > 300000
          || r.displayId != 0
          || r.userId != UserHandle.myUserId()
          || r.allowedPackages == null
          || r.allowedPackages.length == 0
          || r.allowedPackages.length > 32) {
        throw new Failure("INVALID_ARGUMENT");
      }
      readyUser();
      String[] packages = r.allowedPackages.clone();
      Arrays.sort(packages);
      for (String p : packages) {
        if (p == null || p.length() > 255 || !p.matches("[A-Za-z0-9_]+(\\.[A-Za-z0-9_]+)+")) {
          throw new Failure("INVALID_ARGUMENT");
        }
        getPackageManager().getPackageUid(p, 0);
      }
      int boot = platform.bootCount();
      if (boot < 0) {
        throw new Failure("UNAVAILABLE");
      }
      String policy =
          r.taskId
              + ":"
              + r.userId
              + ":"
              + r.displayId
              + ":"
              + new JSONArray(Arrays.asList(packages)).toString();
      JSONObject old = ledger.session(r.sessionId, uid);
      long expiry;
      if (old != null) {
        if (!policy.equals(old.getString("policy"))) {
          throw new Failure("IDEMPOTENCY_CONFLICT");
        }
        session(r.sessionId, uid);
        expiry = old.getLong("expiry");
      } else {
        if (ledger.anyOpenSession(SystemClock.elapsedRealtime(), boot, r.sessionId)) {
          throw new Failure("BUSY");
        }
        visualizer.prepare();
        expiry = SystemClock.elapsedRealtime() + r.timeoutMs;
        ledger.session(
            r.sessionId,
            uid,
            policy,
            new JSONArray(Arrays.asList(packages)).toString(),
            boot,
            expiry);
      }
      if (!visualizer.ready()) {
        visualizer.prepare();
      }
      activeOwner = uid;
      activeSession = r.sessionId;
      SessionResult result = new SessionResult();
      result.requestId = r.requestId;
      result.sessionId = r.sessionId;
      result.state = "OPEN";
      result.expiresAtElapsedMs = expiry;
      result.bootCount = boot;
      reply(() -> l.onSession(result));
      final long deadline = expiry;
      worker.postDelayed(
          () -> {
            try {
              JSONObject s = ledger.session(r.sessionId, uid);
              if (s != null
                  && "OPEN".equals(s.optString("state"))
                  && SystemClock.elapsedRealtime() >= deadline) {
                cancelled.add(uid + ":" + r.sessionId);
                ledger.closeSession(r.sessionId, uid);
                clearCurrent(r.sessionId, uid);
              }
            } catch (Exception ignored) {
            }
          },
          Math.max(0, expiry - SystemClock.elapsedRealtime()));
    } catch (Failure e) {
      error(l, r == null ? "" : r.requestId, e.code);
    } catch (Exception e) {
      error(l, r == null ? "" : r.requestId, "UNAVAILABLE");
    }
  }

  private static String digest(ActionRequest r) throws Exception {
    ByteArrayOutputStream bytes = new ByteArrayOutputStream();
    DataOutputStream out = new DataOutputStream(bytes);
    for (String s :
        new String[] {r.sessionId, r.actionId, r.observationId, r.expectedPackage, r.type}) {
      out.writeUTF(s == null ? "" : s);
    }
    for (int n :
        new int[] {
          r.expectedTaskId,
          r.width,
          r.height,
          r.rotation,
          r.displayId,
          r.stepIndex,
          r.durationMs,
          r.keyCode
        }) {
      out.writeInt(n);
    }
    boolean element = "CLICK_ELEMENT".equals(r.type);
    for (float n : element ? new float[] {0, 0, 0, 0} : new float[] {r.x, r.y, r.x2, r.y2}) {
      out.writeFloat(n);
    }
    // Keep the legacy hash bytes unchanged for existing coordinate/key actions.
    if (element) {
      out.writeUTF(r.elementId == null ? "" : r.elementId);
    }
    StringBuilder hash = new StringBuilder();
    for (byte b : MessageDigest.getInstance("SHA-256").digest(bytes.toByteArray())) {
      hash.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
    }
    return hash.toString();
  }

  private ForegroundState validate(ActionRequest r, JSONObject session) throws Exception {
    readyUser();
    if (!ACTIONS.contains(r.type)) {
      throw new Failure("UNSUPPORTED");
    }
    if (r.displayId != 0
        || r.width <= 0
        || r.height <= 0
        || r.stepIndex < 1
        || r.timeoutMs < 1
        || r.timeoutMs > 10000
        || r.expectedTaskId < 0) {
      throw new Failure("INVALID_ARGUMENT");
    }
    if (!new HashSet<>(Arrays.asList(jsonPackages(session.getString("packages"))))
        .contains(r.expectedPackage)) {
      throw new Failure("PERMISSION_DENIED");
    }
    if ("CLICK_ELEMENT".equals(r.type) && !id(r.elementId)) {
      throw new Failure("INVALID_ARGUMENT");
    }
    if (!"KEY".equals(r.type) && !"BACK".equals(r.type)) {
      if ((!"CLICK_ELEMENT".equals(r.type) && !point(r.x, r.y, r.width, r.height))
          || ("SWIPE".equals(r.type) && !point(r.x2, r.y2, r.width, r.height))) {
        throw new Failure("INVALID_ARGUMENT");
      }
      if (r.durationMs < 1
          || r.durationMs > 2000
          || ("LONG_PRESS".equals(r.type) && r.durationMs < 500)) {
        throw new Failure("INVALID_ARGUMENT");
      }
      if (("TAP".equals(r.type) || "CLICK_ELEMENT".equals(r.type)) && r.durationMs > 250) {
        throw new Failure("INVALID_ARGUMENT");
      }
    }
    if ("KEY".equals(r.type) && !KEYS.contains(r.keyCode)) {
      throw new Failure("UNSUPPORTED");
    }
    ForegroundState f = platform.foreground();
    if (!f.packageName.equals(r.expectedPackage) || f.taskId != r.expectedTaskId) {
      throw new Failure("TARGET_CHANGED");
    }
    if (f.width != r.width || f.height != r.height || f.rotation != r.rotation) {
      throw new Failure("STALE_OBSERVATION");
    }
    if (!visualizer.ready()) {
      throw new Failure("UNAVAILABLE");
    }
    return f;
  }

  private static boolean point(float x, float y, int width, int height) {
    return Float.isFinite(x) && Float.isFinite(y) && x >= 0 && y >= 0 && x < width && y < height;
  }

  private static String[] jsonPackages(String json) throws Exception {
    JSONArray array = new JSONArray(json);
    String[] values = new String[array.length()];
    for (int i = 0; i < values.length; i++) {
      values[i] = array.getString(i);
    }
    return values;
  }

  private void awaitPreview(ActionRequest r, int uid, long deadline) throws Exception {
    visualizer.preview(r);
    long frameDeadline = Math.min(deadline, SystemClock.elapsedRealtime() + 3000);
    while (true) {
      if (stopping || cancelled.contains(uid + ":" + r.sessionId)) {
        throw new Failure("CANCELLED");
      }
      readyUser();
      long now = SystemClock.elapsedRealtime();
      if (now >= deadline) {
        throw new Failure("DEADLINE_EXCEEDED");
      }
      VisualizationState v = visualizer.snapshot();
      if (r.actionId.equals(v.actionId) && v.previewCommittedMonotonicNs > 0) {
        if (System.nanoTime() - v.previewCommittedMonotonicNs >= PREVIEW_DWELL_MS * 1_000_000L) {
          return;
        }
      } else if (now >= frameDeadline || !visualizer.ready()) {
        throw new Failure("UNAVAILABLE");
      }
      SystemClock.sleep(10);
    }
  }

  private void execute(ActionRequest r, IBridgeListener listener, int uid, long submitted) {
    ActionResult result = null;
    boolean reserved = false;
    boolean down = false;
    boolean previewed = false;
    long downTime = 0;
    int target = -1;
    float lastX = 0;
    float lastY = 0;
    try {
      if (r == null
          || !id(r.requestId)
          || !id(r.actionId)
          || !id(r.observationId)
          || !id(r.sessionId)) {
        throw new Failure("INVALID_ARGUMENT");
      }
      JSONObject s = session(r.sessionId, uid);
      String hash = digest(r);
      String prior = ledger.payload(r.actionId);
      if (prior != null) {
        ActionResult old = ledger.get(r.sessionId, r.actionId, uid);
        if (!prior.equals(hash) || old == null) {
          throw new Failure("IDEMPOTENCY_CONFLICT");
        }
        reply(() -> listener.onCompleted(old));
        return;
      }
      result = new ActionResult();
      result.requestId = r.requestId;
      result.sessionId = r.sessionId;
      result.actionId = r.actionId;
      result.state = "ACCEPTED";
      result.dispatchState = "NOT_ATTEMPTED";
      result.errorCode = "";
      ledger.reserve(uid, hash, result);
      reserved = true;
      ActionResult accepted = result;
      reply(() -> listener.onAccepted(accepted));
      ForegroundState foreground = validate(r, s);
      target = foreground.uid;
      if ("CLICK_ELEMENT".equals(r.type)) {
        float[] point = elements.resolve(uid, r, foreground);
        r.x = point[0];
        r.y = point[1];
        result.observationId = r.observationId;
        result.elementId = r.elementId;
        result.elementResolved = true;
        result.resolvedX = r.x;
        result.resolvedY = r.y;
        BridgeTrace.event("action", r.sessionId, r.actionId, "ELEMENT_RESOLVED", r.x, r.y);
      }
      if (cancelled.contains(uid + ":" + r.sessionId)) {
        throw new Failure("CANCELLED");
      }
      long deadline = Math.min(s.getLong("expiry"), submitted + r.timeoutMs);
      if (SystemClock.elapsedRealtime() >= deadline) {
        throw new Failure("DEADLINE_EXCEEDED");
      }
      boolean key = "KEY".equals(r.type) || "BACK".equals(r.type);
      int keyCode = "BACK".equals(r.type) ? KeyEvent.KEYCODE_BACK : r.keyCode;
      if (!key) {
        previewed = true;
        awaitPreview(r, uid, deadline);
        // Recheck foreground/task/geometry after the visible pre-click pause.
        ForegroundState current = validate(r, s);
        target = current.uid;
        if ("CLICK_ELEMENT".equals(r.type)) {
          float[] point = elements.resolve(uid, r, current);
          if (Math.abs(point[0] - r.x) > .5f || Math.abs(point[1] - r.y) > .5f) {
            throw new Failure("STALE_ELEMENT");
          }
        }
        if (cancelled.contains(uid + ":" + r.sessionId)) {
          throw new Failure("CANCELLED");
        }
        if (SystemClock.elapsedRealtime() >= deadline) {
          throw new Failure("DEADLINE_EXCEEDED");
        }
      }
      result.state = "DISPATCHING";
      result.startedMonotonicNs = System.nanoTime();
      ledger.update(result);
      BridgeTrace.event("action", r.sessionId, r.actionId, "DISPATCHING", r.x, r.y);
      downTime = SystemClock.uptimeMillis();
      lastX = r.x;
      lastY = r.y;
      boolean injected =
          key
              ? platform.key(KeyEvent.ACTION_DOWN, keyCode, downTime, target)
              : platform.motion(MotionEvent.ACTION_DOWN, r.x, r.y, downTime, target);
      if (!injected) {
        throw new Failure("EXECUTION_UNKNOWN");
      }
      down = true;
      result.injectedEvents++;
      elements.invalidate(r.sessionId);
      BridgeTrace.event("action", r.sessionId, r.actionId, "DOWN_ACCEPTED", r.x, r.y);
      // Publish immediately after accepted DOWN; fsync must not delay visual feedback.
      visualizer.publish(r, "INPUT_STARTED");
      result.dispatchState = "DISPATCHED";
      result.state = "DISPATCHED";
      ledger.update(result);
      int duration = key ? 50 : r.durationMs;
      long end = SystemClock.uptimeMillis() + duration;
      while (SystemClock.uptimeMillis() < end) {
        if (stopping || cancelled.contains(uid + ":" + r.sessionId)) {
          throw new Failure("CANCELLED");
        }
        if (SystemClock.elapsedRealtime() >= deadline) {
          throw new Failure("DEADLINE_EXCEEDED");
        }
        readyUser();
        if ("SWIPE".equals(r.type)) {
          float progress = Math.min(1, (SystemClock.uptimeMillis() - downTime) / (float) duration);
          float x = r.x + (r.x2 - r.x) * progress;
          float y = r.y + (r.y2 - r.y) * progress;
          if (!platform.motion(MotionEvent.ACTION_MOVE, x, y, downTime, target)) {
            throw new Failure("EXECUTION_UNKNOWN");
          }
          result.injectedEvents++;
          lastX = x;
          lastY = y;
          visualizer.moved(r, x, y);
          BridgeTrace.event("action", r.sessionId, r.actionId, "MOVE_ACCEPTED", x, y);
        }
        SystemClock.sleep(Math.min(16, Math.max(1, end - SystemClock.uptimeMillis())));
      }
      boolean up =
          key
              ? platform.key(KeyEvent.ACTION_UP, keyCode, downTime, target)
              : platform.motion(
                  MotionEvent.ACTION_UP,
                  "SWIPE".equals(r.type) ? r.x2 : r.x,
                  "SWIPE".equals(r.type) ? r.y2 : r.y,
                  downTime,
                  target);
      if (!up) {
        throw new Failure("EXECUTION_UNKNOWN");
      }
      down = false;
      result.injectedEvents++;
      result.state = "COMPLETED";
      visualizer.publish(r, "INPUT_FINISHED");
    } catch (ElementRegistry.Problem e) {
      if (!reserved) {
        error(listener, r == null ? "" : r.requestId, e.code);
        return;
      }
      result.errorCode = e.code;
      result.state = "REJECTED";
    } catch (Failure e) {
      if (!reserved) {
        error(listener, r == null ? "" : r.requestId, e.code);
        return;
      }
      result.errorCode = e.code;
      result.state =
          "CANCELLED".equals(e.code)
              ? "CANCELLED"
              : "NOT_ATTEMPTED".equals(result.dispatchState) && !"DISPATCHING".equals(result.state)
                  ? "REJECTED"
                  : "EXECUTION_UNKNOWN";
    } catch (PlatformAdapter.TargetMismatch e) {
      android.util.Log.w("CausalityBridge", "Targeted input window UID changed", e);
      result.errorCode = "TARGET_CHANGED";
      result.state = "EXECUTION_UNKNOWN";
    } catch (Exception e) {
      if (!reserved) {
        error(listener, r == null ? "" : r.requestId, "INTERNAL");
        return;
      }
      android.util.Log.w("CausalityBridge", "Action dispatch failed", e);
      result.errorCode = "INTERNAL";
      result.state =
          "NOT_ATTEMPTED".equals(result.dispatchState) && !"DISPATCHING".equals(result.state)
              ? "REJECTED"
              : "EXECUTION_UNKNOWN";
    } finally {
      if (down && r != null) {
        try {
          if ("KEY".equals(r.type) || "BACK".equals(r.type)) {
            platform.key(
                KeyEvent.ACTION_UP, "BACK".equals(r.type) ? 4 : r.keyCode, downTime, target);
          } else {
            platform.motion(MotionEvent.ACTION_CANCEL, lastX, lastY, downTime, target);
          }
        } catch (Exception ignored) {
        }
      }
    }
    try {
      if (previewed && result.injectedEvents == 0) {
        visualizer.previewFailed(r);
      }
      if ("EXECUTION_UNKNOWN".equals(result.state)) {
        result.dispatchState = "UNKNOWN";
      }
      result.endedMonotonicNs = System.nanoTime();
      ledger.update(result);
      if (!"COMPLETED".equals(result.state) && result.injectedEvents > 0) {
        visualizer.publish(r, result.state);
      }
      BridgeTrace.event("action", r.sessionId, r.actionId, result.state, r.x, r.y);
      ActionResult done = result;
      reply(() -> listener.onCompleted(done));
    } catch (Exception e) {
      error(listener, r.requestId, "EXECUTION_UNKNOWN");
    }
  }
}
