# Verification snapshot
2026-12-04 UTC (2026-12-05 China time). Independent starter, not a submitted entry.

- Linux: `make test` passed, including CSV accounting, summary and seven invalid CLI cases.
- QNX SDP 8.0 baseline: `com.qnx.qnx800/8.0.0.00141T202311271501L`.
- `qcc` built this source for `gcc_ntox86_64` and `gcc_ntoaarch64le` with warnings treated as errors. Both ELF binaries identify the QNX loader. ARM64 was not executed.
- QEMU 10.0.13, x86-64 software emulation (TCG), 1 vCPU, 768 MiB, guest networking disabled. Built the guest with `mkqnximage --type=qemu --arch=x86_64 --build`, adding the x86-64 program to the data partition through a `data_files` snippet.
- Guest `uname -smr`: `QNX 8.0.0 x86pc`. Ran `/data/pulsewatch 10 24 1000`; native backend `qnx_timer_pulse`, exit status 0. Invalid period test returned 2.
- Preserved CSV: [qnx-smoke.csv](qnx-smoke.csv). In this one smoke test, 1/24 wakeups exceeded 1 ms, no schedule slots were skipped, and observed maximum lateness was 1.036236 ms. These numbers are a smoke-test artifact, not a benchmark or a claim about QNX on hardware.
- No SDK files, QNX guest images, credentials, or license keys are in this project.
