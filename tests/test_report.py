import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import report


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)
        self.meta = {
            "os": "QNX", "release": "8.0.0", "arch": "x86pc", "backend": "qnx_timer_pulse",
            "period_ms": 5, "samples": 3, "threshold_us": 1500, "clock_res_ns": 1000,
            "late_samples": 1, "skipped_slots": 1, "max_lateness_ns": 5000000,
        }
        self.raw = ("sample,target_ns,woke_ns,lateness_ns,skipped_slots\n"
                    "1,5000000,6500000,1500000,0\n"
                    "2,10000000,15000000,5000000,1\n"
                    "3,20000000,20100000,100000,0\n")
        self.write()
        self.args = [sys.executable, str(ROOT / "tools/report.py"), "--run", "Idle <capture>",
                     str(self.p/"run.csv"), str(self.p/"run.txt"), "--out", str(self.p/"out.html")]

    def write(self):
        (self.p/"run.csv").write_text(self.raw, encoding="utf-8")
        (self.p/"run.txt").write_text(" ".join(f"{k}={v}" for k,v in self.meta.items()) + "\n",
                                     encoding="utf-8")

    def get_run(self, label="Idle"):
        return report.read_run(label, self.p/"run.csv", self.p/"run.txt")

    def test_stats_and_threshold_equality(self):
        s = self.get_run().stats()
        self.assertEqual(s, {"samples": 3, "late_samples": 1, "skipped_slots": 1,
                              "p50_ns": 1500000, "p95_ns": 5000000, "p99_ns": 5000000,
                              "max_ns": 5000000, "budget_ok": False})

    def test_bad_sequence(self):
        self.raw = self.raw.replace("3,20000000,20100000,100000", "3,15000000,15100000,100000")
        self.write()
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            self.get_run()

    def test_truncated_and_modified_capture(self):
        self.raw = self.raw.splitlines(keepends=True)[0] + self.raw.splitlines(keepends=True)[1]
        self.write()
        with self.assertRaisesRegex(ValueError, "disagree"):
            self.get_run()

    def test_incompatible_capture(self):
        first = self.get_run()
        self.meta["backend"] = "host_clock_nanosleep"
        self.write()
        with self.assertRaisesRegex(ValueError, "backend"):
            report.require_comparable(first, self.get_run())

    def test_output_input_collision(self):
        args = self.args[:-1] + [str(self.p/"run.csv")]
        self.assertEqual(subprocess.run(args, capture_output=True).returncode, 2)
        self.assertEqual((self.p/"run.csv").read_text(), self.raw)

    def test_gate_report_label_escaping_and_json(self):
        args = self.args + ["--gate", "--json", str(self.p/"out.json")]
        result = subprocess.run(args, capture_output=True)
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertFalse(json.loads((self.p/"out.json").read_text())["runs"][0]["statistics"]["budget_ok"])
        page = (self.p/"out.html").read_text()
        self.assertIn("Idle &lt;capture&gt;", page)
        self.assertNotIn("Idle <capture>", page)
        self.assertIn("QNX target capture", page)
        self.assertNotIn("<script", page)
        self.assertEqual(subprocess.run(self.args, capture_output=True).returncode, 0)

    def test_duplicate_summary(self):
        p = self.p/"run.txt"
        p.write_text(p.read_text() + "os=QNX")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.get_run()

    def test_gate_success(self):
        self.meta["threshold_us"] = 6000
        self.meta["late_samples"] = self.meta["skipped_slots"] = 0
        self.meta["max_lateness_ns"] = 4900000
        self.raw = self.raw.replace("2,10000000,15000000,5000000,1", "2,10000000,14900000,4900000,0").replace(
            "3,20000000,20100000,100000", "3,15000000,15100000,100000")
        self.write()
        self.assertEqual(subprocess.run(self.args + ["--gate"], capture_output=True).returncode, 0)

    def test_size_limit(self):
        p = self.p/"run.txt"
        p.write_bytes(b" " * (report.CAP + 1))
        with self.assertRaisesRegex(ValueError, "exceeds"):
            self.get_run()
