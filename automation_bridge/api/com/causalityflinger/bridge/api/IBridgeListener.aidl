package com.causalityflinger.bridge.api;
import com.causalityflinger.bridge.api.SessionResult;
import com.causalityflinger.bridge.api.ActionResult;
import com.causalityflinger.bridge.api.BridgeError;
import com.causalityflinger.bridge.api.CaptureResult;
oneway interface IBridgeListener {
    void onSession(in SessionResult result);
    void onAccepted(in ActionResult result);
    void onCompleted(in ActionResult result);
    void onFailed(in BridgeError error);
    void onCapture(in CaptureResult result);
    void onClosed(String sessionId);
}
