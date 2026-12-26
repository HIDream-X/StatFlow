#!/usr/bin/env python3
"""Independent audit of formal_20261221_a stability (read-only on sealed batch)."""
import csv, json, statistics
from collections import defaultdict
from pathlib import Path

RES = Path(r"D:\csvbench_work\formal_20261221\results\formal_20261221_a")
OUT = Path(r"D:\StatFlow\supplementary_pilots\formal_original_stability")
OUT.mkdir(parents=True, exist_ok=True)


def main():
    rows = [r for r in csv.DictReader(open(RES / "summary.csv", encoding="utf-8")) if r["phase"] == "formal"]
    comp = [r for r in rows if r["complete"] == "true"]
    runs = [json.loads(l) for l in open(RES / "runs.jsonl", encoding="utf-8") if l.strip()]
    formal = [r for r in runs if r["phase"] == "formal" and r["status"] == "ok" and r["valid"]]
    by = defaultdict(dict)
    for r in formal:
        by[(r["dataset_id"], r["config_id"])][r["repeat_index"]] = r
    out_rows = []
    for r in comp:
        key = (r["dataset_id"], r["config_id"])
        d = by[key]
        others = [d[i]["elapsed_ms"] for i in (1, 2, 4, 5)]
        r3_ratio = d[3]["elapsed_ms"] / statistics.median(others)
        q1, med, q3 = float(r["elapsed_ms_q1"]), float(r["elapsed_ms_median"]), float(r["elapsed_ms_q3"])
        out_rows.append({
            "dataset_id": r["dataset_id"], "config_id": r["config_id"], "method": r["method"],
            "n_valid": r["n_valid"], "elapsed_ms_q1": q1, "elapsed_ms_median": med, "elapsed_ms_q3": q3,
            "rel_iqr": round((q3 - q1) / med, 4),
            "repeat1_ms": round(d[1]["elapsed_ms"], 3), "repeat2_ms": round(d[2]["elapsed_ms"], 3),
            "repeat3_ms": round(d[3]["elapsed_ms"], 3), "repeat4_ms": round(d[4]["elapsed_ms"], 3),
            "repeat5_ms": round(d[5]["elapsed_ms"], 3),
            "repeat3_over_median_others": round(r3_ratio, 4),
        })
    out_rows.sort(key=lambda x: -x["rel_iqr"])
    with open(OUT / "formal_group_stability.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(out_rows)
    rel = [x["rel_iqr"] for x in out_rows]
    r3r = [x["repeat3_over_median_others"] for x in out_rows]
    repeat_med = {}
    for i in (1, 2, 3, 4, 5):
        repeat_med[str(i)] = round(statistics.median(x[f"repeat{i}_ms"] for x in out_rows), 3)
    summary = {
        "complete_groups": len(out_rows),
        "rel_iqr_gt_0.10": sum(1 for x in rel if x > 0.10),
        "rel_iqr_gt_0.20": sum(1 for x in rel if x > 0.20),
        "rel_iqr_gt_0.30": sum(1 for x in rel if x > 0.30),
        "max_rel_iqr": max(rel), "max_group": next(x for x in out_rows if x["rel_iqr"] == max(rel))["dataset_id"] + "/" + next(x for x in out_rows if x["rel_iqr"] == max(rel))["config_id"],
        "repeat3_ratio_gt_1.05": sum(1 for x in r3r if x > 1.05),
        "repeat3_ratio_gt_1.10": sum(1 for x in r3r if x > 1.10),
        "repeat3_ratio_gt_1.20": sum(1 for x in r3r if x > 1.20),
        "repeat3_ratio_median": round(statistics.median(r3r), 4),
        "repeat_index_median_ms": repeat_med,
    }
    (OUT / "formal_stability_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
