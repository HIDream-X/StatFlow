#!/usr/bin/env python3
"""Analyze thread pilot (phase=pilot) independent summary + evidence."""
import csv, json, statistics
from collections import defaultdict
from pathlib import Path

P = Path(r"D:\csvbench_work\supp_20261221\pilot_thread")
res = P / "results"


def main():
    runs = [json.loads(l) for l in open(res / "runs.jsonl", encoding="utf-8") if l.strip()]
    ev = [json.loads(l) for l in open(res / "thread_evidence.jsonl", encoding="utf-8") if l.strip()]
    ev_by_run = {e["run_id"]: e for e in ev}
    rows = []
    for ds in ["plain_10mb_300000_20261220", "plain_100mb_3000000_20261220"]:
        for cid in ["B_sync_csvparser_v5.10.1", "C_par1_buf20m_csvparser_v5.10.1", "C_par2_buf20m_csvparser_v5.10.1",
                    "C_par4_buf20m_csvparser_v5.10.1", "C_par8_buf20m_csvparser_v5.10.1"]:
            rr = [r for r in runs if r["phase"] == "pilot" and r["dataset_id"] == ds and r["config_id"] == cid and r["status"] == "ok"]
            if not rr:
                continue
            el = sorted(r["elapsed_ms"] for r in rr)
            tot = sorted(r["total_ms"] for r in rr)
            evs = [ev_by_run[r["run_id"]] for r in rr]
            rows.append({
                "dataset_id": ds, "config_id": cid, "method": rr[0]["method"],
                "threads_requested": rr[0]["threads_requested"],
                "n": len(rr), "elapsed_median_ms": round(statistics.median(el), 3),
                "elapsed_min_ms": round(min(el), 3), "elapsed_max_ms": round(max(el), 3),
                "total_median_ms": round(statistics.median(tot), 3),
                "library_parse_worker_count": [e["library_parse_worker_count"] for e in evs],
                "library_chunk_size": [e["library_chunk_size"] for e in evs],
                "library_speculative_chunks": [e["library_speculative_chunks"] for e in evs],
                "observed_os_threads_max": [e["observed_os_threads_max"] for e in evs],
                "observed_extra_threads_max": [e["observed_extra_threads_max"] for e in evs],
                "observed_active_extra_threads": [e["observed_active_extra_threads"] for e in evs],
                "extra_thread_cpu_ms_samples": [e["extra_thread_cpu_ms"] for e in evs],
                "sampling_samples": [e["samples"] for e in evs],
            })
    out = P / "thread_pilot_analysis.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        for r in rows:
            rr = dict(r)
            for k, v in rr.items():
                if isinstance(v, (list, dict)):
                    rr[k] = json.dumps(v, ensure_ascii=False)
            w.writerow(rr)
    for r in rows:
        print(r["dataset_id"], r["config_id"], "n", r["n"], "med", r["elapsed_median_ms"],
              "req", r["threads_requested"], "lib", r["library_parse_worker_count"],
              "chunk", r["library_chunk_size"], "extra", r["observed_extra_threads_max"],
              "active", r["observed_active_extra_threads"], "cpu", r["extra_thread_cpu_ms_samples"][0] if r["extra_thread_cpu_ms_samples"] else None)
    print("wrote", out)


if __name__ == "__main__":
    main()
