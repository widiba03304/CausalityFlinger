package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.os.*;
import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;

/** Read-only synthetic ablations. Never connects to Bridge or injects input. */
public final class NavigationDiagnosis extends Instrumentation {
  @Override
  public void onCreate(Bundle args) {
    super.onCreate(args);
    start();
  }

  private void save(JSONObject report) throws Exception {
    File directory = new File(getTargetContext().getFilesDir(), "navigation-diagnosis");
    directory.mkdirs();
    File temp = new File(directory, "report.part");
    try (FileOutputStream out = new FileOutputStream(temp)) {
      out.write(report.toString(2).getBytes(StandardCharsets.UTF_8));
    }
    if (!temp.renameTo(new File(directory, "report.json")))
      throw new IOException("REPORT_WRITE_FAILED");
  }

  private static UiObservation fixture(int index) {
    UiObservation o = LocalBackendTests.scrollObservation(true, true);
    if (index == 0) o.elements[4].actions = new String[] {"SCROLL_FORWARD"};
    if (index == 1 || index == 2 || index == 3) {
      o.elements[0].text = "System";
    }
    if (index == 4) {
      o.elements[0].text = "System";
    }
    if (index == 5) {
      o.elements[0].text = "Accessibility";
    }
    if (index == 6) {
      o.elements[0].text = "Accessibility Menu";
      o.elements[1].text = "TalkBack";
      o.elements[3].parentId = "";
      o.elements[3].text = "Accessibility";
      o.elements[3].resourceId = "android:id/action_bar_title";
    }
    if (index == 7) {
      o.elements[0].text = "2 minutes";
      o.elements[0].checked = true;
      o.elements[1].text = "10 minutes";
      o.elements[2].enabled = true;
      o.elements[2].text = "Navigate up";
      o.elements[3].parentId = "";
      o.elements[3].text = "Screen timeout";
      o.elements[3].resourceId = "android:id/action_bar_title";
    }
    return o;
  }

  @Override
  public void onStart() {
    JSONObject report = new JSONObject();
    Bundle result = new Bundle();
    int correct = 0, total = 0;
    String[] names = {
      "missing_system",
      "visible_system_no_history",
      "visible_system_after_scroll",
      "visible_system_simple_goal",
      "missing_accessibility_compound",
      "visible_accessibility_compound",
      "page_already_open",
      "completed_first_subgoal"
    };
    String[] goals = {
      "Find and open System in Settings. Scroll to find it if it is not visible.",
      "Find and open System in Settings. Scroll to find it if it is not visible.",
      "Find and open System in Settings. Scroll to find it if it is not visible.",
      "Open System.",
      "Accessibility > Audio adjustment > Mono audio: turn Mono audio on.",
      "Accessibility > Audio adjustment > Mono audio: turn Mono audio on.",
      "Open Accessibility.",
      "Set screen timeout to 2 minutes, then return to main Settings and enable Battery percentage."
    };
    try {
      JSONArray rows = new JSONArray();
      report
          .put("status", "running")
          .put("cases", rows)
          .put("input_events", 0)
          .put("fixture_version", 1);
      save(report);
      for (int variant = 0; variant < 3; variant++) {
        LocalInferenceOptions options =
            new LocalInferenceOptions(true, false, "GPU", variant == 1, variant == 2 ? 32 : 0);
        JSONArray raw = new JSONArray();
        LocalDecisionBackend backend =
            new LocalDecisionBackend(getTargetContext(), true, raw::put, options);
        try {
          for (int test = 0; test < names.length; test++) {
            UiObservation o = fixture(test);
            JSONArray history = new JSONArray();
            if (test == 2)
              history.put(
                  new JSONObject()
                      .put("action", "SCROLL_DOWN")
                      .put("label", "SCROLL_DOWN")
                      .put("visible_content_changed", true));
            if (test == 7)
              history.put(
                  new JSONObject().put("action", "CLICK_ELEMENT").put("label", "2 minutes"));
            String expected =
                test == 0 || test == 4 ? "SCROLL_DOWN" : test == 6 ? "DONE" : "CLICK_ELEMENT";
            String target =
                test == 0 || test == 4
                    ? "real-list"
                    : test == 6 ? "" : test == 7 ? "real-2" : "real-0";
            JSONObject row =
                new JSONObject()
                    .put(
                        "variant",
                        variant == 0 ? "production" : variant == 1 ? "constrained" : "thinking32")
                    .put("options", options.json())
                    .put("case", names[test])
                    .put("expected_action", expected)
                    .put("expected_element", target)
                    .put("synthetic_user", new LocalPrompt(o, goals[test], history).compactUser());
            long began = SystemClock.elapsedRealtime();
            int firstRaw = raw.length();
            try {
              StepDecision choice =
                  backend.infer(null, 0, 0, o, goals[test], history, began + 90000, () -> false);
              boolean match = expected.equals(choice.action) && target.equals(choice.elementId);
              row.put("action", choice.action)
                  .put("element_id", choice.elementId)
                  .put("correct", match)
                  .put("usage", choice.usage);
              if (match) correct++;
              if (choice.usage.getBoolean("internet_granted")
                  || choice.usage.getBoolean("input_granted")
                  || !choice.usage.getJSONObject("runtime").getBoolean("gpu_device_open"))
                throw new IOException("ISOLATION_FAILED");
            } catch (Exception failure) {
              row.put("correct", false).put("error_type", failure.getClass().getSimpleName());
              String code = failure.getMessage();
              if (code != null && code.matches("[A-Z][A-Z0-9_]{1,63}")) row.put("error_code", code);
            }
            JSONArray responses = new JSONArray();
            for (int i = firstRaw; i < raw.length(); i++) responses.put(raw.getString(i));
            row.put("raw_responses", responses)
                .put("wall_ms", SystemClock.elapsedRealtime() - began);
            rows.put(row);
            total++;
            report.put("correct", correct).put("total", total);
            save(report);
          }
        } finally {
          backend.close();
        }
      }
      report.put("status", correct == total ? "passed" : "complete_with_quality_failures");
      result.putString("status", report.getString("status"));
    } catch (Exception failure) {
      try {
        report.put("status", "failed").put("error_type", failure.getClass().getSimpleName());
      } catch (Exception ignored) {
      }
      result.putString("status", "failed");
    }
    try {
      save(report);
    } catch (Exception ignored) {
    }
    finish(android.app.Activity.RESULT_OK, result);
  }
}
