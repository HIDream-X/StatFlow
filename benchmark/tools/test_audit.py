#!/usr/bin/env python3
"""Stage 5.5 small verification suite: per-method full checks, binding checks, v2 configs,
variable-repeat summary/quantiles, batch separation, thread evidence smoke."""
import argparse
import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HEADER = ["id", "name", "region", "amount", "note"]


def canon(fp):
    return json.dumps(fp, sort_keys=True, separators=(",", ":"))


def cfg(cid, method, mode, lib, ver, thr, chunk, fp):
    t = "na" if thr is None else str(thr)
    c = "na" if chunk is None else str(chunk)
    return {"config_id": cid, "method": method, "mode": mode, "library": lib, "library_version": ver,
            "threads_requested": thr, "chunk_rows": chunk, "fixed_params": fp,
            "config_key": f"{method}|{mode}|{lib}@{ver}|t={t}|c={c}|p={canon(fp)}"}


def make_runs_record(run_id, batch, elapsed, repeat, status="ok", valid=True, peak=42000000, total=10.0,
                     dataset="plain_x", config_id="A_native_v1", method="A", mode="native_stream",
                     threads_requested=1, threads_actual=1, phase="formal", error=None):
    return {"schema_version": "csvbench-v1", "batch_id": batch, "run_id": run_id, "phase": phase,
            "repeat_index": repeat, "environment_id": "env_test", "dataset_id": dataset,
            "file_sha256": "0" * 64, "file_size_bytes": 10000000, "data_type": "plain", "method": method,
            "config_id": config_id, "mode": mode, "threads_requested": threads_requested,
            "threads_actual": threads_actual, "chunk_rows": None,
            "elapsed_ms": elapsed if status in ("ok", "mismatch") else None,
            "total_ms": total if status in ("ok", "mismatch") else None,
            "baseline_ws_bytes": 10000000 if status in ("ok", "mismatch") else None,
            "peak_ws_bytes": peak if status in ("ok", "mismatch") else None,
            "row_count": 10 if status in ("ok", "mismatch") else None,
            "column_count": 5 if status in ("ok", "mismatch") else None,
            "sum": 0 if status in ("ok", "mismatch") else None,
            "min": 0 if status in ("ok", "mismatch") else None,
            "max": 0 if status in ("ok", "mismatch") else None,
            "mean": 0.0 if status in ("ok", "mismatch") else None,
            "check_id": ("chk_run_" + run_id) if status != "unverified" else None,
            "status": status, "valid": valid, "error": error}


def run_cmd(args, timeout=180):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--fixtures", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()
    exe = str(Path(args.exe).resolve())
    fx = Path(args.fixtures).resolve()
    work = Path(args.workdir).resolve()
    outdir = Path(args.outdir).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    outdir.mkdir(parents=True, exist_ok=True)
    tests = {}

    # 1. verify-method fixture matrix
    configs = [
        ("A", "A_native_v1"), ("B", "B_sync_csvparser_v5.10.1"),
        ("C", "C_par2_csvparser_v5.10.1"), ("D", "D_py3.13.5_csv"),
        ("E", "E_pandas3.0.1_full"), ("F", "F_pandas3.0.1_c2"),
        ("E", "E_pandas3.0.1_full_v2"), ("F", "F_pandas3.0.1_c2_v2"),
        ("C", "C_par1_buf20m_csvparser_v5.10.1"), ("C", "C_par4_buf20m_csvparser_v5.10.1"),
        ("C", "C_par8_buf20m_csvparser_v5.10.1"),
    ]
    matrix = []
    for ds in ("sample_plain_simple", "sample_plain_special", "sample_header_only"):
        for m, cid in configs:
            r = run_cmd([exe, "verify-method", "--method", m, "--config-id", cid,
                         "--input", str(fx / "data" / f"{ds}.csv"), "--manifest", str(fx / "data" / "manifest.json"),
                         "--dataset-id", ds])
            try:
                j = json.loads(r.stdout.strip().splitlines()[-1])
            except Exception:
                j = {"status": "PARSE_FAIL"}
            wrong = False
            if ds == "sample_plain_special" and m == "A":
                wrong = not (r.returncode == 1 and j.get("status") == "unsupported")
            else:
                wrong = not (r.returncode == 0 and j.get("status") == "ok" and j.get("content_hash_match") is True and j.get("stats_match") is True)
            matrix.append({"dataset": ds, "method": m, "config_id": cid, "exit": r.returncode,
                           "status": j.get("status"), "pass": not wrong})
    tests["verify_method_matrix"] = {"pass": all(x["pass"] for x in matrix), "cases": matrix}

    # 2. run-batch sample special: binding full must be unsupported for A
    cA = cfg("A_native_v1", "A", "native_stream", "csvbench-native", "core-0.1.0", 1, None, {"parser": "native_streaming"})
    cE = cfg("E_pandas3.0.1_full_v2", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, None,
             {"dtype": {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"},
              "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False})
    cF = cfg("F_pandas3.0.1_c2_v2", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 2,
             {"chunksize": 2, "dtype": {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"},
              "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False})
    plan = {"schema_version": "csvbench-v1", "batch_id": "sample_audit_binding", "phase": "sample",
            "sample_only": True, "environment_id": "auto", "manifest_file": str(fx / "data" / "manifest.json"),
            "runs_per_config": 1, "warmup_per_config": 1, "random_seed": 20261220, "timeout_ms": 60000,
            "datasets": [{"dataset_id": "sample_plain_special"}],
            "configs": [cA, cE, cF],
            "cases": [{"dataset_id": "sample_plain_special", "config_ids": [c["config_id"] for c in (cA, cE, cF)]}]}
    pp = work / "plan_special.json"
    pp.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out_b = work / "out_special"
    r = run_cmd([exe, "run-batch", "--plan", str(pp), "--out", str(out_b)])
    recs = [json.loads(l) for l in (out_b / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (out_b / "runs.jsonl").exists() else []
    checks = list(csv.DictReader(open(out_b / "checks.csv", encoding="utf-8", newline=""))) if (out_b / "checks.csv").exists() else []
    bchecks = [c for c in checks if c["check_scope"] == "binding"]
    dchecks = list(csv.DictReader(open(out_b / "dataset_checks.csv", encoding="utf-8", newline=""))) if (out_b / "dataset_checks.csv").exists() else []
    a_checks = [c for c in bchecks if c["method"] == "A"]
    e_checks = [c for c in bchecks if c["method"] == "E"]
    f_checks = [c for c in bchecks if c["method"] == "F"]
    b_ok = bool(len(recs) == 6 and sum(1 for x in recs if x["status"] == "ok") == 4
                and sum(1 for x in recs if x["status"] == "unsupported") == 2
                and len(bchecks) == 3 and len(a_checks) == 1 and a_checks[0]["result"] == "unsupported"
                and a_checks[0]["valid"] == "false" and a_checks[0]["error_code"] == "E_UNSUPPORTED_FORMAT"
                and e_checks and e_checks[0]["result"] == "ok" and f_checks and f_checks[0]["result"] == "ok"
                and len(dchecks) == 1 and dchecks[0]["result"] == "ok" and dchecks[0]["valid"] == "true"
                and (out_b / "method_full_checks.json").exists())
    tests["run_batch_binding_special"] = {"pass": b_ok, "exit": r.returncode, "records": len(recs),
                                          "binding": bchecks, "dataset_checks": dchecks, "stderr": r.stderr.strip()[:300]}

    # 3. variable-repeat summary + quantile linear + batch separation
    qruns = []
    for i, e in enumerate(range(1, 13), start=1):
        qruns.append(make_runs_record(f"q12_r{i:02d}", "formal_q12", float(e), i))
    qruns.append(make_runs_record("q12_fail", "formal_q12", 999.0, 13, status="failed", valid=False,
                                  error={"code": "E_CHILD_EXIT", "message": "sim"}))
    for i in range(1, 6):
        qruns.append(make_runs_record(f"q5_r{i:02d}", "formal_q5_other", float(i), i, dataset="plain_x"))
    qp = work / "q_runs.jsonl"
    with open(qp, "w", encoding="utf-8", newline="\n") as f:
        for r in qruns:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    qout = work / "q_summary.csv"
    r = run_cmd([exe, "summarize", "--runs", str(qp), "--out", str(qout), "--required-valid", "12"])
    qs = list(csv.DictReader(open(qout, encoding="utf-8", newline=""))) if qout.exists() else []
    q12 = next((x for x in qs if x["batch_id"] == "formal_q12"), None)
    q5 = next((x for x in qs if x["batch_id"] == "formal_q5_other"), None)
    q_ok = False
    if q12 and q5:
        q_ok = bool(q12["complete"] == "true" and q12["n_valid"] == "12" and q12["n_failed"] == "1"
                    and abs(float(q12["elapsed_ms_q1"]) - 3.75) < 1e-9
                    and abs(float(q12["elapsed_ms_median"]) - 6.5) < 1e-9
                    and abs(float(q12["elapsed_ms_q3"]) - 9.25) < 1e-9
                    and q5["complete"] == "false" and q5["elapsed_ms_q1"] == "")
    tests["variable_repeat_summary"] = {"pass": bool(r.returncode == 0 and q_ok and len(qs) == 2),
                                        "exit": r.returncode, "q12": q12, "q5": q5, "groups": len(qs)}

    # 4. backward-compatible n=5 summary defaults
    f5 = []
    for i, e in enumerate([5.0, 1.0, 3.0, 2.0, 4.0], start=1):
        f5.append(make_runs_record(f"n5_r{i}", "formal_n5", e, i, peak=42000000))
    f5p = work / "n5_runs.jsonl"
    with open(f5p, "w", encoding="utf-8", newline="\n") as f:
        for x in f5:
            f.write(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n")
    f5o = work / "n5_summary.csv"
    r = run_cmd([exe, "summarize", "--runs", str(f5p), "--out", str(f5o)])
    row = list(csv.DictReader(open(f5o, encoding="utf-8", newline="")))[0] if f5o.exists() else None
    n5_ok = bool(row and row["complete"] == "true" and abs(float(row["elapsed_ms_q1"]) - 2.0) < 1e-9
                 and abs(float(row["elapsed_ms_median"]) - 3.0) < 1e-9
                 and abs(float(row["elapsed_ms_q3"]) - 4.0) < 1e-9)
    tests["n5_backward_compatible"] = {"pass": bool(r.returncode == 0 and n5_ok), "row": row}

    # 5. E/F legacy vs v2 on BOM rejected
    bom = work / "bom.csv"
    bom.write_bytes(b"\xef\xbb\xbf" + (fx / "data" / "sample_plain_simple.csv").read_bytes())
    bom_res = {}
    for m, cid in (("E", "E_pandas3.0.1_full"), ("E", "E_pandas3.0.1_full_v2"),
                   ("F", "F_pandas3.0.1_c2"), ("F", "F_pandas3.0.1_c2_v2")):
        rr = run_cmd([exe, "verify-method", "--method", m, "--config-id", cid, "--input", str(bom)])
        try:
            jj = json.loads(rr.stdout.strip().splitlines()[-1])
        except Exception:
            jj = {}
        bom_res[cid] = {"exit": rr.returncode, "status": jj.get("status"), "error_code": (jj.get("error") or {}).get("code")}
    tests["bom_rejected_v2"] = {"pass": all(v["status"] == "failed" and v["error_code"] == "E_ENCODING" for v in bom_res.values()),
                                "detail": bom_res}

    all_passed = all(v.get("pass") for v in tests.values())
    payload = {"timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "all_passed": all_passed, "tests": tests}
    (outdir / "audit_tests.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"all_passed": all_passed, "tests": {k: v["pass"] for k, v in tests.items()}}, ensure_ascii=False))
    return 0 if all_passed else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
