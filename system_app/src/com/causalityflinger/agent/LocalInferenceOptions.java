package com.causalityflinger.agent;

import org.json.JSONObject;

/** Internal options; benchmark variants never change the user's selected provider/model. */
final class LocalInferenceOptions {
  // Pixel measurements favor short validated responses over per-conversation grammar setup.
  static final LocalInferenceOptions DEFAULT = new LocalInferenceOptions(true, false, "GPU", false);
  final boolean compact, speculative, constrained;
  final String backend;
  final int thinkingBudget;

  LocalInferenceOptions(boolean compact, boolean speculative, String backend) {
    this(compact, speculative, backend, true);
  }

  LocalInferenceOptions(boolean compact, boolean speculative, String backend, boolean constrained) {
    this(compact, speculative, backend, constrained, 0);
  }

  LocalInferenceOptions(
      boolean compact,
      boolean speculative,
      String backend,
      boolean constrained,
      int thinkingBudget) {
    if (!"GPU".equals(backend) && !"CPU".equals(backend))
      throw new IllegalArgumentException("Unknown compute backend");
    if (thinkingBudget < 0 || thinkingBudget > 64)
      throw new IllegalArgumentException("Invalid thinking budget");
    this.compact = compact;
    this.speculative = speculative;
    this.backend = backend;
    this.constrained = constrained;
    this.thinkingBudget = thinkingBudget;
  }

  JSONObject json() throws Exception {
    return new JSONObject()
        .put("compact", compact)
        .put("speculative", speculative)
        .put("backend", backend)
        .put("constrained", constrained)
        .put("thinking_budget", thinkingBudget);
  }
}
