package com.causalityflinger.agent;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/** Compatibility entry only: no task UI, prompt content or Activity window. */
public final class PromptActivity extends Activity {
  static final String PREFS = "prompt_runtime";

  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    try {
      startForegroundService(
          new Intent(this, PromptOverlayService.class).setAction(PromptOverlayService.SHOW));
    } finally {
      finish();
    }
  }
}
