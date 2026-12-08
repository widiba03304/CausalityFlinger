package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.content.*;
import android.graphics.*;
import android.os.*;
import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/**
 * Developer controller only. All UI observation/target resolution comes from Bridge accessibility.
 */
public final class AccessibilityAgentDemo extends Instrumentation {
  private IAutomationBridge bridge;
  private String modelId, target, goal, thenGoal, expected, thenExpected;
  private int observeRetries;

  private static final class Reply extends IBridgeListener.Stub {
    final CountDownLatch done = new CountDownLatch(1);
    SessionResult session;
    ActionResult action;
    BridgeError error;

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
      try {
        value.png.close();
      } catch (Exception ignored) {
      }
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

  private static final class Observed extends IObservationListener.Stub {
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

  @Override
  public void onCreate(Bundle args) {
    super.onCreate(args);
    modelId = args.getString("model", "openai/gpt-4.1-mini");
    target = args.getString("package", "com.android.settings");
    goal = args.getString("goal", "Open the Network & internet settings.");
    expected = args.getString("expected", "Internet");
    thenGoal =
        args.getString("then_goal", "Return to the main Settings screen using the back arrow.");
    thenExpected = args.getString("then_expected", "Connected devices");
    start();
  }

  private UiObservation observe(String session) throws Exception {
    for (int attempt = 0; attempt < 20; attempt++) {
      ObservationRequest request = new ObservationRequest();
      request.requestId = "request-" + System.nanoTime();
      request.sessionId = session;
      request.observationId = "obs-" + UUID.randomUUID();
      Observed reply = new Observed();
      bridge.observe(request, reply);
      if (!reply.done.await(20, TimeUnit.SECONDS)) throw new IOException("Observation timeout");
      if (reply.error == null && reply.observation != null) return reply.observation;
      String code = reply.error == null ? "INTERNAL" : reply.error.code;
      if (!Arrays.asList(
              "ACCESSIBILITY_UNAVAILABLE", "UNAVAILABLE", "STALE_OBSERVATION", "TARGET_CHANGED")
          .contains(code)) throw new IOException("Observation rejected: " + code);
      observeRetries++;
      SystemClock.sleep(100);
    }
    throw new IOException("Observation did not settle");
  }

  private static byte[] read(UiObservation observation) throws Exception {
    try (InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(observation.png);
        ByteArrayOutputStream out = new ByteArrayOutputStream()) {
      byte[] buffer = new byte[8192];
      int n;
      while ((n = in.read(buffer)) != -1) {
        if (out.size() + n > 8 * 1024 * 1024) throw new IOException("Image too large");
        out.write(buffer, 0, n);
      }
      return out.toByteArray();
    }
  }

  private static boolean contains(UiObservation observation, String wanted) {
    for (UiElement e : observation.elements)
      if (e.visible
          && (wanted.equalsIgnoreCase(e.text.trim())
              || wanted.equalsIgnoreCase(e.contentDescription.trim()))) return true;
    return false;
  }

  private static void write(File dir, String name, JSONObject json) throws Exception {
    Files.write(new File(dir, name).toPath(), json.toString(2).getBytes(StandardCharsets.UTF_8));
  }

  @Override
  public void onStart() {
    Context context = getTargetContext();
    Bundle result = new Bundle();
    File credential = new File(context.getCacheDir(), "llm-demo-key"),
        go = new File(context.getCacheDir(), "llm-demo-go");
    File dir = new File(context.getFilesDir(), "accessibility-demo");
    dir.mkdirs();
    String session = "elements-" + System.nanoTime(), phase = "configuration";
    boolean bound = false, opened = false;
    ServiceConnection connection =
        new ServiceConnection() {
          public void onServiceConnected(ComponentName name, IBinder value) {
            bridge = IAutomationBridge.Stub.asInterface(value);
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
          Arrays.fill(bytes, (byte) 0);
        } finally {
          if (!credential.delete()) throw new IOException("Credential transfer not removed");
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
      long end = SystemClock.uptimeMillis() + 15000;
      while ((bridge == null || !bridge.getProtocolInfo().accessibilityConnected)
          && SystemClock.uptimeMillis() < end) SystemClock.sleep(50);
      if (bridge == null || !bridge.getProtocolInfo().accessibilityConnected)
        throw new IOException("Accessibility service not connected");
      SessionRequest open = new SessionRequest();
      open.requestId = "open-" + session;
      open.sessionId = session;
      open.taskId = "task-" + session;
      open.allowedPackages = new String[] {target};
      open.timeoutMs = 180000;
      Reply ready = new Reply();
      bridge.openSession(open, ready);
      ready.await();
      opened = true;
      JSONArray steps = new JSONArray();
      int count = thenGoal.isEmpty() ? 1 : 2;
      for (int step = 1; step <= count; step++) {
        String task = step == 1 ? goal : thenGoal, wanted = step == 1 ? expected : thenExpected;
        phase = "observe_before_" + step;
        UiObservation before = observe(session);
        byte[] full = read(before);
        Files.write(new File(dir, "before-" + step + ".png").toPath(), full);
        write(dir, "tree-before-" + step + ".json", OpenRouterTapClient.describe(before));
        Bitmap bitmap = BitmapFactory.decodeByteArray(full, 0, full.length);
        if (bitmap == null) throw new IOException("Invalid image");
        int width = 672,
            height = Math.round(bitmap.getHeight() * (width / (float) bitmap.getWidth()));
        Bitmap resized = Bitmap.createScaledBitmap(bitmap, width, height, true);
        ByteArrayOutputStream encoded = new ByteArrayOutputStream();
        resized.compress(Bitmap.CompressFormat.PNG, 100, encoded);
        if (resized != bitmap) resized.recycle();
        bitmap.recycle();
        phase = "inference_" + step;
        long started = SystemClock.elapsedRealtime();
        OpenRouterTapClient.ElementChoice decision =
            new OpenRouterTapClient()
                .inferElement(key, model, encoded.toByteArray(), width, height, before, task);
        long duration = SystemClock.elapsedRealtime() - started;
        UiElement chosen = null;
        for (UiElement element : before.elements)
          if (element.elementId.equals(decision.elementId)) chosen = element;
        if (chosen == null) throw new IOException("Unknown element decision");
        JSONObject evidence =
            new JSONObject()
                .put("step", step)
                .put("goal", task)
                .put("model", model.id)
                .put("completion_id", decision.completionId)
                .put("usage", decision.usage)
                .put("inference_ms", duration)
                .put("action", "CLICK_ELEMENT")
                .put("element_id", decision.elementId)
                .put("observation_id", before.observationId)
                .put("chosen_text", chosen.text)
                .put("chosen_description", chosen.contentDescription)
                .put("chosen_class", chosen.className)
                .put("model_returned_coordinates", false);
        if (step == 1) {
          write(dir, "decision.json", evidence);
          phase = "recording_gate";
          end = SystemClock.uptimeMillis() + 25000;
          while (!go.exists() && SystemClock.uptimeMillis() < end) SystemClock.sleep(30);
          if (!go.delete()) throw new IOException("Recording gate missing");
        }
        phase = "execute_" + step;
        ActionRequest click = new ActionRequest();
        click.requestId = "request-" + System.nanoTime();
        click.sessionId = session;
        click.actionId = "action-" + step + "-" + session;
        click.observationId = before.observationId;
        click.elementId = decision.elementId;
        click.type = "CLICK_ELEMENT";
        click.expectedPackage = before.foreground.packageName;
        click.expectedTaskId = before.foreground.taskId;
        click.width = before.foreground.width;
        click.height = before.foreground.height;
        click.rotation = before.foreground.rotation;
        click.stepIndex = step;
        click.durationMs = 140;
        Reply reply = new Reply();
        bridge.submitAction(click, reply);
        reply.await();
        if (reply.action == null
            || !"COMPLETED".equals(reply.action.state)
            || !reply.action.elementResolved)
          throw new IOException(
              "Element action rejected: "
                  + (reply.action == null ? "NONE" : reply.action.errorCode));
        evidence
            .put("action_id", click.actionId)
            .put("action_state", reply.action.state)
            .put("injected_events", reply.action.injectedEvents)
            .put("resolved_x", reply.action.resolvedX)
            .put("resolved_y", reply.action.resolvedY);
        phase = "verify_" + step;
        UiObservation after = null;
        byte[] image = null;
        boolean verified = false;
        for (int attempt = 0; attempt < 12; attempt++) {
          after = observe(session);
          image = read(after);
          if (contains(after, wanted)) {
            verified = true;
            break;
          }
          SystemClock.sleep(120);
        }
        if (!verified) throw new IOException("Expected visible text missing");
        Files.write(new File(dir, "after-" + step + ".png").toPath(), image);
        write(dir, "tree-after-" + step + ".json", OpenRouterTapClient.describe(after));
        evidence
            .put("goal_verified", true)
            .put("expected_text", wanted)
            .put("after_observation_id", after.observationId)
            .put("after_window_id", after.windowId);
        steps.put(evidence);
        SystemClock.sleep(400);
      }
      JSONObject receipt =
          new JSONObject()
              .put("status", "passed")
              .put("model", model.id)
              .put("demo_steps", count)
              .put("goal_verified", true)
              .put("injected_events", count * 2)
              .put("agent_uid", android.os.Process.myUid())
              .put("bridge_pid", bridge.getProtocolInfo().servicePid)
              .put("protocol_version", bridge.getProtocolInfo().protocolVersion)
              .put(
                  "observation_source",
                  "Bridge AccessibilityService; no UiAutomation in Agent controller")
              .put("input_source", "Bridge resolves element IDs into revalidated physical TAPs")
              .put("target_package", target)
              .put("observation_retries", observeRetries)
              .put("steps", steps);
      write(dir, "result.json", receipt);
      SystemClock.sleep(1800);
      result.putString("status", "passed");
      result.putBoolean("goal_verified", true);
      result.putInt("steps", count);
    } catch (Throwable error) {
      result.putString("status", "failed");
      result.putString("phase", phase);
      result.putString("error_type", error.getClass().getSimpleName());
      String message = error.getMessage();
      if (message != null
          && message.matches(
              "(?:Bridge rejected|Observation rejected|Element action rejected): [A-Z_]+"))
        result.putString("error_code", message);
      if (error.getStackTrace().length > 0)
        result.putString("error_location", error.getStackTrace()[0].toString());
    } finally {
      credential.delete();
      go.delete();
      try {
        if (opened && bridge != null) {
          Reply closed = new Reply();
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
