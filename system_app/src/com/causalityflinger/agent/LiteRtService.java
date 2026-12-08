package com.causalityflinger.agent;

import android.app.*;
import android.content.*;
import android.os.*;
import com.causalityflinger.agent.local.*;
import com.google.ai.edge.litertlm.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Collections;
import java.util.concurrent.*;
import org.json.*;

/** Official runtime in a separate app UID with no INTERNET or AUTOMATE_UI permissions. */
public final class LiteRtService extends Service {
  static Intent bindingIntent(Context context) {
    return new Intent()
        .setComponent(
            new ComponentName("com.causalityflinger.inference", LiteRtService.class.getName()));
  }

  static void startIfSelected(Context context) {
    if ("litert_lm".equals(new SettingsRepository(context).backend())
        && new LocalModelRepository(context, true).ready()) {
      try {
        context.startForegroundService(bindingIntent(context));
      } catch (RuntimeException failure) {
        android.util.Log.w(
            "CausalityLiteRT", "Service startup failed: " + failure.getClass().getSimpleName());
      }
    }
  }

  private static final String CHANNEL = "local_model_resident";
  private static final int NOTIFICATION = 1404;
  private static final int CONTEXT_TOKENS = 4096;
  private final String instance = java.util.UUID.randomUUID().toString();
  private volatile boolean resident;
  private volatile String preparationState = "NOT_STARTED", preparationError;
  private volatile long startupPrepareMs;
  private final ExecutorService worker = Executors.newSingleThreadExecutor();
  private final Handler timer = new Handler(Looper.getMainLooper());
  private volatile String active;
  private volatile boolean cancelled, destroyed;
  private volatile Conversation conversation;
  private volatile Engine engine;
  private volatile String loadedHash;
  private String identity;
  private volatile String configuredBackend = "GPU";
  private volatile int loads;
  private volatile JSONObject stats = new JSONObject();

  private Notification notification(boolean ready) {
    return new Notification.Builder(this, CHANNEL)
        .setSmallIcon(android.R.drawable.ic_menu_info_details)
        .setContentTitle("온디바이스 모델")
        .setContentText(ready ? "다음 요청을 위해 모델을 메모리에 유지하고 있습니다" : "서비스 시작과 함께 모델을 준비하고 있습니다")
        .setOngoing(true)
        .setOnlyAlertOnce(true)
        .setShowWhen(false)
        .build();
  }

  @Override
  public void onCreate() {
    super.onCreate();
    getSystemService(NotificationManager.class)
        .createNotificationChannel(
            new NotificationChannel(CHANNEL, "온디바이스 모델", NotificationManager.IMPORTANCE_LOW));
  }

  @Override
  public int onStartCommand(Intent intent, int flags, int startId) {
    // A started foreground service outlives the per-task Binder connection.
    resident = true;
    startForeground(NOTIFICATION, notification(engine != null));
    worker.execute(() -> prepareSelected(startId));
    return START_STICKY;
  }

  private void prepareSelected(int startId) {
    if (destroyed) return;
    long began = SystemClock.elapsedRealtime();
    try {
      GemmaModel model;
      ParcelFileDescriptor weights;
      // Once the provider has opened the file, inference owns its FD independently of Agent.
      try (ContentProviderClient provider =
          getContentResolver().acquireUnstableContentProviderClient(LocalModelProvider.GEMMA)) {
        if (provider == null) throw new IOException("MODEL_UNAVAILABLE");
        Bundle selection = provider.call(LocalModelProvider.SELECTED, null, null);
        model = GemmaModel.find(selection == null ? null : selection.getString("sha256"));
        if (model != null && model.sha256.equals(loadedHash)) return;
        if (model == null) throw new IOException("MODEL_UNAVAILABLE");
        android.net.Uri uri =
            android.net.Uri.withAppendedPath(LocalModelProvider.GEMMA, model.sha256);
        weights = provider.openFile(uri, "r");
      }
      try (ParcelFileDescriptor source = weights) {
        if (source == null) throw new IOException("MODEL_UNAVAILABLE");
        preparationState = "PREPARING";
        preparationError = null;
        stats = new JSONObject();
        getSystemService(NotificationManager.class).notify(NOTIFICATION, notification(false));
        synchronized (this) {
          if (active == null) cancelled = false;
        }
        prepareEngine(source, model, "GPU", false, began + 240000);
      }
      startupPrepareMs = SystemClock.elapsedRealtime() - began;
    } catch (Throwable failure) {
      preparationState = "FAILED";
      String code = failure.getMessage();
      preparationError =
          code != null && code.matches("[A-Z][A-Z0-9_]{1,63}") ? code : "MODEL_PREPARE_FAILED";
      android.util.Log.w(
          "CausalityLiteRT", "Model preparation failed: " + failure.getClass().getSimpleName());
      stopSelf(startId);
    }
  }

  private void unload() {
    Engine previous = engine;
    GemmaModel model = GemmaModel.find(loadedHash);
    engine = null;
    loadedHash = null;
    identity = null;
    if (previous != null) {
      previous.close();
      if (model != null) android.util.Log.i("CausalityLiteRT", "Released " + model.name());
    }
  }

  private void prepareEngine(
      ParcelFileDescriptor source,
      GemmaModel model,
      String backend,
      boolean speculative,
      long deadline)
      throws Exception {
    String hash = model.sha256;
    check(deadline);
    String key = hash + ":" + backend + ":" + speculative;
    if (engine != null && key.equals(identity)) return;
    unload();
    File weights = modelFile(source, model, deadline);
    ExperimentalFlags.INSTANCE.setEnableBenchmark(true);
    ExperimentalFlags.INSTANCE.setEnableSpeculativeDecoding(speculative);
    Engine.Companion.setNativeMinLogSeverity(LogSeverity.INFO);
    String suffix =
        "GPU".equals(backend) && !speculative ? "" : "-" + backend + (speculative ? "-mtp" : "");
    File cache =
        new File(
            getNoBackupFilesDir(),
            "runtime-cache/litertlm-0.18.1-" + hash + suffix + "-ctx" + CONTEXT_TOKENS);
    cache.mkdirs();
    Backend compute = "GPU".equals(backend) ? new Backend.GPU() : new Backend.CPU(4, null);
    Engine candidate =
        new Engine(
            new EngineConfig(
                weights.getPath(), compute, null, null, CONTEXT_TOKENS, 1, cache.getPath()));
    try {
      candidate.initialize();
    } catch (Exception | Error failure) {
      try {
        candidate.close();
      } catch (Throwable ignored) {
      }
      throw failure;
    }
    engine = candidate;
    identity = key;
    configuredBackend = backend;
    loads++;
    loadedHash = hash;
    preparationState = "READY";
    preparationError = null;
    android.util.Log.i(
        "CausalityLiteRT", "Ready " + model.name() + " with context " + CONTEXT_TOKENS);
    if (resident)
      getSystemService(NotificationManager.class).notify(NOTIFICATION, notification(true));
  }

  private void caller() {
    try {
      if (Binder.getCallingUid()
          == getPackageManager().getApplicationInfo("com.causalityflinger.agent", 0).uid) return;
    } catch (Exception ignored) {
    }
    throw new SecurityException("Agent-only inference");
  }

  private static void close(ParcelFileDescriptor fd) {
    try {
      if (fd != null) fd.close();
    } catch (IOException ignored) {
    }
  }

  private static void error(ILocalLlamaListener cb, String id, String code) {
    try {
      cb.onError(id, code);
    } catch (Exception ignored) {
    }
  }

  private static boolean gpuOpen() {
    File[] files = new File("/proc/self/fd").listFiles();
    if (files != null)
      for (File f : files)
        try {
          if (android.system.Os.readlink(f.getPath()).equals("/dev/mali0")) return true;
        } catch (Exception ignored) {
        }
    return false;
  }

  private File modelFile(ParcelFileDescriptor fd, GemmaModel model, long deadline)
      throws Exception {
    String hash = model.sha256;
    File directory = new File(getNoBackupFilesDir(), "models");
    directory.mkdirs();
    File target = new File(directory, hash + ".litertlm");
    if (target.isFile() && target.length() == model.bytes) return target;
    File temporary = new File(directory, "import.part");
    MessageDigest digest = MessageDigest.getInstance("SHA-256");
    long size = 0;
    try {
      try (InputStream input =
              new ParcelFileDescriptor.AutoCloseInputStream(
                  ParcelFileDescriptor.dup(fd.getFileDescriptor()));
          FileOutputStream output = new FileOutputStream(temporary)) {
        byte[] block = new byte[1024 * 1024];
        int n;
        while ((n = input.read(block)) != -1) {
          check(deadline);
          size += n;
          if (size > model.bytes) throw new IOException("MODEL_HASH_MISMATCH");
          output.write(block, 0, n);
          digest.update(block, 0, n);
        }
        output.getFD().sync();
      }
      StringBuilder actual = new StringBuilder();
      for (byte b : digest.digest())
        actual.append(String.format(java.util.Locale.ROOT, "%02x", b & 255));
      if (size != model.bytes || !hash.equals(actual.toString()))
        throw new IOException("MODEL_HASH_MISMATCH");
      if (!temporary.renameTo(target)) throw new IOException("STORAGE_FAILED");
      return target;
    } finally {
      temporary.delete();
    }
  }

  private void check(long deadline) throws IOException {
    if (cancelled || destroyed) throw new IOException("CANCELLED");
    if (SystemClock.elapsedRealtime() >= deadline) throw new IOException("DEADLINE_EXCEEDED");
  }

  private void cancelActive(String id) {
    if (id == null || !id.equals(active)) return;
    cancelled = true;
    Conversation c = conversation;
    if (c != null)
      try {
        c.cancelProcess();
      } catch (Exception ignored) {
      }
    // Native initialization can block without a conversation to cancel. Kill only the inference
    // process.
    timer.postDelayed(
        () -> {
          if (id.equals(active)) android.os.Process.killProcess(android.os.Process.myPid());
        },
        5000);
  }

  private final ILocalLlama.Stub binder =
      new ILocalLlama.Stub() {
        public void infer(
            String id,
            String hash,
            ParcelFileDescriptor model,
            ParcelFileDescriptor request,
            int timeout,
            ILocalLlamaListener cb) {
          caller();
          GemmaModel pinned = GemmaModel.find(hash);
          synchronized (LiteRtService.this) {
            if (cb == null
                || id == null
                || !id.matches("local-[a-f0-9-]{36}")
                || pinned == null
                || model == null
                || request == null
                || timeout < 1000
                || timeout > 240000) {
              close(model);
              close(request);
              if (cb != null) error(cb, id, "INVALID_ARGUMENT");
              return;
            }
            if (destroyed || active != null) {
              close(model);
              close(request);
              error(cb, id, destroyed ? "RUNTIME_UNAVAILABLE" : "BUSY");
              return;
            }
            active = id;
            cancelled = false;
          }
          final long started = SystemClock.elapsedRealtime(), deadline = started + timeout;
          Runnable expire = () -> cancelActive(id);
          timer.postDelayed(expire, timeout);
          worker.execute(
              () -> {
                final long workerStarted = SystemClock.elapsedRealtime();
                IBinder.DeathRecipient death = () -> cancelActive(id);
                boolean linked = false;
                String resultJson = null, failureCode = null;
                try (ParcelFileDescriptor ownedModel = model;
                    InputStream input = new ParcelFileDescriptor.AutoCloseInputStream(request);
                    ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
                  cb.asBinder().linkToDeath(death, 0);
                  linked = true;
                  byte[] buffer = new byte[4096];
                  int n;
                  while ((n = input.read(buffer)) != -1) {
                    if (bytes.size() + n > 64000) throw new IOException("RESOURCE_EXHAUSTED");
                    bytes.write(buffer, 0, n);
                  }
                  JSONObject payload = new JSONObject(bytes.toString("UTF-8"));
                  check(deadline);
                  long payloadReadMs = SystemClock.elapsedRealtime() - workerStarted;
                  JSONObject options = payload.optJSONObject("runtime_options");
                  String backend = options == null ? "GPU" : options.getString("backend");
                  boolean speculative = options != null && options.getBoolean("speculative"),
                      compact = options != null && options.getBoolean("compact");
                  boolean constrained = options == null || options.optBoolean("constrained", true);
                  int thinkingBudget = options == null ? 0 : options.optInt("thinking_budget", 0);
                  if (thinkingBudget < 0 || thinkingBudget > 64)
                    throw new IOException("INVALID_ARGUMENT");
                  if (!"GPU".equals(backend) && !"CPU".equals(backend))
                    throw new IOException("INVALID_ARGUMENT");
                  String key = hash + ":" + backend + ":" + speculative;
                  boolean hit = engine != null && key.equals(identity);
                  long init = SystemClock.elapsedRealtime();
                  if (engine == null || !hash.equals(loadedHash))
                    throw new IOException("MODEL_NOT_READY");
                  if (!hit) prepareEngine(ownedModel, pinned, backend, speculative, deadline);
                  check(deadline);
                  if ("GPU".equals(backend) && !gpuOpen()) throw new IOException("GPU_NOT_USED");
                  long initMs = SystemClock.elapsedRealtime() - init;
                  int maxOutput = (compact ? 48 : 128) + thinkingBudget;
                  ThinkingConfig thinking = new ThinkingConfig(thinkingBudget > 0, thinkingBudget);
                  ConversationConfig config =
                      new ConversationConfig(
                          Contents.Companion.of(payload.getString("system")),
                          Collections.emptyList(),
                          Collections.emptyList(),
                          new SamplerConfig(1, 1.0, 0.0, 0),
                          false,
                          null,
                          Collections.emptyMap(),
                          null,
                          false,
                          maxOutput,
                          thinking,
                          constrained,
                          speculative);
                  long createStarted = SystemClock.elapsedRealtime();
                  Conversation c = engine.createConversation(config);
                  long createMs = SystemClock.elapsedRealtime() - createStarted;
                  long sendMs = 0, benchmarkMs = 0, closeMs = 0;
                  JSONObject measurement;
                  try {
                    conversation = c;
                    check(deadline);
                    long sendStarted = SystemClock.elapsedRealtime();
                    com.google.ai.edge.litertlm.Message message =
                        c.sendMessage(
                            payload.getString("user"),
                            Collections.emptyMap(),
                            null,
                            null,
                            null,
                            maxOutput,
                            thinking,
                            constrained ? ResponseFormat.regex(payload.getString("regex")) : null);
                    sendMs = SystemClock.elapsedRealtime() - sendStarted;
                    check(deadline);
                    StringBuilder response = new StringBuilder();
                    for (Content content : message.getContents().getContents())
                      if (content instanceof Content.Text)
                        response.append(((Content.Text) content).getText());
                    if (response.length() == 0 || response.length() > 4096)
                      throw new IOException("INVALID_DECISION");
                    long benchmarkStarted = SystemClock.elapsedRealtime();
                    BenchmarkInfo b = c.getBenchmarkInfo();
                    benchmarkMs = SystemClock.elapsedRealtime() - benchmarkStarted;
                    measurement =
                        new JSONObject()
                            .put("model_load_count", loads)
                            .put("model_cache_hit", hit)
                            .put("init_ms", initMs)
                            .put("gpu_device_open", gpuOpen())
                            .put("prefill_tokens", b.getLastPrefillTokenCount())
                            .put("decode_tokens", b.getLastDecodeTokenCount())
                            .put("prefill_tokens_per_second", b.getLastPrefillTokensPerSecond())
                            .put("decode_tokens_per_second", b.getLastDecodeTokensPerSecond())
                            .put("ttft_seconds", b.getTimeToFirstTokenInSecond())
                            .put("thinking", thinkingBudget > 0)
                            .put("thinking_token_budget", thinkingBudget)
                            .put("max_context_tokens", CONTEXT_TOKENS)
                            .put("speculative_decoding", speculative)
                            .put("generation_constrained", constrained)
                            .put("output_characters", response.length())
                            .put("decision_format", compact ? "compact_v1" : "verbose_v1");
                    resultJson = response.toString();
                  } finally {
                    conversation = null;
                    long closeStarted = SystemClock.elapsedRealtime();
                    c.close();
                    closeMs = SystemClock.elapsedRealtime() - closeStarted;
                  }
                  long measured =
                      payloadReadMs + initMs + createMs + sendMs + benchmarkMs + closeMs;
                  measurement.put(
                      "timing",
                      new JSONObject()
                          .put("queue_wait_ms", workerStarted - started)
                          .put("payload_read_ms", payloadReadMs)
                          .put("engine_init_ms", initMs)
                          .put("conversation_create_ms", createMs)
                          .put("send_message_ms", sendMs)
                          .put("benchmark_read_ms", benchmarkMs)
                          .put("conversation_close_ms", closeMs)
                          .put(
                              "other_worker_ms",
                              SystemClock.elapsedRealtime() - workerStarted - measured));
                  stats = measurement;
                } catch (Throwable failure) {
                  // Do not log native exception text: it can contain request/model data.
                  android.util.Log.w(
                      "CausalityLiteRT", "Inference failed: " + failure.getClass().getSimpleName());
                  String code = failure.getMessage();
                  failureCode =
                      cancelled
                          ? "CANCELLED"
                          : code != null && code.matches("[A-Z][A-Z0-9_]{1,63}")
                              ? code
                              : "INFERENCE_FAILED";
                } finally {
                  timer.removeCallbacks(expire);
                  if (linked) cb.asBinder().unlinkToDeath(death, 0);
                  synchronized (LiteRtService.this) {
                    active = null;
                  }
                }
                // Release the conversation and BUSY gate before publishing completion.
                if (failureCode != null) error(cb, id, failureCode);
                else
                  try {
                    cb.onResult(id, resultJson, SystemClock.elapsedRealtime() - started);
                  } catch (Exception ignored) {
                  }
              });
        }

        public void cancel(String id) {
          caller();
          cancelActive(id);
        }

        public String openclProbe() {
          caller();
          return "{\"error\":\"USE_LITERT_RUNTIME_EVIDENCE\"}";
        }

        public String capabilities() {
          caller();
          try {
            return new JSONObject()
                .put("backend", "litert_lm")
                .put("runtime_version", "0.18.1")
                .put("configured_backend", configuredBackend)
                .put("supports_images", false)
                .put("pid", android.os.Process.myPid())
                .put("service_instance_id", instance)
                .put("resident_service_started", resident)
                .put("model_loaded", engine != null)
                .put("gpu_device_open", gpuOpen())
                .put("model_sha256", loadedHash)
                .put("context_tokens", CONTEXT_TOKENS)
                .put("preparation_state", preparationState)
                .put("preparation_error", preparationError)
                .put("startup_prepare_ms", startupPrepareMs)
                .put("model_load_count", loads)
                .put("uid", android.os.Process.myUid())
                .put("internet_granted", checkSelfPermission("android.permission.INTERNET") == 0)
                .put(
                    "input_granted",
                    checkSelfPermission("com.causalityflinger.permission.AUTOMATE_UI") == 0)
                .put(
                    "selinux_domain",
                    new String(
                            java.nio.file.Files.readAllBytes(
                                java.nio.file.Paths.get("/proc/self/attr/current")),
                            StandardCharsets.US_ASCII)
                        .trim())
                .put("runtime", stats)
                .toString();
          } catch (Exception e) {
            return "{}";
          }
        }
      };

  @Override
  public IBinder onBind(Intent intent) {
    return binder;
  }

  @Override
  public void onDestroy() {
    resident = false;
    destroyed = true;
    cancelActive(active);
    worker.execute(this::unload);
    worker.shutdown();
    super.onDestroy();
  }
}
