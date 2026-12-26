#!/usr/bin/env python3
import json, statistics, collections, math
from datetime import datetime
from pathlib import Path

res = Path(r"D:\csvbench_work\formal_20261221\results\formal_20261221_a")
ev_path = Path(r"D:\csvbench_work\formal_20261221\evidence\events.jsonl")
ev = [json.loads(l) for l in open(ev_path, encoding="utf-8") if l.strip()]
print("events", len(ev), "first", ev[0]["timestamp_utc"], "last", ev[-1]["timestamp_utc"])
runs = [json.loads(l) for l in open(res / "runs.jsonl", encoding="utf-8") if l.strip()]
times = collections.defaultdict(dict)
for e in ev:
    if e["event"] == "started":
        times[e["run_id"]]["start"] = e["timestamp_utc"]
    if e["event"] == "finished":
        times[e["run_id"]]["end"] = e["timestamp_utc"]

fmt = []
for r in runs:
    if r["phase"] == "formal" and r["status"] == "ok" and r["valid"]:
        t = times[r["run_id"]]
        fmt.append((t["start"], r["elapsed_ms"], r["dataset_id"], r["config_id"], r["repeat_index"]))
print("formal starts range", min(x[0] for x in fmt), max(x[0] for x in fmt))
by = collections.defaultdict(list)
for x in fmt:
    by[(x[2], x[3])].append(x)
norm = {}
for k, lst in by.items():
    med = statistics.median(x[1] for x in lst)
    for x in lst:
        norm[x[0]] = x[1] / med
fmt_sorted = sorted(fmt)
buckets = collections.defaultdict(list)
for x in fmt_sorted:
    buckets[x[0][11:16]].append(norm[x[0]])
print("minute buckets: minute n median_norm max_norm")
for m in sorted(buckets):
    print(m, len(buckets[m]), round(statistics.median(buckets[m]), 3), round(max(buckets[m]), 2))
xs = list(range(len(fmt_sorted)))
ys = [norm[x[0]] for x in fmt_sorted]
mx = sum(xs) / len(xs); my = sum(ys) / len(ys)
cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
sx = math.sqrt(sum((x - mx) ** 2 for x in xs)); sy = math.sqrt(sum((y - my) ** 2 for y in ys))
print("pearson order vs normalized elapsed", round(cov / (sx * sy), 3))
r3 = [norm[x[0]] for x in fmt if x[4] == 3]
others = [norm[x[0]] for x in fmt if x[4] != 3]
print("repeat3 median norm", round(statistics.median(r3), 3), "others", round(statistics.median(others), 3))
# gaps between consecutive started events
starts = sorted([e for e in ev if e["event"] == "started"], key=lambda e: e["timestamp_utc"])
gaps = []
for a, b in zip(starts, starts[1:]):
    ta = datetime.fromisoformat(a["timestamp_utc"].replace("Z", "+00:00"))
    tb = datetime.fromisoformat(b["timestamp_utc"].replace("Z", "+00:00"))
    gaps.append(((tb - ta).total_seconds(), a["run_id"], b["run_id"]))
print("largest start gaps", sorted(gaps, reverse=True)[:5])
print("total gap > 2s", round(sum(g[0] for g in gaps if g[0] > 2), 1), "count", sum(1 for g in gaps if g[0] > 2))
# check if slow repeat3 concentrated in late/early time: percentile of start time of repeat3 vs others
fmt_by_start = sorted(fmt)
idx = {x[0]: i for i, x in enumerate(fmt_by_start)}
r3_idx = [idx[x[0]] for x in fmt if x[4] == 3]
oth_idx = [idx[x[0]] for x in fmt if x[4] != 3]
print("repeat3 mean order percentile", round(sum(r3_idx)/len(r3_idx)/len(fmt),3), "others", round(sum(oth_idx)/len(oth_idx)/len(fmt),3))
# slowest normalized runs
slow = sorted(fmt, key=lambda x: -norm[x[0]])[:10]
print("slowest normalized:")
for x in slow:
    print(round(norm[x[0]], 2), x[0][11:19], x[2], x[3], "rep", x[4], "ms", round(x[1], 1))
