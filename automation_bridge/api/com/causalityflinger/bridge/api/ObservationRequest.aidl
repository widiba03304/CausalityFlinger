package com.causalityflinger.bridge.api;
parcelable ObservationRequest {
    String requestId;
    String sessionId;
    String observationId;
    int maxNodes = 128;
    int timeoutMs = 10000;
}
