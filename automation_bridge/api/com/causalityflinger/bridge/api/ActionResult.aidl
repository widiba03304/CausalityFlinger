package com.causalityflinger.bridge.api;
parcelable ActionResult {
    String requestId;
    String sessionId;
    String actionId;
    String state;
    String dispatchState;
    String errorCode;
    int injectedEvents;
    long startedMonotonicNs;
    long endedMonotonicNs;
    String observationId;
    String elementId;
    boolean elementResolved;
    float resolvedX;
    float resolvedY;
}
