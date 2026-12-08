package com.causalityflinger.bridge.api;
parcelable SessionResult {
    String requestId;
    String sessionId;
    String state;
    long expiresAtElapsedMs;
    int bootCount;
}
