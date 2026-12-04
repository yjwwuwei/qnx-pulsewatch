#define _POSIX_C_SOURCE 200809L
#ifdef __QNXNTO__
#define _QNX_SOURCE
#include <sys/neutrino.h>
#endif
#include <errno.h>
#include <inttypes.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/utsname.h>

#define NS_PER_S INT64_C(1000000000)
#define PULSE_GRACE_NS INT64_C(3000000000)
struct sample { int64_t target, woke, late, skipped; };

static int64_t monotonic_ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        perror("clock_gettime");
        exit(1);
    }
    return (int64_t)ts.tv_sec * NS_PER_S + ts.tv_nsec;
}

static struct timespec absolute_ts(int64_t time_ns) {
    return (struct timespec){time_ns / NS_PER_S, time_ns % NS_PER_S};
}

static int read_int(const char *text, int min, int max, int *out) {
    if (!text[0] || strspn(text, "0123456789") != strlen(text)) return -1;
    char *end;
    errno = 0;
    long value = strtol(text, &end, 10);
    if (errno || *end || value < min || value > max) return -1;
    *out = (int)value;
    return 0;
}

#ifdef __QNXNTO__
struct backend { int channel, connection; timer_t timer; };
#define BACKEND_NAME "qnx_timer_pulse"
#define PULSE_CODE _PULSE_CODE_MINAVAIL

static int backend_start(struct backend *b) {
    b->channel = ChannelCreate(0);
    if (b->channel == -1) return -1;
    b->connection = ConnectAttach(0, 0, b->channel, _NTO_SIDE_CHANNEL, 0);
    if (b->connection == -1) {
        int e = errno;
        ChannelDestroy(b->channel);
        errno = e;
        return -1;
    }
    struct sigevent event;
    SIGEV_PULSE_INIT(&event, b->connection, SIGEV_PULSE_PRIO_INHERIT, PULSE_CODE, 0);
    if (timer_create(CLOCK_MONOTONIC, &event, &b->timer) == 0) return 0;
    int e = errno;
    ConnectDetach(b->connection);
    ChannelDestroy(b->channel);
    errno = e;
    return -1;
}

static int wait_until(struct backend *b, int64_t target) {
    struct itimerspec arm = {.it_value = absolute_ts(target)};
    if (timer_settime(b->timer, TIMER_ABSTIME, &arm, NULL) == -1) return -1;
    for (;;) {
        const uint64_t timeout = (uint64_t)(target + PULSE_GRACE_NS);
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE | TIMER_ABSTIME,
                         NULL, &timeout, NULL) == -1) return -1;
        struct _pulse pulse;
        if (MsgReceivePulse(b->channel, &pulse, sizeof pulse, NULL) == -1) {
            if (errno == EINTR) continue;
            return -1;
        }
        if (pulse.code == PULSE_CODE) return 0;
    }
}

static void backend_stop(struct backend *b) {
    timer_delete(b->timer);
    ConnectDetach(b->connection);
    ChannelDestroy(b->channel);
}
#else
struct backend { int unused; };
#define BACKEND_NAME "host_clock_nanosleep"
static int backend_start(struct backend *b) { (void)b; return 0; }

static int wait_until(struct backend *b, int64_t target) {
    struct timespec ts = absolute_ts(target);
    int e;
    (void)b;
    do { e = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL); }
    while (e == EINTR);
    if (e == 0) return 0;
    errno = e;
    return -1;
}
static void backend_stop(struct backend *b) { (void)b; }
#endif

int main(int argc, char **argv) {
    int period_ms, count, threshold_us;
    if (argc != 4 || read_int(argv[1], 1, 1000, &period_ms) ||
        read_int(argv[2], 1, 10000, &count) ||
        read_int(argv[3], 0, 10000000, &threshold_us)) {
        fprintf(stderr, "Usage: %s PERIOD_MS(1..1000) SAMPLE_COUNT(1..10000) LATE_US(0..10000000)\n", argv[0]);
        return 2;
    }
    struct timespec resolution;
    if (clock_getres(CLOCK_MONOTONIC, &resolution) != 0) {
        perror("clock_getres"); return 1;
    }
    const int64_t clock_res = (int64_t)resolution.tv_sec * NS_PER_S + resolution.tv_nsec;
    struct utsname os;
    if (uname(&os) == -1) { perror("uname"); return 1; }
    struct sample *rows = calloc((size_t)count, sizeof(*rows));
    if (!rows) { perror("calloc"); return 1; }
    struct backend backend;
    if (backend_start(&backend) != 0) { perror("backend start"); free(rows); return 1; }

    const int64_t period = (int64_t)period_ms * 1000000;
    const int64_t threshold = (int64_t)threshold_us * 1000;
    const int64_t epoch = monotonic_ns();
    int64_t target = epoch + period, maximum = 0, skipped = 0;
    int late_count = 0;
    for (int i = 0; i < count; ++i) {
        if (wait_until(&backend, target) != 0) {
            perror("wait_until");
            backend_stop(&backend);
            free(rows);
            return 1;
        }
        const int64_t woke = monotonic_ns();
        const int64_t late = woke - target;
        const int64_t missed = late > 0 ? late / period : 0;
        rows[i] = (struct sample){target - epoch, woke - epoch, late, missed};
        if (late > threshold) ++late_count;
        if (late > maximum) maximum = late;
        skipped += missed;
        target += (missed + 1) * period;
    }
    backend_stop(&backend);

    /* Buffer samples in memory; don't put terminal output on the measurement path. */
    puts("sample,target_ns,woke_ns,lateness_ns,skipped_slots");
    for (int i = 0; i < count; ++i) {
        const struct sample *s = &rows[i];
        printf("%d,%" PRId64 ",%" PRId64 ",%" PRId64 ",%" PRId64 "\n",
               i + 1, s->target, s->woke, s->late, s->skipped);
    }
    fprintf(stderr,
            "os=%s release=%s arch=%s backend=%s period_ms=%d samples=%d threshold_us=%d clock_res_ns=%" PRId64 " "
            "late_samples=%d skipped_slots=%" PRId64 " max_lateness_ns=%" PRId64 "\n",
            os.sysname, os.release, os.machine, BACKEND_NAME, period_ms, count, threshold_us, clock_res,
            late_count, skipped, maximum);
    free(rows);
    return fflush(stdout) == EOF ? 1 : 0;
}
