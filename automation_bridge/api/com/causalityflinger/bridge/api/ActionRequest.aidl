package com.causalityflinger.bridge.api;
parcelable ActionRequest {
    String requestId;
    String sessionId;
    String actionId;
    String observationId;
    String expectedPackage;
    int expectedTaskId = -1;
    int width;
    int height;
    int rotation;
    int displayId;
    int stepIndex = 1;
    String type;
    float x;
    float y;
    float x2;
    float y2;
    int durationMs = 80;
    int keyCode;
    int timeoutMs = 10000;
    String elementId;
}
