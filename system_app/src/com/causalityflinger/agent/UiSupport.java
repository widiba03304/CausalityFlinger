package com.causalityflinger.agent;

import android.app.Activity;
import android.graphics.Insets;
import android.view.View;
import android.view.WindowInsets;
import java.text.NumberFormat;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

final class UiSupport {
  // Serialized disk/Keystore work survives Activity recreation without racing writes.
  static final ExecutorService IO = Executors.newSingleThreadExecutor();

  static void insets(Activity activity) {
    activity.getWindow().setDecorFitsSystemWindows(false);
    View root = activity.findViewById(R.id.root);
    root.setOnApplyWindowInsetsListener(
        (view, windowInsets) -> {
          Insets insets =
              windowInsets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime());
          view.setPadding(insets.left, insets.top, insets.right, insets.bottom);
          return windowInsets;
        });
    root.requestApplyInsets();
  }

  static String modelDetail(Activity activity, ModelInfo model) {
    String vision =
        activity.getString(
            !model.capabilitiesKnown
                ? R.string.vision_unknown
                : model.supportsImages ? R.string.vision_yes : R.string.vision_no);
    return model.contextLength > 0
        ? vision
            + " · "
            + activity.getString(
                R.string.context_tokens,
                NumberFormat.getIntegerInstance().format(model.contextLength))
        : vision;
  }
}
