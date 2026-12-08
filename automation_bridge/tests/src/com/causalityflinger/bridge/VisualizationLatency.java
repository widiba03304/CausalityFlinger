package com.causalityflinger.bridge;

import android.app.Instrumentation;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Bundle;
import android.os.IBinder;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import com.causalityflinger.bridge.api.*;

/** No screen readback in the measurement loop: it can itself stall a software GPU. */
public final class VisualizationLatency extends Instrumentation {
  private volatile IAutomationBridge bridge;
  private Bundle options;

  public void onCreate(Bundle args) {
    super.onCreate(args);
    options = args;
    start();
  }

  public void onStart() {
    Bundle result = new Bundle();
    Context context = getTargetContext();
    String session = "latency-" + System.nanoTime();
    ServiceConnection connection =
        new ServiceConnection() {
          public void onServiceConnected(ComponentName n, IBinder b) {
            bridge = IAutomationBridge.Stub.asInterface(b);
          }

          public void onServiceDisconnected(ComponentName n) {
            bridge = null;
          }
        };
    try {
      try (ParcelFileDescriptor fd =
              getUiAutomation(android.app.UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES)
                  .executeShellCommand(
                      "am start -S -W -n com.example.guitraceprobe/.ProbeActivity");
          java.io.InputStream input = new ParcelFileDescriptor.AutoCloseInputStream(fd)) {
        byte[] bytes = new byte[1024];
        while (input.read(bytes) != -1) {}
      }
      if (!context.bindService(
          new Intent()
              .setComponent(
                  new ComponentName(
                      "com.causalityflinger.bridge",
                      "com.causalityflinger.bridge.AutomationBridgeService")),
          connection,
          Context.BIND_AUTO_CREATE)) throw new Exception("Bind failed");
      long deadline = SystemClock.uptimeMillis() + 10000;
      while (bridge == null && SystemClock.uptimeMillis() < deadline) SystemClock.sleep(10);
      if (bridge == null) throw new Exception("Bind timeout");
      if (options != null && options.containsKey("closeSession")) {
        BridgeTests.Callback closed = new BridgeTests.Callback();
        bridge.closeSession(options.getString("closeSession"), closed);
        closed.await();
      }
      ForegroundState f = bridge.getForegroundState();
      SessionRequest open = new SessionRequest();
      open.requestId = "open-" + session;
      open.sessionId = session;
      open.taskId = "task-" + session;
      open.allowedPackages = new String[] {"com.example.guitraceprobe"};
      open.timeoutMs = 120000;
      BridgeTests.Callback ready = new BridgeTests.Callback();
      bridge.openSession(open, ready);
      ready.await();
      if (ready.error != null) throw new Exception(ready.error.code);
      for (int step = 1; step <= 12; step++) {
        ActionRequest r = new ActionRequest();
        r.requestId = "r-" + step + "-" + session;
        r.actionId = "a-" + step + "-" + session;
        r.sessionId = session;
        r.observationId = "obs-" + step;
        r.expectedPackage = f.packageName;
        r.expectedTaskId = f.taskId;
        r.width = f.width;
        r.height = f.height;
        r.rotation = f.rotation;
        r.stepIndex = step;
        r.type = step % 3 == 0 ? "SWIPE" : "TAP";
        r.x = f.width * (step % 2 == 0 ? .65f : .35f);
        r.y = f.height * .47f;
        r.x2 = f.width * .72f;
        r.y2 = f.height * .60f;
        r.durationMs = "TAP".equals(r.type) ? 40 : 300;
        BridgeTests.Callback cb = new BridgeTests.Callback();
        bridge.submitAction(r, cb);
        cb.await();
        if (cb.error != null || cb.action == null || !"COMPLETED".equals(cb.action.state))
          throw new Exception("Input failed");
        deadline = SystemClock.uptimeMillis() + 8000;
        boolean committed = false;
        while (SystemClock.uptimeMillis() < deadline) {
          VisualizationState state = bridge.getVisualizationState();
          if (r.actionId.equals(state.actionId) && state.firstFrameCommittedMonotonicNs > 0) {
            committed = true;
            break;
          }
          SystemClock.sleep(10);
        }
        if (!committed) throw new Exception("No committed marker: " + r.actionId);
        SystemClock.sleep(150);
      }
      result.putString("status", "passed");
      result.putInt("steps", 12);
      result.putString("session", session);
    } catch (Throwable failure) {
      result.putString("status", "failed");
      result.putString("error", failure.toString());
    } finally {
      try {
        if (bridge != null) {
          BridgeTests.Callback closed = new BridgeTests.Callback();
          bridge.closeSession(session, closed);
          closed.await();
        }
        context.unbindService(connection);
      } catch (Exception ignored) {
      }
    }
    finish(android.app.Activity.RESULT_OK, result);
  }
}
