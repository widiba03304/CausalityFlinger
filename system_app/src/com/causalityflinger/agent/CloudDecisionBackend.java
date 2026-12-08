package com.causalityflinger.agent;

import com.causalityflinger.bridge.api.UiObservation;
import java.util.List;
import java.util.function.BooleanSupplier;
import org.json.JSONArray;
import org.json.JSONObject;

final class CloudDecisionBackend implements DecisionBackend {
  private final SettingsRepository settings;
  private final ModelInfo model;

  CloudDecisionBackend(SettingsRepository settings) {
    this.settings = settings;
    model = settings.selectedModel();
  }

  public String id() {
    return "openrouter";
  }

  public String modelId() {
    return model.id;
  }

  public boolean supportsImages() {
    return true;
  }

  public StepDecision infer(
      byte[] png,
      int width,
      int height,
      UiObservation observation,
      String goal,
      JSONArray history,
      long deadline,
      BooleanSupplier cancelled)
      throws Exception {
    if (cancelled.getAsBoolean()) throw new java.io.IOException("CANCELLED");
    return new OpenRouterTapClient()
        .inferStep(settings.readKey(), model, png, width, height, observation, goal, history);
  }

  public StepDecision inferShared(
      JSONObject compiled,
      List<byte[]> images,
      List<Integer> frameAges,
      long deadline,
      BooleanSupplier cancelled)
      throws Exception {
    if (cancelled.getAsBoolean()) throw new java.io.IOException("CANCELLED");
    return new OpenRouterTapClient()
        .inferShared(settings.readKey(), model, compiled, images, frameAges);
  }

  public void cancel() {} // Late HTTP responses are fenced by the controller.

  public void close() {}
}
