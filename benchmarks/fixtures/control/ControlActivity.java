package com.causalityflinger.benchmarkfixture;

import android.app.*;
import android.os.Bundle;
import android.widget.*;

/** Independent control fixtures; contains no AndroidWorld goals or evaluator data. */
public final class ControlActivity extends Activity {
  LinearLayout root;
  TextView state, saved, setup;
  EditText message;
  boolean running;

  @Override
  public void onCreate(Bundle b) {
    super.onCreate(b);
    root = new LinearLayout(this);
    root.setOrientation(1);
    root.setPadding(32, 160, 32, 32);
    setContentView(root);
    TextView title = new TextView(this);
    title.setText("Control Fixture");
    title.setTextSize(26);
    root.addView(title);
    state = new TextView(this);
    state.setText("Operation stopped");
    root.addView(state);
    Button start = button("Start operation");
    start.setOnClickListener(
        v -> {
          running = !running;
          state.setText(running ? "Operation running" : "Operation stopped");
          start.setText(running ? "Pause operation" : "Start operation");
        });
    message = new EditText(this);
    message.setHint("Message");
    message.setSingleLine(true);
    root.addView(message);
    saved = new TextView(this);
    saved.setText("No saved message");
    root.addView(saved);
    button("Save message")
        .setOnClickListener(v -> saved.setText("Saved message: " + message.getText()));
    setup = new TextView(this);
    setup.setText("Setup not applied");
    root.addView(setup);
    button("Open setup")
        .setOnClickListener(
            v -> {
              EditText name = new EditText(this);
              name.setHint("Name");
              name.setText("default");
              AlertDialog dialog =
                  new AlertDialog.Builder(this)
                      .setTitle("Example setup")
                      .setView(name)
                      .setPositiveButton(
                          "Apply", (d, w) -> setup.setText("Setup applied: " + name.getText()))
                      .setNegativeButton("Cancel", null)
                      .setNeutralButton("Reset", null)
                      .create();
              dialog.setOnShowListener(
                  d -> dialog.getButton(-3).setOnClickListener(w -> name.setText("default")));
              dialog.show();
            });
    button("Request notifications")
        .setOnClickListener(
            v -> requestPermissions(new String[] {"android.permission.POST_NOTIFICATIONS"}, 1));
  }

  Button button(String text) {
    Button b = new Button(this);
    b.setText(text);
    root.addView(b);
    return b;
  }
}
