package com.causalityflinger.bridge;

import android.app.ActivityTaskManager;
import android.app.ActivityTaskManager.RootTaskInfo;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Point;
import android.hardware.HardwareBuffer;
import android.hardware.input.InputManager;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.os.UserHandle;
import android.provider.Settings;
import android.view.Display;
import android.view.InputDevice;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.SurfaceControl;
import android.view.WindowManager;
import android.view.WindowManagerGlobal;
import com.causalityflinger.bridge.api.*;
import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;

final class PlatformAdapter {
  static final class TargetMismatch extends RuntimeException {
    TargetMismatch(IllegalArgumentException cause) {
      super(cause);
    }
  }

  final Context context;
  private final InputManager input;
  private static volatile CaptureApi captureApi;

  /** Android 16 moved the hidden capture parcelables into ScreenCaptureInternal. */
  private static final class CaptureApi {
    final Constructor<?> builder;
    final Method secureLayers,
        excludeLayers,
        build,
        listener,
        captureDisplay,
        getBuffer,
        asBitmap,
        hardwareBuffer;
    final Method protectedContent;
    final Object securePolicy;
    final int protectedPolicy;

    CaptureApi() throws ReflectiveOperationException {
      Class<?> api;
      try {
        api = Class.forName("android.window.ScreenCaptureInternal");
      } catch (ClassNotFoundException legacy) {
        api = Class.forName("android.window.ScreenCapture");
      }
      String name = api.getName();
      Class<?> builderType = Class.forName(name + "$CaptureArgs$Builder");
      Class<?> argsType = Class.forName(name + "$CaptureArgs");
      Class<?> listenerType = Class.forName(name + "$ScreenCaptureListener");
      Class<?> syncType = Class.forName(name + "$SynchronousScreenCaptureListener");
      Class<?> bufferType = Class.forName(name + "$ScreenshotHardwareBuffer");
      builder = builderType.getConstructor();
      if (name.endsWith("ScreenCaptureInternal")) {
        Class<?> policies = Class.forName("android.window.ScreenCapture$ScreenCaptureParams");
        secureLayers = builderType.getMethod("setSecureContentPolicy", int.class);
        securePolicy = policies.getField("SECURE_CONTENT_POLICY_REDACT").getInt(null);
        protectedContent = builderType.getMethod("setProtectedContentPolicy", int.class);
        protectedPolicy = policies.getField("PROTECTED_CONTENT_POLICY_REDACT").getInt(null);
      } else {
        secureLayers = builderType.getMethod("setCaptureSecureLayers", boolean.class);
        securePolicy = Boolean.FALSE;
        protectedContent = null;
        protectedPolicy = 0;
      }
      excludeLayers = builderType.getMethod("setExcludeLayers", SurfaceControl[].class);
      build = builderType.getMethod("build");
      listener = api.getMethod("createSyncCaptureListener");
      captureDisplay =
          Class.forName("android.view.IWindowManager")
              .getMethod("captureDisplay", int.class, argsType, listenerType);
      getBuffer = syncType.getMethod("getBuffer");
      asBitmap = bufferType.getMethod("asBitmap");
      hardwareBuffer = bufferType.getMethod("getHardwareBuffer");
    }
  }

  private static CaptureApi captureApi() throws ReflectiveOperationException {
    CaptureApi value = captureApi;
    if (value == null)
      synchronized (PlatformAdapter.class) {
        value = captureApi;
        if (value == null) captureApi = value = new CaptureApi();
      }
    return value;
  }

  PlatformAdapter(Context context) {
    this.context = context;
    input = context.getSystemService(InputManager.class);
  }

  int bootCount() {
    return Settings.Global.getInt(context.getContentResolver(), Settings.Global.BOOT_COUNT, -1);
  }

  ForegroundState foreground() throws Exception {
    ForegroundState s = new ForegroundState();
    s.displayId = 0;
    s.userId = UserHandle.myUserId();
    s.bootCount = bootCount();
    Display d = context.getSystemService(WindowManager.class).getDefaultDisplay();
    Point size = new Point();
    d.getRealSize(size);
    s.width = size.x;
    s.height = size.y;
    s.rotation = d.getRotation();
    RootTaskInfo task = ActivityTaskManager.getService().getFocusedRootTaskInfo();
    if (task == null || task.topActivity == null || task.displayId != 0 || task.userId != s.userId)
      throw new IllegalStateException("No target window");
    s.taskId = task.taskId;
    s.packageName = task.topActivity.getPackageName();
    s.uid = context.getPackageManager().getPackageUid(s.packageName, 0);
    return s;
  }

  boolean motion(int action, float x, float y, long downTime, int targetUid) {
    MotionEvent event = MotionEvent.obtain(downTime, SystemClock.uptimeMillis(), action, x, y, 0);
    event.setSource(InputDevice.SOURCE_TOUCHSCREEN);
    event.setDisplayId(0);
    try {
      return input.injectInputEvent(
          event, InputManager.INJECT_INPUT_EVENT_MODE_WAIT_FOR_RESULT, targetUid);
    } catch (IllegalArgumentException mismatch) {
      throw new TargetMismatch(mismatch);
    } finally {
      event.recycle();
    }
  }

  boolean key(int action, int code, long downTime, int targetUid) {
    KeyEvent event =
        new KeyEvent(
            downTime,
            SystemClock.uptimeMillis(),
            action,
            code,
            0,
            0,
            KeyCharacterMap.VIRTUAL_KEYBOARD,
            0,
            0,
            InputDevice.SOURCE_KEYBOARD);
    event.setDisplayId(0);
    try {
      return input.injectInputEvent(
          event, InputManager.INJECT_INPUT_EVENT_MODE_WAIT_FOR_RESULT, targetUid);
    } catch (IllegalArgumentException mismatch) {
      throw new TargetMismatch(mismatch);
    }
  }

  CaptureResult capture(CaptureRequest request, ActionVisualizer visualizer) throws Exception {
    SurfaceControl[] overlays = visualizer.surfaces();
    if (visualizer.ready() && overlays.length == 0)
      throw new IllegalStateException("Overlay surface not ready");
    CaptureApi api = captureApi();
    Object builder = api.builder.newInstance();
    // Both supported APIs must provide secure-layer filtering and explicit
    // surface exclusion; an unknown API fails instead of weakening capture.
    api.secureLayers.invoke(builder, api.securePolicy);
    if (api.protectedContent != null) api.protectedContent.invoke(builder, api.protectedPolicy);
    if (!request.includeVisualization && overlays.length > 0)
      api.excludeLayers.invoke(builder, (Object) overlays);
    Object args = api.build.invoke(builder);
    Object listener = api.listener.invoke(null);
    VisualizationState before = visualizer.snapshot();
    long captureTime = System.nanoTime();
    api.captureDisplay.invoke(WindowManagerGlobal.getWindowManagerService(), 0, args, listener);
    Object buffer = api.getBuffer.invoke(listener);
    VisualizationState after = visualizer.snapshot();
    if (buffer == null) throw new IllegalStateException("Capture unavailable");
    HardwareBuffer hardware = (HardwareBuffer) api.hardwareBuffer.invoke(buffer);
    if (hardware == null) throw new IllegalStateException("Capture hardware buffer unavailable");
    File file = null;
    Bitmap bitmap = null;
    try {
      bitmap = (Bitmap) api.asBitmap.invoke(buffer);
      if (bitmap == null) throw new IllegalStateException("Capture bitmap unavailable");
      file = File.createTempFile("capture-", ".png", context.getCacheDir());
      int width = bitmap.getWidth(), height = bitmap.getHeight();
      try (FileOutputStream output = new FileOutputStream(file)) {
        if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, output))
          throw new IllegalStateException("PNG encoding failed");
      }
      CaptureResult result = new CaptureResult();
      result.requestId = request.requestId;
      result.observationId = request.observationId;
      result.overlayExcluded = !request.includeVisualization;
      result.overlayVisibleDuringCapture =
          before.visible && after.visible && before.actionId.equals(after.actionId);
      result.width = width;
      result.height = height;
      result.monotonicNs = captureTime;
      result.png = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY);
      return result;
    } finally {
      if (bitmap != null) bitmap.recycle();
      hardware.close();
      if (file != null) file.delete();
    }
  }
}
