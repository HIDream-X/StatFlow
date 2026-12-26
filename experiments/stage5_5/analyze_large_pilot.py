#!/usr/bin/env python3
import csv, json, statistics
from pathlib import Path

P = Path(r"D:\csvbench_work\supp_20261221\pilot_large")
res = P / "results"


def main():
    runs = [json.loads(l) for l in open(res / "runs.jsonl", encoding="utf-8") if l.strip()]
    rows = []
    for ds in ["plain_200mb_6000000_20261220", "plain_500mb_14000000_20261220"]:
        for cid in ["A_native_v1", "B_sync_csvparser_v5.10.1", "C_par2_buf20m_csvparser_v5.10.1",
                    "D_py3.13.5_csv", "E_pandas3.0.1_full_v2", "F_pandas3.0.1_c50000_v2"]:
            rr = [r for r in runs if r["phase"] == "pilot" and r["dataset_id"] == ds and r["config_id"] == cid and r["status"] == "ok"]
            w = [r for r in runs if r["phase"] == "warmup" and r["dataset_id"] == ds and r["config_id"] == cid and r["status"] == "ok"]
            if not rr:
                continue
            el = [r["elapsed_ms"] for r in rr]
            tot = [r["total_ms"] for r in rr]
            peak = [r["peak_ws_bytes"] for r in rr]
            size = rr[0]["file_size_bytes"]
            rows.append({"dataset_id": ds, "config_id": cid, "method": rr[0]["method"],
                         "actual_MB": round(size / 1e6, 3), "n": len(rr),
                         "elapsed_median_ms": round(statistics.median(el), 2),
                         "elapsed_min_ms": round(min(el), 2), "elapsed_max_ms": round(max(el), 2),
                         "total_median_ms": round(statistics.median(tot), 2),
                         "throughput_median_MBps": round(statistics.median([size / 1e6 / (x / 1000) for x in el]), 3),
                         "peak_MB_max": round(max(peak) / 1e6, 3),
                         "peak_MB_median": round(statistics.median(peak) / 1e6, 3),
                         "memory_ratio_median": round(statistics.median([p / size for p in peak]), 3),
                         "values": "|".join(f"{x:.1f}" for x in el),
                         "warmup_ok": len(w)})
    with open(P / "large_pilot_analysis.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    for r in rows:
        print(r["dataset_id"], r["config_id"], "med", r["elapsed_median_ms"], "min/max", r["elapsed_min_ms"], r["elapsed_max_ms"], "peakMaxMB", r["peak_MB_max"], "ratio", r["memory_ratio_median"])
    all_peak = max(r["peak_ws_bytes"] for r in runs if r["peak_ws_bytes"] is not None)
    sum_total = sum(r["total_ms"] for r in runs if r["total_ms"] is not None)
    print("max_peak_MB", round(all_peak / 1e6, 3), "sum_run_total_s", round(sum_total / 1000, 1),
          "n_runs", len(runs), "all_ok", all(r["status"] == "ok" and r["valid"] for r in runs))
    if (P / "monitor_summary.json").exists():
        print("monitor", (P / "monitor_summary.json").read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    main()
