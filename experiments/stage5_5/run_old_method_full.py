#!/usr/bin/env python3
"""Independent per-method full verification for every case/config of sealed formal_20261221_a.
Read-only on the sealed batch; does not run timed measurements."""
import csv, json, subprocess, sys, time
from pathlib import Path

EXE = r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe"
FDIR = Path(r"D:\csvbench_work\formal_20261221")
RES = FDIR / "results" / "formal_20261221_a"
OUT = Path(r"D:\StatFlow\supplementary_pilots\method_full_checks_old_batch.csv")


def main():
    plan = json.loads((FDIR / "formal_plan.json").read_text(encoding="utf-8"))
    manifest = json.loads((FDIR / "data" / "manifest.json").read_text(encoding="utf-8"))
    dsmap = {d["dataset_id"]: d for d in manifest["datasets"]}
    cfgs = {c["config_id"]: c for c in plan["configs"]}
    # unique planned (dataset, config) case pairs in plan case order
    pairs = []
    for c in plan["cases"]:
        for cid in c["config_ids"]:
            pairs.append((c["dataset_id"], cid))
    rows = []
    for dsid, cid in pairs:
        c = cfgs[cid]
        t0 = time.time()
        r = subprocess.run([EXE, "verify-method", "--method", c["method"], "--config-id", cid,
                            "--input", str(FDIR / "data" / f"{dsid}.csv"), "--manifest", str(FDIR / "data" / "manifest.json"),
                            "--dataset-id", dsid], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, encoding="utf-8", errors="replace")
        dt = round(time.time() - t0, 2)
        try:
            j = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception:
            j = {"status": "PARSE_FAIL"}
        act = j.get("actual") or {}; exp = j.get("expected") or {}; err = j.get("error") or {}
        rows.append({"batch_id": "formal_20261221_a", "dataset_id": dsid, "file_sha256": dsmap[dsid]["file_sha256"],
                     "method": c["method"], "config_id": cid, "exit_code": r.returncode, "status": j.get("status"),
                     "supported": j.get("supported"), "stats_match": j.get("stats_match"),
                     "content_hash_match": j.get("content_hash_match"), "file_sha256_match": j.get("file_sha256_match"),
                     "actual_row_count": act.get("row_count"), "actual_sum": act.get("sum"),
                     "actual_content_sha256": act.get("content_sha256"),
                     "expected_content_sha256": exp.get("content_sha256"),
                     "error_code": err.get("code"), "wall_s": dt})
        print(dsid, cid, j.get("status"), dt, flush=True)
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    bad = [r for r in rows if r["status"] not in ("ok", "unsupported")]
    print("rows", len(rows), "ok", sum(r["status"] == "ok" for r in rows), "unsupported", sum(r["status"] == "unsupported" for r in rows),
          "bad", len(bad))
    return 0 if not bad else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
