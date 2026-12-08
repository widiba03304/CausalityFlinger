package com.causalityflinger.agent;

import com.causalityflinger.agent.core.AgentCore;
import java.util.Set;
import org.json.*;

/** Provider-independent, single bounded GUI decision. Never grants input authority. */
public class StepDecision {
  public final String action, elementId, completionId;
  public final JSONObject usage;
  final JSONObject nativeAction, history;
  final String termination;

  StepDecision(String action, String elementId, String id, JSONObject usage) {
    this(action, elementId, id, usage, null, null, "");
  }

  private StepDecision(
      String action,
      String elementId,
      String id,
      JSONObject usage,
      JSONObject nativeAction,
      JSONObject history,
      String termination) {
    this.action = action;
    this.elementId = elementId;
    this.completionId = id;
    this.usage = usage == null ? new JSONObject() : usage;
    this.nativeAction = nativeAction;
    this.history = history;
    this.termination = termination;
  }

  static StepDecision shared(String raw, JSONObject compiled, String id, JSONObject usage)
      throws JSONException {
    JSONObject result = AgentCore.decide(raw, compiled), action = result.getJSONObject("action");
    return new StepDecision(
        action.getString("action_type"),
        action.optString("_element_id"),
        id,
        usage,
        action,
        result.getJSONObject("history"),
        result.getString("termination"));
  }

  static StepDecision parse(String content, Set<String> allowed, String id, JSONObject usage)
      throws Exception {
    JSONTokener tokens = new JSONTokener(content);
    Object value = tokens.nextValue();
    if (!(value instanceof JSONObject) || tokens.nextClean() != 0)
      throw new IllegalArgumentException("Expected one step");
    JSONObject decision = (JSONObject) value;
    if (decision.length() != 2
        || !(decision.opt("action") instanceof String)
        || !(decision.opt("element_id") instanceof String))
      throw new IllegalArgumentException("Invalid step");
    String action = decision.getString("action"), element = decision.getString("element_id");
    if ("CLICK_ELEMENT".equals(action)) {
      if (element.isEmpty() || !allowed.contains(element))
        throw new IllegalArgumentException("Unknown element");
    } else if ((!"DONE".equals(action) && !"STOP".equals(action)) || !element.isEmpty())
      throw new IllegalArgumentException("Unsupported step");
    return new StepDecision(action, element, id, usage);
  }
}
