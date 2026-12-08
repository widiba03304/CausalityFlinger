package com.causalityflinger.agent;

/** Loaded only in the isolated service. Native code has no input or networking implementation. */
final class LlamaNative {
  static {
    System.loadLibrary("causality_llama");
  }

  static native byte[] infer(
      int modelFd, String identity, byte[] system, byte[] user, byte[] grammar, int timeoutMs)
      throws java.io.IOException;

  static native void cancel();

  static native void resetCancel();

  static native void unload();

  static native String stats();

  static native String openclProbe() throws java.io.IOException;
}
