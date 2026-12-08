package com.causalityflinger.untrusted;

import android.app.Activity;
import android.content.*;
import android.os.Bundle;
import android.os.IBinder;
import android.widget.TextView;

public final class DeniedActivity extends Activity {
  public void onCreate(Bundle state) {
    super.onCreate(state);
    TextView label = new TextView(this);
    label.setTextSize(24);
    setContentView(label);
    try {
      boolean bound =
          bindService(
              new Intent()
                  .setComponent(
                      new ComponentName(
                          "com.causalityflinger.bridge",
                          "com.causalityflinger.bridge.AutomationBridgeService")),
              new ServiceConnection() {
                public void onServiceConnected(ComponentName name, IBinder service) {
                  label.setText("UNEXPECTED_ACCESS");
                  label.setContentDescription("unexpected_access");
                }

                public void onServiceDisconnected(ComponentName name) {}
              },
              BIND_AUTO_CREATE);
      if (!bound) {
        label.setText("Service not found");
        label.setContentDescription("service_not_found");
      }
    } catch (SecurityException expected) {
      label.setText("Bridge access denied");
      label.setContentDescription("permission_denied");
    }
  }
}
