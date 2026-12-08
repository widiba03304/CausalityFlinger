package com.causalityflinger.agent;

import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;

/** Host harness around unmodified production prompt compiler and decision parser. */
public final class BenchmarkPrompt {
  static UiObservation observation(JSONObject input) throws Exception {
    UiObservation o = new UiObservation();
    o.observationId = input.getString("observation_id");
    o.consistency = "COHERENT";
    o.overlayExcluded = true;
    o.truncated = input.optBoolean("truncated");
    o.foreground = new ForegroundState();
    o.foreground.packageName = input.optString("package_name");
    o.foreground.width = input.getInt("width");
    o.foreground.height = input.getInt("height");
    JSONArray nodes = input.getJSONArray("elements");
    o.elements = new UiElement[nodes.length()];
    for (int i = 0; i < nodes.length(); i++) {
      JSONObject n = nodes.getJSONObject(i);
      UiElement e = new UiElement();
      e.elementId = n.getString("element_id");
      e.parentId = n.optString("parent_id");
      e.packageName = n.optString("package_name");
      e.className = n.optString("class_name");
      e.text = n.optString("text");
      e.contentDescription = n.optString("content_description");
      e.resourceId = n.optString("resource_id");
      e.left = n.getInt("left");
      e.top = n.getInt("top");
      e.right = n.getInt("right");
      e.bottom = n.getInt("bottom");
      e.visible = n.optBoolean("visible");
      e.enabled = n.optBoolean("enabled");
      e.clickable = n.optBoolean("clickable");
      e.scrollable = n.optBoolean("scrollable");
      e.checked = n.optBoolean("checked");
      e.selected = n.optBoolean("selected");
      e.password = n.optBoolean("password");
      JSONArray actions = n.getJSONArray("actions");
      e.actions = new String[actions.length()];
      for (int j = 0; j < actions.length(); j++) e.actions[j] = actions.getString(j);
      o.elements[i] = e;
    }
    return o;
  }

  public static void main(String[] args) throws Exception {
    BufferedReader input =
        new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
    String line;
    while ((line = input.readLine()) != null) {
      JSONObject out = new JSONObject();
      try {
        JSONObject request = new JSONObject(line);
        LocalPrompt p =
            new LocalPrompt(
                observation(request.getJSONObject("observation")),
                request.getString("goal"),
                request.getJSONArray("history"));
        out.put("system", LocalPrompt.GEMMA_COMPACT_SYSTEM)
            .put("user", p.compactUser())
            .put("regex", p.compactRegex());
        if (request.has("raw")) {
          StepDecision d =
              p.resolveCompact(request.getString("raw"), "benchmark", new JSONObject());
          out.put(
              "decision", new JSONObject().put("action", d.action).put("element_id", d.elementId));
        }
        out.put("status", "ok");
      } catch (Exception error) {
        out.put("status", "error").put("error_type", error.getClass().getSimpleName());
        String code = error.getMessage();
        out.put(
            "error_code",
            code != null && code.matches("[A-Z][A-Z0-9_]{1,63}")
                ? code
                : "INVALID_DECISION_OR_OBSERVATION");
      }
      System.out.println(out.toString());
      System.out.flush();
    }
  }
}
