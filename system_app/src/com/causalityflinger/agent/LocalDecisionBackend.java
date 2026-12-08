package com.causalityflinger.agent;

import android.content.*;
import android.os.*;
import com.causalityflinger.agent.core.AgentCore;
import com.causalityflinger.agent.local.*;
import com.causalityflinger.bridge.api.UiObservation;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.*;
import java.util.function.BooleanSupplier;
import org.json.*;

/** Local-only FD/Binder transport. Does not construct a cloud client or read an API key. */
final class LocalDecisionBackend implements DecisionBackend {
  private final Context context;
  private final LocalModelRepository model;
  private final CountDownLatch connected = new CountDownLatch(1);
  private volatile ILocalLlama service;
  private volatile String active;
  private boolean bound;
  private final boolean liteRt;
  private final java.util.function.Consumer<String> fixtureDiagnostic;
  private final LocalInferenceOptions options;
  private final ServiceConnection connection =
      new ServiceConnection() {
        public void onServiceConnected(ComponentName name, IBinder binder) {
          service = ILocalLlama.Stub.asInterface(binder);
          connected.countDown();
        }

        public void onServiceDisconnected(ComponentName name) {
          service = null;
          connected.countDown();
        }

        public void onBindingDied(ComponentName name) {
          service = null;
          connected.countDown();
        }

        public void onNullBinding(ComponentName name) {
          service = null;
          connected.countDown();
        }
      };

  LocalDecisionBackend(Context context) {
    this(context, false);
  }

  LocalDecisionBackend(Context context, boolean liteRt) {
    this(context, liteRt, null);
  }

  LocalDecisionBackend(
      Context context, boolean liteRt, java.util.function.Consumer<String> fixtureDiagnostic) {
    this(context, liteRt, fixtureDiagnostic, LocalInferenceOptions.DEFAULT);
  }

  LocalDecisionBackend(
      Context context,
      boolean liteRt,
      java.util.function.Consumer<String> fixtureDiagnostic,
      LocalInferenceOptions options) {
    this.context = context.getApplicationContext();
    this.liteRt = liteRt;
    this.fixtureDiagnostic = fixtureDiagnostic;
    this.options = options;
    model = new LocalModelRepository(context, liteRt);
  }

  public String id() {
    return liteRt ? "litert_lm" : "llama_cpp";
  }

  public String modelId() {
    return model.modelId();
  }

  public boolean supportsImages() {
    return false;
  }

  private static void check(long deadline, BooleanSupplier cancelled) throws IOException {
    if (cancelled.getAsBoolean() || Thread.currentThread().isInterrupted())
      throw new IOException("CANCELLED");
    if (SystemClock.elapsedRealtime() >= deadline) throw new IOException("DEADLINE_EXCEEDED");
  }

  private static final class InvalidDecision extends IOException {
    InvalidDecision() {
      super("INVALID_DECISION");
    }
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
    long started = SystemClock.elapsedRealtime();
    try {
      StepDecision decision =
          inferAttempt(
              png, width, height, observation, goal, history, deadline, cancelled, options);
      decision.usage.put("format_retries", 0);
      return decision;
    } catch (InvalidDecision invalid) {
      if (!liteRt || !options.compact || options.constrained) throw invalid;
      check(deadline, cancelled);
      LocalInferenceOptions constrained =
          new LocalInferenceOptions(
              true, options.speculative, options.backend, true, options.thinkingBudget);
      StepDecision decision =
          inferAttempt(
              png, width, height, observation, goal, history, deadline, cancelled, constrained);
      decision
          .usage
          .put("format_retries", 1)
          .put("client_elapsed_ms", SystemClock.elapsedRealtime() - started);
      return decision;
    }
  }

  @Override
  public StepDecision inferShared(
      JSONObject compiled,
      List<byte[]> images,
      List<Integer> frameAges,
      long deadline,
      BooleanSupplier cancelled)
      throws Exception {
    if (!images.isEmpty()) throw new IOException("CAPABILITY_MISMATCH");
    LocalInferenceOptions sharedOptions =
        new LocalInferenceOptions(
            false, options.speculative, options.backend, true, options.thinkingBudget);
    return inferAttempt(null, 0, 0, null, null, null, deadline, cancelled, sharedOptions, compiled);
  }

  private StepDecision inferAttempt(
      byte[] png,
      int width,
      int height,
      UiObservation observation,
      String goal,
      JSONArray history,
      long deadline,
      BooleanSupplier cancelled,
      LocalInferenceOptions attemptOptions)
      throws Exception {
    return inferAttempt(
        png, width, height, observation, goal, history, deadline, cancelled, attemptOptions, null);
  }

  private StepDecision inferAttempt(
      byte[] png,
      int width,
      int height,
      UiObservation observation,
      String goal,
      JSONArray history,
      long deadline,
      BooleanSupplier cancelled,
      LocalInferenceOptions attemptOptions,
      JSONObject compiled)
      throws Exception {
    long clientStarted = SystemClock.elapsedRealtime();
    if (png != null)
      throw new IOException("CAPABILITY_MISMATCH"); // Never silently discard a supplied image.
    if (!model.ready()) throw new IOException("MODEL_UNAVAILABLE");
    check(deadline, cancelled);
    String modelHash = model.identity();
    File weightsFile = model.selectedFile();
    if (!bound) {
      if (liteRt) context.startForegroundService(LiteRtService.bindingIntent(context));
      bound =
          context.bindService(
              liteRt
                  ? LiteRtService.bindingIntent(context)
                  : LocalLlamaService.bindingIntent(context),
              connection,
              Context.BIND_AUTO_CREATE);
      if (!bound) throw new IOException("RUNTIME_UNAVAILABLE");
    }
    long limit = Math.min(deadline, SystemClock.elapsedRealtime() + 12000);
    while (!connected.await(100, TimeUnit.MILLISECONDS)) {
      check(deadline, cancelled);
      if (SystemClock.elapsedRealtime() > limit) throw new IOException("RUNTIME_UNAVAILABLE");
    }
    ILocalLlama target = service;
    if (target == null) throw new IOException("RUNTIME_UNAVAILABLE");
    if (liteRt) {
      while (true) {
        check(deadline, cancelled);
        JSONObject ready = new JSONObject(target.capabilities());
        if (ready.optBoolean("resident_service_started")
            && ready.optBoolean("model_loaded")
            && "READY".equals(ready.optString("preparation_state"))
            && modelHash.equals(ready.optString("model_sha256"))) break;
        if ("FAILED".equals(ready.optString("preparation_state")))
          throw new IOException("MODEL_PREPARE_FAILED");
        if (service == null) throw new IOException("RUNTIME_UNAVAILABLE");
        Thread.sleep(50);
      }
    }
    LocalPrompt prompt = compiled == null ? new LocalPrompt(observation, goal, history) : null;
    File temporary = File.createTempFile("local-inference-", ".json", context.getCacheDir());
    String id = "local-" + UUID.randomUUID();
    CountDownLatch done = new CountDownLatch(1);
    String[] reply = new String[2];
    long[] elapsed = {0};
    ILocalLlamaListener callback =
        new ILocalLlamaListener.Stub() {
          public void onResult(String requestId, String decision, long time) {
            if (id.equals(requestId)) {
              reply[0] = decision;
              elapsed[0] = time;
              done.countDown();
            }
          }

          public void onError(String requestId, String code) {
            if (id.equals(requestId)) {
              reply[1] = code;
              done.countDown();
            }
          }
        };
    try {
      JSONObject payload;
      if (compiled != null) {
        payload =
            new JSONObject()
                .put("system", compiled.getString("system"))
                .put("user", compiled.getString("user"))
                .put("schema", compiled.getJSONObject("schema"))
                .put("grammar", AgentCore.JSON_GRAMMAR)
                .put("regex", AgentCore.decisionRegex(compiled));
      } else {
        payload =
            new JSONObject()
                .put(
                    "system",
                    liteRt
                        ? (attemptOptions.compact
                            ? LocalPrompt.GEMMA_COMPACT_SYSTEM
                            : LocalPrompt.GEMMA_SYSTEM)
                        : LocalPrompt.SYSTEM)
                .put(
                    "user",
                    liteRt
                        ? (attemptOptions.compact
                            ? prompt.compactUser()
                            : prompt.user.replace(" /no_think", ""))
                        : prompt.user)
                .put("grammar", prompt.grammar)
                .put("schema", prompt.schema())
                .put(
                    "regex",
                    liteRt && attemptOptions.compact ? prompt.compactRegex() : prompt.regex());
      }
      byte[] body =
          payload
              .put("runtime_options", attemptOptions.json())
              .toString()
              .getBytes(StandardCharsets.UTF_8);
      if (body.length > 64000) throw new IOException("RESOURCE_EXHAUSTED");
      try (FileOutputStream output = new FileOutputStream(temporary)) {
        output.write(body);
      }
      int budget = (int) Math.min(240000, deadline - SystemClock.elapsedRealtime());
      if (budget < 1000) throw new IOException("DEADLINE_EXCEEDED");
      active = id;
      try (ParcelFileDescriptor weights =
              ParcelFileDescriptor.open(weightsFile, ParcelFileDescriptor.MODE_READ_ONLY);
          ParcelFileDescriptor request =
              ParcelFileDescriptor.open(temporary, ParcelFileDescriptor.MODE_READ_ONLY)) {
        target.infer(id, modelHash, weights, request, budget, callback);
      }
      temporary.delete();
      while (!done.await(100, TimeUnit.MILLISECONDS)) {
        check(deadline, cancelled);
        if (service == null) throw new IOException("RUNTIME_UNAVAILABLE");
      }
      check(deadline, cancelled);
      if (reply[1] != null)
        throw new IOException(
            reply[1].matches("[A-Z][A-Z0-9_]{1,63}") ? reply[1] : "INFERENCE_FAILED");
      if (reply[0] == null || reply[0].length() > 4096) throw new IOException("INVALID_DECISION");
      // Only synthetic instrumentation fixtures opt in. Production never supplies this callback.
      if (fixtureDiagnostic != null) fixtureDiagnostic.accept(reply[0]);
      JSONObject usage =
          new JSONObject(target.capabilities())
              .put("backend", id())
              .put("elapsed_ms", elapsed[0])
              .put("client_elapsed_ms", SystemClock.elapsedRealtime() - clientStarted)
              .put(
                  "decision_format",
                  compiled != null
                      ? AgentCore.VERSION
                      : liteRt && attemptOptions.compact ? "compact_v1" : "verbose_v1")
              .put("input_mode", "accessibility_text_only");
      try {
        if (compiled != null) return StepDecision.shared(reply[0], compiled, id, usage);
        return liteRt && attemptOptions.compact
            ? prompt.resolveCompact(reply[0], id, usage)
            : prompt.resolve(reply[0], id, usage);
      } catch (IllegalArgumentException | JSONException invalid) {
        throw new InvalidDecision();
      }
    } finally {
      cancel();
      active = null;
      temporary.delete();
    }
  }

  public void cancel() {
    ILocalLlama target = service;
    String id = active;
    if (target != null && id != null)
      try {
        target.cancel(id);
      } catch (Exception ignored) {
      }
  }

  public void close() {
    cancel();
    if (bound) {
      context.unbindService(connection);
      bound = false;
    }
    service = null;
  }
}
