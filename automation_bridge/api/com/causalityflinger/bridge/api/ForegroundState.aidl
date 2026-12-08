package com.causalityflinger.bridge.api;
parcelable ForegroundState {
    String packageName;
    int uid = -1;
    int taskId = -1;
    int userId;
    int displayId;
    int width;
    int height;
    int rotation;
    int bootCount;
}
