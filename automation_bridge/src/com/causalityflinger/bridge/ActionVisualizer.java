package com.causalityflinger.bridge;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.graphics.RectF;
import android.graphics.Shader;
import android.os.Handler;
import android.os.Looper;
import android.view.Choreographer;
import android.view.Gravity;
import android.view.SurfaceControl;
import android.view.View;
import android.view.WindowManager;
import com.causalityflinger.bridge.api.ActionRequest;
import com.causalityflinger.bridge.api.VisualizationState;
import java.util.ArrayList;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

/** A fixed-size click-through cursor. Preview precedes touch; accepted samples drive gestures. */
final class ActionVisualizer {
  static final String TITLE = "CausalityAgentActionOverlay";
  private static final int WIDTH_DP = 80, HEIGHT_DP = 80, HOTSPOT_DP = 40;
  static final long RIPPLE_MS = 1700;
  static final long MAX_APPROACH_MS = 600;
  private static final long ENTER_NS = 240_000_000L, EXIT_NS = 160_000_000L;
  private final ArrayList<RippleView> ripples = new ArrayList<>();
  private final ArrayList<Runnable> hiddenCallbacks = new ArrayList<>();
  private final Context context;
  private final Handler main = new Handler(Looper.getMainLooper());
  private final WindowManager windows;
  private final AtomicReference<Move> pendingMove = new AtomicReference<>();
  private final AtomicBoolean moveQueued = new AtomicBoolean();
  private volatile VisualizationState state = empty();
  private volatile boolean attached;
  private CursorView view;
  private WindowManager.LayoutParams params;
  private ActionRequest current;
  private long generation, downNs, releasedNs;
  private long appearedNs, hidingNs;
  private float hideFromAlpha = 1, visualOpacity = 1;
  private float approachX, approachY;
  private long approachDurationNs;
  private float releasedDepth;
  private boolean frameScheduled;
  private final Choreographer.FrameCallback frame = time -> renderFrame();

  ActionVisualizer(Context c) {
    context = c;
    windows = c.getSystemService(WindowManager.class);
  }

  private static VisualizationState empty() {
    VisualizationState s = new VisualizationState();
    s.actionId = "";
    s.phase = "HIDDEN";
    s.actionType = "";
    s.windowTitle = TITLE;
    return s;
  }

  private static VisualizationState copy(VisualizationState s) {
    VisualizationState n = new VisualizationState();
    n.visible = s.visible;
    n.actionId = s.actionId;
    n.phase = s.phase;
    n.x = s.x;
    n.y = s.y;
    n.stepIndex = s.stepIndex;
    n.lastDrawMonotonicNs = s.lastDrawMonotonicNs;
    n.seq = s.seq;
    n.windowTitle = s.windowTitle;
    n.firstFrameCommittedMonotonicNs = s.firstFrameCommittedMonotonicNs;
    n.pressed = s.pressed;
    n.actionType = s.actionType;
    n.inputMonotonicNs = s.inputMonotonicNs;
    n.previewCommittedMonotonicNs = s.previewCommittedMonotonicNs;
    n.rippleCount = s.rippleCount;
    n.rippleX = s.rippleX;
    n.rippleY = s.rippleY;
    n.lastRippleMonotonicNs = s.lastRippleMonotonicNs;
    n.approachStartedMonotonicNs = s.approachStartedMonotonicNs;
    n.arrivalMonotonicNs = s.arrivalMonotonicNs;
    return n;
  }

  <T> T onMain(Callable<T> callable) throws Exception {
    FutureTask<T> task = new FutureTask<>(callable);
    main.post(task);
    return task.get(2, TimeUnit.SECONDS);
  }

  private float dp(float v) {
    return v * context.getResources().getDisplayMetrics().density;
  }

  void prepare() throws Exception {
    CountDownLatch warmed = new CountDownLatch(1);
    onMain(
        () -> {
          // A previous close queues removal on this thread. Never trust attached before
          // crossing the main-thread barrier, or a new session can inherit that removal.
          ++generation;
          pendingMove.set(null);
          current = null;
          state = empty();
          appearedNs = 0;
          hidingNs = 0;
          visualOpacity = 1;
          clearRipples();
          Choreographer.getInstance().removeFrameCallback(frame);
          frameScheduled = false;
          if (view != null) windows.removeViewImmediate(view);
          notifyHidden();
          view = new CursorView(context);
          view.warming = true;
          params =
              new WindowManager.LayoutParams(
                  Math.round(dp(WIDTH_DP)),
                  Math.round(dp(HEIGHT_DP)),
                  WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                  WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                      | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                      | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                      | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS
                      | WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED,
                  PixelFormat.TRANSLUCENT);
          params.gravity = Gravity.TOP | Gravity.LEFT;
          params.setTitle(TITLE);
          params.setFitInsetsTypes(0);
          params.layoutInDisplayCutoutMode =
              WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
          params.setTrustedOverlay();
          params.setCanPlayMoveAnimation(false);
          params.alpha = 0;
          windows.addView(view, params);
          view.getViewTreeObserver().registerFrameCommitCallback(warmed::countDown);
          view.invalidate();
          return null;
        });
    if (!warmed.await(5, TimeUnit.SECONDS)) {
      clearImmediately();
      throw new IllegalStateException("Cursor warmup unavailable");
    }
    CountDownLatch cleared = new CountDownLatch(1);
    onMain(
        () -> {
          view.warming = false;
          view.getViewTreeObserver().registerFrameCommitCallback(cleared::countDown);
          view.invalidate();
          return null;
        });
    if (!cleared.await(2, TimeUnit.SECONDS)) {
      clearImmediately();
      throw new IllegalStateException("Cursor clear unavailable");
    }
    onMain(
        () -> {
          params.alpha = 1;
          windows.updateViewLayout(view, params);
          attached = true;
          return null;
        });
  }

  private static boolean pointer(ActionRequest a) {
    return !"KEY".equals(a.type) && !"BACK".equals(a.type);
  }

  private void select(ActionRequest a) {
    if (a.actionId.equals(state.actionId)) return;
    if (!state.visible) {
      appearedNs = 0;
      applyOpacity(ValueAnimator.areAnimatorsEnabled() ? 0 : 1, true);
    }
    ++generation;
    current = a;
    releasedNs = 0;
    releasedDepth = 0;
    VisualizationState s = empty();
    s.visible = true;
    s.actionId = a.actionId;
    s.actionType = a.type;
    s.stepIndex = a.stepIndex;
    s.seq = generation;
    s.x = a.x;
    s.y = a.y;
    s.rippleCount = ripples.size();
    s.rippleX = state.rippleX;
    s.rippleY = state.rippleY;
    s.lastRippleMonotonicNs = state.lastRippleMonotonicNs;
    state = s;
  }

  void preview(ActionRequest a) {
    main.post(
        () -> {
          if (view == null || hidingNs != 0) return;
          float fromX = state.x, fromY = state.y;
          boolean travel =
              state.visible
                  && ValueAnimator.areAnimatorsEnabled()
                  && Math.hypot(a.x - fromX, a.y - fromY) > 1;
          pendingMove.set(null);
          select(a);
          final long ticket = generation;
          VisualizationState s = copy(state);
          s.phase = travel ? "APPROACHING" : "PREVIEW";
          if (travel) {
            approachX = fromX;
            approachY = fromY;
            s.x = fromX;
            s.y = fromY;
            float distance = (float) Math.hypot(a.x - fromX, a.y - fromY) / dp(1);
            approachDurationNs =
                (long) (Math.min(MAX_APPROACH_MS, 180 + distance * .6f) * 1_000_000L);
          } else s.arrivalMonotonicNs = System.nanoTime();
          state = s;
          if (travel)
            view.getViewTreeObserver()
                .registerFrameCommitCallback(
                    () -> {
                      if (ticket != generation
                          || view == null
                          || !"APPROACHING".equals(state.phase)) return;
                      VisualizationState n = copy(state);
                      n.approachStartedMonotonicNs = System.nanoTime();
                      state = n;
                      BridgeTrace.event(
                          "visual", a.sessionId, a.actionId, "APPROACH_STARTED", n.x, n.y);
                      requestFrame();
                    });
          else commitPreview(a, ticket);
          BridgeTrace.event("visual", a.sessionId, a.actionId, "PREVIEW_REQUESTED", a.x, a.y);
          requestFrame();
        });
  }

  private void commitPreview(ActionRequest a, long ticket) {
    view.getViewTreeObserver()
        .registerFrameCommitCallback(
            () -> {
              if (ticket != generation || view == null || !"PREVIEW".equals(state.phase)) return;
              VisualizationState n = copy(state);
              n.previewCommittedMonotonicNs = System.nanoTime();
              state = n;
              if (appearedNs == 0) {
                appearedNs = n.previewCommittedMonotonicNs;
                applyOpacity(ValueAnimator.areAnimatorsEnabled() ? 0 : 1, true);
                requestFrame();
              }
              BridgeTrace.event("visual", a.sessionId, a.actionId, "PREVIEW_COMMITTED", n.x, n.y);
            });
  }

  void previewFailed(ActionRequest a) {
    main.post(
        () -> {
          if (view == null
              || hidingNs != 0
              || !a.actionId.equals(state.actionId)
              || state.inputMonotonicNs != 0) return;
          VisualizationState s = copy(state);
          s.phase = "NOT_INJECTED";
          state = s;
          requestFrame();
        });
  }

  void publish(ActionRequest a, String phase) {
    // A key has no pointer location. Do not invent a click at a screen coordinate.
    if (!pointer(a)) return;
    long accepted = System.nanoTime();
    BridgeTrace.event("visual", a.sessionId, a.actionId, "ENQUEUED_" + phase, a.x, a.y);
    main.post(
        () -> {
          if (view == null || hidingNs != 0) return;
          boolean same = a.actionId.equals(state.actionId);
          Move last = pendingMove.getAndSet(null);
          if (same) applyMove(last);
          select(a);
          if ("INPUT_STARTED".equals(phase)) {
            final long ticket = generation;
            // ViewRootImpl collects commit callbacks before onDraw.
            view.getViewTreeObserver()
                .registerFrameCommitCallback(
                    () -> {
                      if (ticket != generation || view == null) return;
                      VisualizationState n = copy(state);
                      n.firstFrameCommittedMonotonicNs = System.nanoTime();
                      state = n;
                      BridgeTrace.event(
                          "visual", a.sessionId, a.actionId, "COMMITTED_INPUT_STARTED", n.x, n.y);
                    });
          }
          VisualizationState s = copy(state);
          s.phase = phase;
          s.inputMonotonicNs = accepted;
          s.pressed = "INPUT_STARTED".equals(phase);
          if (s.pressed) {
            downNs = accepted;
            releasedNs = 0;
            releasedDepth = 0;
          } else {
            if ("INPUT_FINISHED".equals(phase) && "SWIPE".equals(a.type)) {
              s.x = a.x2;
              s.y = a.y2;
            }
            releasedDepth = easeOut((accepted - downNs) / 90_000_000f);
            releasedNs = accepted;
          }
          if ("INPUT_FINISHED".equals(phase)) addRipple(s);
          state = s;
          BridgeTrace.event("visual", a.sessionId, a.actionId, "APPLIED_" + phase, s.x, s.y);
          requestFrame();
        });
  }

  private static final class Move {
    final ActionRequest action;
    final float x, y;
    final long ns;

    Move(ActionRequest a, float x, float y) {
      action = a;
      this.x = x;
      this.y = y;
      ns = System.nanoTime();
    }
  }

  void moved(ActionRequest a, float x, float y) {
    pendingMove.set(new Move(a, x, y));
    if (moveQueued.compareAndSet(false, true))
      main.post(
          () -> {
            moveQueued.set(false);
            requestFrame();
          });
  }

  private void applyMove(Move m) {
    if (m == null
        || !state.pressed
        || !m.action.actionId.equals(state.actionId)
        || m.ns < state.inputMonotonicNs) return;
    VisualizationState s = copy(state);
    s.x = m.x;
    s.y = m.y;
    s.inputMonotonicNs = m.ns;
    s.phase = "POINTER_MOVED";
    state = s;
    BridgeTrace.event("visual", m.action.sessionId, m.action.actionId, "POINTER_MOVED", m.x, m.y);
  }

  private void requestFrame() {
    if (view == null || !state.visible || frameScheduled) return;
    frameScheduled = true;
    Choreographer.getInstance().postFrameCallback(frame);
  }

  private void renderFrame() {
    frameScheduled = false;
    applyMove(pendingMove.getAndSet(null));
    if (view == null || !state.visible) return;
    long now = System.nanoTime();
    boolean arrived = false;
    if ("APPROACHING".equals(state.phase) && state.approachStartedMonotonicNs > 0) {
      float
          progress =
              Math.min(1, (now - state.approachStartedMonotonicNs) / (float) approachDurationNs),
          t = smooth(progress);
      VisualizationState n = copy(state);
      n.x = approachX + (current.x - approachX) * t;
      n.y = approachY + (current.y - approachY) * t;
      if (progress >= 1) {
        n.x = current.x;
        n.y = current.y;
        n.phase = "PREVIEW";
        n.arrivalMonotonicNs = now;
        arrived = true;
      }
      state = n;
      BridgeTrace.event(
          "visual",
          current.sessionId,
          current.actionId,
          arrived ? "APPROACH_ARRIVED" : "APPROACH_POSITION",
          n.x,
          n.y);
    }
    if (hidingNs < 0) hidingNs = now;
    if (hidingNs != 0 && now - hidingNs >= EXIT_NS) {
      removeViews();
      return;
    }
    float opacity =
        hidingNs != 0
            ? hideFromAlpha * (1 - smooth((now - hidingNs) / (float) EXIT_NS))
            : ValueAnimator.areAnimatorsEnabled()
                ? (appearedNs == 0 ? 0 : smooth((now - appearedNs) / (float) ENTER_NS))
                : 1;
    // WMS owns the window position. Its BLAST child can reset its local
    // position on buffer updates, so never translate that child independently.
    int x = Math.round(state.x - dp(HOTSPOT_DP)), y = Math.round(state.y - dp(HOTSPOT_DP));
    boolean reposition = params.x != x || params.y != y;
    if (reposition) {
      params.x = x;
      params.y = y;
      windows.updateViewLayout(view, params);
    }
    applyOpacity(opacity, reposition);
    if (arrived) {
      commitPreview(current, generation);
      view.invalidate();
    }
    // Opacity uses the compositor's existing buffers, so an overloaded HWUI
    // draw cannot hold the fade behind another buffer or make its first step late.
    if (hidingNs == 0
        && ((!"PREVIEW".equals(state.phase) && !"APPROACHING".equals(state.phase))
            || state.lastDrawMonotonicNs == 0)) view.invalidate();
    if (hidingNs != 0
        || (ValueAnimator.areAnimatorsEnabled() && appearedNs > 0 && now - appearedNs < ENTER_NS)
        || ("APPROACHING".equals(state.phase) && state.approachStartedMonotonicNs > 0)
        || (state.pressed && now - downNs < 90_000_000L)
        || (releasedNs != 0 && now - releasedNs < 180_000_000L)) requestFrame();
  }

  void clear() {
    clear(null);
  }

  void clear(Runnable completion) {
    main.post(
        () -> {
          if (completion != null) hiddenCallbacks.add(completion);
          if (view == null || !state.visible || !ValueAnimator.areAnimatorsEnabled()) {
            removeViews();
            return;
          }
          if (hidingNs != 0) return;
          attached = false;
          pendingMove.set(null);
          hidingNs = -1;
          hideFromAlpha = visualOpacity;
          VisualizationState n = copy(state);
          n.phase = "HIDING";
          n.seq = ++generation;
          state = n;
          if (current != null)
            BridgeTrace.event(
                "visual", current.sessionId, current.actionId, "EXIT_STARTED", n.x, n.y);
          requestFrame();
        });
  }

  void clearImmediately() {
    main.post(this::removeViews);
  }

  void afterHidden(String session, Runnable completion) {
    main.post(
        () -> {
          // A repeated close joins only its own pending exit. A newer session's
          // roots must never be cleared or held by the old close request.
          if (current != null && session.equals(current.sessionId) && hidingNs != 0)
            hiddenCallbacks.add(completion);
          else completion.run();
        });
  }

  private void applyOpacity(float opacity, boolean force) {
    if (!force && opacity == visualOpacity) return;
    visualOpacity = opacity;
    try (SurfaceControl.Transaction transaction = new SurfaceControl.Transaction()) {
      if (view != null) opacity(transaction, view, opacity);
      if (hidingNs != 0) for (RippleView ripple : ripples) opacity(transaction, ripple, opacity);
      transaction.apply();
    }
  }

  private void opacity(SurfaceControl.Transaction transaction, View target, float alpha) {
    if (target.getViewRootImpl() == null) return;
    SurfaceControl surface = target.getViewRootImpl().getSurfaceControl();
    if (surface != null && surface.isValid()) transaction.setAlpha(surface, alpha);
  }

  private void removeViews() {
    if (current != null && state.visible)
      BridgeTrace.event("visual", current.sessionId, current.actionId, "HIDDEN", state.x, state.y);
    ++generation;
    pendingMove.set(null);
    current = null;
    Choreographer.getInstance().removeFrameCallback(frame);
    frameScheduled = false;
    clearRipples();
    if (view != null) {
      windows.removeViewImmediate(view);
      view = null;
    }
    attached = false;
    hidingNs = 0;
    appearedNs = 0;
    visualOpacity = 1;
    state = empty();
    notifyHidden();
  }

  private void notifyHidden() {
    ArrayList<Runnable> callbacks = new ArrayList<>(hiddenCallbacks);
    hiddenCallbacks.clear();
    for (Runnable callback : callbacks) callback.run();
  }

  boolean ready() {
    return attached;
  }

  VisualizationState snapshot() {
    return state;
  }

  SurfaceControl[] surfaces() throws Exception {
    return onMain(
        () -> {
          ArrayList<SurfaceControl> surfaces = new ArrayList<>();
          if (view != null) surfaces.add(surface(view));
          for (RippleView ripple : ripples) surfaces.add(surface(ripple));
          return surfaces.toArray(new SurfaceControl[0]);
        });
  }

  private SurfaceControl surface(View v) {
    SurfaceControl surface =
        v.getViewRootImpl() == null ? null : v.getViewRootImpl().getSurfaceControl();
    if (surface == null || !surface.isValid())
      throw new IllegalStateException("Visualization surface not ready");
    return surface;
  }

  private void clearRipples() {
    for (RippleView ripple : new ArrayList<>(ripples)) removeRipple(ripple);
  }

  private void removeRipple(RippleView ripple) {
    if (!ripples.remove(ripple)) return;
    main.removeCallbacks(ripple.expire);
    windows.removeViewImmediate(ripple);
    VisualizationState n = copy(state);
    n.rippleCount = ripples.size();
    state = n;
  }

  private void addRipple(VisualizationState n) {
    float x = n.x, y = n.y;
    if (ripples.size() == 6) removeRipple(ripples.get(0));
    RippleView ripple = new RippleView(context);
    int size = Math.round(dp(96));
    WindowManager.LayoutParams p =
        new WindowManager.LayoutParams(
            size, size, params.type, params.flags, PixelFormat.TRANSLUCENT);
    p.gravity = params.gravity;
    p.setFitInsetsTypes(0);
    p.layoutInDisplayCutoutMode = params.layoutInDisplayCutoutMode;
    p.setTitle("CausalityAgentClickRipple");
    p.setTrustedOverlay();
    p.setCanPlayMoveAnimation(false);
    p.x = Math.round(x - dp(48));
    p.y = Math.round(y - dp(48));
    windows.addView(ripple, p);
    ripples.add(ripple);
    main.postDelayed(ripple.expire, RIPPLE_MS);
    // Publish INPUT_FINISHED and its ripple metadata together after attachment.
    n.rippleCount = ripples.size();
    n.rippleX = x;
    n.rippleY = y;
    n.lastRippleMonotonicNs = ripple.bornNs;
    BridgeTrace.event("visual", current.sessionId, current.actionId, "RIPPLE_STARTED", x, y);
  }

  private final class RippleView extends View {
    final long bornNs = System.nanoTime();
    final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    final Runnable expire = () -> removeRipple(this);

    RippleView(Context c) {
      super(c);
      setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
      setFocusable(false);
      setClickable(false);
    }

    protected void onDraw(Canvas canvas) {
      float age = Math.min(1, (System.nanoTime() - bornNs) / (RIPPLE_MS * 1_000_000f));
      if (age >= 1) return;
      boolean animate = ValueAnimator.areAnimatorsEnabled();
      float fade = 1 - smooth((age * RIPPLE_MS - 300) / (RIPPLE_MS - 300f));
      if (animate) fade *= smooth(age * RIPPLE_MS / 70);
      float radius = dp(animate ? 6 + 22 * easeOut(Math.min(1, age * 2.8f)) : 28);
      canvas.translate(dp(48), dp(48));
      paint.setStyle(Paint.Style.FILL);
      paint.setColor(0xFF7BE5C4);
      paint.setAlpha(Math.round(18 * fade));
      canvas.drawCircle(0, 0, radius, paint);
      // A single fine wave, with a coincident contrast edge for light backgrounds.
      paint.setStyle(Paint.Style.STROKE);
      paint.setStrokeWidth(dp(3.2f));
      paint.setColor(0xFF164D45);
      paint.setAlpha(Math.round(110 * fade));
      canvas.drawCircle(0, 0, radius, paint);
      paint.setStrokeWidth(dp(1.5f));
      paint.setColor(0xFFCAFFEC);
      paint.setAlpha(Math.round(255 * fade));
      canvas.drawCircle(0, 0, radius, paint);
      paint.setStyle(Paint.Style.FILL);
      paint.setColor(0xFF60DFB8);
      paint.setAlpha(Math.round(245 * fade));
      canvas.drawCircle(0, 0, dp(2.2f), paint);
      paint.setStyle(Paint.Style.STROKE);
      paint.setStrokeWidth(dp(.65f));
      paint.setColor(0xFFEDFFF7);
      paint.setAlpha(Math.round(230 * fade));
      canvas.drawCircle(0, 0, dp(2.2f), paint);
      if (hidingNs == 0) postInvalidateOnAnimation();
    }
  }

  private static float easeOut(float t) {
    t = Math.max(0, Math.min(1, t));
    return 1 - (1 - t) * (1 - t) * (1 - t);
  }

  private static float smooth(float t) {
    t = Math.max(0, Math.min(1, t));
    return t * t * (3 - 2 * t);
  }

  private final class CursorView extends View {
    final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    final Path arrow = new Path();
    boolean warming;
    long loggedGeneration = -1;
    String loggedPhase = "";
    final Shader idleFill =
        new LinearGradient(
            1,
            1,
            19,
            23,
            new int[] {0xFF7B92AC, 0xFF455D7B, 0xFF30465F},
            new float[] {0, .48f, 1},
            Shader.TileMode.CLAMP);
    final Shader pressedFill =
        new LinearGradient(
            1,
            1,
            19,
            23,
            new int[] {0xFF4F8D82, 0xFF285B52, 0xFF153A34},
            new float[] {0, .48f, 1},
            Shader.TileMode.CLAMP);
    final Bitmap idleGlow, pressedGlow;
    final Bitmap[] hoverShadows = new Bitmap[4], contactShadows = new Bitmap[4];
    final RectF spriteBounds =
        new RectF(-HOTSPOT_DP, -HOTSPOT_DP, WIDTH_DP - HOTSPOT_DP, HEIGHT_DP - HOTSPOT_DP);

    CursorView(Context c) {
      super(c);
      setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
      setFocusable(false);
      setClickable(false);
      setWillNotDraw(false);
      // Soft plane silhouette with a continuous face and a rounded rear notch.
      // Its nose stays at the input hotspot through every press/release transform.
      arrow.moveTo(1.8f, .9f);
      arrow.cubicTo(.55f, .1f, -.05f, .65f, .2f, 2.15f);
      arrow.lineTo(3.6f, 20.1f);
      arrow.cubicTo(4.05f, 22.15f, 5.4f, 22.65f, 6.85f, 21.15f);
      arrow.lineTo(11, 16.9f);
      arrow.quadTo(11.6f, 16.3f, 12.5f, 16.15f);
      arrow.lineTo(20.9f, 14.7f);
      arrow.cubicTo(22.95f, 14.35f, 23.3f, 12.85f, 21.45f, 11.75f);
      arrow.close();
      paint.setStrokeJoin(Paint.Join.ROUND);
      paint.setStrokeCap(Paint.Cap.ROUND);
      paint.setFilterBitmap(true);
      for (int i = 0; i < 4; i++) {
        float sx = (i & 1) != 0 ? -1 : 1, sy = (i & 2) != 0 ? -1 : 1;
        hoverShadows[i] = shadow(3.6f, sx * .65f, sy * 3, 0x460D1C32);
        contactShadows[i] = shadow(1.1f, sx * .2f, sy * .6f, 0x510D1C32);
      }
      idleGlow = glow(0x246D9FDB, 0x38CEE5FF);
      pressedGlow = glow(0x4675DDBB, 0x60ADFFE1);
    }

    private Bitmap glow(int outer, int inner) {
      Bitmap image =
          Bitmap.createBitmap(
              Math.round(dp(WIDTH_DP)), Math.round(dp(HEIGHT_DP)), Bitmap.Config.ARGB_8888);
      Canvas cache = new Canvas(image);
      cache.translate(dp(HOTSPOT_DP), dp(HOTSPOT_DP));
      Path shape = new Path(arrow);
      Matrix scale = new Matrix();
      scale.setScale(dp(1), dp(1));
      shape.transform(scale);
      Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
      brush.setColor(0xFFFFFFFF);
      // Quiet ambient light; pre-render both states so no blur runs per frame.
      brush.setShadowLayer(dp(3.5f), 0, 0, outer);
      cache.drawPath(shape, brush);
      brush.setShadowLayer(dp(1.1f), 0, 0, inner);
      cache.drawPath(shape, brush);
      brush.clearShadowLayer();
      brush.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.CLEAR));
      cache.drawPath(shape, brush);
      return image;
    }

    private Bitmap shadow(float radius, float x, float y, int color) {
      Bitmap image =
          Bitmap.createBitmap(
              Math.round(dp(WIDTH_DP)), Math.round(dp(HEIGHT_DP)), Bitmap.Config.ARGB_8888);
      Canvas cache = new Canvas(image);
      cache.translate(dp(HOTSPOT_DP + .35f), dp(HOTSPOT_DP + 2.25f));
      Path shape = new Path(arrow);
      Matrix scale = new Matrix();
      scale.setScale(dp(1), dp(1));
      shape.transform(scale);
      Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
      brush.setColor(0xFF101A2A);
      // Rasterize once in software; path shadows are not portable across HWUI backends.
      brush.setShadowLayer(dp(radius), dp(x), dp(y), color);
      cache.drawPath(shape, brush);
      brush.clearShadowLayer();
      brush.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.CLEAR));
      cache.drawPath(shape, brush);
      return image;
    }

    private void pointer(Canvas canvas, float depth, boolean flipX, boolean flipY) {
      paint.setShader(null);
      paint.setStyle(Paint.Style.FILL);
      paint.setColor(0xFF2B3E59);
      int orientation = (flipX ? 1 : 0) | (flipY ? 2 : 0);
      // Fade complete shadow textures. Paint.setAlpha alone does not fade a
      // translucent setShadowLayer color, and no blur is calculated per frame.
      paint.setAlpha(Math.round(255 * (1 - depth)));
      canvas.drawBitmap(hoverShadows[orientation], null, spriteBounds, paint);
      paint.setAlpha(Math.round(255 * depth));
      canvas.drawBitmap(contactShadows[orientation], null, spriteBounds, paint);
      paint.setAlpha(255);
      int save = canvas.save();
      canvas.scale(1 - .02f * depth, 1 - .02f * depth);
      // The pinned nose keeps the click precise while the lit face settles down.
      canvas.skew(0, .035f * depth);
      canvas.scale(1, 1 + .055f * depth);
      paint.setAlpha(Math.round(255 * (1 - depth)));
      canvas.drawBitmap(idleGlow, null, spriteBounds, paint);
      paint.setAlpha(Math.round(255 * depth));
      canvas.drawBitmap(pressedGlow, null, spriteBounds, paint);
      paint.setAlpha(255);
      paint.setShader(idleFill);
      canvas.drawPath(arrow, paint);
      paint.setShader(pressedFill);
      paint.setAlpha(Math.round(255 * depth));
      canvas.drawPath(arrow, paint);
      paint.setAlpha(255);
      paint.setShader(null);
      paint.setStyle(Paint.Style.STROKE);
      paint.setStrokeWidth(.65f);
      int r = Math.round(229 + (178 - 229) * depth),
          g = Math.round(247 + (255 - 247) * depth),
          b = Math.round(255 + (227 - 255) * depth);
      paint.setColor(0xFF000000 | (r << 16) | (g << 8) | b);
      paint.setAlpha(235);
      canvas.drawPath(arrow, paint);
      paint.setAlpha(255);
      canvas.restoreToCount(save);
    }

    protected void onDraw(Canvas canvas) {
      super.onDraw(canvas);
      VisualizationState s = state;
      if (!warming && !s.visible) return;
      long now = System.nanoTime();
      boolean animate = ValueAnimator.areAnimatorsEnabled();
      float age = releasedNs == 0 ? 1 : Math.min(1, (now - releasedNs) / 220_000_000f);
      float depth =
          s.pressed
              ? easeOut((now - downNs) / 90_000_000f)
              : releasedDepth * (1 - easeOut((now - releasedNs) / 180_000_000f));
      boolean accent = warming || s.pressed || (!animate && age < .5f);
      if (!animate) depth = accent ? 1 : 0;
      int save = canvas.save();
      canvas.translate(dp(HOTSPOT_DP), dp(HOTSPOT_DP));
      boolean flipX = current != null && s.x + dp(24) > current.width,
          flipY = current != null && s.y + dp(32) > current.height;
      canvas.scale(dp(1) * (flipX ? -1 : 1), dp(1) * (flipY ? -1 : 1));
      if (warming) pointer(canvas, 0, flipX, flipY);
      pointer(canvas, warming ? 1 : depth, flipX, flipY);
      canvas.restoreToCount(save);
      if (warming) return;
      VisualizationState n = copy(state);
      n.lastDrawMonotonicNs = now;
      state = n;
      if (current != null && (loggedGeneration != generation || !loggedPhase.equals(state.phase))) {
        loggedGeneration = generation;
        loggedPhase = state.phase;
        BridgeTrace.event(
            "visual",
            current.sessionId,
            current.actionId,
            "DRAWN_" + state.phase,
            state.x,
            state.y);
      }
    }
  }
}
