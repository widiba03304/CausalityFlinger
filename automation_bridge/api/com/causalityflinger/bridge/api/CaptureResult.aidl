package com.causalityflinger.bridge.api;
import android.os.ParcelFileDescriptor;
parcelable CaptureResult {
    String requestId;
    String observationId;
    boolean overlayExcluded;
    boolean overlayVisibleDuringCapture;
    int width;
    int height;
    long monotonicNs;
    ParcelFileDescriptor png;
}
