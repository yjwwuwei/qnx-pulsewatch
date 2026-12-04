"""Validate comparable PulseWatch captures and build a self-contained report."""
import argparse
import csv
import html
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

FIELDS = ["sample", "target_ns", "woke_ns", "lateness_ns", "skipped_slots"]
META = {"os", "release", "arch", "backend", "period_ms", "samples", "threshold_us",
        "clock_res_ns", "late_samples", "skipped_slots", "max_lateness_ns"}
COMPARE = ("os", "release", "arch", "backend", "period_ms", "samples", "threshold_us", "clock_res_ns")
CAP = 2_000_000


@dataclass(frozen=True)
class Run:
    label: str
    meta: dict
    lateness: tuple
    skipped: int

    @property
    def late(self):
        return sum(x > self.meta["threshold_us"] * 1000 for x in self.lateness)

    def stats(self):
        sorted_ns = sorted(self.lateness)
        at = lambda p: sorted_ns[math.ceil(len(sorted_ns) * p) - 1]
        return {"samples": len(sorted_ns), "late_samples": self.late,
                "skipped_slots": self.skipped, "p50_ns": at(.50), "p95_ns": at(.95),
                "p99_ns": at(.99), "max_ns": sorted_ns[-1],
                "budget_ok": not (self.late or self.skipped)}


def read_small(path):
    with Path(path).open("rb") as stream:
        data = stream.read(CAP + 1)
    if len(data) > CAP:
        raise ValueError(f"{path}: file exceeds 2 MB")
    return data.decode("utf-8")


def meta_from(path):
    pairs = [p.split("=", 1) for p in read_small(path).split()]
    if any(len(p) != 2 or not p[1] for p in pairs):
        raise ValueError(f"{path}: expected one capture summary, as key=value tokens")
    values = dict(pairs)
    if len(pairs) != len(META) or values.keys() != META:
        raise ValueError(f"{path}: missing, duplicate or unexpected summary fields")
    ranges = {"period_ms": (1, 1000), "samples": (1, 10000),
              "threshold_us": (0, 10000000), "clock_res_ns": (1, 10**12),
              "late_samples": (0, 10000), "skipped_slots": (0, 2**63-1),
              "max_lateness_ns": (0, 2**63-1)}
    for key, (low, high) in ranges.items():
        if not re.fullmatch(r"[0-9]{1,19}", values[key]):
            raise ValueError(f"{path}: invalid number in {key}")
        values[key] = int(values[key])
        if not low <= values[key] <= high:
            raise ValueError(f"{path}: {key} out of range")
    return values


def read_run(label, csv_path, meta_path):
    meta = meta_from(meta_path)
    data = csv.reader(read_small(csv_path).splitlines(), strict=True)
    if next(data, None) != FIELDS:
        raise ValueError(f"{csv_path}: unexpected CSV header")
    period = meta["period_ms"] * 1_000_000
    expected = period
    prior_woke = 0
    lateness, skipped = [], 0
    for index, row in enumerate(data, 1):
        if len(row) != len(FIELDS) or any(not re.fullmatch(r"-?[0-9]{1,19}", x) for x in row):
            raise ValueError(f"{csv_path}: malformed sample {index}")
        sample, target, woke, delay, missed = map(int, row)
        if (index > meta["samples"] or sample != index or target != expected
                or not prior_woke <= woke <= 2**63-1 or delay != woke - target
                or missed != max(0, delay) // period):
            raise ValueError(f"{csv_path}: inconsistent timestamp or slot accounting at sample {index}")
        lateness.append(delay)
        skipped += missed
        expected = target + (missed + 1) * period
        prior_woke = woke
    run = Run(label, meta, tuple(lateness), skipped)
    if (len(lateness) != meta["samples"] or run.late != meta["late_samples"]
            or skipped != meta["skipped_slots"] or max(0, *lateness) != meta["max_lateness_ns"]):
        raise ValueError(f"{csv_path}: CSV and summary disagree")
    return run


def require_comparable(first, second):
    different = [key for key in COMPARE if first.meta[key] != second.meta[key]]
    if different:
        raise ValueError("captures are not comparable: " + ", ".join(different))


def ms(ns):
    return f"{ns / 1_000_000:.3f}"


def chart(runs):
    colors = ("#53e1d3", "#ffa765")
    threshold = runs[0].meta["threshold_us"] * 1000
    values = [n for r in runs for n in r.lateness]
    low = min(0, *values)
    high = max(1, threshold, *values)
    top, left, width, height = 24, 92, 750, 260
    scale = (high-low)*1.05 or 1
    xy = lambda i, ns, count: (left + width*i/max(1,count-1), top+height*(1-(ns-low)/scale))
    parts = ['<svg viewBox="0 0 880 335" role="img" aria-labelledby="plot-title plot-desc">',
             '<title id="plot-title">Wake-up lateness per sample</title>',
             '<desc id="plot-desc">Each trace is indexed by received sample. The dashed line is the selected wake-up budget.</desc>']
    for frac in (0, .25, .5, .75, 1):
        ns = low + scale*frac
        _, y = xy(0, ns, 1)
        parts += [f'<path d="M {left} {y:.1f} h {width}" class="grid"/>',
                  f'<text x="{left-12}" y="{y+4:.1f}" text-anchor="end">{ms(ns)}</text>']
    _, y = xy(0, threshold, 1)
    parts += [f'<path d="M {left} {y:.1f} h {width}" class="budget"/>',
              '<text x="18" y="15">ms</text>',
              f'<text x="{left+width/2:.0f}" y="321" text-anchor="middle">Received sample index</text>']
    # With long runs keep peaks: every min/max pair of each pixel-sized interval is rendered.
    for r, color in zip(runs, colors):
        n = len(r.lateness)
        if n <= 850:
            indexed = list(enumerate(r.lateness))
        else:
            indexed = []
            stride = math.ceil(n/425)
            for start in range(0, n, stride):
                window = list(enumerate(r.lateness[start:start+stride], start))
                indexed.extend(sorted({min(window, key=lambda v:v[1]), max(window, key=lambda v:v[1])}))
        points = " ".join(f"{x:.1f},{y:.1f}" for i, ns in indexed for x, y in [xy(i,ns,n)])
        parts.append(f'<polyline stroke="{color}" points="{points}"/>')
        if n == 1:
            x,y = xy(0,r.lateness[0],1)
            parts.append(f'<circle fill="{color}" cx="{x:.1f}" cy="{y:.1f}" r="4"/>')
    parts.append('</svg>')
    return "".join(parts)


def render(runs):
    meta = runs[0].meta
    escape = html.escape
    source = ("QNX target capture" if meta["backend"] == "qnx_timer_pulse" and meta["os"] == "QNX"
              else "Host capture (not QNX runtime evidence)")
    cards = []
    for r in runs:
        s = r.stats()
        status = "Within budget in this capture" if s["budget_ok"] else "Budget exceeded in this capture"
        cards.append(f'<article><h2>{escape(r.label)}</h2><div class="badge {"ok" if s["budget_ok"] else "warn"}">{status}</div>'
                     f'<dl><dt>p95 delay</dt><dd>{ms(s["p95_ns"])} ms</dd><dt>Max delay</dt><dd>{ms(s["max_ns"])} ms</dd>'
                     f'<dt>Wakeups late</dt><dd>{s["late_samples"]}/{s["samples"]}</dd>'
                     f'<dt>Skipped slots</dt><dd>{s["skipped_slots"]}</dd></dl></article>')
    legend = ''.join(f'<span><i style="background:{color}"></i>{escape(r.label)}</span>'
                     for r, color in zip(runs, ("#53e1d3", "#ffa765")))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PulseWatch | Wake-up budget report</title>
<style>
:root{{color-scheme:dark;font-family:system-ui,sans-serif;background:#0b1322;color:#f2f7ff}}
body{{margin:0}} main{{max-width:1040px;margin:auto;padding:28px}}
header{{display:grid;gap:6px;margin-bottom:20px}} .kicker{{color:#53e1d3;letter-spacing:.16em;font-size:.81rem;font-weight:bold}}
h1{{font-size:clamp(1.8rem,5vw,3.1rem);margin:0}} h2{{margin:.1rem 0 .55rem}}
p{{line-height:1.48;margin:.3rem 0;color:#bfccdf}} .cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:14px}}
article,.plot{{background:#121e32;border:1px solid #2a3b55;border-radius:16px;padding:14px 18px}}
.plot{{margin-top:14px}} svg{{display:block;width:100%;max-height:360px}} svg text{{fill:#d4e1f1;font-size:13px}}
.grid{{stroke:#344862;stroke-width:1;fill:none}} .budget{{stroke:#e3dc90;stroke-width:1.6;stroke-dasharray:7 5}}
polyline{{fill:none;stroke-width:2}} .legend{{display:flex;gap:16px;flex-wrap:wrap;color:#e3ebfb}}
i{{display:inline-block;width:12px;height:4px;vertical-align:middle;margin-right:6px;border-radius:6px}}
dl{{display:grid;grid-template-columns:1fr auto;gap:5px;margin:.6rem 0 0}} dd{{margin:0;font-weight:bold;font-variant-numeric:tabular-nums}}
.badge{{font-size:.85rem;font-weight:bold}} .ok{{color:#75edcd}} .warn{{color:#ffb175}} footer{{margin-top:12px}}
</style></head><body><main><header><div class="kicker">PULSEWATCH / PERIODIC WORKER DIAGNOSTICS</div>
<h1>Wake-up budget report</h1><p>{escape(source)} · {escape(meta["os"])} {escape(meta["release"])} · {escape(meta["arch"])} · {escape(meta["backend"])}</p>
<p>{meta["period_ms"]} ms period · {meta["threshold_us"]} µs wake-up budget · clock reports {meta["clock_res_ns"]} ns resolution</p>
</header><section class="cards" aria-label="Capture summaries">{''.join(cards)}</section>
<section class="plot" aria-label="Lateness timeline"><div class="legend">{legend}<span>– – Wake-up budget</span></div>{chart(runs)}</section>
<footer><p>Measurement starts at scheduled wake-up and ends when the collector can read the clock. It is not job-completion latency, a hardware benchmark, or a real-time guarantee. A skipped slot is counted separately from a late received wakeup.</p></footer>
</main></body></html>"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", nargs=3, metavar=("LABEL", "CSV", "SUMMARY"), action="append", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--json", type=Path)
    p.add_argument("--gate", action="store_true", help="return 3 if any capture exceeded budget or skipped a slot")
    args = p.parse_args()
    if not 1 <= len(args.run) <= 2:
        p.error("supply one or two --run groups")
    if any(not 1 <= len(label.strip()) <= 48 for label, *_ in args.run):
        p.error("labels must contain 1–48 characters")
    targets = [args.out] + ([args.json] if args.json else [])
    inputs = {Path(x).resolve() for _, csv_path, meta_path in args.run for x in (csv_path, meta_path)}
    resolved = [p.resolve() for p in targets]
    if len(set(resolved)) != len(resolved) or any(path in inputs for path in resolved):
        p.error("output paths must be distinct and must not overwrite inputs")
    try:
        runs = [read_run(*args_run) for args_run in args.run]
        if len(runs) == 2:
            require_comparable(*runs)
        args.out.write_text(render(runs), encoding="utf-8")
        if args.json:
            args.json.write_text(json.dumps({"format": 1, "runs": [
                {"label": r.label, "capture": r.meta, "statistics": r.stats()} for r in runs
            ]}, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, csv.Error) as ex:
        print(f"PulseWatch report: {ex}", file=sys.stderr)
        return 2
    return 3 if args.gate and any(not r.stats()["budget_ok"] for r in runs) else 0


if __name__ == "__main__":
    sys.exit(main())
