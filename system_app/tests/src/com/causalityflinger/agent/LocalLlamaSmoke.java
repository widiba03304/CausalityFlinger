package com.causalityflinger.agent;

import android.app.Instrumentation;
import android.content.Context;
import android.os.*;
import com.causalityflinger.bridge.api.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;

/**
 * Real GGUF inference without input authority; optional model provisioning is private-file-only.
 */
public final class LocalLlamaSmoke extends Instrumentation {
  private String mode;

  @Override
  public void onCreate(Bundle args) {
    super.onCreate(args);
    mode = args.getString("mode", "probe");
    start();
  }

  @Override
  public void onStart() {
    Bundle result = new Bundle();
    Context context = getTargetContext();
    JSONObject report = new JSONObject();
    LocalDecisionBackend backend = null;
    try {
      LocalModelRepository models = new LocalModelRepository(context);
      if ("opencl".equals(mode)) {
        java.util.concurrent.CountDownLatch latch = new java.util.concurrent.CountDownLatch(1);
        com.causalityflinger.agent.local.ILocalLlama[] service = {null};
        android.content.ServiceConnection connection =
            new android.content.ServiceConnection() {
              public void onServiceConnected(android.content.ComponentName name, IBinder binder) {
                service[0] = com.causalityflinger.agent.local.ILocalLlama.Stub.asInterface(binder);
                latch.countDown();
              }

              public void onServiceDisconnected(android.content.ComponentName name) {}
            };
        if (!context.bindService(
            LocalLlamaService.bindingIntent(context), connection, Context.BIND_AUTO_CREATE))
          throw new IOException("BIND_FAILED");
        try {
          if (!latch.await(10, java.util.concurrent.TimeUnit.SECONDS))
            throw new IOException("BIND_TIMEOUT");
          JSONObject caps = new JSONObject(service[0].capabilities());
          report.put("capabilities", caps);
          JSONObject probe = new JSONObject(service[0].openclProbe());
          report.put("opencl", probe);
          if (!probe.optBoolean("matrix_self_test"))
            throw new IOException(probe.optString("error", "OPENCL_PROBE_FAILED"));
          if (caps.getBoolean("internet_granted") || caps.getBoolean("input_granted"))
            throw new IOException("ISOLATION_FAILED");
        } finally {
          context.unbindService(connection);
        }
      } else if ("import".equals(mode)) {
        File source = new File(context.getCacheDir(), "import-model.gguf");
        try (InputStream input = new FileInputStream(source)) {
          models.importModel(input, "Qwen3-1.7B-Q8_0.gguf");
        } finally {
          source.delete();
        }
        if (!"061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a"
            .equals(models.identity())) throw new IOException("MODEL_HASH_MISMATCH");
        new SettingsRepository(context).selectBackend("llama_cpp");
        report.put("model_sha256", models.identity());
      } else {
        backend = new LocalDecisionBackend(context);
        UiObservation observation = LocalBackendTests.observation();
        if ("cancel".equals(mode)) {
          final LocalDecisionBackend active = backend;
          Thread cancel =
              new Thread(
                  () -> {
                    SystemClock.sleep(1500);
                    active.cancel();
                  });
          cancel.start();
          long started = SystemClock.elapsedRealtime();
          try {
            backend.infer(
                null,
                0,
                0,
                observation,
                "설정에서 화면 메뉴를 열어줘.",
                new JSONArray(),
                started + 90000,
                () -> false);
            throw new IOException("CANCEL_DID_NOT_ABORT");
          } catch (IOException expected) {
            if (!"CANCELLED".equals(expected.getMessage())) throw expected;
            report
                .put("cancelled", true)
                .put("elapsed_ms", SystemClock.elapsedRealtime() - started);
          }
          cancel.join();
        } else {
          StepDecision decision =
              backend.infer(
                  null,
                  0,
                  0,
                  observation,
                  "디스플레이 설정을 열어줘.",
                  new JSONArray(),
                  SystemClock.elapsedRealtime() + 220000,
                  () -> false);
          if (!"OpenCL".equals(decision.usage.optString("compute_engine"))
              || decision.usage.getJSONObject("runtime").getLong("gpu_matmul_calls_this_inference")
                  <= 0) throw new IOException("OPENCL_NOT_USED");
          if (!"CLICK_ELEMENT".equals(decision.action) || !"real-1".equals(decision.elementId))
            throw new IOException("WRONG_ELEMENT");
          report.put(
              "click",
              new JSONObject()
                  .put("action", decision.action)
                  .put("element_id", decision.elementId)
                  .put("usage", decision.usage));
          observation.elements[0].text = "2 minutes";
          observation.elements[0].checked = true;
          observation.elements[1].text = "10 minutes";
          observation.elements[3].parentId = "";
          observation.elements[3].visible = true;
          observation.elements[3].text = "Screen timeout";
          StepDecision done =
              backend.infer(
                  null,
                  0,
                  0,
                  observation,
                  "화면 꺼짐 시간을 2분으로 바꿔줘.",
                  new JSONArray(),
                  SystemClock.elapsedRealtime() + 220000,
                  () -> false);
          report.put(
              "done",
              new JSONObject()
                  .put("action", done.action)
                  .put("element_id", done.elementId)
                  .put("usage", done.usage));
          if (done.usage.getJSONObject("runtime").getLong("gpu_matmul_calls_this_inference") <= 0)
            throw new IOException("OPENCL_NOT_USED");
          if (!"DONE".equals(done.action)) throw new IOException("WRONG_COMPLETION");
        }
      }
      report
          .put("status", "passed")
          .put("mode", mode)
          .put("model", models.name())
          .put("input_events", 0);
      result.putString("status", "passed");
    } catch (Exception failure) {
      result.putString("status", "failed");
      result.putString("error_type", failure.getClass().getSimpleName());
      String code = failure.getMessage();
      if (code != null && code.matches("[A-Z][A-Z0-9_]+")) result.putString("error_code", code);
      try {
        report
            .put("status", "failed")
            .put("mode", mode)
            .put("error_type", failure.getClass().getSimpleName());
        if (code != null && code.matches("[A-Z][A-Z0-9_]+")) report.put("error_code", code);
      } catch (Exception ignored) {
      }
    } finally {
      if (backend != null) backend.close();
    }
    try {
      File directory = new File(context.getFilesDir(), "local-llama");
      directory.mkdirs();
      try (FileOutputStream output = new FileOutputStream(new File(directory, mode + ".json"))) {
        output.write(report.toString(2).getBytes(StandardCharsets.UTF_8));
      }
    } catch (Exception ignored) {
    }
    finish(android.app.Activity.RESULT_OK, result);
  }
}
