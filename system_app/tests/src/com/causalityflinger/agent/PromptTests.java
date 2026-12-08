package com.causalityflinger.agent;

import android.app.UiAutomation;
import android.content.*;
import android.os.*;
import android.test.InstrumentationTestCase;
import android.view.*;
import java.io.*;

/** Real overlay focus, original-task preservation and explicit-submit behavior; no model calls. */
public final class PromptTests extends InstrumentationTestCase {
  private PromptOverlayService service;
  private Context context;
  private String originalTask;
  private static final int FLAGS = UiAutomation.FLAG_DONT_SUPPRESS_ACCESSIBILITY_SERVICES;

  private String shell(String command) throws Exception {
    try (InputStream input =
            new ParcelFileDescriptor.AutoCloseInputStream(
                getInstrumentation().getUiAutomation(FLAGS).executeShellCommand(command));
        ByteArrayOutputStream out = new ByteArrayOutputStream()) {
      byte[] buffer = new byte[1024];
      int n;
      while ((n = input.read(buffer)) != -1) out.write(buffer, 0, n);
      return out.toString("UTF-8");
    }
  }

  private String foreground() throws Exception {
    for (String line : shell("dumpsys activity activities").split("\\n"))
      if (line.contains("topResumedActivity=")) return line.trim();
    return "";
  }

  private void show() throws Exception {
    show(new Intent(context, PromptOverlayService.class).setAction(PromptOverlayService.SHOW));
  }

  private void show(Intent intent) throws Exception {
    getInstrumentation().runOnMainSync(() -> context.startForegroundService(intent));
    long end = SystemClock.uptimeMillis() + 7000;
    while (SystemClock.uptimeMillis() < end) {
      service = PromptOverlayService.current;
      if (service != null
          && service.root != null
          && service.root.isAttachedToWindow()
          && service.root.hasWindowFocus()
          && service.root.getAlpha() >= .99f) return;
      SystemClock.sleep(30);
    }
    fail("Modal did not become interactive");
  }

  @Override
  protected void setUp() throws Exception {
    super.setUp();
    context = getInstrumentation().getTargetContext();
    shell("input keyevent 224");
    shell("wm dismiss-keyguard");
    shell("am start -S -W -a android.settings.SETTINGS");
    originalTask = foreground();
    assertTrue(originalTask.contains("com.android.settings/"));
    show();
  }

  @Override
  protected void tearDown() throws Exception {
    if (service != null) getInstrumentation().runOnMainSync(() -> service.close(false, null));
    long end = SystemClock.uptimeMillis() + 3000;
    while (PromptOverlayService.current != null && SystemClock.uptimeMillis() < end)
      SystemClock.sleep(20);
    super.tearDown();
  }

  public void testModalKeepsOriginalActivityAndRequiresExplicitSubmit() throws Exception {
    assertEquals(originalTask, foreground());
    assertFalse(PromptExecutionService.isRunning());
    getInstrumentation()
        .runOnMainSync(
            () -> {
              assertEquals(
                  WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                  ((WindowManager.LayoutParams) service.root.getLayoutParams()).type);
              assertFalse(service.input.isSaveEnabled());
              assertEquals(View.IMPORTANT_FOR_AUTOFILL_NO, service.input.getImportantForAutofill());
              assertEquals("", service.input.getText().toString());
              assertFalse(service.send.isEnabled());
            });
    android.content.pm.ServiceInfo info =
        context
            .getPackageManager()
            .getServiceInfo(new ComponentName(context, PromptOverlayService.class), 0);
    assertEquals("com.causalityflinger.permission.AUTOMATE_UI", info.permission);
    assertTrue(info.exported);
  }

  public void testBlankPromptDoesNotEnableSendOrStartRuntime() throws Exception {
    getInstrumentation()
        .runOnMainSync(
            () -> {
              service.input.setText("   ");
              assertFalse(service.send.isEnabled());
            });
    assertFalse(PromptExecutionService.isRunning());
    assertEquals(originalTask, foreground());
  }

  public void testPromptInputIsBounded() throws Exception {
    getInstrumentation()
        .runOnMainSync(
            () -> {
              char[] chars = new char[2500];
              java.util.Arrays.fill(chars, 'x');
              service.input.setText(new String(chars));
              assertEquals(2000, service.input.length());
              assertTrue(service.send.isEnabled());
            });
    assertFalse(PromptExecutionService.isRunning());
  }

  public void testRepeatedPowerEntryPreservesOneModalAndDraft() throws Exception {
    PromptOverlayService first = service;
    View root = service.root;
    getInstrumentation().runOnMainSync(() -> service.input.setText("Open a menu"));
    show();
    assertSame(first, service);
    assertSame(root, service.root);
    getInstrumentation()
        .runOnMainSync(() -> assertEquals("Open a menu", service.input.getText().toString()));
    assertEquals(originalTask, foreground());
    assertFalse(PromptExecutionService.isRunning());
  }

  public void testClosingRestoresOriginalScreenWithoutInput() throws Exception {
    View root = service.root;
    getInstrumentation()
        .runOnMainSync(() -> service.root.findViewById(R.id.prompt_close).performClick());
    long end = SystemClock.uptimeMillis() + 3000;
    while (root.isAttachedToWindow() && SystemClock.uptimeMillis() < end) SystemClock.sleep(30);
    assertFalse(root.isAttachedToWindow());
    assertEquals(originalTask, foreground());
    assertFalse(PromptExecutionService.isRunning());
  }

  public void testAnswerReopensModalOverOriginalAppWithScrollableText() throws Exception {
    getInstrumentation().runOnMainSync(() -> service.close(false, null));
    long end = SystemClock.uptimeMillis() + 3000;
    while (PromptOverlayService.current != null && SystemClock.uptimeMillis() < end)
      SystemClock.sleep(20);
    assertNull(PromptOverlayService.current);
    String answer =
        "A multiline answer.\n"
            + String.join("", java.util.Collections.nCopies(30, "읽을 수 있는 응답입니다.\n"));
    show(PromptOverlayService.answerIntent(context, answer));
    getInstrumentation()
        .runOnMainSync(
            () -> {
              android.widget.TextView text = service.root.findViewById(R.id.prompt_answer);
              assertTrue(text.isShown());
              assertEquals(answer, text.getText().toString());
              assertTrue(((View) text.getParent()).canScrollVertically(1));
              assertFalse(service.input.isShown());
              assertFalse(service.send.isShown());
              assertFalse(service.root.getRootWindowInsets().isVisible(WindowInsets.Type.ime()));
            });
    assertEquals(originalTask, foreground());
  }

  public void testModalRemainsAboveKeyboard() throws Exception {
    String previous = shell("settings get secure show_ime_with_hard_keyboard").trim();
    try {
      shell("settings put secure show_ime_with_hard_keyboard 1");
      getInstrumentation()
          .runOnMainSync(
              () -> {
                service.input.requestFocus();
                service
                    .input
                    .getContext()
                    .getSystemService(android.view.inputmethod.InputMethodManager.class)
                    .showSoftInput(service.input, 0);
              });
      long end = SystemClock.uptimeMillis() + 7000;
      boolean[] geometry = new boolean[2];
      // Insets visibility precedes the layout/animation that places the panel.
      // Read the resulting geometry on the UI thread and assert on the test thread.
      while (SystemClock.uptimeMillis() < end) {
        getInstrumentation()
            .runOnMainSync(
                () -> {
                  WindowInsets insets = service.root.getRootWindowInsets();
                  geometry[0] = insets != null && insets.isVisible(WindowInsets.Type.ime());
                  View panel = service.root.findViewById(R.id.prompt_panel);
                  int[] position = new int[2];
                  panel.getLocationOnScreen(position);
                  geometry[1] =
                      geometry[0]
                          && position[1] >= 0
                          && position[1] + panel.getHeight()
                              <= service.root.getHeight()
                                  - insets.getInsets(WindowInsets.Type.ime()).bottom
                                  + 1;
                });
        if (geometry[0] && geometry[1]) break;
        SystemClock.sleep(40);
      }
      assertTrue("Keyboard never appeared", geometry[0]);
      assertTrue("Modal hidden by keyboard", geometry[1]);
      assertEquals(originalTask, foreground());
    } finally {
      if ("null".equals(previous)) shell("settings delete secure show_ime_with_hard_keyboard");
      else shell("settings put secure show_ime_with_hard_keyboard " + previous);
    }
  }
}
