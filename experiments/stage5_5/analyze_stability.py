#!/usr/bin/env python3
"""Analyze stability of formal_20261221_a (read-only)."""
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

FDIR = Path(r"D:\csvbench_work\formal_20261221")
RES = FDIR / "results" / "formal_20261221_a"

rows = [r for r in csv.DictReader(open(RES / "summary.csv", encoding="utf-8")) if r["phase"] == "formal"]
comp = [r for r in rows if r["complete"] == "true"]
print("complete formal groups", len(comp))
vals = []
for r in comp:
    q1 = float(r["elapsed_ms_q1"]); med = float(r["elapsed_ms_median"]); q3 = float(r["elapsed_ms_q3"])
    vals.append(((q3 - q1) / med, r))
for th in (0.10, 0.20, 0.30):
    print(f"relative IQR (q3-q1)/median > {th:.0%}: {sum(1 for x,_ in vals if x > th)}/{len(vals)}")
print("--- top relative IQR ---")
for x, r in sorted(vals, key=lambda t: -t[0])[:15]:
    print(f"{x*100:5.1f}% {r['dataset_id']} {r['config_id']} q1={r['elapsed_ms_q1']} med={r['elapsed_ms_median']} q3={r['elapsed_ms_q3']}")

runs = [json.loads(l) for l in open(RES / "runs.jsonl", encoding="utf-8") if l.strip()]
f = [r for r in runs if r["phase"] == "formal" and r["status"] == "ok" and r["valid"]]
by = defaultdict(dict)
for r in f:
    by[(r["dataset_id"], r["config_id"])][r["repeat_index"]] = r["elapsed_ms"]
ratios = []
for k, d in by.items():
    if len(d) == 5:
        others = [d[i] for i in (1, 2, 4, 5)]
        base = statistics.median(others)
        ratios.append((d[3] / base, k, d))
print("--- repeat 3 vs median(others) ---")
for th in (1.05, 1.10, 1.20, 1.30):
    print(f"r3/others > {th}: {sum(1 for x,_,_ in ratios if x > th)}/{len(ratios)}")
print("median ratio r3/others", round(statistics.median(x for x, _, _ in ratios), 3))
for x, k, d in sorted(ratios, key=lambda t: -t[0])[:12]:
    print(f"{x:.2f} {k[0]} {k[1]} vals={[round(d[i], 1) for i in range(1, 6)]}")
print("--- median by repeat index (all 46 groups) ---")
for i in range(1, 6):
    arr = [d[i] for _, _, d in ratios]
    print("repeat", i, "median elapsed_ms", round(statistics.median(arr), 2))

# sequence order position vs repeat index (detect systematic drift)
ordered = [(idx, r["phase"], r["run_id"], r["elapsed_ms"]) for idx, r in enumerate(runs)]
print("total runs", len(runs), "first 5", ordered[:3])
# correlation between order within formal records and elapsed? skip
# per repeat median normalized to group median
print("--- ratio to group median by repeat ---")
for i in range(1, 6):
    rr = []
    for x, k, d in ratios:
        med = statistics.median(d.values())
        rr.append(d[i] / med)
    print("repeat", i, "median/group median", round(statistics.median(rr), 4), "mean", round(sum(rr)/len(rr), 4))

# check actual record order: which formal repeat runs appear by position blocks
formal_order = [(r["repeat_index"], r["dataset_id"], r["config_id"]) for r in runs if r["phase"] == "formal"]
counts = defaultdict(int)
for i, (rep, _, _) in enumerate(formal_order[:60]):
    counts[rep] += 1
print("first 60 formal positions repeat distribution", dict(counts))
