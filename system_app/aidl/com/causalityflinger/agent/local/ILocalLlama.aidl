package com.causalityflinger.agent.local;
import android.os.ParcelFileDescriptor;
import com.causalityflinger.agent.local.ILocalLlamaListener;
interface ILocalLlama {
    void infer(String requestId, String modelIdentity, in ParcelFileDescriptor model, in ParcelFileDescriptor request, int timeoutMs, ILocalLlamaListener listener);
    String capabilities();
    String openclProbe();
    void cancel(String requestId);
}
