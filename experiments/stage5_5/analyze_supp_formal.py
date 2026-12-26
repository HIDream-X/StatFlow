#!/usr/bin/env python3
"""Analyze the four supplementary FORMAL batches (phase=formal only; warmup excluded from stats)."""
import csv, json, math, statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(r"D:\csvbench_work\supp_20261221\formal")
OUT = Path(r"D:\StatFlow\supplementary_formal")
OUT.mkdir(parents=True, exist_ok=True)
TZ8 = timezone(timedelta(hours=8))


def q7(v, p):
    v = sorted(v); n = len(v)
    h = (n - 1) * p; lo = int(math.floor(h)); hi = int(math.ceil(h))
    return v[lo] if lo == hi else v[lo] + (h - lo) * (v[hi] - v[lo])


def load(bid):
    d = ROOT / bid
    res = d / "results" / bid
    runs = [json.loads(l) for l in (res / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    summ = list(csv.DictReader((res / "summary.csv").open(encoding="utf-8", newline="")))
    env = json.loads((res / "environment.json").read_text(encoding="utf-8"))
    mon = json.loads((d / "monitor_summary.json").read_text(encoding="utf-8")) if (d / "monitor_summary.json").exists() else None
    meta = json.loads((d / "run_meta.json").read_text(encoding="utf-8")) if (d / "run_meta.json").exists() else None
    f_runs = [r for r in runs if r["phase"] == "formal" and r["status"] == "ok" and r["valid"] is True]
    return d, res, runs, summ, env, mon, meta, f_runs


def wcsv(path, rows):
    names = []
    for r in rows:
        for k in r.keys():
            if k not in names:
                names.append(k)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=names, lineterminator="\n")
        w.writeheader(); w.writerows(rows)


def spearman(xs, ys):
    def rank(a):
        order = sorted(range(len(a)), key=lambda i: a[i])
        r = [0.0] * len(a)
        i = 0
        while i < len(a):
            j = i
            while j + 1 < len(a) and a[order[j + 1]] == a[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    rx, ry = rank(xs), rank(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0


def pearson(xs, ys):
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
    return num / den if den else 0.0


def fmt(x, nd=3):
    if x is None:
        return "null"
    return f"{x:.{nd}f}"


facts = {}

# ---------------- thread batch ----------------
bid = "supp_thread_20261221_b"
d, res, runs, summ, env, mon, meta, fr = load(bid)
te = [json.loads(l) for l in (res / "thread_evidence.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
te_by_rid = {e["run_id"]: e for e in te}
g = defaultdict(list)
for r in fr:
    g[(r["dataset_id"], r["config_id"])].append(r)
facts[bid] = {"environment_id": env["environment_id"], "runs_total": len(runs), "formal_valid": len(fr),
              "monitor": mon}
trows = []
for (ds, cid), recs in sorted(g.items()):
    el = [r["elapsed_ms"] for r in recs]
    tot = [r["total_ms"] for r in recs]
    pk = [r["peak_ws_bytes"] for r in recs]
    evs = [te_by_rid[r["run_id"]] for r in recs if r["run_id"] in te_by_rid]
    extra = sorted({e.get("observed_extra_threads_max") for e in evs})
    act = [e.get("observed_active_extra_threads") or 0 for e in evs]
    osmax = sorted({e.get("observed_os_threads_max") for e in evs})
    chunks = sorted({e.get("library_speculative_chunks") for e in evs})
    lpwc = sorted({e.get("library_parse_worker_count") for e in evs})
    lcs = sorted({e.get("library_chunk_size") for e in evs})
    th = sorted({e.get("library_threading_enabled") for e in evs})
    trows.append({"dataset_id": ds, "config_id": cid, "method": recs[0]["method"], "n": len(recs),
                  "threads_requested": recs[0]["threads_requested"],
                  "library_parse_worker_count": ";".join(map(str, lpwc)),
                  "library_chunk_size": ";".join(map(str, lcs)),
                  "library_threading_enabled": ";".join(map(str, th)),
                  "observed_extra_threads_max_values": ";".join(map(str, extra)),
                  "observed_active_extra_threads_min": min(act), "observed_active_extra_threads_max": max(act),
                  "observed_os_threads_max_values": ";".join(map(str, osmax)),
                  "library_speculative_chunks_values": ";".join(map(str, chunks)),
                  "elapsed_ms_min": fmt(min(el)), "elapsed_ms_median": fmt(statistics.median(el)),
                  "elapsed_ms_q1": fmt(q7(el, 0.25)), "elapsed_ms_q3": fmt(q7(el, 0.75)), "elapsed_ms_max": fmt(max(el)),
                  "total_ms_median": fmt(statistics.median(tot)), "peak_MB_max": fmt(max(pk) / 1e6),
                  "threads_actual_recorded": "null"})
wcsv(OUT / "thread_formal_analysis.csv", trows)
# speedups
med = {(r["dataset_id"], r["config_id"]): statistics.median([x["elapsed_ms"] for x in fr if x["dataset_id"] == r["dataset_id"] and x["config_id"] == r["config_id"]]) for r in fr}
sp = []
for row in trows:
    ds = row["dataset_id"]
    base_b = med.get((ds, "B_sync_csvparser_v5.10.1"))
    cid = row["config_id"]
    n = row["threads_requested"]
    sp_row = {"dataset_id": ds, "config_id": cid, "threads_requested": n, "elapsed_median_ms": row["elapsed_ms_median"]}
    if row["method"] == "C":
        base1 = med.get((ds, "C_par1_buf20m_csvparser_v5.10.1"))
        sp_row["speedup_vs_B_sync"] = fmt(base_b / float(row["elapsed_ms_median"]), 4) if base_b else ""
        sp_row["speedup_vs_C_par1_buf20m"] = fmt(base1 / float(row["elapsed_ms_median"]), 4)
        sp_row["parallel_efficiency_vs_C_par1"] = fmt((base1 / float(row["elapsed_ms_median"])) / n, 4) if n else ""
    sp.append(sp_row)
wcsv(OUT / "thread_formal_speedup.csv", sp)
facts[bid]["speedup"] = sp

# ---------------- stability batch ----------------
bid = "supp_stability_20261221_b"
d, res, runs, summ, env, mon, meta, fr = load(bid)
g = defaultdict(list)
for r in fr:
    g[(r["dataset_id"], r["config_id"])].append(r)
ev = [json.loads(l) for l in (d / "events.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
start_ts = {e["run_id"]: e["timestamp_utc"] for e in ev if e["event"] == "started"}
end_ts = {e["run_id"]: e["timestamp_utc"] for e in ev if e["event"] == "finished"}
samples = [json.loads(l) for l in (d / "monitor_samples.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
t0_local = datetime.strptime(meta["started_local"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ8)
t0_epoch = t0_local.timestamp()
# run start order (all formal ok runs)
order = sorted(fr, key=lambda r: start_ts[r["run_id"]])
srows = []
for (ds, cid), recs in sorted(g.items()):
    el = [r["elapsed_ms"] for r in recs]
    med = statistics.median(el)
    q1, q3 = q7(el, 0.25), q7(el, 0.75)
    iqr = q3 - q1
    srows.append({"dataset_id": ds, "config_id": cid, "method": recs[0]["method"], "n": len(recs),
                  "elapsed_ms_min": fmt(min(el)), "elapsed_ms_q1": fmt(q1), "elapsed_ms_median": fmt(med),
                  "elapsed_ms_q3": fmt(q3), "elapsed_ms_max": fmt(max(el)),
                  "rel_iqr_pct": fmt(100 * iqr / med, 2),
                  "cv_pct": fmt(100 * statistics.pstdev(el) / statistics.mean(el), 2),
                  "total_ms_median": fmt(statistics.median([r["total_ms"] for r in recs])),
                  "peak_MB_max": fmt(max(r["peak_ws_bytes"] for r in recs) / 1e6)})
wcsv(OUT / "stability_formal_analysis.csv", srows)
round_rows = []
norm_by_rep = defaultdict(list)
for ri in range(1, int(json.loads((res / "batch_plan.json").read_text(encoding="utf-8"))["runs_per_config"]) + 1):
    vals = []
    for (ds, cid), recs in g.items():
        med = statistics.median([r["elapsed_ms"] for r in recs])
        for r in recs:
            if r["repeat_index"] == ri:
                vals.append(r["elapsed_ms"] / med)
                norm_by_rep[ri].append(r["elapsed_ms"] / med)
    round_rows.append({"repeat_index": ri, "n": len(vals), "median_normalized_elapsed": fmt(statistics.median(vals), 4),
                       "mean_normalized_elapsed": fmt(statistics.mean(vals), 4),
                       "q1": fmt(q7(vals, 0.25), 4), "q3": fmt(q7(vals, 0.75), 4)})
wcsv(OUT / "stability_formal_round_effects.csv", round_rows)
# normalized elapsed vs order and CPU
gmed = {k: statistics.median([r["elapsed_ms"] for r in v]) for k, v in g.items()}
xs_ord, ys_norm, cpu_vals, ys_for_cpu, freq_vals = [], [], [], [], []
for i, r in enumerate(order):
    key = (r["dataset_id"], r["config_id"])
    norm = r["elapsed_ms"] / gmed[key]
    ts = datetime.fromisoformat(start_ts[r["run_id"]].replace("Z", "+00:00")).timestamp()
    te_ = datetime.fromisoformat(end_ts[r["run_id"]].replace("Z", "+00:00")).timestamp()
    a, b = ts - t0_epoch, te_ - t0_epoch
    win = [s for s in samples if a - 0.5 <= s["t"] <= b + 0.5]
    cpu = statistics.mean([s["cpu_pct"] for s in win]) if win else None
    xs_ord.append(float(i)); ys_norm.append(norm)
    if cpu is not None:
        cpu_vals.append(cpu)
        ys_for_cpu.append(norm)
    freq = [s["freq_mhz"] for s in win if s.get("freq_mhz")]
    if freq:
        freq_vals.append(statistics.mean(freq))
st_facts = {
    "environment_id": env["environment_id"], "runs_total": len(runs), "formal_valid": len(fr),
    "rel_iqr_over_10": sum(1 for r in srows if float(r["rel_iqr_pct"]) > 10.0),
    "rel_iqr_over_20": sum(1 for r in srows if float(r["rel_iqr_pct"]) > 20.0),
    "rel_iqr_over_30": sum(1 for r in srows if float(r["rel_iqr_pct"]) > 30.0),
    "rel_iqr_max_pct": max(float(r["rel_iqr_pct"]) for r in srows),
    "rel_iqr_max_group": max(srows, key=lambda r: float(r["rel_iqr_pct"]))["dataset_id"] + "|" + max(srows, key=lambda r: float(r["rel_iqr_pct"]))["config_id"],
    "rel_iqr_median_pct": statistics.median([float(r["rel_iqr_pct"]) for r in srows]),
    "round_median_normalized": {str(r["repeat_index"]): r["median_normalized_elapsed"] for r in round_rows},
    "pearson_order_vs_norm": fmt(pearson(xs_ord, ys_norm), 4),
    "spearman_order_vs_norm": fmt(spearman(xs_ord, ys_norm), 4),
    "pearson_cpu_vs_norm": fmt(pearson(cpu_vals, ys_for_cpu), 4) if len(cpu_vals) > 2 else None,
    "cpu_within_run_median": fmt(statistics.median(cpu_vals), 2) if cpu_vals else None,
    "cpu_within_run_max": fmt(max(cpu_vals), 2) if cpu_vals else None,
    "freq_mean_min": min(freq_vals) if freq_vals else None, "freq_mean_max": max(freq_vals) if freq_vals else None,
    "monitor": mon, "round_rows": round_rows,
}
facts[bid] = st_facts

# ---------------- large batch ----------------
bid = "supp_large_20261221_b"
d, res, runs, summ, env, mon, meta, fr = load(bid)
g = defaultdict(list)
for r in fr:
    g[(r["dataset_id"], r["config_id"])].append(r)
lrows = []
for (ds, cid), recs in sorted(g.items()):
    el = [r["elapsed_ms"] for r in recs]
    size = recs[0]["file_size_bytes"]
    thr = [size / 1e6 / (e / 1000.0) for e in el]
    pk = [r["peak_ws_bytes"] for r in recs]
    lrows.append({"dataset_id": ds, "file_MB": fmt(size / 1e6), "config_id": cid, "method": recs[0]["method"], "n": len(recs),
                  "elapsed_ms_min": fmt(min(el)), "elapsed_ms_q1": fmt(q7(el, 0.25)),
                  "elapsed_ms_median": fmt(statistics.median(el)), "elapsed_ms_q3": fmt(q7(el, 0.75)),
                  "elapsed_ms_max": fmt(max(el)),
                  "total_ms_median": fmt(statistics.median([r["total_ms"] for r in recs])),
                  "throughput_MBps_median": fmt(statistics.median(thr)),
                  "peak_MB_median": fmt(statistics.median(pk) / 1e6),
                  "peak_MB_max": fmt(max(pk) / 1e6),
                  "memory_ratio_median": fmt(statistics.median(p / size for p in pk), 4)})
wcsv(OUT / "large_formal_analysis.csv", lrows)
facts[bid] = {"environment_id": env["environment_id"], "runs_total": len(runs), "formal_valid": len(fr),
              "monitor": mon}

# ---------------- pandas_v2 batch ----------------
bid = "supp_pandas_v2_20261221_b"
d, res, runs, summ, env, mon, meta, fr = load(bid)
g = defaultdict(list)
for r in fr:
    g[(r["dataset_id"], r["config_id"])].append(r)
prows = []
for (ds, cid), recs in sorted(g.items()):
    el = [r["elapsed_ms"] for r in recs]
    size = recs[0]["file_size_bytes"]
    pk = [r["peak_ws_bytes"] for r in recs]
    prows.append({"dataset_id": ds, "data_type": recs[0]["data_type"], "file_MB": fmt(size / 1e6),
                  "method": recs[0]["method"], "config_id": cid, "chunk_rows": recs[0]["chunk_rows"], "n": len(recs),
                  "elapsed_ms_min": fmt(min(el)), "elapsed_ms_q1": fmt(q7(el, 0.25)),
                  "elapsed_ms_median": fmt(statistics.median(el)), "elapsed_ms_q3": fmt(q7(el, 0.75)),
                  "elapsed_ms_max": fmt(max(el)),
                  "total_ms_median": fmt(statistics.median([r["total_ms"] for r in recs])),
                  "throughput_MBps_median": fmt(statistics.median([size / 1e6 / (e / 1000.0) for e in el])),
                  "peak_MB_median": fmt(statistics.median(pk) / 1e6), "peak_MB_max": fmt(max(pk) / 1e6),
                  "memory_ratio_median": fmt(statistics.median(p / size for p in pk), 4)})
wcsv(OUT / "pandas_v2_formal_analysis.csv", prows)
facts[bid] = {"environment_id": env["environment_id"], "runs_total": len(runs), "formal_valid": len(fr),
              "monitor": mon}

(OUT / "formal_analysis_facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("environment_id", "runs_total", "formal_valid")} for k, v in facts.items()}, ensure_ascii=False))
print("stability:", json.dumps({k: facts["supp_stability_20261221_b"][k] for k in
                                ("rel_iqr_over_10", "rel_iqr_over_20", "rel_iqr_over_30", "rel_iqr_max_pct",
                                 "rel_iqr_max_group", "rel_iqr_median_pct", "pearson_order_vs_norm",
                                 "spearman_order_vs_norm", "pearson_cpu_vs_norm", "cpu_within_run_median",
                                 "cpu_within_run_max")}, ensure_ascii=False))
print("thread speedup:", json.dumps(facts["supp_thread_20261221_b"]["speedup"], ensure_ascii=False))
