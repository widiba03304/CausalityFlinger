package com.example.guitraceprobe;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** A native View fixture: real touch/key delivery must cause an HWUI/Skia frame. */
public final class ProbeActivity extends Activity {
  @Override
  public void onCreate(Bundle state) {
    super.onCreate(state);
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    final FrameLayout root = new FrameLayout(this);
    final CounterView counter = new CounterView(this);
    root.addView(
        counter,
        new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

    // Keep the original center-screen raw touch/key fixture unobscured. The native
    // controls below occupy only the bottom portion and have stable public IDs.
    final LinearLayout controls = new LinearLayout(this);
    controls.setOrientation(LinearLayout.VERTICAL);
    controls.setPadding(dp(16), dp(4), dp(16), dp(8));
    controls.setOnApplyWindowInsetsListener(
        new View.OnApplyWindowInsetsListener() {
          public WindowInsets onApplyWindowInsets(View view, WindowInsets insets) {
            // Keep the native controls above three-button/gesture navigation.
            view.setPadding(dp(16), dp(4), dp(16), dp(8) + insets.getSystemWindowInsetBottom());
            return insets;
          }
        });
    controls.setBackgroundColor(Color.rgb(238, 244, 250));
    final EditText editor = new EditText(this);
    editor.setId(android.R.id.edit);
    editor.setContentDescription("probe_editor");
    editor.setHint("InputConnection probe");
    editor.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
    editor.setSingleLine(true);
    editor.setShowSoftInputOnFocus(false);

    final TextView status = new TextView(this);
    status.setId(android.R.id.text1);
    status.setContentDescription("probe_status");
    status.setText("ready");
    status.setTextColor(Color.rgb(20, 40, 62));
    status.setGravity(Gravity.CENTER_VERTICAL);

    final Button apply = new Button(this);
    apply.setId(android.R.id.button1);
    apply.setContentDescription("probe_apply");
    apply.setText("Apply InputConnection");
    apply.setOnClickListener(
        new View.OnClickListener() {
          @Override
          public void onClick(View view) {
            applyInputConnection(editor, status);
          }
        });
    apply.setOnLongClickListener(
        new View.OnLongClickListener() {
          @Override
          public boolean onLongClick(View view) {
            status.setText("long_clicked");
            return true;
          }
        });

    final Button openDialog = new Button(this);
    openDialog.setId(android.R.id.button2);
    openDialog.setContentDescription("probe_dialog");
    openDialog.setText("Open dialog");
    openDialog.setOnClickListener(
        new View.OnClickListener() {
          @Override
          public void onClick(View view) {
            final AlertDialog dialog =
                new AlertDialog.Builder(ProbeActivity.this)
                    .setTitle("Probe dialog")
                    .setMessage("Window focus probe")
                    .setPositiveButton(
                        "Close",
                        new DialogInterface.OnClickListener() {
                          @Override
                          public void onClick(DialogInterface window, int which) {}
                        })
                    .create();
            dialog.setOnDismissListener(
                new DialogInterface.OnDismissListener() {
                  @Override
                  public void onDismiss(DialogInterface window) {
                    status.setText("dialog_closed");
                  }
                });
            dialog.setOnShowListener(
                new DialogInterface.OnShowListener() {
                  @Override
                  public void onShow(DialogInterface window) {
                    dialog
                        .getButton(AlertDialog.BUTTON_POSITIVE)
                        .setContentDescription("probe_dialog_close");
                  }
                });
            status.setText("dialog_open");
            dialog.show();
          }
        });

    controls.addView(editor, controlParams(48));
    controls.addView(apply, controlParams(44));
    controls.addView(openDialog, controlParams(44));
    controls.addView(status, controlParams(28));
    root.addView(
        controls,
        new FrameLayout.LayoutParams(
            FrameLayout.LayoutParams.MATCH_PARENT,
            FrameLayout.LayoutParams.WRAP_CONTENT,
            Gravity.BOTTOM));
    setContentView(root);
    // EditText is deliberately not the initial keyboard target. Existing raw touch
    // and DPAD_DOWN checks must still change the background counter from 0 to 1 to 2.
    counter.requestFocus();
  }

  private int dp(int value) {
    return Math.round(value * getResources().getDisplayMetrics().density);
  }

  private LinearLayout.LayoutParams controlParams(int height) {
    return new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(height));
  }

  private static void applyInputConnection(EditText editor, TextView status) {
    editor.requestFocus();
    editor.setText("");
    editor.setSelection(0);
    final InputConnection connection = editor.onCreateInputConnection(new EditorInfo());
    if (connection == null) {
      status.setText("no_connection");
      return;
    }
    // Exercise the actual public InputConnection implementation directly. This
    // intentionally does not claim to test IPC from a running input-method service.
    boolean applied;
    connection.beginBatchEdit();
    try {
      applied = connection.setComposingText("agent", 1);
      applied &= connection.finishComposingText();
      applied &= connection.commitText("!", 1);
      applied &= connection.deleteSurroundingText(1, 0);
      applied &= connection.commitText("x", 1);
      applied &= connection.deleteSurroundingTextInCodePoints(1, 0);
    } finally {
      connection.endBatchEdit();
      connection.closeConnection();
    }
    status.setText(applied && "agent".contentEquals(editor.getText()) ? "applied" : "input_failed");
  }

  private static final class CounterView extends View {
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private int counter;
    private int settlingFrames;
    private int downs, moves, ups, cancels, keyDowns, keyUps, lastKeyDown, lastKeyUp;
    private float downRawX, downRawY, upRawX, upRawY;
    private long downEventMs, upEventMs;

    CounterView(Context context) {
      super(context);
      setFocusableInTouchMode(true);
      requestFocus();
      setContentDescription("counter=0");
    }

    private void increment() {
      counter++;
      // Submit subsequent real frames so delayed GPU/present fence reports can drain.
      settlingFrames = 16;
      setContentDescription("counter=" + counter);
      invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
      canvas.drawColor(Color.rgb(20, 40, 62));
      paint.setColor(Color.WHITE);
      paint.setTextSize(64);
      canvas.drawText("GUI trace probe", 72, 160, paint);
      paint.setTextSize(52);
      canvas.drawText("Touch or press D-pad down", 72, 260, paint);
      paint.setColor(Color.rgb(84, 210, 184));
      canvas.drawRoundRect(
          72, getHeight() * .40f, getWidth() - 72, getHeight() * .67f, 32, 32, paint);
      paint.setColor(Color.rgb(20, 40, 62));
      paint.setTextSize(90);
      canvas.drawText("Input count: " + counter, 120, getHeight() * .55f, paint);
      if (settlingFrames > 0) {
        settlingFrames--;
        postInvalidateOnAnimation();
      }
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
      switch (event.getActionMasked()) {
        case MotionEvent.ACTION_DOWN:
          downs++;
          downRawX = event.getRawX();
          downRawY = event.getRawY();
          downEventMs = event.getEventTime();
          break;
        case MotionEvent.ACTION_MOVE:
          moves++;
          break;
        case MotionEvent.ACTION_UP:
          ups++;
          upRawX = event.getRawX();
          upRawY = event.getRawY();
          upEventMs = event.getEventTime();
          break;
        case MotionEvent.ACTION_CANCEL:
          cancels++;
          break;
      }
      if (event.getActionMasked() == MotionEvent.ACTION_UP) {
        increment();
        performClick();
      }
      return true;
    }

    @Override
    public boolean performClick() {
      super.performClick();
      return true;
    }

    @Override
    public boolean onKeyDown(int code, KeyEvent event) {
      if (probeKey(code)) {
        if (event.getRepeatCount() == 0) {
          keyDowns++;
          lastKeyDown = code;
        }
        if (code == KeyEvent.KEYCODE_DPAD_DOWN && event.getRepeatCount() == 0) increment();
        return true;
      }
      return super.onKeyDown(code, event);
    }

    @Override
    public boolean onKeyUp(int code, KeyEvent event) {
      if (probeKey(code)) {
        keyUps++;
        lastKeyUp = code;
        return true;
      }
      return super.onKeyUp(code, event);
    }

    private static boolean probeKey(int code) {
      switch (code) {
        case 4:
        case 19:
        case 20:
        case 21:
        case 22:
        case 23:
        case 61:
        case 66:
        case 67:
        case 111:
        case 112:
        case 122:
        case 123:
          return true;
        default:
          return false;
      }
    }

    @Override
    public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo info) {
      super.onInitializeAccessibilityNodeInfo(info);
      Bundle e = info.getExtras();
      e.putInt("probe_downs", downs);
      e.putInt("probe_moves", moves);
      e.putInt("probe_ups", ups);
      e.putInt("probe_cancels", cancels);
      e.putFloat("probe_down_x", downRawX);
      e.putFloat("probe_down_y", downRawY);
      e.putFloat("probe_up_x", upRawX);
      e.putFloat("probe_up_y", upRawY);
      e.putLong("probe_down_ms", downEventMs);
      e.putLong("probe_up_ms", upEventMs);
      e.putInt("probe_key_downs", keyDowns);
      e.putInt("probe_key_ups", keyUps);
      e.putInt("probe_key_down_code", lastKeyDown);
      e.putInt("probe_key_up_code", lastKeyUp);
    }
  }

  /** Real scrollable content; the Bridge tests assert its visible scroll offset. */
  public static final class ScrollScreen extends Activity {
    public void onCreate(Bundle state) {
      super.onCreate(state);
      getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
      final boolean horizontal = getIntent().getBooleanExtra("horizontal", false);
      LinearLayout root = new LinearLayout(this);
      root.setOrientation(LinearLayout.VERTICAL);
      root.setBackgroundColor(0xFFF2F5FA);
      final TextView status = new TextView(this);
      status.setTextSize(18);
      status.setText("Scroll offset: 0");
      status.setContentDescription("scroll_offset=0");
      root.addView(
          status,
          new LinearLayout.LayoutParams(
              -1, (int) (64 * getResources().getDisplayMetrics().density)));
      ViewGroup scroller;
      if (horizontal) {
        HorizontalScrollView scroll = new HorizontalScrollView(this);
        scroll.setFillViewport(true);
        scroller = scroll;
      } else {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroller = scroll;
      }
      scroller.setContentDescription("scroll_surface");
      LinearLayout content = new LinearLayout(this);
      content.setOrientation(horizontal ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
      float density = getResources().getDisplayMetrics().density;
      for (int i = 0; i < 60; i++) {
        TextView row = new TextView(this);
        row.setText("Item " + (i + 1));
        row.setTextSize(22);
        row.setGravity(Gravity.CENTER);
        row.setTextColor(0xFF21384F);
        row.setBackgroundColor(i % 2 == 0 ? 0xFFE0EAF5 : 0xFFF4F7FB);
        content.addView(
            row,
            new LinearLayout.LayoutParams(
                horizontal ? (int) (180 * density) : -1, horizontal ? -1 : (int) (64 * density)));
      }
      scroller.addView(
          content, new ViewGroup.LayoutParams(horizontal ? -2 : -1, horizontal ? -1 : -2));
      scroller.setOnScrollChangeListener(
          new View.OnScrollChangeListener() {
            public void onScrollChange(View v, int x, int y, int oldX, int oldY) {
              int offset = horizontal ? x : y;
              status.setText("Scroll offset: " + offset);
              status.setContentDescription("scroll_offset=" + offset);
            }
          });
      root.addView(scroller, new LinearLayout.LayoutParams(-1, 0, 1));
      setContentView(root);
    }
  }
}
