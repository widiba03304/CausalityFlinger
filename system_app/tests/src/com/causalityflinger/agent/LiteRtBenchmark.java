package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.os.*;
import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;

/** Synthetic read-only inference A/B. No Bridge connection and no input events. */
public final class LiteRtBenchmark extends Instrumentation {
  private String variant;
  private int repeats;

  @Override
  public void onCreate(Bundle args) {
    super.onCreate(args);
    variant = args.getString("variant", "baseline");
    repeats = Math.max(1, Math.min(5, args.getInt("repeats", 2)));
    start();
  }

  private void save(JSONObject report) throws Exception {
    File dir = new File(getTargetContext().getFilesDir(), "litert-optimization");
    dir.mkdirs();
    File temp = new File(dir, variant + ".part");
    try (FileOutputStream out = new FileOutputStream(temp)) {
      out.write(report.toString(2).getBytes(StandardCharsets.UTF_8));
    }
    if (!temp.renameTo(new File(dir, variant + ".json")))
      throw new IOException("REPORT_WRITE_FAILED");
  }

  private static UiObservation screen(int test) {
    UiObservation o = LocalBackendTests.observation();
    if (test == 1 || test == 2) {
      o.elements[0].text = "2 minutes";
      o.elements[0].checked = test == 1;
      o.elements[1].text = "10 minutes";
      o.elements[1].checked = test == 2;
      o.elements[3].parentId = "";
      o.elements[3].text = "Screen timeout";
    }
    if (test == 3) {
      o.elements[0].text = "Brightness level";
      o.elements[1].text = "Screen timeout";
      o.elements[3].parentId = "";
      o.elements[3].text = "Display";
      o.elements[3].resourceId = "android:id/action_bar_title";
      o.elements[3].className = "android.widget.TextView";
    }
    return o;
  }

  @Override
  public void onStart() {
    Bundle result = new Bundle();
    JSONObject report = new JSONObject();
    LocalDecisionBackend backend = null;
    try {
      if (!variant.matches(
          "baseline|compact|mtp|cpu|fast|fast_mtp|fast_cpu|fast_reverse|fast_think"))
        throw new IOException("INVALID_VARIANT");
      boolean reverse = variant.endsWith("reverse");
      LocalInferenceOptions options =
          new LocalInferenceOptions(
              !"baseline".equals(variant),
              variant.endsWith("mtp"),
              variant.endsWith("cpu") ? "CPU" : "GPU",
              !variant.startsWith("fast"),
              variant.endsWith("think") ? 32 : 0);
      JSONArray rows = new JSONArray(), raw = new JSONArray();
      report
          .put("variant", variant)
          .put("options", options.json())
          .put("status", "running")
          .put("cases", rows)
          .put("synthetic_fixture_responses", raw)
          .put("input_events", 0);
      backend = new LocalDecisionBackend(getTargetContext(), true, raw::put, options);
      save(report);
      StepDecision warmup =
          backend.infer(
              null,
              0,
              0,
              screen(reverse ? 3 : 0),
              "디스플레이 설정을 열어줘.",
              new JSONArray(),
              SystemClock.elapsedRealtime() + 180000,
              () -> false);
      boolean warmupCorrect =
          reverse
              ? "DONE".equals(warmup.action)
              : "CLICK_ELEMENT".equals(warmup.action) && "real-1".equals(warmup.elementId);
      report
          .put("warmup_correct", warmupCorrect)
          .put("fixture_version", 2)
          .put(
              "warmup",
              new JSONObject()
                  .put("action", warmup.action)
                  .put("element_id", warmup.elementId)
                  .put("usage", warmup.usage));
      save(report);
      int correct = 0, total = 0;
      for (int repeat = 0; repeat < repeats; repeat++)
        for (int index = 0; index < 4; index++) {
          int test = reverse ? 3 - index : index;
          String goal = test == 1 || test == 2 ? "화면 꺼짐 시간을 2분으로 바꿔줘." : "디스플레이 설정을 열어줘.";
          String expected = test == 1 || test == 3 ? "DONE" : "CLICK_ELEMENT",
              id = test == 0 ? "real-1" : test == 2 ? "real-0" : "";
          long start = SystemClock.elapsedRealtime();
          StepDecision decision =
              backend.infer(
                  null, 0, 0, screen(test), goal, new JSONArray(), start + 45000, () -> false);
          boolean match = expected.equals(decision.action) && id.equals(decision.elementId);
          if (match) correct++;
          total++;
          if (decision.usage.getBoolean("internet_granted")
              || decision.usage.getBoolean("input_granted")
              || decision.usage.getInt("uid") == android.os.Process.myUid())
            throw new IOException("ISOLATION_FAILED");
          if (!options.backend.equals(decision.usage.getString("configured_backend")))
            throw new IOException("BACKEND_MISMATCH");
          if ("GPU".equals(options.backend)
              && !decision.usage.getJSONObject("runtime").getBoolean("gpu_device_open"))
            throw new IOException("GPU_NOT_USED");
          rows.put(
              new JSONObject()
                  .put("repeat", repeat)
                  .put("case", test)
                  .put("correct", match)
                  .put("expected_action", expected)
                  .put("expected_element", id)
                  .put("action", decision.action)
                  .put("element_id", decision.elementId)
                  .put("wall_ms", SystemClock.elapsedRealtime() - start)
                  .put("usage", decision.usage)
                  .put(
                      "synthetic_input",
                      new LocalPrompt(screen(test), goal, new JSONArray()).compactUser()));
          report.put("correct", correct).put("total", total);
          save(report);
        }
      report.put("status", correct == total && warmupCorrect ? "passed" : "quality_failed");
      result.putString("status", correct == total && warmupCorrect ? "passed" : "quality_failed");
    } catch (Throwable failure) {
      try {
        report.put("status", "failed").put("error_type", failure.getClass().getSimpleName());
        String code = failure.getMessage();
        if (code != null && code.matches("[A-Z][A-Z0-9_]+")) report.put("error_code", code);
      } catch (Exception ignored) {
      }
      result.putString("status", "failed");
    } finally {
      if (backend != null) backend.close();
    }
    try {
      save(report);
    } catch (Exception ignored) {
    }
    finish(android.app.Activity.RESULT_OK, result);
  }
}
