package com.causalityflinger.agent.local;
oneway interface ILocalLlamaListener {
    void onResult(String requestId, String decision, long elapsedMs);
    void onError(String requestId, String errorCode);
}
