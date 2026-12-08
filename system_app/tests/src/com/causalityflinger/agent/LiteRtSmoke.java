package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.content.*;
import android.os.*;
import com.causalityflinger.agent.local.ILocalLlama;
import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import org.json.*;

/** Real Gemma 4 GPU decisions with no input injection; import is app-private and hash checked. */
public final class LiteRtSmoke extends Instrumentation {
  private String mode;

  private JSONObject ready(Context context) throws Exception {
    String expectedHash = new LocalModelRepository(context, true).identity();
    CountDownLatch connected = new CountDownLatch(1);
    ILocalLlama[] remote = {null};
    ServiceConnection connection =
        new ServiceConnection() {
          public void onServiceConnected(ComponentName name, IBinder binder) {
            remote[0] = ILocalLlama.Stub.asInterface(binder);
            connected.countDown();
          }

          public void onServiceDisconnected(ComponentName name) {
            remote[0] = null;
          }
        };
    context.startForegroundService(LiteRtService.bindingIntent(context));
    if (!context.bindService(
        LiteRtService.bindingIntent(context), connection, Context.BIND_AUTO_CREATE))
      throw new IOException("RUNTIME_UNAVAILABLE");
    try {
      if (!connected.await(12, TimeUnit.SECONDS) || remote[0] == null)
        throw new IOException("RUNTIME_UNAVAILABLE");
      long deadline = SystemClock.elapsedRealtime() + 230000;
      do {
        JSONObject state = new JSONObject(remote[0].capabilities());
        if ("FAILED".equals(state.optString("preparation_state")))
          throw new IOException("MODEL_PREPARE_FAILED");
        if (state.optBoolean("resident_service_started")
            && state.optBoolean("model_loaded")
            && "READY".equals(state.optString("preparation_state"))
            && expectedHash.equals(state.optString("model_sha256"))) {
          if (state.getBoolean("internet_granted") || state.getBoolean("input_granted"))
            throw new IOException("ISOLATION_FAILED");
          return state;
        }
        SystemClock.sleep(50);
      } while (SystemClock.elapsedRealtime() < deadline);
      throw new IOException("MODEL_PREPARE_TIMEOUT");
    } finally {
      context.unbindService(connection);
    }
  }

  @Override
  public void onCreate(Bundle args) {
    super.onCreate(args);
    mode = args.getString("mode", "probe");
    start();
  }

  @Override
  public void onStart() {
    Bundle result = new Bundle();
    Context context = getTargetContext();
    JSONObject report = new JSONObject();
    LocalDecisionBackend backend = null;
    try {
      LocalModelRepository models = new LocalModelRepository(context, true);
      if ("import".equals(mode) || "import-keep-selection".equals(mode)) {
        GemmaModel previous = GemmaModel.find(models.identity());
        File source = new File(context.getCacheDir(), "import-model.litertlm");
        try (InputStream input = new FileInputStream(source)) {
          models.importModel(input, null);
        } finally {
          source.delete();
        }
        report.put("imported_sha256", models.identity());
        if ("import-keep-selection".equals(mode) && previous != null) models.selectGemma(previous);
        new SettingsRepository(context).selectBackend("litert_lm");
        LiteRtService.startIfSelected(context);
        report.put("model_sha256", models.identity());
      } else if ("ready".equals(mode)) {
        report.put("prepared", ready(context));
      } else if ("startup".equals(mode)) {
        JSONObject state = ready(context);
        report.put("before_any_inference", state);
        if (state.getJSONObject("runtime").length() != 0 || state.getInt("model_load_count") != 1)
          throw new IOException("STARTUP_DID_NOT_PRELOAD");
      } else if ("scroll".equals(mode)) {
        JSONArray raw = new JSONArray();
        report.put("synthetic_fixture_responses", raw);
        backend = new LocalDecisionBackend(context, true, raw::put);
        String goal = "Find and open System in Settings. Scroll to find it if it is not visible.";
        StepDecision down =
            backend.infer(
                null,
                0,
                0,
                LocalBackendTests.scrollObservation(true, false),
                goal,
                new JSONArray(),
                SystemClock.elapsedRealtime() + 30000,
                () -> false);
        report.put("scroll_down", decision(down));
        validate(down);
        if (!"SCROLL_DOWN".equals(down.action) || !"real-list".equals(down.elementId))
          throw new IOException("WRONG_SCROLL_DECISION");
        UiObservation found = LocalBackendTests.scrollObservation(true, true);
        found.elements[0].text = "System";
        JSONArray history =
            new JSONArray()
                .put(
                    new JSONObject()
                        .put("action", "SCROLL_DOWN")
                        .put("label", "SCROLL_DOWN")
                        .put("visible_content_changed", true));
        StepDecision click =
            backend.infer(
                null,
                0,
                0,
                found,
                goal,
                history,
                SystemClock.elapsedRealtime() + 30000,
                () -> false);
        report.put("found_click", decision(click));
        validate(click);
        if (!"CLICK_ELEMENT".equals(click.action) || !"real-0".equals(click.elementId))
          throw new IOException("WRONG_ELEMENT_AFTER_SCROLL");
        StepDecision up =
            backend.infer(
                null,
                0,
                0,
                LocalBackendTests.scrollObservation(false, true),
                "Find Battery near the top of Settings. It is above the visible items.",
                new JSONArray(),
                SystemClock.elapsedRealtime() + 30000,
                () -> false);
        report.put("scroll_up", decision(up));
        validate(up);
        if (!"SCROLL_UP".equals(up.action) || !"real-list".equals(up.elementId))
          throw new IOException("WRONG_SCROLL_UP_DECISION");
      } else if ("resident".equals(mode)) {
        JSONObject prepared = ready(context);
        report.put("prepared", prepared);
        SystemClock.sleep(500);
        backend = new LocalDecisionBackend(context, true);
        StepDecision first =
            backend.infer(
                null,
                0,
                0,
                LocalBackendTests.observation(),
                "디스플레이 설정을 열어줘.",
                new JSONArray(),
                SystemClock.elapsedRealtime() + 30000,
                () -> false);
        report.put("first_task", decision(first));
        validate(first);
        backend.close();
        backend = null;
        SystemClock.sleep(2000);
        backend = new LocalDecisionBackend(context, true);
        StepDecision second =
            backend.infer(
                null,
                0,
                0,
                LocalBackendTests.observation(),
                "디스플레이 설정을 열어줘.",
                new JSONArray(),
                SystemClock.elapsedRealtime() + 30000,
                () -> false);
        report.put("second_task", decision(second));
        validate(second);
        for (StepDecision choice : new StepDecision[] {first, second}) {
          if (!"CLICK_ELEMENT".equals(choice.action) || !"real-1".equals(choice.elementId))
            throw new IOException("WRONG_ELEMENT");
          if (choice.usage.getInt("pid") != prepared.getInt("pid")
              || !prepared
                  .getString("service_instance_id")
                  .equals(choice.usage.getString("service_instance_id"))
              || !choice.usage.getJSONObject("runtime").getBoolean("model_cache_hit")
              || choice.usage.getJSONObject("runtime").getInt("model_load_count")
                  != prepared.getInt("model_load_count"))
            throw new IOException("MODEL_RELOADED_BETWEEN_TASKS");
        }
      } else {
        JSONArray fixtureResponses = new JSONArray();
        report.put("synthetic_fixture_responses", fixtureResponses);
        backend = new LocalDecisionBackend(context, true, fixtureResponses::put);
        UiObservation observation = LocalBackendTests.observation();
        if ("cancel".equals(mode)) {
          ready(context);
          long start = SystemClock.elapsedRealtime();
          try {
            backend.infer(
                null,
                0,
                0,
                observation,
                "디스플레이 설정을 열어줘.",
                new JSONArray(),
                start + 90000,
                () -> SystemClock.elapsedRealtime() - start >= 100);
            throw new IOException("CANCEL_DID_NOT_ABORT");
          } catch (IOException expected) {
            if (!"CANCELLED".equals(expected.getMessage())) throw expected;
            report.put("cancelled", true).put("elapsed_ms", SystemClock.elapsedRealtime() - start);
          }
        } else {
          StepDecision click =
              backend.infer(
                  null,
                  0,
                  0,
                  observation,
                  "디스플레이 설정을 열어줘.",
                  new JSONArray(),
                  SystemClock.elapsedRealtime() + 230000,
                  () -> false);
          report.put("click", decision(click));
          validate(click);
          if (!"CLICK_ELEMENT".equals(click.action) || !"real-1".equals(click.elementId))
            throw new IOException("WRONG_ELEMENT");
          observation.elements[0].text = "2 minutes";
          observation.elements[0].checked = true;
          observation.elements[1].text = "10 minutes";
          observation.elements[3].parentId = "";
          observation.elements[3].visible = true;
          observation.elements[3].text = "Screen timeout";
          report.put(
              "synthetic_selected_input",
              new LocalPrompt(observation, "화면 꺼짐 시간을 2분으로 바꿔줘.", new JSONArray()).user);
          StepDecision done =
              backend.infer(
                  null,
                  0,
                  0,
                  observation,
                  "화면 꺼짐 시간을 2분으로 바꿔줘.",
                  new JSONArray(),
                  SystemClock.elapsedRealtime() + 90000,
                  () -> false);
          report.put("done", decision(done));
          validate(done);
          if (!"DONE".equals(done.action)) throw new IOException("WRONG_COMPLETION");
          if (!done.usage.getJSONObject("runtime").getBoolean("model_cache_hit")
              || done.usage.getJSONObject("runtime").getInt("model_load_count") != 1)
            throw new IOException("MODEL_RELOADED");
        }
      }
      report.put("status", "passed").put("mode", mode).put("input_events", 0);
      result.putString("status", "passed");
    } catch (Throwable failure) {
      result.putString("status", "failed");
      String code = failure.getMessage();
      try {
        report.put("status", "failed").put("error_type", failure.getClass().getSimpleName());
        if (code != null && code.matches("[A-Z][A-Z0-9_]+")) {
          report.put("error_code", code);
          result.putString("error_code", code);
        }
      } catch (Exception ignored) {
      }
    } finally {
      if (backend != null) backend.close();
    }
    try {
      File dir = new File(context.getFilesDir(), "litert-gemma4");
      dir.mkdirs();
      try (FileOutputStream out = new FileOutputStream(new File(dir, mode + ".json"))) {
        out.write(report.toString(2).getBytes(StandardCharsets.UTF_8));
      }
    } catch (Exception ignored) {
    }
    finish(android.app.Activity.RESULT_OK, result);
  }

  private static JSONObject decision(StepDecision d) throws Exception {
    return new JSONObject()
        .put("action", d.action)
        .put("element_id", d.elementId)
        .put("usage", d.usage);
  }

  private static void validate(StepDecision d) throws Exception {
    JSONObject u = d.usage;
    if (!"litert_lm".equals(u.getString("backend"))
        || !"GPU".equals(u.getString("configured_backend"))
        || !u.getJSONObject("runtime").getBoolean("gpu_device_open"))
      throw new IOException("GPU_NOT_USED");
    if (u.getBoolean("internet_granted")
        || u.getBoolean("input_granted")
        || u.getInt("uid") < 10000
        || u.getInt("uid") == android.os.Process.myUid()) throw new IOException("ISOLATION_FAILED");
  }
}
