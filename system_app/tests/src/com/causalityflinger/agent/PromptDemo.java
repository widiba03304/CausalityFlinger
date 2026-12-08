package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.app.UiAutomation;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.os.*;
import android.view.accessibility.AccessibilityNodeInfo;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/**
 * End-to-end test: real power key -> prompt UI -> user submit -> real model -> Bridge -> Settings.
 */
public final class PromptDemo extends Instrumentation {
  private static final int FLAGS = UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES;
  private boolean observeAnswer;
  private String goal, expected, expectedAnswer, expectedTitle;
  private int proxy, minActions;
  private long expectedTimeout;

  @Override
  public void onCreate(Bundle args) {
    super.onCreate(args);
    goal = args.getString("goal", "설정에서 화면 꺼짐 시간을 2분으로 바꿔줘.");
    expected = args.getString("expected", "2 minutes");
    expectedAnswer = args.getString("expected_answer");
    expectedTitle = args.getString("expected_title");
    observeAnswer = "true".equals(args.getString("observe_answer"));
    proxy = Integer.parseInt(args.getString("proxy_port", "18888"));
    minActions = Integer.parseInt(args.getString("min_actions", "3"));
    expectedTimeout = Long.parseLong(args.getString("expected_timeout", "120000"));
    if (minActions < 0 || minActions > 8) throw new IllegalArgumentException();
    start();
  }

  private void shell(String command) throws Exception {
    try (InputStream in =
        new ParcelFileDescriptor.AutoCloseInputStream(
            getUiAutomation(FLAGS).executeShellCommand(command))) {
      byte[] b = new byte[1024];
      while (in.read(b) != -1) {}
    }
  }

  private AccessibilityNodeInfo id(String resource) throws Exception {
    long end = SystemClock.uptimeMillis() + 7000;
    do {
      AccessibilityNodeInfo root = getUiAutomation(FLAGS).getRootInActiveWindow();
      if (root != null) {
        java.util.List<AccessibilityNodeInfo> nodes =
            root.findAccessibilityNodeInfosByViewId("com.causalityflinger.agent:id/" + resource);
        if (!nodes.isEmpty()) return nodes.get(0);
      }
      SystemClock.sleep(40);
    } while (SystemClock.uptimeMillis() < end);
    throw new IOException("Prompt control missing");
  }

  private void visibleModal() throws Exception {
    long end = SystemClock.uptimeMillis() + 10000;
    while (SystemClock.uptimeMillis() < end) {
      Rect bounds = new Rect();
      id("prompt_panel").getBoundsInScreen(bounds);
      Bitmap screen = getUiAutomation(FLAGS).takeScreenshot();
      if (screen != null) {
        int x = Math.min(screen.getWidth() - 1, Math.max(0, bounds.left + bounds.width() * 3 / 4)),
            y = Math.min(screen.getHeight() - 1, Math.max(0, bounds.top + bounds.height() / 2));
        int pixel = screen.getPixel(x, y);
        screen.recycle();
        if (android.graphics.Color.red(pixel) < 80
            && android.graphics.Color.green(pixel) < 90
            && android.graphics.Color.blue(pixel) > android.graphics.Color.red(pixel) + 5) return;
      }
      SystemClock.sleep(100);
    }
    throw new IOException("Prompt did not become visible");
  }

  private boolean matchesSettingsScreen(AccessibilityNodeInfo root, JSONObject receipt) {
    if (root == null
        || !"com.android.settings"
            .contentEquals(root.getPackageName() == null ? "" : root.getPackageName()))
      return false;
    if (expectedTitle == null) {
      for (AccessibilityNodeInfo node : root.findAccessibilityNodeInfosByText(expected))
        if (node.getText() != null && expected.contentEquals(node.getText())) return true;
      return false;
    }
    if (!"model_complete".equals(receipt.optString("termination"))) return false;
    for (String id :
        new String[] {
          "com.android.settings:id/collapsing_toolbar",
          "android:id/action_bar_title",
          "com.android.settings:id/action_bar_title"
        }) {
      for (AccessibilityNodeInfo node : root.findAccessibilityNodeInfosByViewId(id)) {
        CharSequence title = node.getText();
        if (title == null || title.length() == 0) title = node.getContentDescription();
        if (node.isVisibleToUser() && title != null && expectedTitle.contentEquals(title))
          return true;
      }
    }
    return false;
  }

  @Override
  public void onStart() {
    Bundle result = new Bundle();
    String phase = "prepare";
    String initialReceipt =
        getTargetContext()
            .getSharedPreferences(PromptActivity.PREFS, 0)
            .getString("last_result", "");
    java.net.ProxySelector previousProxy =
        proxy == 0 ? java.net.ProxySelector.getDefault() : DemoCredentialConfig.proxyForDemo(proxy);
    try {
      android.accessibilityservice.AccessibilityServiceInfo info =
          getUiAutomation(FLAGS).getServiceInfo();
      info.flags |= android.accessibilityservice.AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;
      getUiAutomation(FLAGS).setServiceInfo(info);
      Context context = getTargetContext();
      String previous =
          context.getSharedPreferences(PromptActivity.PREFS, 0).getString("last_result", "");
      shell("am start -S -W -a android.settings.SETTINGS");
      SystemClock.sleep(600);
      phase = "double_power";
      shell("input keyevent 26 26");
      SystemClock.sleep(450);
      // On the fresh, non-secure development phone, the first power press may engage swipe
      // keyguard.
      // Dismiss the same non-secure keyguard as preparation; never bypass a PIN/password lock.
      shell("wm dismiss-keyguard");
      id("prompt_input");
      visibleModal();
      phase = "submit";
      SystemClock.sleep(1200);
      Bundle text = new Bundle();
      for (int length = 1; length <= goal.length(); length++) {
        text.putCharSequence(
            AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, goal.substring(0, length));
        if (!id("prompt_input").performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, text))
          throw new IOException("Prompt input failed");
        SystemClock.sleep(55);
      }
      SystemClock.sleep(700);
      if (!id("prompt_send").performAction(AccessibilityNodeInfo.ACTION_CLICK))
        throw new IOException("Prompt submit failed");
      phase = "runtime";
      long end = SystemClock.elapsedRealtime() + 260000;
      JSONObject receipt = null;
      while (SystemClock.elapsedRealtime() < end) {
        String current =
            context.getSharedPreferences(PromptActivity.PREFS, 0).getString("last_result", "");
        if (!current.isEmpty() && !current.equals(previous)) {
          receipt = new JSONObject(current);
          break;
        }
        SystemClock.sleep(150);
      }
      if (receipt == null || !"COMPLETED".equals(receipt.optString("state")))
        throw new IOException("Runtime did not complete");
      phase = "verify";
      boolean found = false;
      String observedAnswer = null;
      end = SystemClock.uptimeMillis() + 5000;
      if (observeAnswer || expectedAnswer != null) {
        if (!"model_answer".equals(receipt.optString("termination")))
          throw new IOException("Runtime did not return an answer");
        AccessibilityNodeInfo answer = id("prompt_answer");
        observedAnswer = answer.getText() == null ? "" : answer.getText().toString();
        found =
            answer.isVisibleToUser()
                && !observedAnswer.trim().isEmpty()
                && (expectedAnswer == null || expectedAnswer.equals(observedAnswer));
      } else {
        do {
          found = matchesSettingsScreen(getUiAutomation(FLAGS).getRootInActiveWindow(), receipt);
          if (found) break;
          SystemClock.sleep(60);
        } while (SystemClock.uptimeMillis() < end);
      }
      if (!found
          || (expectedTimeout >= 0
              && android.provider.Settings.System.getLong(
                      context.getContentResolver(), "screen_off_timeout", -1)
                  != expectedTimeout)
          || receipt.optInt("action_count") < minActions)
        throw new IOException("Expected screen missing");
      receipt
          .put("test_expected_timeout", expectedTimeout)
          .put("entry", "real power double press and prompt submit");
      if (observeAnswer)
        receipt
            .put("test_observed_answer", observedAnswer)
            .put("test_answer_overlay_verified", true);
      else receipt.put("test_goal_verified", true).put("test_expected_ui", expected);
      if (expectedAnswer != null)
        receipt.put("test_expected_ui", expectedAnswer).put("test_answer_overlay_verified", true);
      if (expectedTitle != null)
        receipt.put("test_expected_ui", expectedTitle).put("test_settings_title_verified", true);
      File directory = new File(context.getFilesDir(), "power-prompt");
      directory.mkdirs();
      try (FileOutputStream output = new FileOutputStream(new File(directory, "result.json"))) {
        output.write(receipt.toString(2).getBytes(StandardCharsets.UTF_8));
      }
      SystemClock.sleep(1500);
      result.putString("status", "passed");
      result.putBoolean(observeAnswer ? "answer_overlay_verified" : "goal_verified", true);
    } catch (Exception error) {
      if (PromptExecutionService.isRunning()) {
        getTargetContext()
            .startService(
                new android.content.Intent(getTargetContext(), PromptExecutionService.class)
                    .setAction(PromptExecutionService.STOP));
        long stopped = SystemClock.elapsedRealtime() + 5000;
        while (PromptExecutionService.isRunning() && SystemClock.elapsedRealtime() < stopped)
          SystemClock.sleep(100);
      }
      String last =
          getTargetContext()
              .getSharedPreferences(PromptActivity.PREFS, 0)
              .getString("last_result", "");
      if (last.equals(initialReceipt)) result.putBoolean("no_fresh_runtime_receipt", true);
      result.putString("status", "failed");
      result.putString("phase", phase);
      result.putString("error_type", error.getClass().getSimpleName());
      String message = error.getMessage();
      if (message != null
          && message.matches(
              "Prompt (?:control missing|input failed|submit failed)|Runtime did not"
                  + " complete|Runtime did not return an answer|Expected screen missing"))
        result.putString("error", message);
      if (error.getStackTrace().length > 0)
        result.putString("error_location", error.getStackTrace()[0].toString());
    }
    java.net.ProxySelector.setDefault(previousProxy);
    finish(android.app.Activity.RESULT_OK, result);
  }
}
