/* Copyright 2026. Licensed under the Apache License, Version 2.0. */
package android.util;

/**
 * Structured, opt-in GUI boundary logging.
 *
 * @hide
 */
public final class CausalityGuiTrace {
  private static final String TAG = "CausalityGUI";
  private static final Scope NOOP = new Scope();

  private CausalityGuiTrace() {}

  public static Scope begin(String layer, String op, String kind, long id, long aux) {
    return Log.isLoggable(TAG, Log.DEBUG) ? new Scope(layer, op, kind, id, aux) : NOOP;
  }

  /** @hide */
  public static final class Scope implements AutoCloseable {
    private final boolean mEnabled;
    private String mLayer;
    private String mOp;
    private String mKind;
    private long mId;
    private long mAux;
    private long mStart;
    private boolean mResultKnown;
    private boolean mOutKnown;
    private long mResult;
    private long mOutId;

    private Scope() {
      mEnabled = false;
    }

    private Scope(String layer, String op, String kind, long id, long aux) {
      mEnabled = true;
      mLayer = layer;
      mOp = op;
      mKind = kind;
      mId = id;
      mAux = aux;
      mStart = System.nanoTime();
      emit("IN", "");
    }

    public boolean enabled() {
      return mEnabled;
    }

    public int result(int value) {
      if (mEnabled) {
        mResult = value;
        mResultKnown = true;
      }
      return value;
    }

    public boolean result(boolean value) {
      if (mEnabled) {
        mResult = value ? 1 : 0;
        mResultKnown = true;
      }
      return value;
    }

    public void output(long value) {
      if (mEnabled) {
        mOutId = value;
        mOutKnown = true;
      }
    }

    public void note(String fields) {
      if (mEnabled) emit("DATA", fields);
    }

    @Override
    public void close() {
      if (mEnabled) emit("OUT", "");
    }

    private void emit(String phase, String fields) {
      final long now = System.nanoTime();
      Log.i(
          TAG,
          "schema=1 layer="
              + mLayer
              + " op="
              + mOp
              + " phase="
              + phase
              + " span="
              + mStart
              + " mono_ns="
              + now
              + " pid="
              + android.os.Process.myPid()
              + " tid="
              + android.os.Process.myTid()
              + " id_kind="
              + mKind
              + " id="
              + mId
              + " aux="
              + mAux
              + " out_known="
              + (mOutKnown ? 1 : 0)
              + " out_id="
              + mOutId
              + " result_known="
              + (mResultKnown ? 1 : 0)
              + " result="
              + mResult
              + " duration_ns="
              + (now - mStart)
              + (fields.isEmpty() ? "" : " " + fields));
    }
  }
}
