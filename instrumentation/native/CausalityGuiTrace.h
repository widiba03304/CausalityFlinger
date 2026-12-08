/* Copyright 2026. Licensed under the Apache License, Version 2.0. */
#pragma once

#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <inttypes.h>
#include <android/log.h>
#include <time.h>
#include <unistd.h>
#ifdef __ANDROID__
#include <sys/system_properties.h>
#endif

namespace android::causality {

// Header-only and hidden: adding probes does not add exported ABI symbols.
class __attribute__((visibility("hidden"))) GuiTraceScope final {
public:
    static bool isEnabled() {
#ifdef __ANDROID__
        char value[PROP_VALUE_MAX] = {};
        __system_property_get("log.tag.CausalityGUI", value);
        return value[0] == 'D' || value[0] == 'd' || value[0] == 'V' || value[0] == 'v';
#else
        return false;
#endif
    }

    GuiTraceScope(const char* layer, const char* op, const char* kind,
                  int64_t id = 0, int64_t aux = 0, bool active = true)
          : mEnabled(active && isEnabled()), mLayer(layer), mOp(op), mKind(kind),
            mId(id), mAux(aux), mStart(mEnabled ? now() : 0) {
        if (mEnabled) emit("IN", nullptr);
    }
    ~GuiTraceScope() { if (mEnabled) emit("OUT", nullptr); }
    GuiTraceScope(const GuiTraceScope&) = delete;
    GuiTraceScope& operator=(const GuiTraceScope&) = delete;
    bool enabled() const { return mEnabled; }
    void result(int64_t value) { mResult = value; mResultKnown = true; }
    void output(int64_t value) { mOutId = value; mOutKnown = true; }
    void note(const char* format, ...) __attribute__((format(printf, 2, 3))) {
        if (!mEnabled) return;
        char fields[512];
        va_list args;
        va_start(args, format);
        vsnprintf(fields, sizeof(fields), format, args);
        va_end(args);
        emit("DATA", fields);
    }

private:
    static int64_t now() {
        timespec ts{};
        clock_gettime(CLOCK_MONOTONIC, &ts);
        return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
    }
    void emit(const char* phase, const char* fields) const {
        const int64_t timestamp = now();
#ifdef __ANDROID__
        const int tid = gettid();
#else
        const int tid = 0;
#endif
        __android_log_print(ANDROID_LOG_INFO, "CausalityGUI",
                "schema=1 layer=%s op=%s phase=%s span=%" PRId64
                " mono_ns=%" PRId64 " pid=%d tid=%d id_kind=%s id=%" PRId64
                " aux=%" PRId64 " out_known=%d out_id=%" PRId64
                " result_known=%d result=%" PRId64 " duration_ns=%" PRId64 "%s%s",
                mLayer, mOp, phase, mStart, timestamp, getpid(), tid, mKind, mId, mAux,
                mOutKnown, mOutId, mResultKnown, mResult, timestamp - mStart,
                fields ? " " : "", fields ? fields : "");
    }
    const bool mEnabled;
    const char* const mLayer;
    const char* const mOp;
    const char* const mKind;
    const int64_t mId;
    const int64_t mAux;
    const int64_t mStart;
    bool mOutKnown = false;
    bool mResultKnown = false;
    int64_t mOutId = 0;
    int64_t mResult = 0;
};
} // namespace android::causality
