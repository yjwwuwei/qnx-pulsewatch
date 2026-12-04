import csv
import io
import re
import subprocess
import sys

exe = sys.argv[1]
period_ns = 5_000_000
samples = 24
threshold_ns = 1_000_000
p = subprocess.run([exe, "5", str(samples), "1000"], text=True,
                   capture_output=True, timeout=10, check=True)
rows = [{k: int(v) for k, v in row.items()}
        for row in csv.DictReader(io.StringIO(p.stdout))]
assert len(rows) == samples
assert "backend=host_clock_nanosleep " in p.stderr
assert rows[0]["target_ns"] == period_ns
for index, row in enumerate(rows, 1):
    assert row["sample"] == index
    assert row["lateness_ns"] == row["woke_ns"] - row["target_ns"]
    assert row["skipped_slots"] == max(0, row["lateness_ns"]) // period_ns
    if index < samples:
        assert rows[index]["target_ns"] - row["target_ns"] == (1 + row["skipped_slots"]) * period_ns
for key, value in [
    ("late_samples", sum(r["lateness_ns"] > threshold_ns for r in rows)),
    ("skipped_slots", sum(r["skipped_slots"] for r in rows)),
    ("max_lateness_ns", max(0, *(r["lateness_ns"] for r in rows))),
]:
    assert re.search(rf"\b{key}={value}\b", p.stderr), p.stderr
for args in [[], ["0", "3", "1000"], ["1", "0", "1"], ["1", "10", "-1"],
             [" 1", "3", "0"], ["1", "10001", "0"], ["1", "1", "12.5"]]:
    invalid = subprocess.run([exe, *args], capture_output=True, timeout=2)
    assert invalid.returncode == 2 and not invalid.stdout, args
print("PASS: Linux host timing/CSV invariants, summary and seven invalid-input cases")
