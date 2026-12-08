package com.causalityflinger.bridge.api;
parcelable SessionRequest {
    String requestId;
    String taskId;
    String sessionId;
    String[] allowedPackages;
    int timeoutMs = 300000;
    int userId;
    int displayId;
}
