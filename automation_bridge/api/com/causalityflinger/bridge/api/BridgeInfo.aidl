package com.causalityflinger.bridge.api;
parcelable BridgeInfo {
    String protocolVersion = "0.2";
    String[] supportedActions;
    boolean capturesExcludeOverlay;
    int servicePid;
    String[] unsupportedActions;
    boolean supportsUiTree;
    boolean accessibilityConnected;
}
