# PulseWatch for QNX

A small command-line diagnostic for developers bringing up a periodic worker. It measures how late each scheduled wakeup arrives and reports entire schedule slots skipped before the next arm. Data comes from the monotonic clock; this does not measure end-to-end task deadlines, IRQ latency, or prove hard real-time bounds.

The QNX backend delivers absolute one-shot timer expirations as native pulses through a local message channel. The Linux backend is only a portable smoke-test path. Both arm against the same fixed schedule, skipping stale slots instead of replaying them. CSV is written after measurement so terminal I/O is not on the measurement path. A sample is classified as late only if it exceeds the supplied threshold.

## Validate the host workflow
Requires a C compiler, make and Python 3 on Linux:
```sh
make test
./build/host/pulsewatch 10 100 1000 > host.csv
```

## Build for QNX SDP 8.0
Open a shell with the licensed SDP 8.0 environment (source its `qnxsdp-env.sh`):
```sh
make qnx
make qnx QNX_VARIANT=gcc_ntoaarch64le
```
Use the executable that matches your QNX target. On a QNX 8.0 target or matching QEMU guest, run:
```sh
./pulsewatch 10 100 1000 > qnx.csv
```
Arguments: period in milliseconds, sample count, late threshold in microseconds. Keep stderr with the CSV; it identifies the backend, OS and target architecture. For useful results, document the target, virtual/native mode and workload. Guest measurements are not hardware latency claims.

This starter does not distribute the SDK, license files, QNX boot images, or personal data. It is not yet a finished contest submission.
