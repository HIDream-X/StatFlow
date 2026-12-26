#!/usr/bin/env python3
"""Analyze stability pilot (phase=pilot, 4 formal pilot runs per config) + monitor."""
import csv, json, statistics
from collections import defaultdict
from pathlib import Path

P = Path(r"D:\csvbench_work\supp_20261221\pilot_stability")
res = P / "results"


def main():
    runs = [json.loads(l) for l in open(res / "runs.jsonl", encoding="utf-8") if l.strip()]
    rows = []
    for ds in ["plain_10mb_300000_20261220", "plain_100mb_3000000_20261220"]:
        for cid in ["A_native_v1", "B_sync_csvparser_v5.10.1", "C_par2_buf20m_csvparser_v5.10.1",
                    "D_py3.13.5_csv", "E_pandas3.0.1_full_v2", "F_pandas3.0.1_c50000_v2"]:
            rr = [r for r in runs if r["phase"] == "pilot" and r["dataset_id"] == ds and r["config_id"] == cid and r["status"] == "ok"]
            if not rr:
                continue
            el = sorted(r["elapsed_ms"] for r in rr)
            reps = sorted(rr, key=lambda r: r["repeat_index"])
            med = statistics.median(el)
            q1 = el[0] + 0.75 * (el[1] - el[0]) if len(el) >= 2 else el[0]
            q3 = el[-2] + 0.25 * (el[-1] - el[-2]) if len(el) >= 2 else el[0]
            rows.append({"dataset_id": ds, "config_id": cid, "method": rr[0]["method"], "n": len(rr),
                         "elapsed_median_ms": round(med, 3), "elapsed_min_ms": round(min(el), 3),
                         "elapsed_max_ms": round(max(el), 3),
                         "rel_iqr": round((q3 - q1) / med, 4) if med else None,
                         "peak_MB_max": round(max(r["peak_ws_bytes"] for r in rr) / 1e6, 3),
                         "repeat_elapsed_ms": [round(r["elapsed_ms"], 3) for r in reps]})
    with open(P / "stability_pilot_analysis.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        for r in rows:
            rr = dict(r); rr["repeat_elapsed_ms"] = "|".join(str(x) for x in rr["repeat_elapsed_ms"]); w.writerow(rr)
    for r in rows:
        print(r["dataset_id"], r["config_id"], "med", r["elapsed_median_ms"], "min", r["elapsed_min_ms"], "max", r["elapsed_max_ms"], "vals", r["repeat_elapsed_ms"], "peakmaxMB", r["peak_MB_max"])
    if (P / "monitor_summary.json").exists():
        print("monitor", (P / "monitor_summary.json").read_text(encoding="utf-8").strip())


if __name__ == "__main__":
    main()
