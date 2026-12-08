package com.causalityflinger.agent;

import android.content.*;

/** Restore the selected local model after boot or an Agent package update, without a prompt. */
public final class LocalModelStartupReceiver extends BroadcastReceiver {
  @Override
  public void onReceive(Context context, Intent intent) {
    if (Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())
        || Intent.ACTION_MY_PACKAGE_REPLACED.equals(intent.getAction()))
      LiteRtService.startIfSelected(context);
  }
}
