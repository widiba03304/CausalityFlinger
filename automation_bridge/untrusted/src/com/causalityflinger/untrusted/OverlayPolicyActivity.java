package com.causalityflinger.untrusted;

import android.app.Activity;
import android.os.Bundle;
import android.view.MotionEvent;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.FrameLayout;

/** Ordinary app fixture: overlay-hide policy and secure capture are different mechanisms. */
public final class OverlayPolicyActivity extends Activity {
  public void onCreate(Bundle state) {
    super.onCreate(state);
    String mode = getIntent().getStringExtra("mode");
    if ("hide".equals(mode)) getWindow().setHideOverlayWindows(true);
    if ("secure".equals(mode)) getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    FrameLayout content = new FrameLayout(this);
    content.setBackgroundColor(0xFF243451);
    setContentView(content);
    if ("keyboard".equals(mode)) {
      getWindow()
          .setSoftInputMode(
              WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN
                  | WindowManager.LayoutParams.SOFT_INPUT_ADJUST_NOTHING);
      content.setFocusableInTouchMode(true);
      content.requestFocus();
      content.setOnTouchListener(
          (v, event) -> {
            if (event.getActionMasked() == MotionEvent.ACTION_UP && content.getChildCount() == 0) {
              // No editor exists before the first click: restored IME focus must not
              // bring up the keyboard ahead of the input this fixture is testing.
              EditText input = new EditText(this);
              input.setSingleLine();
              input.setHint("Keyboard layer fixture");
              content.addView(input, new FrameLayout.LayoutParams(-1, 150));
              input.requestFocus();
              input.post(
                  () ->
                      getSystemService(InputMethodManager.class)
                          .showSoftInput(input, InputMethodManager.SHOW_IMPLICIT));
            }
            return true;
          });
    }
  }
}
