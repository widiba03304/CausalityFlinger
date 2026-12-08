package com.causalityflinger.agent;

import android.os.Bundle;
import android.test.InstrumentationTestCase;
import android.util.Base64;
import com.causalityflinger.agent.core.AgentCore;
import com.causalityflinger.bridge.api.ForegroundState;
import com.causalityflinger.bridge.api.UiElement;
import com.causalityflinger.bridge.api.UiObservation;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;
import org.json.JSONObject;

public final class SharedAgentCoreTests extends InstrumentationTestCase {
  private static UiObservation observation(String label) {
    UiObservation snapshot = new UiObservation();
    snapshot.observationId = "observation-parity";
    snapshot.consistency = "COHERENT";
    snapshot.foreground = new ForegroundState();
    snapshot.foreground.packageName = "com.android.settings";
    snapshot.foreground.width = 1080;
    snapshot.foreground.height = 2400;
    UiElement scroll = new UiElement();
    scroll.elementId = "e-scroll";
    scroll.parentId = "";
    scroll.packageName = snapshot.foreground.packageName;
    scroll.className = "android.widget.ScrollView";
    scroll.bottom = 2050;
    scroll.top = 250;
    scroll.right = 1080;
    scroll.enabled = true;
    scroll.visible = true;
    scroll.scrollable = true;
    scroll.actions = new String[] {"SCROLL_FORWARD"};
    UiElement toggle = new UiElement();
    toggle.elementId = "e-wifi";
    toggle.parentId = scroll.elementId;
    toggle.packageName = scroll.packageName;
    toggle.className = "android.widget.Switch";
    toggle.text = label;
    toggle.top = 600;
    toggle.bottom = 740;
    toggle.right = 1080;
    toggle.enabled = true;
    toggle.visible = true;
    toggle.clickable = true;
    toggle.checked = true;
    toggle.checkable = true;
    toggle.actions = new String[] {"CLICK"};
    UiElement title = new UiElement();
    title.elementId = "e-title";
    title.packageName = scroll.packageName;
    title.className = "android.widget.FrameLayout";
    title.contentDescription = "Internet settings";
    title.resourceId = scroll.packageName + ":id/collapsing_toolbar";
    title.right = 1080;
    title.bottom = 240;
    title.enabled = true;
    title.visible = true;
    snapshot.elements = new UiElement[] {scroll, toggle, title};
    return snapshot;
  }

  public void testSharedAndroidAndBenchmarkFixture() throws Exception {
    JSONObject before = AgentObservation.from(observation("Wi-Fi"));
    JSONObject after = AgentObservation.from(observation("Battery"));
    assertEquals(Boolean.FALSE, AgentCore.screenChanged(before, before));
    assertEquals(Boolean.TRUE, AgentCore.screenChanged(before, after));
    JSONArray history =
        new JSONArray()
            .put(
                new JSONObject()
                    .put("action_type", "scroll")
                    .put("index", 0)
                    .put("direction", "down")
                    .put("visible_content_changed", false))
            .put(
                new JSONObject()
                    .put("action_type", "click")
                    .put("index", 3)
                    .put("label", "Internet")
                    .put("visible_content_changed", true));
    JSONObject feedback = new JSONObject().put("previous_visible_content_changed", true);
    JSONObject image =
        new JSONObject()
            .put("width", 576)
            .put("height", 1280)
            .put("original_width", 1080)
            .put("original_height", 2400);
    String goal = "Turn off Wi-Fi";
    JSONObject compiled = AgentObservation.compile(goal, before, history, feedback, image);
    JSONObject user = new JSONObject(compiled.getString("user"));
    assertEquals("Internet settings", user.getString("current_screen_title"));
    JSONObject last = user.getJSONObject("last_action");
    assertEquals("click", last.getString("action_type"));
    assertEquals("Internet", last.getString("label"));
    assertTrue(last.getBoolean("visible_content_changed"));
    assertFalse(last.has("index"));
    String system = compiled.getString("system");
    assertTrue(system.indexOf("First check") < system.indexOf("Allowed action_type values"));
    JSONArray decisions = new JSONArray();
    for (String raw :
        new String[] {
          "{\"action_type\":\"scroll\",\"direction\":\"down\",\"index\":0}",
          "{\"action_type\":\"click\",\"index\":1}",
          "{\"action_type\":\"answer\",\"text\":\"Wi-Fi on\"}",
          "{\"action_type\":\"status\",\"goal_status\":\"complete\"}"
        }) {
      StepDecision step = StepDecision.shared(raw, compiled, "fixture", null);
      assertTrue(java.util.regex.Pattern.matches(AgentCore.decisionRegex(compiled), raw));
      decisions.put(
          new JSONObject()
              .put("raw", raw)
              .put("action", step.nativeAction)
              .put("history", step.history)
              .put("termination", step.termination));
    }
    assertEquals("model_answer", decisions.getJSONObject(2).getString("termination"));
    assertEquals("model_complete", decisions.getJSONObject(3).getString("termination"));
    try {
      StepDecision.shared(
          "{\"action_type\":\"scroll\",\"direction\":\"up\",\"index\":0}",
          compiled,
          "fixture",
          null);
      fail("Offered scroll direction was ignored");
    } catch (IllegalArgumentException expected) {
      assertEquals("Unsupported scroll direction", expected.getMessage());
    }
    JSONObject proof =
        new JSONObject()
            .put("request", AgentObservation.request(goal, before, history, feedback, image))
            .put("system", compiled.getString("system"))
            .put("user", compiled.getString("user"))
            .put("schema", compiled.getJSONObject("schema"))
            .put("decisions", decisions)
            .put("after", after);
    Bundle status = new Bundle();
    status.putString(
        "shared_agent_parity",
        Base64.encodeToString(proof.toString().getBytes(StandardCharsets.UTF_8), Base64.NO_WRAP));
    getInstrumentation().sendStatus(0, status);
  }
}
