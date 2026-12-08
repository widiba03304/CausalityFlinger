package com.causalityflinger.agent;

import com.causalityflinger.agent.core.AgentCore;
import com.causalityflinger.bridge.api.UiElement;
import com.causalityflinger.bridge.api.UiObservation;
import java.util.Arrays;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Converts the Bridge parcel to the same observation contract AndroidWorld uses. */
final class AgentObservation {
  static JSONObject from(UiObservation snapshot) throws JSONException {
    JSONArray elements = new JSONArray();
    for (UiElement element : snapshot.elements) {
      boolean checkable =
          element.checked
              || element.checkable
              || element.className != null
                  && element.className.matches(
                      ".*(?:Switch|CheckBox|RadioButton|ToggleButton|CheckedTextView)$");
      elements.put(
          new JSONObject()
              .put("element_id", element.elementId)
              .put("parent_id", string(element.parentId))
              .put("package_name", string(element.packageName))
              .put("class_name", string(element.className))
              .put("window_type", "APP")
              .put("text", element.password ? "" : string(element.text))
              .put(
                  "content_description", element.password ? "" : string(element.contentDescription))
              .put("resource_id", string(element.resourceId))
              .put("hint", element.password ? "" : string(element.hint))
              .put("left", element.left)
              .put("top", element.top)
              .put("right", element.right)
              .put("bottom", element.bottom)
              .put("visible", element.visible)
              .put("enabled", element.enabled)
              .put("clickable", element.clickable)
              .put("editable", element.editable)
              .put("scrollable", element.scrollable)
              .put("checkable", checkable)
              .put("checked", element.checked)
              .put("selected", element.selected)
              .put("password", element.password)
              .put(
                  "actions",
                  element.actions == null
                      ? new JSONArray()
                      : new JSONArray(Arrays.asList(element.actions))));
    }
    String app = snapshot.foreground.packageName;
    return new JSONObject()
        .put("observation_id", snapshot.observationId)
        .put("package_name", app)
        .put("width", snapshot.foreground.width)
        .put("height", snapshot.foreground.height)
        .put("consistency", snapshot.consistency)
        .put("truncated", snapshot.truncated)
        .put("context", new JSONObject().put("task_app", app).put("active_window_owner", app))
        .put("elements", elements);
  }

  static JSONObject request(
      String goal, JSONObject observation, JSONArray history, JSONObject feedback, JSONObject image)
      throws JSONException {
    JSONObject request =
        new JSONObject()
            .put("goal", goal)
            .put("observation", observation)
            .put("history", history)
            .put("feedback", feedback)
            .put("answer_terminal", true)
            .put("profile", "causalityflinger");
    if (image != null) request.put("image", image);
    return request;
  }

  static JSONObject compile(
      String goal, JSONObject observation, JSONArray history, JSONObject feedback, JSONObject image)
      throws JSONException {
    return AgentCore.compile(request(goal, observation, history, feedback, image), 0);
  }

  private static String string(String value) {
    return value == null ? "" : value;
  }
}
