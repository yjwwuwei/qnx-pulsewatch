/* Bounded synthetic CPU competitor. For the demo, not a benchmark workload. */
#define _POSIX_C_SOURCE 200809L
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static int64_t now_ms(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) != 0) {
        perror("clock_gettime");
        exit(1);
    }
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

int main(int argc, char **argv) {
    char *end;
    if (argc != 2) return 2;
    long duration = strtol(argv[1], &end, 10);
    if (*end || end == argv[1] || duration < 100 || duration > 30000) return 2;
    printf("WORKER_READY\n");
    if (fflush(stdout) == EOF) return 1;
    const int64_t start = now_ms();
    uint32_t state = 0x12345678u;
    while (now_ms() - start < duration) {
        for (int i = 0; i < 16384; ++i) {
            state ^= state << 13;
            state ^= state >> 17;
            state ^= state << 5;
        }
    }
    printf("WORKER_DONE elapsed_ms=%" PRId64 " checksum=%08" PRIx32 "\n", now_ms()-start, state);
    return 0;
}
