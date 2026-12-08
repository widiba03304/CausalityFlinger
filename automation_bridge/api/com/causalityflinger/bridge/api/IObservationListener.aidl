package com.causalityflinger.bridge.api;
import com.causalityflinger.bridge.api.UiObservation;
import com.causalityflinger.bridge.api.BridgeError;
oneway interface IObservationListener {
    void onObservation(in UiObservation observation);
    void onFailed(in BridgeError error);
}
