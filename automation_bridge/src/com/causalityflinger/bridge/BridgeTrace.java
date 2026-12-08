package com.causalityflinger.bridge;
import android.os.SystemClock;
import android.util.Log;
import org.json.JSONObject;
final class BridgeTrace {
    static void event(String kind, String session, String action, String state, float x, float y) {
        try {
            JSONObject row = new JSONObject();
            row.put("schema", "bridge0.1"); row.put("kind", kind); row.put("session_id", session);
            row.put("action_id", action); row.put("state", state); row.put("x", x); row.put("y", y);
            row.put("clock_domain", "DEVICE_MONOTONIC"); row.put("mono_ns", Long.toString(System.nanoTime()));
            Log.i("CausalityBridge", row.toString());
        } catch (Exception ignored) { /* Telemetry never changes execution semantics. */ }
    }
}
