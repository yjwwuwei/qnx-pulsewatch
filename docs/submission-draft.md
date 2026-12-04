# PulseWatch for QNX
**Category:** Developer Tooling & Host Tools

**Repository:** https://github.com/yjwwuwei/qnx-pulsewatch

**Public demo (58 seconds):** https://www.youtube.com/watch?v=Ljb41xogN94

**Elevator pitch:** Test whether a periodic QNX worker wakes up within its timing budget, then compare idle and loaded runs in a reproducible offline report.

## Inspiration
A periodic task can look healthy during bring-up and wake late once other work competes for CPU time. We wanted a small check that developers can use before diving into a bigger trace, one that keeps “a late wakeup” separate from “an entire schedule slot skipped.”

## What it does
A QNX-side probe captures native timer pulses, calculates wake-up lateness against a fixed monotonic schedule, and exports validated CSV plus capture metadata. The host tool renders an offline HTML comparison with percentile and maximum lateness, late wakeups and skipped slots. An optional machine-readable report and exit code support regression checks.

## How it was built
The native C probe uses QNX channels, connections, absolute monotonic one-shot timers and `MsgReceivePulse`. It collects in memory to keep terminal I/O off the measurement path. A standard-library Python tool validates timestamp accounting before comparing data. The reproducible QEMU example uses an isolated, network-disabled x86-64 guest and a bounded CPU workload. Original project code was developed with AI assistance; the QNX builds, guest runs and capture data were produced and checked on the working software.

## What was verified
The Linux test suite checks capture accounting, comparison and gate behavior. The native code cross-compiles for x86-64 and ARM64 using QNX SDP 8.0; only x86-64 was executed. Three pairs of idle and CPU-loaded traces were collected from QNX 8.0.0 in QEMU. The raw records and configuration are in the repository. The observed numbers characterize this guest, not real hardware.

## What we learned
A skipped schedule slot is not another received sample. Reporting both prevents a clean-looking wakeup stream from hiding periods that were missed outright. A stable test procedure and explicit capture metadata matter as much as a percentile.

## Next
Run the same workflow beside a representative workload on a physical QNX target and retain a device-specific reference trace. Treat the gate as a regression signal, not a safety case.
