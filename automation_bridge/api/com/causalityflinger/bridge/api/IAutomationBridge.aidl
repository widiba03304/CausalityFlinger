package com.causalityflinger.bridge.api;
import com.causalityflinger.bridge.api.BridgeInfo;
import com.causalityflinger.bridge.api.ForegroundState;
import com.causalityflinger.bridge.api.SessionRequest;
import com.causalityflinger.bridge.api.ActionRequest;
import com.causalityflinger.bridge.api.ActionResult;
import com.causalityflinger.bridge.api.CaptureRequest;
import com.causalityflinger.bridge.api.VisualizationState;
import com.causalityflinger.bridge.api.IBridgeListener;
import com.causalityflinger.bridge.api.ObservationRequest;
import com.causalityflinger.bridge.api.IObservationListener;
interface IAutomationBridge {
    BridgeInfo getProtocolInfo();
    ForegroundState getForegroundState();
    oneway void openSession(in SessionRequest request, IBridgeListener listener);
    oneway void submitAction(in ActionRequest request, IBridgeListener listener);
    ActionResult getAction(String sessionId, String actionId);
    oneway void closeSession(String sessionId, IBridgeListener listener);
    oneway void capture(in CaptureRequest request, IBridgeListener listener);
    VisualizationState getVisualizationState();
    oneway void observe(in ObservationRequest request, IObservationListener listener);
}
