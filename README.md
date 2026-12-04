# PulseWatch for QNX

**Does a periodic worker wake up within its budget when the target is busy?** PulseWatch gives QNX developers a small, repeatable check they can use during bring-up and regression testing. It captures native timer pulses on the target and produces a no-network comparison report on the host.

## What you get

- **Target probe:** a C command-line tool for QNX SDP 8.0. It arms absolute monotonic one-shot timers, receives native `SIGEV_PULSE` notifications through a local QNX message channel, and buffers samples before writing CSV. Fixed targets prevent schedule drift. Late received wakeups and entire skipped slots are counted separately.
- **Offline report:** a Python CLI that checks raw CSV against its matching summary, refuses to compare mismatched configurations, and produces HTML and optional JSON. An optional exit-code gate can fail a regression run.
- **Reproducible test drive:** builds an isolated x86-64 QNX guest with QEMU and records three paired idle/load runs without networking. Raw evidence and the procedure are in [the verification guide](docs/verification.md).

A timing budget is a user-selected wake-up threshold, not a job deadline. The measurement includes timer delivery, scheduling and collector overhead. A QEMU result cannot establish timing guarantees for real hardware.

## 1. Build and run on the target

Requires a licensed QNX SDP 8.0 installation and a QNX 8.0 target or matching QEMU guest. On the Linux build host:

```sh
. /path/to/qnx800/qnxsdp-env.sh
make qnx                              # x86-64
make qnx QNX_VARIANT=gcc_ntoaarch64le   # ARM64
```

Copy the matching `pulsewatch` binary to the target and run there:

```sh
./pulsewatch 5 300 1500 > idle.csv 2> idle.txt
# Repeat with the same inputs while running your representative workload:
./pulsewatch 5 300 1500 > load.csv 2> load.txt
```

Arguments: period in ms (1–1000), number of received samples (1–10,000), and wake-up budget in µs (0–10,000,000). Keep the CSV and its associated stderr summary together. The native probe fails instead of hanging indefinitely when it receives no expected pulse within 3 seconds of the scheduled target.

## 2. Compare the captures on the host

Requires Python 3.10+ (standard library only). Try the bundled real QNX captures without installing the SDK:

```sh
python3 tools/report.py \
  --run "Idle" evidence/1-idle.csv evidence/1-idle.txt \
  --run "CPU load" evidence/1-load.csv evidence/1-load.txt \
  --out report.html --json report.json
```

Open `report.html` in a browser (no internet required). The two runs must match OS, release, architecture, backend, period, sample count, timing budget and reported clock resolution. The tool cannot detect all environmental differences, so keep the hardware/VM and scheduling setup constant yourself. Comparison aligns traces by received sample index, not elapsed time; the original CSV provides scheduled and observed timestamps. The gate treats any over-budget sample or skipped slot as a failure: use `--gate` (exit 0 for within budget, 3 for exceeded, 2 for invalid input). These are observed results, not guarantees.

## 3. Reproduce the QEMU test drive

On Linux x86-64, source the SDP environment and install `qemu-system-x86_64` plus its firmware through your distribution. The reference used QEMU 10.0.13, one vCPU, 768 MiB, TCG software emulation, and no network. Use an empty output path (no spaces or commas in project/guest disk paths):

```sh
tools/build-guest.sh /tmp/pulsewatch-guest
python3 tools/qemu_capture.py \
  --qemu "$(command -v qemu-system-x86_64)" \
  --disk /tmp/pulsewatch-guest/output/disk-qemu \
  --firmware-dir /usr/share/qemu --bios /usr/share/seabios/bios-256k.bin \
  --out results/trial-1 --timeout 170
```

Firmware paths may differ by distribution. The output contains a serial transcript, six CSV/summary pairs and aggregate JSON. The guest, firmware and licensed QNX SDK are not distributed here. Only run the demo image as an isolated development guest.

## 4. Host-side verification

```sh
make test
```

The Linux smoke test uses `clock_nanosleep`, not QNX IPC, and does not count as runtime evidence. QNX native runtime was verified on x86-64; ARM64 was cross-compiled, not boot-tested.

[MIT License](LICENSE) · This project is independent and is not a QNX product.
