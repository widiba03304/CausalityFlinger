package com.causalityflinger.agent;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.os.*;
import android.view.KeyEvent;
import com.causalityflinger.agent.core.AgentCore;
import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONArray;
import org.json.JSONObject;

/** Executes the shared AndroidWorld policy inside a cancellable same-app Bridge session. */
public final class PromptExecutionService extends Service {
  static final String RUN = "com.causalityflinger.agent.RUN_PROMPT",
      STOP = "com.causalityflinger.agent.STOP_PROMPT";
  private static final int NOTICE = 42;
  private static volatile boolean running;
  private final ExecutorService executor = Executors.newSingleThreadExecutor();
  private volatile boolean cancelled;
  private volatile DecisionBackend inference;
  private volatile IAutomationBridge bridge;
  private volatile String session;
  private volatile long deadline;

  static boolean isRunning() {
    return running;
  }

  @Override
  public IBinder onBind(Intent intent) {
    return null;
  }

  @Override
  public void onCreate() {
    super.onCreate();
    getSystemService(NotificationManager.class)
        .createNotificationChannel(
            new NotificationChannel(
                "agent_requests",
                getString(R.string.prompt_channel),
                NotificationManager.IMPORTANCE_LOW));
  }

  private Notification notification(int text, boolean active) {
    PendingIntent open =
        PendingIntent.getForegroundService(
            this,
            0,
            new Intent(this, PromptOverlayService.class).setAction(PromptOverlayService.SHOW),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    Notification.Builder notice =
        new Notification.Builder(this, "agent_requests")
            .setSmallIcon(android.R.drawable.ic_menu_compass)
            .setContentTitle(getString(R.string.prompt_title))
            .setContentText(getString(text))
            .setContentIntent(open)
            .setOngoing(active)
            .setOnlyAlertOnce(true);
    if (active) {
      PendingIntent stop =
          PendingIntent.getService(
              this,
              1,
              new Intent(this, PromptExecutionService.class).setAction(STOP),
              PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
      notice.addAction(
          new Notification.Action.Builder(null, getString(R.string.prompt_stop), stop).build());
    }
    return notice.build();
  }

  private void status(int message, boolean active) {
    getSharedPreferences(PromptActivity.PREFS, 0)
        .edit()
        .putString("status", getString(message))
        .putInt("status_res", message)
        .apply();
    getSystemService(NotificationManager.class).notify(NOTICE, notification(message, active));
  }

  @Override
  public int onStartCommand(Intent intent, int flags, int startId) {
    if (intent != null && STOP.equals(intent.getAction())) {
      cancelled = true;
      DecisionBackend backend = inference;
      if (backend != null) backend.cancel();
      closeAsync();
      if (!running) stopSelf();
      return START_NOT_STICKY;
    }
    String goal = intent == null ? null : intent.getStringExtra("goal");
    if (goal == null || goal.trim().isEmpty() || goal.length() > 2000) {
      stopSelf(startId);
      return START_NOT_STICKY;
    }
    startForeground(NOTICE, notification(R.string.prompt_observing, true));
    if (running) return START_NOT_STICKY;
    running = true;
    cancelled = false;
    deadline = SystemClock.elapsedRealtime() + 240000;
    executor.execute(() -> execute(goal.trim(), startId));
    return START_NOT_STICKY;
  }

  private void check() throws IOException {
    if (cancelled || Thread.currentThread().isInterrupted()) throw new IOException("CANCELLED");
    if (SystemClock.elapsedRealtime() >= deadline) throw new IOException("DEADLINE_EXCEEDED");
  }

  private void closeAsync() {
    IAutomationBridge current = bridge;
    String id = session;
    if (current != null && id != null)
      try {
        current.closeSession(id, null);
      } catch (Exception ignored) {
      }
  }

  private static final class Reply extends IBridgeListener.Stub {
    final CountDownLatch done = new CountDownLatch(1);
    SessionResult opened;
    ActionResult action;
    BridgeError error;
    private boolean receiveCapture;
    private CaptureResult capture;

    Reply() {}

    Reply(boolean receiveCapture) {
      this.receiveCapture = receiveCapture;
    }

    public void onSession(SessionResult value) {
      opened = value;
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

    public synchronized void onCapture(CaptureResult value) {
      if (receiveCapture) capture = value;
      else
        try {
          value.png.close();
        } catch (IOException ignored) {
        }
      done.countDown();
    }

    synchronized CaptureResult takeCapture() {
      receiveCapture = false;
      CaptureResult value = capture;
      capture = null;
      return value;
    }

    public void onClosed(String id) {
      done.countDown();
    }
  }

  private void await(Reply reply) throws Exception {
    long limit = Math.min(deadline, SystemClock.elapsedRealtime() + 15000);
    while (!reply.done.await(100, TimeUnit.MILLISECONDS)) {
      check();
      if (SystemClock.elapsedRealtime() > limit) throw new IOException("UNAVAILABLE");
    }
    check();
    if (reply.error != null) throw new IOException(reply.error.code);
  }

  private static final class Observation extends IObservationListener.Stub {
    final CountDownLatch done = new CountDownLatch(1);
    UiObservation value;
    BridgeError error;

    public void onObservation(UiObservation result) {
      value = result;
      done.countDown();
    }

    public void onFailed(BridgeError result) {
      error = result;
      done.countDown();
    }
  }

  private UiObservation observe(int attempts) throws Exception {
    String lastError = "UNAVAILABLE";
    for (int attempt = 0; attempt < attempts; attempt++) {
      check();
      ObservationRequest request = new ObservationRequest();
      request.requestId = "request-" + UUID.randomUUID();
      request.sessionId = session;
      request.observationId = "observation-" + UUID.randomUUID();
      Observation response = new Observation();
      bridge.observe(request, response);
      if (!response.done.await(12, TimeUnit.SECONDS)) throw new IOException("UNAVAILABLE");
      if (response.value != null) {
        if (cancelled) {
          response.value.png.close();
          check();
        }
        return response.value;
      }
      lastError = response.error == null ? "UNAVAILABLE" : response.error.code;
      if (!Arrays.asList(
              "UNAVAILABLE", "STALE_OBSERVATION", "ACCESSIBILITY_UNAVAILABLE", "TARGET_CHANGED")
          .contains(lastError)) throw new IOException(lastError);
      Thread.sleep(100);
    }
    throw new IOException(lastError);
  }

  private static byte[] png(ParcelFileDescriptor fd) throws Exception {
    try (InputStream input = new ParcelFileDescriptor.AutoCloseInputStream(fd);
        ByteArrayOutputStream output = new ByteArrayOutputStream()) {
      byte[] bytes = new byte[8192];
      int size;
      while ((size = input.read(bytes)) != -1) {
        if (output.size() + size > 8 * 1024 * 1024) throw new IOException("RESOURCE_EXHAUSTED");
        output.write(bytes, 0, size);
      }
      return output.toByteArray();
    }
  }

  private static final class Frame {
    final UiObservation snapshot;
    final JSONObject observation, image;
    final byte[] pixels;

    Frame(UiObservation snapshot, JSONObject observation, JSONObject image, byte[] pixels) {
      this.snapshot = snapshot;
      this.observation = observation;
      this.image = image;
      this.pixels = pixels;
    }
  }

  private Frame frame(String target, boolean vision) throws Exception {
    UiObservation observation;
    try {
      observation = observe(vision ? 2 : 20);
    } catch (IOException error) {
      if (!vision
          || !Arrays.asList("UNAVAILABLE", "STALE_OBSERVATION", "ACCESSIBILITY_UNAVAILABLE")
              .contains(error.getMessage())) throw error;
      return screenshotFrame(target);
    }
    try (ParcelFileDescriptor fd = observation.png) {
      if (!target.equals(observation.foreground.packageName))
        throw new IOException("TARGET_CHANGED");
      JSONObject normalized = AgentObservation.from(observation);
      if (!observation.overlayExcluded) throw new IOException("UNAVAILABLE");
      return imageFrame(
          observation, normalized, png(ParcelFileDescriptor.dup(fd.getFileDescriptor())), vision);
    }
  }

  private Frame screenshotFrame(String target) throws Exception {
    ForegroundState before = bridge.getForegroundState();
    if (!target.equals(before.packageName)) throw new IOException("TARGET_CHANGED");
    CaptureRequest request = new CaptureRequest();
    request.requestId = "capture-" + UUID.randomUUID();
    request.sessionId = session;
    request.observationId = "observation-" + UUID.randomUUID();
    Reply pending = new Reply(true);
    CaptureResult captured = null;
    try {
      bridge.capture(request, pending);
      await(pending);
      captured = pending.takeCapture();
      ForegroundState after = bridge.getForegroundState();
      if (captured == null
          || !captured.overlayExcluded
          || captured.width != before.width
          || captured.height != before.height
          || !target.equals(after.packageName)
          || before.taskId != after.taskId
          || before.rotation != after.rotation
          || before.displayId != after.displayId
          || before.width != after.width
          || before.height != after.height) throw new IOException("STALE_OBSERVATION");
      UiObservation snapshot = new UiObservation();
      snapshot.foreground = after;
      snapshot.observationId = request.observationId;
      snapshot.consistency = "SCREENSHOT_ONLY";
      snapshot.elements = new UiElement[0];
      return imageFrame(
          snapshot,
          AgentObservation.from(snapshot),
          png(ParcelFileDescriptor.dup(captured.png.getFileDescriptor())),
          true);
    } finally {
      if (captured == null) captured = pending.takeCapture();
      if (captured != null) captured.png.close();
    }
  }

  private static Frame imageFrame(
      UiObservation snapshot, JSONObject normalized, byte[] png, boolean attach) throws Exception {
    Bitmap original = BitmapFactory.decodeByteArray(png, 0, png.length);
    if (original == null) throw new IOException("UNAVAILABLE");
    Bitmap resized = original;
    try {
      int w = original.getWidth(), h = original.getHeight();
      if (w != snapshot.foreground.width || h != snapshot.foreground.height)
        throw new IOException("STALE_OBSERVATION");
      int top = h * 8 / 100, bottom = h * 92 / 100;
      JSONArray samples = new JSONArray();
      for (int y = 0; y < 24; y++)
        for (int x = 0; x < 24; x++) {
          int pixel =
              original.getPixel((2 * x + 1) * w / 48, top + (2 * y + 1) * (bottom - top) / 48);
          samples.put(
              (77 * Color.red(pixel) + 150 * Color.green(pixel) + 29 * Color.blue(pixel)) / 256);
        }
      normalized.put("visual_samples", samples);
      if (!attach) return new Frame(snapshot, normalized, null, null);
      double scale = Math.min(1, 1280.0 / Math.max(w, h));
      resized =
          Bitmap.createScaledBitmap(
              original,
              Math.max(1, (int) Math.round(w * scale)),
              Math.max(1, (int) Math.round(h * scale)),
              false);
      ByteArrayOutputStream encoded = new ByteArrayOutputStream();
      if (!resized.compress(Bitmap.CompressFormat.PNG, 100, encoded))
        throw new IOException("UNAVAILABLE");
      JSONObject geometry =
          new JSONObject()
              .put("original_width", w)
              .put("original_height", h)
              .put("width", resized.getWidth())
              .put("height", resized.getHeight());
      return new Frame(snapshot, normalized, geometry, encoded.toByteArray());
    } finally {
      if (resized != original) resized.recycle();
      original.recycle();
    }
  }

  private ActionRequest toBridgeAction(StepDecision decision, Frame before, Frame current, int step)
      throws Exception {
    UiObservation snapshot = current.snapshot;
    ForegroundState foreground = snapshot.foreground;
    ForegroundState source = before.snapshot.foreground;
    if (source.taskId != foreground.taskId
        || source.displayId != foreground.displayId
        || source.rotation != foreground.rotation
        || source.width != foreground.width
        || source.height != foreground.height) throw new IOException("STALE_OBSERVATION");
    ActionRequest request = new ActionRequest();
    request.requestId = "request-" + UUID.randomUUID();
    request.sessionId = session;
    request.actionId = "action-" + UUID.randomUUID();
    request.observationId = snapshot.observationId;
    request.expectedPackage = foreground.packageName;
    request.expectedTaskId = foreground.taskId;
    request.width = foreground.width;
    request.height = foreground.height;
    request.rotation = foreground.rotation;
    request.displayId = foreground.displayId;
    request.stepIndex = step + 1;
    JSONObject target =
        decision.elementId.isEmpty()
            ? null
            : AgentCore.rebindElement(before.observation, current.observation, decision.elementId);
    JSONObject raw = decision.nativeAction;
    switch (decision.action) {
      case "navigate_back":
        request.type = "BACK";
        break;
      case "keyboard_enter":
        request.type = "KEY";
        request.keyCode = KeyEvent.KEYCODE_ENTER;
        break;
      case "scroll":
      case "swipe":
        String direction = raw.getString("direction");
        if (decision.action.equals("swipe")) direction = AgentCore.opposite(direction);
        if (target != null) {
          List<String> available = AgentCore.scrollDirections(target);
          if (!available.isEmpty() && !available.contains(direction))
            throw new IOException("SCROLL_UNAVAILABLE");
        }
        float[] points =
            AgentCore.scrollGesture(
                target == null ? 0 : target.getInt("left"),
                target == null ? 0 : target.getInt("top"),
                target == null ? request.width : target.getInt("right"),
                target == null ? request.height : target.getInt("bottom"),
                request.width,
                request.height,
                direction);
        request.type = "SWIPE";
        request.durationMs = 420;
        request.x = points[0];
        request.y = points[1];
        request.x2 = points[2];
        request.y2 = points[3];
        break;
      case "click":
      case "long_press":
        boolean hold = decision.action.equals("long_press");
        request.durationMs = hold ? 650 : 140;
        request.type = hold ? "LONG_PRESS" : "TAP";
        if (target == null) {
          request.x = raw.getInt("x");
          request.y = raw.getInt("y");
        } else {
          request.x = (target.getInt("left") + target.getInt("right")) / 2;
          request.y = (target.getInt("top") + target.getInt("bottom")) / 2;
          String id = target.getString("element_id");
          for (UiElement e : snapshot.elements)
            if (!hold
                && id.equals(e.elementId)
                && e.actions != null
                && Arrays.asList(e.actions).contains("CLICK")) {
              request.type = "CLICK_ELEMENT";
              request.elementId = id;
              break;
            }
        }
        break;
      default:
        throw new IOException("UNSUPPORTED_ACTION");
    }
    if (target == null
        && Arrays.asList("TAP", "LONG_PRESS", "SWIPE").contains(request.type)
        && !Boolean.FALSE.equals(AgentCore.screenChanged(before.observation, current.observation)))
      throw new IOException("STALE_OBSERVATION");
    return request;
  }

  private void execute(String goal, int startId) {
    boolean bound = false;
    String phase = "connect", answer = null;
    int finalMessage = R.string.prompt_failed;
    JSONObject receipt = new JSONObject();
    ServiceConnection connection =
        new ServiceConnection() {
          public void onServiceConnected(ComponentName name, IBinder binder) {
            bridge = IAutomationBridge.Stub.asInterface(binder);
          }

          public void onServiceDisconnected(ComponentName name) {
            bridge = null;
            cancelled = true;
          }
        };
    try {
      bound =
          bindService(
              new Intent()
                  .setComponent(
                      new ComponentName(
                          "com.causalityflinger.bridge",
                          "com.causalityflinger.bridge.AutomationBridgeService")),
              connection,
              BIND_AUTO_CREATE);
      long end = SystemClock.elapsedRealtime() + 10000;
      while (bridge == null && SystemClock.elapsedRealtime() < end) {
        check();
        Thread.sleep(40);
      }
      if (bridge == null) throw new IOException("UNAVAILABLE");
      ForegroundState foreground = null;
      end = SystemClock.elapsedRealtime() + 7000;
      while (SystemClock.elapsedRealtime() < end) {
        check();
        try {
          ForegroundState f = bridge.getForegroundState();
          if (!getPackageName().equals(f.packageName)) {
            foreground = f;
            break;
          }
        } catch (Exception ignored) {
        }
        Thread.sleep(100);
      }
      if (foreground == null) {
        finalMessage = R.string.prompt_no_target;
        throw new IOException("NO_TARGET");
      }
      String target = foreground.packageName;
      Thread.sleep(350);
      check();
      phase = "session";
      session = "prompt-" + UUID.randomUUID();
      SessionRequest open = new SessionRequest();
      open.requestId = "open-" + session;
      open.sessionId = session;
      open.taskId = "task-" + session;
      open.allowedPackages = new String[] {target};
      open.timeoutMs = 240000;
      Reply ready = new Reply();
      bridge.openSession(open, ready);
      await(ready);
      SettingsRepository settings = new SettingsRepository(this);
      if (!settings.ready(this)) throw new IOException("BACKEND_NOT_CONFIGURED");
      inference =
          "litert_lm".equals(settings.backend())
              ? new LocalDecisionBackend(this, true)
              : "llama_cpp".equals(settings.backend())
                  ? new LocalDecisionBackend(this)
                  : new CloudDecisionBackend(settings);
      boolean vision = inference.supportsImages();
      if (!vision && !bridge.getProtocolInfo().accessibilityConnected)
        throw new IOException("ACCESSIBILITY_UNAVAILABLE");
      receipt
          .put("backend", inference.id())
          .put("model", inference.modelId())
          .put("agent_core", AgentCore.VERSION)
          .put("input_mode", vision ? "image_and_accessibility" : "accessibility_text_only");
      JSONArray history = new JSONArray(),
          steps = new JSONArray(),
          promptEvidence = new JSONArray();
      receipt
          .put("steps", steps)
          .put("prompt_evidence", promptEvidence)
          .put("action_count", 0)
          .put("injected_events", 0);
      ArrayList<byte[]> images = new ArrayList<>();
      ArrayList<Integer> capturedAt = new ArrayList<>();
      Frame priorAction = null;
      JSONObject priorResult = null, priorHistory = null, feedback = new JSONObject();
      int events = 0;
      boolean modelDone = false;
      for (int step = 0; step <= 8; step++) {
        phase = "observe_" + step;
        status(R.string.prompt_observing, true);
        Frame before = frame(target, vision);
        if (priorAction != null) {
          Boolean changed = AgentCore.screenChanged(priorAction.observation, before.observation);
          if (changed != null) {
            priorHistory.put("visible_content_changed", changed);
            priorResult.put("visible_content_changed", changed);
            feedback.put("previous_visible_content_changed", changed);
          }
          priorAction = null;
        }
        if (vision) {
          images.add(before.pixels);
          capturedAt.add(step);
          while (images.size() > AgentCore.SCREEN_LIMIT) {
            images.remove(0);
            capturedAt.remove(0);
          }
          if ("SCREENSHOT_ONLY".equals(before.snapshot.consistency))
            feedback.put("observation_mode", "screenshot_only").put("use_screen_coordinates", true);
        }
        ArrayList<Integer> ages = new ArrayList<>();
        for (int frameStep : capturedAt) ages.add(step - frameStep);
        phase = "inference_" + step;
        status(R.string.prompt_working, true);
        JSONObject compiled =
            AgentObservation.compile(goal, before.observation, history, feedback, before.image);
        JSONObject evidence = scrollPromptEvidence(compiled, step);
        promptEvidence.put(evidence);
        StepDecision choice;
        try {
          choice = inference.inferShared(compiled, images, ages, deadline, () -> cancelled);
        } catch (IllegalArgumentException | org.json.JSONException invalid) {
          evidence.put("decision_error", "INVALID_DECISION");
          feedback = rejected(history, "INVALID_DECISION");
          continue;
        } catch (IOException error) {
          if (!"INVALID_DECISION".equals(error.getMessage())) throw error;
          evidence.put("decision_error", "INVALID_DECISION");
          feedback = rejected(history, "INVALID_DECISION");
          continue;
        }
        check();
        evidence.put("model_action", choice.action).put("model_termination", choice.termination);
        if (!choice.termination.isEmpty()) {
          receipt
              .put("termination", choice.termination)
              .put("final_completion_id", choice.completionId)
              .put("final_observation_id", before.snapshot.observationId);
          if ("model_infeasible".equals(choice.termination))
            throw new IOException("UNSUPPORTED_GOAL");
          if ("model_answer".equals(choice.termination))
            answer = choice.nativeAction.getString("text");
          modelDone = true;
          break;
        }
        if (step == 8) throw new IOException("STEP_LIMIT");
        JSONObject stepRecord =
            new JSONObject()
                .put("completion_id", choice.completionId)
                .put("observation_id", before.snapshot.observationId)
                .put("element_id", choice.elementId)
                .put("action", choice.action)
                .put("inference", choice.usage)
                .put("screen_count", images.size())
                .put("prompt_step", step)
                .put("direction", choice.nativeAction.optString("direction"))
                .put("target_index", choice.nativeAction.optInt("index", -1));
        JSONObject historyRecord = choice.history;
        Frame execution = before;
        if (!"wait".equals(choice.action)) {
          phase = "revalidate_" + step;
          try {
            execution = frame(target, vision);
            ActionRequest action = toBridgeAction(choice, before, execution, step);
            phase = "execute_" + step;
            status(R.string.prompt_executing, true);
            Reply result = new Reply();
            check();
            bridge.submitAction(action, result);
            await(result);
            if (result.action == null || !"COMPLETED".equals(result.action.state))
              throw new IOException(
                  result.action == null ? "UNAVAILABLE" : result.action.errorCode);
            events += result.action.injectedEvents;
            stepRecord
                .put("action_id", action.actionId)
                .put("bridge_action", action.type)
                .put("state", result.action.state)
                .put("injected_events", result.action.injectedEvents);
            choice
                .usage
                .put("model_observation_id", before.snapshot.observationId)
                .put("execution_observation_id", execution.snapshot.observationId)
                .put("semantic_observation_revalidated", true);
          } catch (IllegalArgumentException rejected) {
            feedback = rejected(history, rejected.getMessage());
            continue;
          } catch (IOException error) {
            if (!Arrays.asList(
                    "STALE_OBSERVATION", "STALE_ELEMENT", "TARGET_CHANGED", "SCROLL_UNAVAILABLE")
                .contains(error.getMessage())) throw error;
            feedback = rejected(history, error.getMessage());
            continue;
          }
        } else stepRecord.put("state", "COMPLETED").put("injected_events", 0);
        steps.put(stepRecord);
        receipt.put("action_count", steps.length()).put("injected_events", events);
        history.put(historyRecord);
        priorAction = execution;
        priorHistory = historyRecord;
        priorResult = stepRecord;
        feedback = new JSONObject();
        Thread.sleep("wait".equals(choice.action) ? 1000 : 800);
        check();
      }
      if (!modelDone) throw new IOException("STEP_LIMIT");
      receipt
          .put("state", "COMPLETED")
          .put("model", inference.modelId())
          .put("target_package", target)
          .put("steps", steps)
          .put("action_count", steps.length())
          .put("injected_events", events)
          .put("model_reported_goal_complete", true)
          .put("goal_verified", false);
      finalMessage = R.string.prompt_completed;
    } catch (Exception error) {
      try {
        receipt
            .put("state", cancelled ? "CANCELLED" : "FAILED")
            .put("phase", phase)
            .put("error_type", error.getClass().getSimpleName());
        String message = error.getMessage();
        if (message != null && message.matches("[A-Z][A-Z0-9_]{1,63}"))
          receipt.put("error_code", message);
      } catch (Exception ignored) {
      }
      if (cancelled) finalMessage = R.string.prompt_cancelled;
    } finally {
      DecisionBackend backend = inference;
      if (backend != null)
        try {
          backend.close();
        } catch (Exception ignored) {
        }
      inference = null;
      IAutomationBridge current = bridge;
      String id = session;
      if (current != null && id != null)
        try {
          Reply closed = new Reply();
          current.closeSession(id, closed);
          closed.done.await(5, TimeUnit.SECONDS);
        } catch (Exception ignored) {
        }
      if (bound) unbindService(connection);
      bridge = null;
      session = null;
      running = false;
      try {
        receipt.put("ended_elapsed_ms", SystemClock.elapsedRealtime());
        getSharedPreferences(PromptActivity.PREFS, 0)
            .edit()
            .putString("last_result", receipt.toString())
            .apply();
      } catch (Exception ignored) {
      }
      Intent result =
          answer != null && !answer.trim().isEmpty() && finalMessage == R.string.prompt_completed
              ? PromptOverlayService.answerIntent(this, answer)
              : null;
      if (result != null) {
        try {
          startForegroundService(result);
        } catch (IllegalStateException | SecurityException unavailable) {
          android.util.Log.i(
              "PromptExecutionService", "Answer available from notification", unavailable);
        }
      }
      stopForeground(STOP_FOREGROUND_DETACH);
      status(finalMessage, false);
      if (result != null) {
        PendingIntent reopen =
            PendingIntent.getForegroundService(
                this, 2, result, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        getSystemService(NotificationManager.class)
            .notify(
                NOTICE,
                Notification.Builder.recoverBuilder(this, notification(finalMessage, false))
                    .setContentText(answer)
                    .setStyle(new Notification.BigTextStyle().bigText(answer))
                    .setVisibility(Notification.VISIBILITY_PRIVATE)
                    .setContentIntent(reopen)
                    .build());
      }
      stopSelf(startId);
    }
  }

  private static JSONObject scrollPromptEvidence(JSONObject compiled, int step)
      throws org.json.JSONException {
    // Record only control capabilities and outcome flags from the actual model prompt.
    JSONObject user = new JSONObject(compiled.getString("user"));
    JSONArray elements = user.getJSONArray("elements"), scrolls = new JSONArray();
    for (int i = 0; i < elements.length(); i++) {
      JSONObject element = elements.getJSONObject(i);
      if (element.has("scroll_directions"))
        scrolls.put(
            new JSONObject()
                .put("index", element.getInt("index"))
                .put("directions", element.getJSONArray("scroll_directions")));
    }
    JSONObject evidence = new JSONObject().put("step", step).put("scroll_containers", scrolls);
    JSONArray prior = user.getJSONArray("previous_actions");
    if (prior.length() > 0) {
      JSONObject last = prior.getJSONObject(prior.length() - 1);
      JSONObject action = new JSONObject().put("action_type", last.optString("action_type"));
      for (String key : Arrays.asList("index", "direction", "visible_content_changed"))
        if (last.has(key)) action.put(key, last.get(key));
      evidence.put("previous_action", action);
    }
    JSONObject feedback = user.getJSONObject("feedback");
    if (feedback.has("previous_visible_content_changed"))
      evidence.put(
          "previous_visible_content_changed",
          feedback.getBoolean("previous_visible_content_changed"));
    return evidence;
  }

  private static JSONObject rejected(JSONArray history, String error)
      throws org.json.JSONException {
    history.put(new JSONObject().put("action_type", "rejected").put("error", error));
    return new JSONObject().put("previous_action_executed", false).put("error", error);
  }

  @Override
  public void onDestroy() {
    cancelled = true;
    DecisionBackend backend = inference;
    if (backend != null) backend.cancel();
    closeAsync();
    executor.shutdownNow();
    running = false;
    super.onDestroy();
  }
}
