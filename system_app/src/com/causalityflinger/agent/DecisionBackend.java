package com.causalityflinger.agent;

import com.causalityflinger.bridge.api.UiObservation;
import java.io.Closeable;
import java.util.List;
import java.util.function.BooleanSupplier;
import org.json.JSONArray;
import org.json.JSONObject;

/** Runtime adapter subset of the v1 inference contract; no Bridge/input handle. */
interface DecisionBackend extends Closeable {
  String id();

  String modelId();

  boolean supportsImages();

  StepDecision infer(
      byte[] png,
      int width,
      int height,
      UiObservation observation,
      String goal,
      JSONArray history,
      long deadline,
      BooleanSupplier cancelled)
      throws Exception;

  StepDecision inferShared(
      JSONObject compiled,
      List<byte[]> images,
      List<Integer> frameAges,
      long deadline,
      BooleanSupplier cancelled)
      throws Exception;

  void cancel();
}
