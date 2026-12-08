package com.causalityflinger.agent;

import android.app.Service;
import android.content.Intent;
import android.os.*;
import com.causalityflinger.agent.local.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import org.json.JSONObject;

/** Isolated UID: no INTERNET, credentials, model-path access, or AUTOMATE_UI permission. */
public final class LocalLlamaService extends Service {
  static Intent bindingIntent(android.content.Context context) {
    // AOSP's compute-isolation service action grants GPU access while retaining isolated UID/no
    // egress.
    return new Intent("android.service.ondeviceintelligence.OnDeviceSandboxedInferenceService")
        .setComponent(new android.content.ComponentName(context, LocalLlamaService.class));
  }

  private final ExecutorService worker = Executors.newSingleThreadExecutor();
  private String active;
  private boolean loaded, destroyed;

  private void caller() {
    if (Binder.getCallingUid() != getApplicationInfo().uid)
      throw new SecurityException("App-private inference");
  }

  private void error(ILocalLlamaListener listener, String id, String code) {
    try {
      listener.onError(id, code);
    } catch (Exception ignored) {
    }
  }

  private static void close(ParcelFileDescriptor fd) {
    try {
      if (fd != null) fd.close();
    } catch (IOException ignored) {
    }
  }

  private final ILocalLlama.Stub binder =
      new ILocalLlama.Stub() {
        public void infer(
            String id,
            String identity,
            ParcelFileDescriptor model,
            ParcelFileDescriptor request,
            int timeout,
            ILocalLlamaListener listener) {
          caller();
          synchronized (LocalLlamaService.this) {
            if (listener == null
                || id == null
                || !id.matches("local-[a-f0-9-]{36}")
                || identity == null
                || !identity.matches("[a-f0-9]{64}")
                || model == null
                || request == null
                || timeout < 1000
                || timeout > 240000) {
              close(model);
              close(request);
              if (listener != null) error(listener, id, "INVALID_ARGUMENT");
              return;
            }
            if (destroyed) {
              close(model);
              close(request);
              error(listener, id, "RUNTIME_UNAVAILABLE");
              return;
            }
            if (active != null) {
              close(model);
              close(request);
              error(listener, id, "BUSY");
              return;
            }
            try {
              LlamaNative.resetCancel();
              loaded = true;
            } catch (LinkageError failure) {
              close(model);
              close(request);
              error(listener, id, "RUNTIME_UNAVAILABLE");
              return;
            }
            active = id;
          }
          worker.execute(
              () -> {
                IBinder.DeathRecipient death =
                    () -> {
                      synchronized (LocalLlamaService.this) {
                        if (id.equals(active)) LlamaNative.cancel();
                      }
                    };
                boolean linked = false;
                long start = SystemClock.elapsedRealtime();
                try (ParcelFileDescriptor ownedModel = model;
                    InputStream input = new ParcelFileDescriptor.AutoCloseInputStream(request);
                    ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                  listener.asBinder().linkToDeath(death, 0);
                  linked = true;
                  byte[] buffer = new byte[4096];
                  int n;
                  while ((n = input.read(buffer)) != -1) {
                    if (output.size() + n > 64000) throw new IOException("RESOURCE_EXHAUSTED");
                    output.write(buffer, 0, n);
                  }
                  JSONObject payload = new JSONObject(output.toString("UTF-8"));
                  int remaining = timeout - (int) (SystemClock.elapsedRealtime() - start);
                  if (remaining < 1000) throw new IOException("DEADLINE_EXCEEDED");
                  byte[] response =
                      LlamaNative.infer(
                          ownedModel.getFd(),
                          identity,
                          payload.getString("system").getBytes(StandardCharsets.UTF_8),
                          payload.getString("user").getBytes(StandardCharsets.UTF_8),
                          payload.getString("grammar").getBytes(StandardCharsets.UTF_8),
                          remaining);
                  listener.onResult(
                      id,
                      new String(response, StandardCharsets.UTF_8),
                      SystemClock.elapsedRealtime() - start);
                } catch (Throwable failure) {
                  String code = failure.getMessage();
                  error(
                      listener,
                      id,
                      code != null && code.matches("[A-Z][A-Z0-9_]{1,63}")
                          ? code
                          : "INFERENCE_FAILED");
                } finally {
                  if (linked) listener.asBinder().unlinkToDeath(death, 0);
                  synchronized (LocalLlamaService.this) {
                    active = null;
                  }
                }
              });
        }

        public String openclProbe() {
          caller();
          synchronized (LocalLlamaService.this) {
            if (active != null || destroyed) return "{\"error\":\"BUSY\"}";
            active = "opencl-probe";
          }
          try {
            String result = LlamaNative.openclProbe();
            synchronized (LocalLlamaService.this) {
              loaded = true;
            }
            return result;
          } catch (Throwable failure) {
            String code = failure.getMessage();
            return "{\"error\":\""
                + (code != null && code.matches("[A-Z][A-Z0-9_]{1,63}")
                    ? code
                    : "OPENCL_UNAVAILABLE")
                + "\"}";
          } finally {
            synchronized (LocalLlamaService.this) {
              active = null;
            }
          }
        }

        public String capabilities() {
          caller();
          String basic =
              "{\"backend\":\"llama_cpp\",\"supports_images\":false,\"uid\":"
                  + android.os.Process.myUid()
                  + ",\"internet_granted\":"
                  + (checkSelfPermission("android.permission.INTERNET") == 0)
                  + ",\"input_granted\":"
                  + (checkSelfPermission("com.causalityflinger.permission.AUTOMATE_UI") == 0)
                  + "}";
          try {
            org.json.JSONObject caps = new org.json.JSONObject(basic);
            caps.put("compute_engine", "OpenCL")
                .put("opencl_required", true)
                .put("cpu_auxiliary_ops", true);
            try {
              caps.put(
                  "selinux_domain",
                  new String(
                          java.nio.file.Files.readAllBytes(
                              java.nio.file.Paths.get("/proc/self/attr/current")),
                          java.nio.charset.StandardCharsets.US_ASCII)
                      .trim());
            } catch (Exception ignored) {
            }
            if (loaded) caps.put("runtime", new org.json.JSONObject(LlamaNative.stats()));
            return caps.toString();
          } catch (Exception failure) {
            return basic;
          }
        }

        public void cancel(String id) {
          caller();
          synchronized (LocalLlamaService.this) {
            if (id != null && id.equals(active) && loaded) LlamaNative.cancel();
          }
        }
      };

  @Override
  public IBinder onBind(Intent intent) {
    return binder;
  }

  @Override
  public void onDestroy() {
    synchronized (this) {
      destroyed = true;
      if (loaded) {
        LlamaNative.cancel();
        worker.execute(LlamaNative::unload);
      }
    }
    worker.shutdown();
    super.onDestroy();
  }
}
