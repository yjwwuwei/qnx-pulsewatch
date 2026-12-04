"""Run the paired demo in an isolated QNX QEMU guest, with an explicit time limit."""
import argparse
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import tempfile
import time
import sys

from report import read_run, require_comparable

CAPTURE = re.compile(r"^PULSEWATCH_BEGIN ([1-3]-(?:idle|load))\n"
                     r"(os=[^\n]+)\n(.*?)^PULSEWATCH_END \1$", re.M | re.S)
MAX_LOG = 1_500_000


def extract(text, out):
    if not re.search(r"^PULSEWATCH_OS QNX 8\.0", text, re.M):
        raise ValueError("guest platform marker is not QNX 8.0")
    matches = CAPTURE.findall(text)
    expected = {f"{i}-{m}" for i in range(1, 4) for m in ("idle", "load")}
    if len(matches) != 6 or {key for key, _, _ in matches} != expected:
        raise ValueError("not exactly six complete captures")
    with tempfile.TemporaryDirectory() as staging:
        files = {}
        runs = {}
        for key, meta, raw in matches:
            csv_file, txt_file = f"{key}.csv", f"{key}.txt"
            Path(staging, csv_file).write_text(raw, encoding="utf-8")
            Path(staging, txt_file).write_text(meta + "\n", encoding="utf-8")
            run = read_run(key, Path(staging, csv_file), Path(staging, txt_file))
            if run.meta["os"] != "QNX" or run.meta["backend"] != "qnx_timer_pulse":
                raise ValueError("not a native QNX capture")
            runs[key] = run
            files.update({csv_file: raw, txt_file: meta + "\n"})
        for run in runs.values():
            require_comparable(runs["1-idle"], run)
    for name, content in files.items():
        (out / name).write_text(content, encoding="utf-8")
    totals = {key: run.stats() for key, run in sorted(runs.items())}
    (out / "all-runs.json").write_text(json.dumps(totals, indent=2) + "\n", encoding="utf-8")
    return totals


def capture(qemu, disk, firmware_dir, bios, out, timeout):
    cmd = [qemu, "-machine", "pc,accel=tcg", "-cpu", "max", "-m", "768", "-smp", "1",
           "-nodefaults", "-display", "none", "-serial", "stdio", "-monitor", "none",
           "-nic", "none", "-no-reboot", "-L", firmware_dir, "-bios", bios,
           "-drive", f"file={disk},format=raw,if=ide,index=0", "-snapshot"]
    start = time.monotonic()
    sent = complete = False
    log = bytearray()
    events = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, bufsize=0) as proc, selectors.DefaultSelector() as sel:
        sel.register(proc.stdout, selectors.EVENT_READ)
        try:
            while time.monotonic() - start < timeout:
                for key, _ in sel.select(timeout=1):
                    chunk = os.read(key.fd, 4096)
                    if not chunk:
                        if not complete:
                            raise ValueError("guest exited before capture completed")
                        break
                    log.extend(chunk)
                    if len(log) > MAX_LOG:
                        raise ValueError("guest console exceeded capture limit")
                    events.append({"second": round(time.monotonic()-start, 3),
                                   "text": chunk.decode("utf-8", "replace")})
                    if not sent and b"Startup complete" in log:
                        command = b"sh /data/capture-qnx.sh; rc=$?; echo PULSEWATCH_STATUS=$rc; sync; shutdown\n"
                        proc.stdin.write(command)
                        sent = True
                    if re.search(rb"(?m)^PULSEWATCH_STATUS=\d+\r*$", log):
                        if not re.search(rb"(?m)^PULSEWATCH_STATUS=0\r*$", log):
                            raise ValueError("guest capture returned a nonzero status")
                        complete = True
                        break
                if complete:
                    try:
                        proc.wait(timeout=6)
                    except subprocess.TimeoutExpired:
                        pass
                    break
            if not complete:
                raise ValueError("guest capture exceeded the time limit")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            text = log.decode("utf-8", "replace").replace("\r", "")
            (out / "console.txt").write_text(text, encoding="utf-8")
            (out / "console-events.json").write_text(json.dumps(events), encoding="utf-8")
    return extract(text, out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("qemu", "disk", "firmware-dir", "bios"):
        p.add_argument("--" + flag, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--timeout", type=int, default=120)
    args = p.parse_args()
    if not 15 <= args.timeout <= 600 or "," in args.disk:
        p.error("use a 15–600 s timeout and a disk path without commas")
    try:
        args.out.mkdir(parents=True, exist_ok=False)
        print(json.dumps(capture(args.qemu, args.disk, args.firmware_dir, args.bios,
                                 args.out, args.timeout), indent=2))
    except (ValueError, OSError) as ex:
        print(f"QEMU capture: {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
