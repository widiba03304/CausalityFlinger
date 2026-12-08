package com.causalityflinger.bridge.api;
parcelable VisualizationState {
    boolean visible;
    String actionId;
    String phase;
    float x;
    float y;
    int stepIndex;
    long lastDrawMonotonicNs;
    long seq;
    String windowTitle;
    long firstFrameCommittedMonotonicNs;
    boolean pressed;
    String actionType;
    long inputMonotonicNs;
    long previewCommittedMonotonicNs;
    int rippleCount;
    float rippleX;
    float rippleY;
    long lastRippleMonotonicNs;
    long approachStartedMonotonicNs;
    long arrivalMonotonicNs;
}
