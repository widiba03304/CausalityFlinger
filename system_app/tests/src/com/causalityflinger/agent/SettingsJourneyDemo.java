package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.content.*;
import android.os.*;
import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

/** Development-only, deterministic demo controller. Observations and input use the real Bridge. */
public final class SettingsJourneyDemo extends Instrumentation {
  private IAutomationBridge bridge;
  private UiObservation last;
  private String session;
  private File directory;
  private final JSONArray actions = new JSONArray();

  private static final class Reply extends IBridgeListener.Stub {
    final CountDownLatch done = new CountDownLatch(1);
    ActionResult action;
    BridgeError error;

    public void onSession(SessionResult value) {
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

    public void onClosed(String value) {
      done.countDown();
    }

    void await() throws Exception {
      if (!done.await(20, TimeUnit.SECONDS)) throw new IOException("Bridge timeout");
      if (error != null) throw new IOException("Bridge rejected: " + error.code);
    }
  }

  private static final class Observed extends IObservationListener.Stub {
    final CountDownLatch done = new CountDownLatch(1);
    UiObservation value;
    BridgeError error;

    public void onObservation(UiObservation v) {
      value = v;
      done.countDown();
    }

    public void onFailed(BridgeError v) {
      error = v;
      done.countDown();
    }
  }

  @Override
  public void onCreate(Bundle args) {
    super.onCreate(args);
    start();
  }

  private static void write(File path, JSONObject value) throws Exception {
    File temporary = new File(path.getParentFile(), path.getName() + ".tmp");
    Files.write(temporary.toPath(), value.toString(2).getBytes(StandardCharsets.UTF_8));
    Files.move(
        temporary.toPath(),
        path.toPath(),
        java.nio.file.StandardCopyOption.REPLACE_EXISTING,
        java.nio.file.StandardCopyOption.ATOMIC_MOVE);
  }

  private void openSession() throws Exception {
    session = "journey-" + System.nanoTime();
    last = null;
    SessionRequest open = new SessionRequest();
    open.requestId = "open-" + session;
    open.taskId = session;
    open.sessionId = session;
    open.allowedPackages = new String[] {"com.android.settings"};
    open.timeoutMs = 300000;
    Reply ready = new Reply();
    bridge.openSession(open, ready);
    ready.await();
  }

  private UiObservation observe() throws Exception {
    for (int attempt = 0; attempt < 30; attempt++) {
      ObservationRequest request = new ObservationRequest();
      request.requestId = "journey-observe-" + System.nanoTime();
      request.sessionId = session;
      request.observationId = "journey-" + UUID.randomUUID();
      request.maxNodes = 128;
      Observed reply = new Observed();
      bridge.observe(request, reply);
      if (!reply.done.await(20, TimeUnit.SECONDS)) throw new IOException("Observation timeout");
      if (reply.value != null) {
        File image = new File(directory, "screen-" + request.observationId + ".png");
        try (InputStream in = new ParcelFileDescriptor.AutoCloseInputStream(reply.value.png);
            OutputStream out = new FileOutputStream(image)) {
          byte[] buffer = new byte[8192];
          int n;
          while ((n = in.read(buffer)) != -1) out.write(buffer, 0, n);
        }
        return reply.value;
      }
      String code = reply.error == null ? "INTERNAL" : reply.error.code;
      if (!Arrays.asList(
              "STALE_OBSERVATION",
              "STALE_ELEMENT",
              "UNAVAILABLE",
              "ACCESSIBILITY_UNAVAILABLE",
              "TARGET_CHANGED")
          .contains(code)) throw new IOException("Observation rejected: " + code);
      SystemClock.sleep(100);
    }
    throw new IOException("Observation did not settle");
  }

  private JSONObject describe(UiObservation observation) throws Exception {
    ForegroundState f = observation.foreground;
    JSONArray elements = new JSONArray();
    for (UiElement e : observation.elements)
      elements.put(
          new JSONObject()
              .put("id", e.elementId)
              .put("parent", e.parentId)
              .put("text", e.text)
              .put("description", e.contentDescription)
              .put("resource", e.resourceId)
              .put("class", e.className)
              .put("left", e.left)
              .put("top", e.top)
              .put("right", e.right)
              .put("bottom", e.bottom)
              .put("visible", e.visible)
              .put("enabled", e.enabled)
              .put("clickable", e.clickable)
              .put("checked", e.checked)
              .put("selected", e.selected)
              .put("scrollable", e.scrollable)
              .put("actions", new JSONArray(Arrays.asList(e.actions))));
    return new JSONObject()
        .put("observation_id", observation.observationId)
        .put("window_id", observation.windowId)
        .put("consistency", observation.consistency)
        .put("package", f.packageName)
        .put("task_id", f.taskId)
        .put("width", f.width)
        .put("height", f.height)
        .put("rotation", f.rotation)
        .put("elements", elements);
  }

  private JSONObject execute(JSONObject command) throws Exception {
    String type = command.getString("type");
    if ("reopen".equals(type)) {
      Reply closed = new Reply();
      bridge.closeSession(session, closed);
      closed.await();
      openSession();
      return new JSONObject()
          .put("session", session)
          .put("reason", "explicit configuration-change boundary; no action replay");
    }
    if ("observe".equals(type)) {
      last = observe();
      return describe(last);
    }
    if (last == null) throw new IOException("Observe before acting");
    ForegroundState f = last.foreground;
    ActionRequest action = new ActionRequest();
    action.sessionId = session;
    action.requestId = "journey-request-" + System.nanoTime();
    action.actionId = "journey-action-" + System.nanoTime();
    action.observationId = last.observationId;
    action.expectedPackage = f.packageName;
    action.expectedTaskId = f.taskId;
    action.width = f.width;
    action.height = f.height;
    action.rotation = f.rotation;
    action.stepIndex = actions.length() + 1;
    action.durationMs = 110;
    action.timeoutMs = 10000;
    if ("click".equals(type)) {
      if (!last.observationId.equals(command.getString("observation_id")))
        throw new IOException("Stale command observation");
      action.type = "CLICK_ELEMENT";
      action.elementId = command.getString("element_id");
    } else if ("back".equals(type)) action.type = "BACK";
    else if ("swipe".equals(type)) {
      action.type = "SWIPE";
      action.durationMs = 650;
      double x = command.optDouble("x", .5), y = command.optDouble("y", .8);
      double x2 = command.optDouble("x2", .5), y2 = command.optDouble("y2", .3);
      for (double value : new double[] {x, y, x2, y2})
        if (value < .08 || value > .92) throw new IOException("Swipe outside safe viewport");
      action.x = (float) (f.width * x);
      action.y = (float) (f.height * y);
      action.x2 = (float) (f.width * x2);
      action.y2 = (float) (f.height * y2);
    } else throw new IOException("Unsupported demo action");
    long started = SystemClock.elapsedRealtime();
    Reply reply = new Reply();
    bridge.submitAction(action, reply);
    reply.await();
    if (reply.action == null) throw new IOException("Missing action result");
    JSONObject evidence =
        new JSONObject()
            .put("step", action.stepIndex)
            .put("label", command.optString("label", type))
            .put("type", action.type)
            .put("action_id", action.actionId)
            .put("observation_id", action.observationId)
            .put("element_id", action.elementId == null ? "" : action.elementId)
            .put("state", reply.action.state)
            .put("error", reply.action.errorCode)
            .put("injected_events", reply.action.injectedEvents)
            .put("started_elapsed_ms", started)
            .put("ended_elapsed_ms", SystemClock.elapsedRealtime());
    actions.put(evidence);
    write(new File(directory, "actions.json"), new JSONObject().put("actions", actions));
    return evidence;
  }

  @Override
  public void onStart() {
    Context context = getTargetContext();
    Bundle result = new Bundle();
    boolean bound = false, opened = false;
    directory = new File(context.getFilesDir(), "settings-journey");
    directory.mkdirs();
    File commandFile = new File(directory, "command.json"),
        replyFile = new File(directory, "reply.json");
    commandFile.delete();
    replyFile.delete();
    session = "journey-" + System.nanoTime();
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
      bound =
          context.bindService(
              new Intent()
                  .setComponent(
                      new ComponentName(
                          "com.causalityflinger.bridge",
                          "com.causalityflinger.bridge.AutomationBridgeService")),
              connection,
              Context.BIND_AUTO_CREATE);
      long deadline = SystemClock.uptimeMillis() + 15000;
      while ((bridge == null || !bridge.getProtocolInfo().accessibilityConnected)
          && SystemClock.uptimeMillis() < deadline) SystemClock.sleep(50);
      if (bridge == null || !bridge.getProtocolInfo().accessibilityConnected)
        throw new IOException("Bridge accessibility unavailable");
      openSession();
      opened = true;
      write(
          replyFile,
          new JSONObject()
              .put("id", "ready")
              .put("status", "ready")
              .put("session", session)
              .put("controller_uid", android.os.Process.myUid())
              .put("cloud_model_used", false));
      deadline = SystemClock.uptimeMillis() + 290000;
      while (SystemClock.uptimeMillis() < deadline) {
        if (!commandFile.exists()) {
          SystemClock.sleep(30);
          continue;
        }
        JSONObject command =
            new JSONObject(
                new String(Files.readAllBytes(commandFile.toPath()), StandardCharsets.UTF_8));
        commandFile.delete();
        String id = command.getString("id");
        if ("finish".equals(command.getString("type"))) {
          write(
              replyFile,
              new JSONObject()
                  .put("id", id)
                  .put("status", "finished")
                  .put("actions", actions.length()));
          result.putString("status", "passed");
          result.putInt("steps", actions.length());
          break;
        }
        try {
          write(
              replyFile,
              new JSONObject().put("id", id).put("status", "ok").put("result", execute(command)));
        } catch (Exception error) {
          write(
              replyFile,
              new JSONObject()
                  .put("id", id)
                  .put("status", "error")
                  .put("error_type", error.getClass().getSimpleName())
                  .put("error", error.getMessage()));
        }
      }
    } catch (Exception error) {
      result.putString("status", "failed");
      result.putString("error", error.getClass().getSimpleName());
      result.putString("reason", error.getMessage());
    } finally {
      commandFile.delete();
      if (opened && bridge != null)
        try {
          Reply closed = new Reply();
          bridge.closeSession(session, closed);
          closed.await();
        } catch (Exception ignored) {
        }
      if (bound) context.unbindService(connection);
    }
    finish(android.app.Activity.RESULT_OK, result);
  }
}
