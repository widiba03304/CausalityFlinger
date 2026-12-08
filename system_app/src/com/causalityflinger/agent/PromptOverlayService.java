package com.causalityflinger.agent;

import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.hardware.display.DisplayManager;
import android.os.*;
import android.text.*;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;

/** Focusable modal window over the current task. It never starts a prompt Activity. */
public final class PromptOverlayService extends Service {
  public static final String SHOW = "com.causalityflinger.agent.SHOW_PROMPT",
      HIDE = "com.causalityflinger.agent.HIDE_PROMPT";
  private static final String SHOW_ANSWER = "com.causalityflinger.agent.SHOW_ANSWER";
  private static final String ANSWER = "answer";
  private static final int NOTICE = 43;
  static volatile PromptOverlayService current;
  ModalRoot root;
  EditText input;
  TextView status;
  ImageButton send;
  private TextView stop;
  private TextView answerText;
  private ScrollView answerScroll;
  private LinearLayout footer;
  private FrameLayout panel;
  private WindowManager windows;
  private Context visual;
  private WindowManager.LayoutParams params;
  private boolean closing, attached;
  private Runnable afterClose;
  private final Handler main = new Handler(Looper.getMainLooper());
  private final SharedPreferences.OnSharedPreferenceChangeListener listener =
      (prefs, key) -> main.post(this::refresh);
  private final BroadcastReceiver screenOff =
      new BroadcastReceiver() {
        public void onReceive(Context c, Intent i) {
          // The first power press can queue SCREEN_OFF before the double-press wake.
          // Ignore that stale broadcast when the display has already woken again.
          if (getSystemService(PowerManager.class).isInteractive()) return;
          afterClose = null;
          closing = true;
          remove();
        }
      };

  private int dp(float value) {
    return Math.round(value * getResources().getDisplayMetrics().density);
  }

  private String label(int id) {
    return (visual == null ? this : visual).getString(id);
  }

  static Intent answerIntent(Context context, String answer) {
    return new Intent(context, PromptOverlayService.class)
        .setAction(SHOW_ANSWER)
        .putExtra(ANSWER, answer);
  }

  @Override
  public IBinder onBind(Intent intent) {
    return null;
  }

  @Override
  public void onCreate() {
    super.onCreate();
    current = this;
    Context display =
        createDisplayContext(
            getSystemService(DisplayManager.class).getDisplay(Display.DEFAULT_DISPLAY));
    Context window =
        display.createWindowContext(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY, null);
    android.os.LocaleList locales =
        getSystemService(android.app.LocaleManager.class).getApplicationLocales();
    if (!locales.isEmpty()) {
      Configuration configuration = new Configuration(window.getResources().getConfiguration());
      configuration.setLocales(locales);
      window = window.createConfigurationContext(configuration);
    }
    visual = new ContextThemeWrapper(window, R.style.PromptOverlayTheme);
    windows = visual.getSystemService(WindowManager.class);
    getSystemService(NotificationManager.class)
        .createNotificationChannel(
            new NotificationChannel(
                "agent_prompt", label(R.string.prompt_title), NotificationManager.IMPORTANCE_MIN));
    registerReceiver(
        screenOff, new IntentFilter(Intent.ACTION_SCREEN_OFF), Context.RECEIVER_NOT_EXPORTED);
    getSharedPreferences(PromptActivity.PREFS, 0)
        .registerOnSharedPreferenceChangeListener(listener);
  }

  @Override
  public int onStartCommand(Intent intent, int flags, int startId) {
    if (intent != null && HIDE.equals(intent.getAction())) {
      close(true, null);
      return START_NOT_STICKY;
    }
    String answer =
        intent != null && SHOW_ANSWER.equals(intent.getAction())
            ? intent.getStringExtra(ANSWER)
            : null;
    PendingIntent hide =
        PendingIntent.getForegroundService(
            this,
            9,
            new Intent(this, PromptOverlayService.class).setAction(HIDE),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    startForeground(
        NOTICE,
        new Notification.Builder(this, "agent_prompt")
            .setSmallIcon(android.R.drawable.ic_menu_compass)
            .setContentTitle(label(R.string.prompt_title))
            .setContentText(label(R.string.prompt_close))
            .setContentIntent(hide)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .build());
    PowerManager power = getSystemService(PowerManager.class);
    if (!android.provider.Settings.canDrawOverlays(this)
        || getSystemService(KeyguardManager.class).isKeyguardLocked()
        || (answer != null && !power.isInteractive())) {
      if (root != null) close(false, null);
      else stopSelf();
      return START_NOT_STICKY;
    }
    if (root != null) {
      if (answer != null && !closing) displayAnswer(answer);
      else refresh();
      return START_NOT_STICKY;
    }
    // A user opening the composer can wake the display. Answer delivery leaves a sleeping display
    // off.
    if (!power.isInteractive())
      power
          .newWakeLock(
              PowerManager.SCREEN_BRIGHT_WAKE_LOCK | PowerManager.ACQUIRE_CAUSES_WAKEUP,
              "CausalityAgent:prompt")
          .acquire(1500);
    show(answer);
    return START_NOT_STICKY;
  }

  private TextView text(String value, float size, int color) {
    TextView view = new TextView(visual);
    view.setText(value);
    view.setTextSize(size);
    view.setTextColor(color);
    view.setFontFeatureSettings("kern");
    return view;
  }

  private GradientDrawable fill(int color, int radius) {
    GradientDrawable draw = new GradientDrawable();
    draw.setColor(color);
    draw.setCornerRadius(dp(radius));
    return draw;
  }

  private void show(String answer) {
    closing = false;
    root = new ModalRoot(visual);
    root.setClipChildren(false);
    root.setClipToPadding(false);
    View scrim = new View(visual);
    scrim.setBackgroundColor(0x19090C18);
    scrim.setOnClickListener(v -> close(true, null));
    root.addView(scrim, new FrameLayout.LayoutParams(-1, -1));
    panel = new FrameLayout(visual);
    panel.setId(R.id.prompt_panel);
    panel.setClipChildren(false);
    panel.setClipToPadding(false);
    panel.setOnClickListener(v -> {});
    View halo = new Rim(visual, true);
    halo.setRenderEffect(RenderEffect.createBlurEffect(dp(9), dp(9), Shader.TileMode.DECAL));
    panel.addView(halo, new FrameLayout.LayoutParams(-1, -1));
    panel.addView(new Rim(visual, false), new FrameLayout.LayoutParams(-1, -1));
    LinearLayout content = new LinearLayout(visual);
    content.setOrientation(LinearLayout.VERTICAL);
    content.setPadding(dp(24), dp(20), dp(20), dp(16));
    FrameLayout.LayoutParams inside = new FrameLayout.LayoutParams(-1, -2);
    inside.setMargins(dp(8), dp(8), dp(8), dp(8));
    panel.addView(content, inside);
    LinearLayout header = new LinearLayout(visual);
    header.setGravity(Gravity.CENTER_VERTICAL);
    Orb orb = new Orb(visual);
    header.addView(orb, new LinearLayout.LayoutParams(dp(36), dp(36)));
    TextView title = text(label(R.string.prompt_brand), 14, 0xFFDEE3EE);
    title.setLetterSpacing(.035f);
    title.setTypeface(android.graphics.Typeface.create("sans-serif-medium", 0));
    LinearLayout.LayoutParams titleSpace = new LinearLayout.LayoutParams(0, -2, 1);
    titleSpace.setMarginStart(dp(10));
    header.addView(title, titleSpace);
    ImageButton dismiss = new ImageButton(visual);
    dismiss.setId(R.id.prompt_close);
    dismiss.setContentDescription(label(R.string.prompt_close));
    dismiss.setImageDrawable(new Mark(false));
    dismiss.setBackground(fill(0x10FFFFFF, 24));
    dismiss.setPadding(dp(14), dp(14), dp(14), dp(14));
    dismiss.setOnClickListener(v -> close(true, null));
    header.addView(dismiss, new LinearLayout.LayoutParams(dp(44), dp(44)));
    content.addView(header);
    answerScroll =
        new ScrollView(visual) {
          @Override
          protected void onMeasure(int width, int height) {
            int limit = Math.min(dp(320), getResources().getDisplayMetrics().heightPixels / 2);
            if (MeasureSpec.getMode(height) != MeasureSpec.UNSPECIFIED)
              limit = Math.min(limit, MeasureSpec.getSize(height));
            super.onMeasure(width, MeasureSpec.makeMeasureSpec(limit, MeasureSpec.AT_MOST));
          }
        };
    answerScroll.setVisibility(View.GONE);
    answerText = text("", 18, 0xFFF4F5FC);
    answerText.setId(R.id.prompt_answer);
    answerText.setPadding(0, dp(12), dp(8), dp(8));
    answerText.setLineSpacing(dp(3), 1);
    answerText.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
    answerScroll.addView(answerText, new ScrollView.LayoutParams(-1, -2));
    content.addView(answerScroll, new LinearLayout.LayoutParams(-1, -2));
    input = new EditText(visual);
    input.setId(R.id.prompt_input);
    input.setHint(R.string.prompt_modal_hint);
    input.setTextColor(0xFFF4F5FC);
    input.setHintTextColor(0xFF9AA3B7);
    input.setTextSize(22);
    input.setTypeface(android.graphics.Typeface.create("sans-serif", 0));
    input.setBackground(null);
    input.setGravity(Gravity.TOP | Gravity.START);
    input.setMinLines(2);
    input.setMaxLines(4);
    input.setInputType(
        android.text.InputType.TYPE_CLASS_TEXT
            | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
            | android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
    input.setFilters(
        new android.text.InputFilter[] {new android.text.InputFilter.LengthFilter(2000)});
    input.setSaveEnabled(false);
    input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
    input.setPadding(0, dp(14), dp(4), dp(18));
    content.addView(input, new LinearLayout.LayoutParams(-1, -2));
    footer = new LinearLayout(visual);
    footer.setGravity(Gravity.CENTER_VERTICAL);
    status = text(label(R.string.prompt_modal_scope), 12, 0xFF9FAAC0);
    status.setId(R.id.prompt_status);
    status.setMaxLines(3);
    status.setLineSpacing(dp(2), 1);
    footer.addView(status, new LinearLayout.LayoutParams(0, -2, 1));
    stop = text(label(R.string.prompt_stop), 13, 0xFFF0C5D3);
    stop.setId(R.id.prompt_stop);
    stop.setGravity(Gravity.CENTER);
    stop.setPadding(dp(12), 0, dp(12), 0);
    stop.setBackground(fill(0x22E58EAD, 24));
    stop.setOnClickListener(
        v ->
            close(
                true,
                () ->
                    startService(
                        new Intent(this, PromptExecutionService.class)
                            .setAction(PromptExecutionService.STOP))));
    footer.addView(stop, new LinearLayout.LayoutParams(-2, dp(48)));
    send = new ImageButton(visual);
    send.setId(R.id.prompt_send);
    send.setContentDescription(label(R.string.prompt_send));
    send.setImageDrawable(new Mark(true));
    send.setPadding(dp(13), dp(13), dp(13), dp(13));
    GradientDrawable sendFill =
        new GradientDrawable(
            GradientDrawable.Orientation.TL_BR, new int[] {0xFFDBE9FF, 0xFFC6C8FB});
    sendFill.setCornerRadius(dp(24));
    send.setBackground(sendFill);
    send.setOnClickListener(v -> submit());
    LinearLayout.LayoutParams sendSpace = new LinearLayout.LayoutParams(dp(48), dp(48));
    sendSpace.setMarginStart(dp(12));
    footer.addView(send, sendSpace);
    content.addView(footer);
    FrameLayout.LayoutParams card =
        new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
    card.setMargins(dp(12), 0, dp(12), dp(22));
    root.addView(panel, card);
    params =
        new WindowManager.LayoutParams(
            -1,
            -1,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED
                | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
                | WindowManager.LayoutParams.FLAG_DIM_BEHIND
                | WindowManager.LayoutParams.FLAG_BLUR_BEHIND,
            PixelFormat.TRANSLUCENT);
    params.setTitle("CausalityAgentPromptModal");
    params.dimAmount = .08f;
    params.setBlurBehindRadius(dp(18));
    params.gravity = Gravity.TOP | Gravity.START;
    params.softInputMode =
        WindowManager.LayoutParams.SOFT_INPUT_ADJUST_NOTHING
            | WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE;
    if (answer != null) displayAnswer(answer);
    params.layoutInDisplayCutoutMode =
        WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
    root.setOnApplyWindowInsetsListener(
        (view, insets) -> {
          place(insets);
          return insets;
        });
    root.setWindowInsetsAnimationCallback(
        new WindowInsetsAnimation.Callback(
            WindowInsetsAnimation.Callback.DISPATCH_MODE_CONTINUE_ON_SUBTREE) {
          @Override
          public WindowInsets onProgress(
              WindowInsets insets, java.util.List<WindowInsetsAnimation> animations) {
            place(insets);
            return insets;
          }
        });
    root.addOnLayoutChangeListener(
        (v, l, t, r, b, ol, ot, or, ob) -> {
          if (r - l != or - ol || b - t != ob - ot) place(root.getRootWindowInsets());
        });
    input.addTextChangedListener(
        new TextWatcher() {
          public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

          public void onTextChanged(CharSequence s, int start, int before, int count) {
            updateSend();
          }

          public void afterTextChanged(Editable value) {}
        });
    root.setAlpha(0);
    panel.setTranslationY(dp(18));
    windows.addView(root, params);
    attached = true;
    refresh();
    final ModalRoot target = root;
    final FrameLayout cardView = panel;
    if (android.animation.ValueAnimator.areAnimatorsEnabled())
      root.getViewTreeObserver()
          .addOnPreDrawListener(
              new ViewTreeObserver.OnPreDrawListener() {
                @Override
                public boolean onPreDraw() {
                  target.getViewTreeObserver().removeOnPreDrawListener(this);
                  // Start after the first layout/draw, including software-rendering fallback.
                  target.postOnAnimation(
                      () -> {
                        if (root != target || closing) return;
                        target
                            .animate()
                            .alpha(1)
                            .setDuration(220)
                            .setInterpolator(new android.view.animation.DecelerateInterpolator())
                            .start();
                        cardView
                            .animate()
                            .translationY(0)
                            .setDuration(260)
                            .setInterpolator(new android.view.animation.DecelerateInterpolator())
                            .start();
                      });
                  return true;
                }
              });
    else {
      root.setAlpha(1);
      panel.setTranslationY(0);
    }
    root.post(
        () -> {
          if (root != target || closing) return;
          root.requestApplyInsets();
          if (answerScroll.getVisibility() != View.VISIBLE) input.requestFocus();
          main.postDelayed(() -> showKeyboard(target), 180);
        });
  }

  private void displayAnswer(String answer) {
    input.setVisibility(View.GONE);
    footer.setVisibility(View.GONE);
    answerText.setText(answer);
    answerScroll.setVisibility(View.VISIBLE);
    answerScroll.scrollTo(0, 0);
    params.softInputMode =
        WindowManager.LayoutParams.SOFT_INPUT_ADJUST_NOTHING
            | WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN;
    if (attached) {
      visual
          .getSystemService(InputMethodManager.class)
          .hideSoftInputFromWindow(root.getWindowToken(), 0);
      windows.updateViewLayout(root, params);
    }
  }

  private void showKeyboard(ModalRoot target) {
    if (root != target
        || closing
        || answerScroll.getVisibility() == View.VISIBLE
        || PromptExecutionService.isRunning()) return;
    input.requestFocus();
    visual
        .getSystemService(InputMethodManager.class)
        .showSoftInput(input, InputMethodManager.SHOW_IMPLICIT);
  }

  private void place(WindowInsets insets) {
    if (root == null || panel == null) return;
    Insets safe =
        insets == null
            ? Insets.NONE
            : insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
    int keyboard = insets == null ? 0 : insets.getInsets(WindowInsets.Type.ime()).bottom;
    FrameLayout.LayoutParams layout = (FrameLayout.LayoutParams) panel.getLayoutParams();
    int width =
        root.getWidth() > 0 ? root.getWidth() : getResources().getDisplayMetrics().widthPixels;
    layout.width = Math.min(dp(560), Math.max(dp(180), width - safe.left - safe.right - dp(24)));
    layout.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
    layout.bottomMargin = Math.max(safe.bottom, keyboard) + dp(14);
    panel.setLayoutParams(layout);
  }

  private void updateSend() {
    if (send == null || input == null) return;
    boolean enabled =
        !closing
            && !PromptExecutionService.isRunning()
            && !input.getText().toString().trim().isEmpty();
    send.setEnabled(enabled);
    send.setAlpha(enabled ? 1 : .38f);
  }

  private void refresh() {
    if (root == null || closing) return;
    boolean busy = PromptExecutionService.isRunning();
    input.setEnabled(!busy);
    stop.setVisibility(busy ? View.VISIBLE : View.GONE);
    int message =
        getSharedPreferences(PromptActivity.PREFS, 0).getInt("status_res", R.string.prompt_working);
    status.setText(busy ? label(message) : label(R.string.prompt_modal_scope));
    updateSend();
  }

  private void submit() {
    if (closing || PromptExecutionService.isRunning()) return;
    String goal = input.getText().toString().trim();
    if (goal.isEmpty()) {
      status.setText(R.string.prompt_empty);
      return;
    }
    SettingsRepository settings = new SettingsRepository(this);
    if (!settings.ready(this)) {
      status.setText(R.string.prompt_configure);
      return;
    }
    close(
        true,
        () ->
            startForegroundService(
                new Intent(this, PromptExecutionService.class)
                    .setAction(PromptExecutionService.RUN)
                    .putExtra("goal", goal)));
  }

  void close(boolean animate, Runnable completion) {
    if (closing) return;
    closing = true;
    afterClose = completion;
    if (root == null) {
      remove();
      return;
    }
    visual
        .getSystemService(InputMethodManager.class)
        .hideSoftInputFromWindow(root.getWindowToken(), 0);
    if (animate && android.animation.ValueAnimator.areAnimatorsEnabled()) {
      root.animate().cancel();
      panel.animate().cancel();
      panel.animate().translationY(dp(12)).setDuration(160).start();
      root.animate().alpha(0).setDuration(160).withEndAction(this::remove).start();
    } else remove();
  }

  private void remove() {
    main.removeCallbacksAndMessages(null);
    if (root != null) {
      root.animate().cancel();
      root.setOnApplyWindowInsetsListener(null);
      if (attached) {
        windows.removeViewImmediate(root);
        attached = false;
      }
      input.setText("");
      root = null;
    }
    Runnable completion = afterClose;
    afterClose = null;
    if (completion != null) completion.run();
    stopForeground(STOP_FOREGROUND_REMOVE);
    stopSelf();
  }

  @Override
  public void onDestroy() {
    unregisterReceiver(screenOff);
    getSharedPreferences(PromptActivity.PREFS, 0)
        .unregisterOnSharedPreferenceChangeListener(listener);
    afterClose = null;
    if (root != null) {
      closing = true;
      remove();
    }
    if (current == this) current = null;
    super.onDestroy();
  }

  final class ModalRoot extends FrameLayout {
    ModalRoot(Context context) {
      super(context);
    }

    @Override
    public void onWindowFocusChanged(boolean focused) {
      super.onWindowFocusChanged(focused);
      if (focused) post(() -> showKeyboard(this));
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
      if (event.getKeyCode() == KeyEvent.KEYCODE_BACK) {
        if (event.getAction() == KeyEvent.ACTION_UP) close(true, null);
        return true;
      }
      return super.dispatchKeyEvent(event);
    }
  }

  private final class Mark extends android.graphics.drawable.Drawable {
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final boolean arrow;

    Mark(boolean arrow) {
      this.arrow = arrow;
    }

    @Override
    public void draw(Canvas canvas) {
      Rect b = getBounds();
      canvas.save();
      canvas.translate(b.left, b.top);
      canvas.scale(b.width() / 24f, b.height() / 24f);
      paint.setColor(arrow ? 0xFF253047 : 0xFFB5BED0);
      paint.setStyle(Paint.Style.STROKE);
      paint.setStrokeWidth(1.8f);
      paint.setStrokeCap(Paint.Cap.ROUND);
      paint.setStrokeJoin(Paint.Join.ROUND);
      if (arrow) {
        canvas.drawLine(12, 19, 12, 5, paint);
        Path path = new Path();
        path.moveTo(6, 11);
        path.lineTo(12, 5);
        path.lineTo(18, 11);
        canvas.drawPath(path, paint);
      } else {
        canvas.drawLine(7, 7, 17, 17, paint);
        canvas.drawLine(17, 7, 7, 17, paint);
      }
      canvas.restore();
    }

    public void setAlpha(int alpha) {
      paint.setAlpha(alpha);
    }

    public void setColorFilter(ColorFilter color) {
      paint.setColorFilter(color);
    }

    public int getOpacity() {
      return PixelFormat.TRANSLUCENT;
    }
  }

  private final class Rim extends View {
    private final boolean glow;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

    Rim(Context context, boolean glow) {
      super(context);
      this.glow = glow;
      setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override
    protected void onMeasure(int width, int height) {
      setMeasuredDimension(resolveSize(0, width), resolveSize(0, height));
    }

    @Override
    protected void onDraw(Canvas canvas) {
      float edge = dp(8), radius = dp(30);
      RectF box = new RectF(edge, edge, getWidth() - edge, getHeight() - edge);
      int[] colors = {0xFF8DDFF5, 0xFF8CA6FF, 0xFFB696EF, 0xFFE7A7CD, 0xFF91DAEA, 0xFF8DDFF5};
      paint.setShader(new SweepGradient(getWidth() / 2f, getHeight() / 2f, colors, null));
      paint.setStyle(Paint.Style.STROKE);
      paint.setStrokeWidth(dp(glow ? 7 : 1));
      paint.setAlpha(glow ? 100 : 170);
      canvas.drawRoundRect(box, radius, radius, paint);
      if (!glow) {
        paint.setStyle(Paint.Style.FILL);
        paint.setAlpha(255);
        paint.setShader(
            new LinearGradient(
                0,
                0,
                getWidth(),
                getHeight(),
                new int[] {0xF52C3041, 0xFA181C2B, 0xF5212435},
                null,
                Shader.TileMode.CLAMP));
        box.inset(dp(.7f), dp(.7f));
        canvas.drawRoundRect(box, radius, radius, paint);
        paint.setShader(null);
      }
    }
  }

  private final class Orb extends View {
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

    Orb(Context context) {
      super(context);
      setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override
    protected void onDraw(Canvas canvas) {
      float w = getWidth(), h = getHeight(), r = w * .42f;
      paint.setShader(
          new RadialGradient(
              w * .39f,
              h * .42f,
              r,
              new int[] {0xFFD7F2FF, 0xFF85C1EE, 0x0085C1EE},
              null,
              Shader.TileMode.CLAMP));
      canvas.drawCircle(w * .4f, h * .43f, r, paint);
      paint.setShader(
          new RadialGradient(
              w * .64f,
              h * .52f,
              r * .85f,
              new int[] {0xDDB5A3FA, 0x667B8FF0, 0x007B8FF0},
              null,
              Shader.TileMode.CLAMP));
      canvas.drawCircle(w * .6f, h * .52f, r, paint);
      paint.setShader(null);
      paint.setColor(0xEAF4F5FF);
      paint.setStrokeWidth(dp(1.5f));
      paint.setStrokeCap(Paint.Cap.ROUND);
      canvas.drawLine(w * .5f, h * .31f, w * .5f, h * .63f, paint);
      canvas.drawLine(w * .34f, h * .47f, w * .66f, h * .47f, paint);
    }
  }
}
