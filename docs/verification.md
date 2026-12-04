# Verification and reproduction

Run recorded 2026-12-04 UTC (December 5, Beijing time). No physical QNX device was tested.

## Target and software

- QNX SDP 8.0 baseline `com.qnx.qnx800/8.0.0.00141T202311271501L`.
- QNX guest independently reported `QNX 8.0.0 x86pc`; summaries report `backend=qnx_timer_pulse`.
- Native source built with `qcc -std=c11 -O2 -Wall -Wextra -Werror` for both `gcc_ntox86_64` and `gcc_ntoaarch64le`. Both outputs were QNX ELF files; only x86-64 ran.
- QEMU 10.0.13 on Linux x86-64, TCG software emulation, 1 vCPU, 768 MiB, network disabled. The QNX guest is made locally with the licensed SDK; it is not redistributed.

## Design

The collector recorded **300 received wakeups per run** with a 5 ms schedule and a **1.5 ms wake-up budget**. It ran three paired trials, ordered idle/load, load/idle, idle/load, all in one guest. In each load run two bounded, same-priority CPU workers ran in that same single-vCPU guest. The harness verified both workers were ready before sampling and still active at the end. Idle means those two workers were absent, not that background activity was zero. The HTML and video use pair 1, not a best run.

| Pair | Idle p95 | Loaded p95 | Idle late | Loaded late | Idle skipped | Loaded skipped |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.101 ms | 9.872 ms | 11 / 300 | 300 / 300 | 3 | 268 |
| 2 | 1.238 ms | 8.880 ms | 9 / 300 | 299 / 300 | 11 | 266 |
| 3 | 0.498 ms | 10.001 ms | 3 / 300 | 300 / 300 | 4 | 275 |

[Raw captures](../evidence/) · [All-run statistics](../evidence/all-runs.json) · [Pair 1 HTML report](../evidence/pair-1-report.html)

These observations demonstrate that the tool detects scheduler/virtualization pressure in this test setup. This is not a QNX benchmark, not a measurement of end-to-end work, and not a timing bound. Different hosts and guest settings can produce different numbers. The stress workers are a controlled stimulus, not a model of a hardware workload.

## Acceptance checks

1. Run `make test`: Linux CLI/CSV checks and nine report unit/integration tests. These cover malformed inputs, schedule accounting, threshold equality, incompatible configuration, gate success/failure, report label escaping and preserving input files.
2. Run both `make qnx` commands in the README. Verify the native binaries against an actual QNX target, not by running them on the build host.
3. Run the QEMU workflow in the README. It checks six complete, comparable native QNX data sets, and ends the guest within a fixed time limit. A different result is expected on a different host; validate completeness and accounting, not exact timing.
4. Run the report command and open its static HTML offline. Pair 1 was rendered in Chromium at both 1200 px and 390 px widths, without network requests, script errors or horizontal overflow.
5. Add `--gate` to the same report command; it must still emit the report but return 3 for the bundled pair.

The earlier [24-sample smoke run](qnx-smoke.csv) used the first prototype; it is not included in the six final captures.
