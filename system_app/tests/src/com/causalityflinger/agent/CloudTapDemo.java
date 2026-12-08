package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.content.*;
import android.graphics.*;
import android.os.*;
import android.view.accessibility.AccessibilityNodeInfo;
import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.concurrent.*;
import org.json.JSONArray;
import org.json.JSONObject;

/** Explicit developer-only one-step demo, executed under the real Agent UID. */
public final class CloudTapDemo extends Instrumentation {
  private static final String PROBE = "com.example.guitraceprobe";
  private IAutomationBridge bridge;
  private String modelId;
  private int captureRetries;

  private static final class Callback extends IBridgeListener.Stub {
    final CountDownLatch done = new CountDownLatch(1);
    SessionResult session;
    ActionResult action;
    BridgeError error;
    CaptureResult capture;

    public void onSession(SessionResult r) {
      session = r;
      done.countDown();
    }

    public void onAccepted(ActionResult r) {}

    public void onCompleted(ActionResult r) {
      action = r;
      done.countDown();
    }

    public void onFailed(BridgeError r) {
      error = r;
      done.countDown();
    }

    public void onCapture(CaptureResult r) {
      capture = r;
      done.countDown();
    }

    public void onClosed(String id) {
      done.countDown();
    }

    void await() throws Exception {
      if (!done.await(20, TimeUnit.SECONDS)) throw new IOException("Bridge timeout");
      if (error != null) throw new IOException("Bridge rejected: " + error.code);
    }
  }

  public void onCreate(Bundle args) {
    super.onCreate(args);
    modelId = args.getString("model", "openai/gpt-4.1-mini");
    start();
  }

  private void shell(String command) throws Exception {
    try (InputStream input =
        new ParcelFileDescriptor.AutoCloseInputStream(
            getUiAutomation().executeShellCommand(command))) {
      byte[] b = new byte[1024];
      while (input.read(b) != -1) {}
    }
  }

  private static AccessibilityNodeInfo find(AccessibilityNodeInfo node, String description) {
    if (node == null) return null;
    CharSequence label = node.getContentDescription();
    if (label != null && description.contentEquals(label)) return node;
    for (int i = 0; i < node.getChildCount(); i++) {
      AccessibilityNodeInfo child = find(node.getChild(i), description);
      if (child != null) return child;
    }
    return null;
  }

  private AccessibilityNodeInfo waitNode(String description) throws Exception {
    long end = SystemClock.uptimeMillis() + 5000;
    do {
      AccessibilityNodeInfo node = find(getUiAutomation().getRootInActiveWindow(), description);
      if (node != null && node.refresh()) return node;
      SystemClock.sleep(40);
    } while (SystemClock.uptimeMillis() < end);
    throw new IOException("Expected demo control unavailable");
  }

  private static void collectControls(
      AccessibilityNodeInfo node,
      ForegroundState display,
      int width,
      int height,
      JSONArray controls,
      int[] budget)
      throws Exception {
    if (node == null || budget[0]-- <= 0 || controls.length() >= 32) return;
    if (node.isVisibleToUser() && node.isEnabled() && node.isClickable()) {
      Rect bounds = new Rect();
      node.getBoundsInScreen(bounds);
      if (bounds.intersect(0, 0, display.width, display.height)) {
        CharSequence label = node.getText();
        if (label == null || label.length() == 0) label = node.getContentDescription();
        String text = label == null ? "" : label.toString();
        if (text.length() > 200) text = text.substring(0, 200);
        controls.put(
            new JSONObject()
                .put("label", text)
                .put("class", String.valueOf(node.getClassName()))
                .put(
                    "bounds_image",
                    new JSONArray()
                        .put(bounds.left * width / display.width)
                        .put(bounds.top * height / display.height)
                        .put(bounds.right * width / display.width)
                        .put(bounds.bottom * height / display.height)));
      }
    }
    for (int i = 0; i < node.getChildCount(); i++)
      collectControls(node.getChild(i), display, width, height, controls, budget);
  }

  private static void same(ForegroundState a, ForegroundState b) throws Exception {
    if (!a.packageName.equals(b.packageName)
        || a.uid != b.uid
        || a.taskId != b.taskId
        || a.width != b.width
        || a.height != b.height
        || a.rotation != b.rotation
        || a.bootCount != b.bootCount) throw new IOException("Observation target changed");
  }

  private CaptureResult capture(String session, String observation) throws Exception {
    for (int attempt = 0; attempt < 12; attempt++) {
      CaptureRequest r = new CaptureRequest();
      r.requestId = "capture-" + System.nanoTime();
      r.sessionId = session;
      r.observationId = observation;
      Callback cb = new Callback();
      bridge.capture(r, cb);
      try {
        cb.await();
      } catch (IOException error) {
        if (cb.error != null && "UNAVAILABLE".equals(cb.error.code) && attempt < 11) {
          captureRetries++;
          SystemClock.sleep(100);
          continue;
        }
        throw error;
      }
      if (cb.capture == null || !cb.capture.overlayExcluded)
        throw new IOException("Clean capture unavailable");
      return cb.capture;
    }
    throw new IOException("Clean capture unavailable");
  }

  private static byte[] image(CaptureResult result) throws Exception {
    try (InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(result.png);
        ByteArrayOutputStream out = new ByteArrayOutputStream()) {
      byte[] buffer = new byte[8192];
      int n;
      while ((n = in.read(buffer)) != -1) {
        if (out.size() + n > 8 * 1024 * 1024) throw new IOException("Capture too large");
        out.write(buffer, 0, n);
      }
      return out.toByteArray();
    }
  }

  public void onStart() {
    Bundle result = new Bundle();
    Context context = getTargetContext();
    File credential = new File(context.getCacheDir(), "llm-demo-key");
    File dir = new File(context.getFilesDir(), "llm-demo");
    dir.mkdirs();
    String session = "cloud-demo-" + System.nanoTime();
    boolean bound = false, opened = false;
    String phase = "configuration";
    ServiceConnection connection =
        new ServiceConnection() {
          public void onServiceConnected(ComponentName name, IBinder binder) {
            bridge = IAutomationBridge.Stub.asInterface(binder);
          }

          public void onServiceDisconnected(ComponentName name) {
            bridge = null;
          }
        };
    try {
      SettingsRepository settings = new SettingsRepository(context);
      String key;
      if (credential.isFile()) {
        try {
          byte[] bytes = Files.readAllBytes(credential.toPath());
          if (bytes.length > 512) throw new IOException("Credential too large");
          key = new String(bytes, StandardCharsets.US_ASCII).trim();
          java.util.Arrays.fill(bytes, (byte) 0);
        } finally {
          if (!credential.delete()) throw new IOException("Could not remove credential transfer");
        }
        settings.saveKey(key);
      } else key = settings.readKey();
      if (!SettingsRepository.validKey(key)) throw new IOException("Saved credential unavailable");
      ModelInfo model = null;
      for (ModelInfo candidate : ModelInfo.parseCatalog(new OpenRouterClient().models()))
        if (candidate.id.equals(modelId)) model = candidate;
      if (model == null || !model.capabilitiesKnown || !model.supportsImages)
        throw new IOException("Vision model unavailable");
      settings.selectModel(model);
      phase = "prepare_target";
      shell("am start -S -W -n " + PROBE + "/.ProbeActivity");
      waitNode("probe_dialog");
      phase = "bind_bridge";
      bound =
          context.bindService(
              new Intent()
                  .setComponent(
                      new ComponentName(
                          "com.causalityflinger.bridge",
                          "com.causalityflinger.bridge.AutomationBridgeService")),
              connection,
              Context.BIND_AUTO_CREATE);
      long end = SystemClock.uptimeMillis() + 10000;
      while (bridge == null && SystemClock.uptimeMillis() < end) SystemClock.sleep(20);
      if (!bound || bridge == null) throw new IOException("Agent could not bind Bridge");
      ForegroundState before = bridge.getForegroundState();
      if (!PROBE.equals(before.packageName)) throw new IOException("Unexpected target");
      SessionRequest open = new SessionRequest();
      open.requestId = "open-" + session;
      open.sessionId = session;
      open.taskId = "task-" + session;
      open.allowedPackages = new String[] {PROBE};
      open.timeoutMs = 180000;
      Callback ready = new Callback();
      bridge.openSession(open, ready);
      ready.await();
      opened = true;
      phase = "capture";
      String observation = "observation-" + System.nanoTime();
      byte[] full = image(capture(session, observation));
      same(before, bridge.getForegroundState());
      Files.write(new File(dir, "before.png").toPath(), full);
      Bitmap bitmap = BitmapFactory.decodeByteArray(full, 0, full.length);
      if (bitmap == null
          || bitmap.getWidth() != before.width
          || bitmap.getHeight() != before.height)
        throw new IOException("Capture geometry mismatch");
      int width = 672,
          height = Math.round(bitmap.getHeight() * (width / (float) bitmap.getWidth()));
      Bitmap scaled = Bitmap.createScaledBitmap(bitmap, width, height, true);
      ByteArrayOutputStream encoded = new ByteArrayOutputStream();
      scaled.compress(Bitmap.CompressFormat.PNG, 100, encoded);
      if (scaled != bitmap) scaled.recycle();
      bitmap.recycle();
      JSONArray controls = new JSONArray();
      collectControls(
          getUiAutomation().getRootInActiveWindow(),
          before,
          width,
          height,
          controls,
          new int[] {256});
      String goal = "Tap the Open dialog button once to open the dialog.";
      long inferenceStarted = SystemClock.elapsedRealtime();
      phase = "inference";
      OpenRouterTapClient.Tap decision =
          new OpenRouterTapClient()
              .infer(key, model, encoded.toByteArray(), width, height, goal, controls);
      key = null;
      long inferenceMs = SystemClock.elapsedRealtime() - inferenceStarted;
      same(before, bridge.getForegroundState());
      float x = (decision.x + .5f) * before.width / width,
          y = (decision.y + .5f) * before.height / height;
      // Check the returned target after inference; never replace or correct the model's point.
      phase = "validate_model_target";
      Rect requestedButton = new Rect();
      waitNode("probe_dialog").getBoundsInScreen(requestedButton);
      JSONObject receipt =
          new JSONObject()
              .put("status", "ready")
              .put("goal", goal)
              .put("model", model.id)
              .put("completion_id", decision.completionId)
              .put("inference_ms", inferenceMs)
              .put("model_image_width", width)
              .put("model_image_height", height)
              .put("model_x", decision.x)
              .put("model_y", decision.y)
              .put("display_x", x)
              .put("display_y", y)
              .put("agent_uid", android.os.Process.myUid())
              .put("bridge_pid", bridge.getProtocolInfo().servicePid)
              .put("usage", decision.usage)
              .put(
                  "coordinate_source",
                  "live model screenshot and visible-controls response; no fallback coordinates")
              .put("visible_controls", controls)
              .put("native_bounds_checked_after_inference", true);
      Files.write(
          new File(dir, "inference.json").toPath(),
          receipt.toString(2).getBytes(StandardCharsets.UTF_8));
      if (!requestedButton.contains(Math.round(x), Math.round(y)))
        throw new IOException("Model point missed requested button; no input executed");
      Files.write(
          new File(dir, "decision.json").toPath(),
          receipt.toString(2).getBytes(StandardCharsets.UTF_8));
      // Host begins a short recording here, after network waiting has completed.
      File go = new File(context.getCacheDir(), "llm-demo-go");
      end = SystemClock.uptimeMillis() + 30000;
      while (!go.exists() && SystemClock.uptimeMillis() < end) SystemClock.sleep(40);
      if (!go.delete()) throw new IOException("Demo start gate not received");
      same(before, bridge.getForegroundState());
      ActionRequest tap = new ActionRequest();
      tap.requestId = "request-" + session;
      tap.sessionId = session;
      tap.actionId = "action-" + session;
      tap.observationId = observation;
      tap.expectedPackage = before.packageName;
      tap.expectedTaskId = before.taskId;
      tap.width = before.width;
      tap.height = before.height;
      tap.rotation = before.rotation;
      tap.type = "TAP";
      tap.x = x;
      tap.y = y;
      tap.durationMs = 140;
      phase = "execute";
      Callback completed = new Callback();
      bridge.submitAction(tap, completed);
      completed.await();
      if (completed.action == null || !"COMPLETED".equals(completed.action.state))
        throw new IOException("Action not completed");
      phase = "verify_goal";
      end = SystemClock.uptimeMillis() + 5000;
      boolean verified = false;
      do {
        AccessibilityNodeInfo node = getUiAutomation().getRootInActiveWindow();
        if (node != null
            && PROBE.contentEquals(node.getPackageName())
            && !node.findAccessibilityNodeInfosByText("Probe dialog").isEmpty()
            && !node.findAccessibilityNodeInfosByText("Window focus probe").isEmpty()) {
          verified = true;
          break;
        }
        SystemClock.sleep(40);
      } while (SystemClock.uptimeMillis() < end);
      if (!verified) throw new IOException("Dialog did not open");
      receipt
          .put("status", "passed")
          .put("action_id", tap.actionId)
          .put("action_state", completed.action.state)
          .put("injected_events", completed.action.injectedEvents)
          .put("goal_verified", true)
          .put(
              "verification",
              "native dialog title, message and target package after real Bridge tap");
      phase = "capture_after";
      try {
        Files.write(
            new File(dir, "after.png").toPath(), image(capture(session, "after-" + observation)));
        receipt.put("after_capture", "bridge_clean");
      } catch (IOException captureError) {
        // Goal verification above is independent of optional artifact capture.
        receipt.put("after_capture", "ui_automation_human_capture");
        String message = captureError.getMessage();
        receipt.put(
            "after_bridge_capture_error",
            message != null && message.matches("Bridge rejected: [A-Z_]+")
                ? message
                : "unavailable");
        Bitmap human = getUiAutomation().takeScreenshot();
        if (human == null) throw new IOException("After screenshot unavailable");
        try (FileOutputStream output = new FileOutputStream(new File(dir, "after.png"))) {
          human.compress(Bitmap.CompressFormat.PNG, 100, output);
        } finally {
          human.recycle();
        }
      }
      receipt.put("clean_capture_retries", captureRetries);
      Files.write(
          new File(dir, "result.json").toPath(),
          receipt.toString(2).getBytes(StandardCharsets.UTF_8));
      SystemClock.sleep(2200);
      result.putString("status", "passed");
      result.putString("model", model.id);
      result.putBoolean("goal_verified", true);
    } catch (Throwable error) {
      result.putString("status", "failed");
      result.putString("error_type", error.getClass().getSimpleName());
      result.putString("phase", phase);
      if (error.getStackTrace().length > 0)
        result.putString("error_location", error.getStackTrace()[0].toString());
    } finally {
      credential.delete();
      new File(context.getCacheDir(), "llm-demo-go").delete();
      try {
        if (opened && bridge != null) {
          Callback closed = new Callback();
          bridge.closeSession(session, closed);
          closed.await();
        }
      } catch (Exception ignored) {
      }
      if (bound) context.unbindService(connection);
    }
    finish(android.app.Activity.RESULT_OK, result);
  }
}
