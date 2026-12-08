package com.causalityflinger.bridge.api;
import android.os.ParcelFileDescriptor;
import com.causalityflinger.bridge.api.ForegroundState;
import com.causalityflinger.bridge.api.UiElement;
parcelable UiObservation {
    String requestId;
    String sessionId;
    String observationId;
    ForegroundState foreground;
    int windowId;
    long captureStartMonotonicNs;
    long captureEndMonotonicNs;
    long expiresAtElapsedMs;
    boolean truncated;
    int visitedNodes;
    String consistency;
    UiElement[] elements;
    boolean overlayExcluded;
    ParcelFileDescriptor png;
}
