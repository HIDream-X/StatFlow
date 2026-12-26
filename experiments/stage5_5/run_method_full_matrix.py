#!/usr/bin/env python3
"""Run per-method independent full verification (verify-method) across datasets."""
import csv, json, subprocess, sys, time
from pathlib import Path

EXE = r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe"
DATA = Path(r"D:\csvbench_work\supp_20261221\data")
MANIFEST = DATA / "manifest.json"
OUT = Path(r"D:\StatFlow\supplementary_pilots")
OUT.mkdir(parents=True, exist_ok=True)

CONFIGS = [
    ("A", "A_native_v1"),
    ("B", "B_sync_csvparser_v5.10.1"),
    ("C", "C_par2_buf20m_csvparser_v5.10.1"),
    ("D", "D_py3.13.5_csv"),
    ("E", "E_pandas3.0.1_full_v2"),
    ("F", "F_pandas3.0.1_c50000_v2"),
]
DATASETS = [
    "plain_1mb_30000_20261220", "plain_10mb_300000_20261220", "plain_50mb_1500000_20261220",
    "plain_100mb_3000000_20261220", "quoted_50mb_1500000_20261220", "multiline_50mb_1500000_20261220",
]


def main():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    by_id = {d["dataset_id"]: d for d in manifest["datasets"]}
    rows = []
    for ds in DATASETS:
        for m, cid in CONFIGS:
            t0 = time.time()
            r = subprocess.run([EXE, "verify-method", "--method", m, "--config-id", cid,
                                "--input", str(DATA / f"{ds}.csv"), "--manifest", str(MANIFEST),
                                "--dataset-id", ds], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, encoding="utf-8", errors="replace")
            dt = round(time.time() - t0, 2)
            try:
                j = json.loads(r.stdout.strip().splitlines()[-1])
            except Exception:
                j = {"status": "PARSE_FAIL", "error": {"code": "PARSE_FAIL", "message": r.stderr[-200:]}}
            act = j.get("actual") or {}
            exp = j.get("expected") or {}
            err = j.get("error") or {}
            rows.append({
                "dataset_id": ds, "data_type": by_id[ds]["data_type"], "file_size_bytes": by_id[ds]["file_size_bytes"],
                "method": m, "config_id": cid, "exit_code": r.returncode, "status": j.get("status"),
                "supported": j.get("supported"), "stats_match": j.get("stats_match"),
                "content_hash_match": j.get("content_hash_match"), "file_sha256_match": j.get("file_sha256_match"),
                "actual_row_count": act.get("row_count"), "actual_sum": act.get("sum"),
                "actual_content_sha256": act.get("content_sha256"), "expected_content_sha256": exp.get("content_sha256"),
                "error_code": err.get("code"), "wall_s": dt,
            })
            print(ds, cid, j.get("status"), "wall", dt, flush=True)
    out_csv = OUT / "method_full_checks_6datasets.csv"
    with open(out_csv, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    # merge 200/500 results from large pilot cache
    cache = Path(r"D:\csvbench_work\supp_20261221\pilot_large\results\method_full_checks.json")
    if cache.exists():
        cj = json.loads(cache.read_text(encoding="utf-8"))
        cmap = {(c["dataset_id"], c["config_id"]): c for c in cj["cases"]}
        for ds in ("plain_200mb_6000000_20261220", "plain_500mb_14000000_20261220"):
            d = by_id[ds]
            for m, cid in CONFIGS:
                c = cmap.get((ds, cid))
                if not c:
                    continue
                rows.append({
                    "dataset_id": ds, "data_type": d["data_type"], "file_size_bytes": d["file_size_bytes"],
                    "method": m, "config_id": cid, "exit_code": 0 if c.get("ok") else 1,
                    "status": "ok" if c.get("ok") else ("unsupported" if c.get("unsupported") else "failed"),
                    "supported": not c.get("unsupported", False), "stats_match": bool(c.get("ok")),
                    "content_hash_match": bool(c.get("ok")), "file_sha256_match": True,
                    "actual_row_count": c.get("row_count"), "actual_sum": c.get("sum"),
                    "actual_content_sha256": c.get("content_sha256"),
                    "expected_content_sha256": d["standard_answer"]["content_sha256"],
                    "error_code": (c.get("error") or {}).get("code"), "wall_s": "",
                })
    with open(OUT / "method_full_checks_all.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    print("wrote", OUT / "method_full_checks_all.csv", "rows", len(rows))
    # summary
    ok = sum(1 for r in rows if r["status"] == "ok")
    uns = sum(1 for r in rows if r["status"] == "unsupported")
    bad = [r for r in rows if r["status"] not in ("ok", "unsupported")]
    print("summary ok", ok, "unsupported", uns, "other", len(bad), bad[:3])
    return 0 if not bad else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
