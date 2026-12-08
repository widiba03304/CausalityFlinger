package com.causalityflinger.agent.power;

import android.app.Activity;
import android.content.*;
import android.content.pm.ResolveInfo;
import android.os.Bundle;

/** SystemUI gesture router. Ordinary camera launches are not redirected. */
public final class PowerEntryActivity extends Activity {
  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    try {
      Intent source = getIntent();
      if (source.getIntExtra("com.android.systemui.camera_launch_source", -1) == 1) {
        startForegroundService(
            new Intent("com.causalityflinger.agent.SHOW_PROMPT")
                .setComponent(
                    new ComponentName(
                        "com.causalityflinger.agent",
                        "com.causalityflinger.agent.PromptOverlayService")));
      } else {
        Intent camera = new Intent(source.getAction()).addCategory(Intent.CATEGORY_DEFAULT);
        for (ResolveInfo candidate : getPackageManager().queryIntentActivities(camera, 0)) {
          if (candidate.activityInfo == null
              || candidate.activityInfo.packageName.equals(getPackageName())) continue;
          // Preserve non-power camera gestures and keyguard shortcuts.
          startActivity(
              new Intent(camera)
                  .setComponent(
                      new ComponentName(
                          candidate.activityInfo.packageName, candidate.activityInfo.name))
                  .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
          break;
        }
      }
    } finally {
      finish();
    }
  }
}
