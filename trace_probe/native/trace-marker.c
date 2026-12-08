/* An out-of-process marker uses the same clock as the framework trace scopes. */
#include <android/log.h>
#include <ctype.h>
#include <inttypes.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

int main(int argc, char** argv) {
    if (argc != 3 || strlen(argv[1]) == 0 || strlen(argv[1]) > 64 ||
            (strcmp(argv[2], "BEGIN") != 0 && strcmp(argv[2], "END") != 0)) return 2;
    for (const unsigned char* p = (const unsigned char*) argv[1]; *p; ++p) {
        if (!isalnum(*p) && *p != '_' && *p != '-') return 2;
    }
    struct timespec timestamp;
    if (clock_gettime(CLOCK_MONOTONIC, &timestamp) != 0) return 1;
    const int64_t ns = (int64_t) timestamp.tv_sec * 1000000000LL + timestamp.tv_nsec;
    return __android_log_print(ANDROID_LOG_INFO, "CausalityAction",
            "schema=agent1 action_id=%s phase=%s mono_ns=%" PRId64,
            argv[1], argv[2], ns) < 0 ? 1 : 0;
}
