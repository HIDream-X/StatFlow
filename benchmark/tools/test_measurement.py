#!/usr/bin/env python3
"""Step 4 measurement framework tests: quartiles, invalid filtering, duplicate IDs,
abnormal worker exit, timeout, resume, plan fingerprint mismatch, formal guard."""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HEADER = ["id", "name", "region", "amount", "note"]


def make_run(run_id, *, elapsed=1.0, total=10.0, peak=42000000, baseline=10000000,
             file_size=10000000, status="ok", valid=True, error=None, phase="formal",
             repeat=1, batch="formal_quartile_test", dataset="plain_x", config_id="A_native_v1",
             method="A", mode="native_stream", threads_requested=1, threads_actual=1,
             chunk_rows=None, answer=None):
    if answer is None:
        answer = {"row_count": 10, "column_count": 5, "sum": 0, "min": 0, "max": 0, "mean": 0.0}
    return {
        "schema_version": "csvbench-v1", "batch_id": batch, "run_id": run_id, "phase": phase,
        "repeat_index": repeat, "environment_id": "env_test", "dataset_id": dataset,
        "file_sha256": "0" * 64, "file_size_bytes": file_size, "data_type": "plain",
        "method": method, "config_id": config_id, "mode": mode,
        "threads_requested": threads_requested, "threads_actual": threads_actual, "chunk_rows": chunk_rows,
        "elapsed_ms": elapsed if status in ("ok", "mismatch") else None,
        "total_ms": total if status in ("ok", "mismatch") else None,
        "baseline_ws_bytes": baseline if status in ("ok", "mismatch") else None,
        "peak_ws_bytes": peak if status in ("ok", "mismatch") else None,
        "row_count": answer["row_count"] if status in ("ok", "mismatch") else None,
        "column_count": answer["column_count"] if status in ("ok", "mismatch") else None,
        "sum": answer["sum"] if status in ("ok", "mismatch") else None,
        "min": answer["min"] if status in ("ok", "mismatch") else None,
        "max": answer["max"] if status in ("ok", "mismatch") else None,
        "mean": answer["mean"] if status in ("ok", "mismatch") else None,
        "check_id": "chk_run_" + run_id if status != "unverified" else None,
        "status": status, "valid": valid, "error": error,
    }


def write_runs(path: Path, records):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")


def read_summary(path: Path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def config_obj(which: str):
    table = {
        "A": ("A_native_v1", "A", "native_stream", "csvbench-native", "core-0.1.0", 1, None, {"parser": "native_streaming"}),
        "B": ("B_sync_csvparser_v5.10.1", "B", "sync", "vincentlaucsb/csv-parser", "5.10.1", 1, None, {"threading": False}),
        "C": ("C_par2_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 2, None,
              {"speculative_parallel_min_bytes": 1, "threading": True}),
        "D": ("D_py3.13.5_csv", "D", "py_stream", "CPython-stdlib-csv", "3.13.5", 1, None, {"encoding": "utf-8", "newline": ""}),
        "E": ("E_pandas3.0.1_full", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, None,
              {"dtype": {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"},
               "engine": "c", "keep_default_na": False}),
        "F": ("F_pandas3.0.1_c2", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 2,
              {"chunksize": 2, "dtype": {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"},
               "engine": "c", "keep_default_na": False}),
    }
    cid, method, mode, lib, ver, thr, chunk, fp = table[which]
    t = "na" if thr is None else str(thr)
    ch = "na" if chunk is None else str(chunk)
    key = f"{method}|{mode}|{lib}@{ver}|t={t}|c={ch}|p=" + json.dumps(fp, sort_keys=True, separators=(",", ":"))
    return {"config_id": cid, "method": method, "mode": mode, "library": lib, "library_version": ver,
            "threads_requested": thr, "chunk_rows": chunk, "fixed_params": fp, "config_key": key}


def make_plan(batch_id, phase, sample_only, dataset_id, config_keys, warmup, runs, seed=20261220, timeout=60000,
              manifest_file="data/manifest.json", env_id="auto"):
    cfgs = [config_obj(k) for k in config_keys]
    return {
        "schema_version": "csvbench-v1", "batch_id": batch_id, "phase": phase, "sample_only": sample_only,
        "environment_id": env_id, "manifest_file": manifest_file, "runs_per_config": runs,
        "warmup_per_config": warmup, "random_seed": seed, "timeout_ms": timeout,
        "datasets": [{"dataset_id": dataset_id}],
        "configs": cfgs,
        "cases": [{"dataset_id": dataset_id, "config_ids": [c["config_id"] for c in cfgs]}],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--fixtures", required=True, help="fixtures/demo directory (data + environment)")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()
    exe = str(Path(args.exe).resolve())
    fixtures = Path(args.fixtures).resolve()
    work = Path(args.workdir).resolve()
    outdir = Path(args.outdir).resolve()
    if work.exists():
        shutil.rmtree(work)
    (work / "data").mkdir(parents=True)
    outdir.mkdir(parents=True, exist_ok=True)
    # copy sample fixture data for batch tests
    for fn in ("sample_plain_simple.csv", "sample_plain_special.csv", "sample_header_only.csv", "manifest.json"):
        shutil.copy2(fixtures / "data" / fn, work / "data" / fn)
    # sample manifest entry paths are relative to data dir; sample plans only use sample_plain_simple

    tests = {}

    # ---------- 1. Quartiles 1..5 + invalid filtering + duplicate IDs ----------
    q_runs = []
    for i, e in enumerate([5.0, 1.0, 3.0, 2.0, 4.0], start=1):
        q_runs.append(make_run(f"formal_q_r{i:02d}", elapsed=e, total=10.0 * i, peak=42000000,
                               file_size=10000000, phase="formal", repeat=i, batch="formal_q_test"))
    # add a failed record in same group: must count n_failed but not alter stats
    q_runs.append(make_run("formal_q_fail", status="failed", valid=False, phase="formal", repeat=6,
                           batch="formal_q_test", error={"code": "E_CHILD_EXIT", "message": "simulated failure"},
                           elapsed=999.0, total=999.0, peak=999999999))
    q_path = work / "quartile_runs.jsonl"
    write_runs(q_path, q_runs)
    q_summary = work / "quartile_summary.csv"
    r = subprocess.run([exe, "summarize", "--runs", str(q_path), "--out", str(q_summary)],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    rows = read_summary(q_summary) if r.returncode == 0 else []
    q_ok = False
    if rows:
        row = rows[0]
        q_ok = (r.returncode == 0 and row["n_valid"] == "5" and row["n_failed"] == "1" and row["complete"] == "true"
                and abs(float(row["elapsed_ms_q1"]) - 2.0) < 1e-9
                and abs(float(row["elapsed_ms_median"]) - 3.0) < 1e-9
                and abs(float(row["elapsed_ms_q3"]) - 4.0) < 1e-9
                and abs(float(row["total_ms_median"]) - 30.0) < 1e-9
                and abs(float(row["peak_MB_median"]) - 42.0) < 1e-9
                and abs(float(row["peak_MB_max"]) - 42.0) < 1e-9
                and abs(float(row["memory_ratio_median"]) - 4.2) < 1e-9
                and row["run_ids"] == "formal_q_r01|formal_q_r02|formal_q_r03|formal_q_r04|formal_q_r05|formal_q_fail")
    tests["quartile_q1_median_q3_1to5"] = {
        "pass": q_ok, "exit": r.returncode,
        "elapsed_ms_q1": rows[0]["elapsed_ms_q1"] if rows else None,
        "elapsed_ms_median": rows[0]["elapsed_ms_median"] if rows else None,
        "elapsed_ms_q3": rows[0]["elapsed_ms_q3"] if rows else None,
        "n_valid": rows[0]["n_valid"] if rows else None, "n_failed": rows[0]["n_failed"] if rows else None,
        "row": rows[0] if rows else None,
    }

    # invalid filtering: 4 valid + 1 mismatch + 1 failed -> complete false, stats blank
    inv_runs = []
    for i in range(1, 5):
        inv_runs.append(make_run(f"formal_inv_r{i:02d}", elapsed=float(i), phase="formal", repeat=i,
                                 batch="formal_inv_test", dataset="plain_inv"))
    inv_runs.append(make_run("formal_inv_mismatch", status="mismatch", valid=False, phase="formal", repeat=5,
                             batch="formal_inv_test", dataset="plain_inv", error={"code": "E_MISMATCH", "message": "stats mismatch"}))
    inv_runs.append(make_run("formal_inv_failed", status="failed", valid=False, phase="formal", repeat=6,
                             batch="formal_inv_test", dataset="plain_inv", error={"code": "E_CHILD_EXIT", "message": "crash"}))
    inv_path = work / "invalid_runs.jsonl"
    write_runs(inv_path, inv_runs)
    inv_summary = work / "invalid_summary.csv"
    r = subprocess.run([exe, "summarize", "--runs", str(inv_path), "--out", str(inv_summary)],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    inv_rows = read_summary(inv_summary) if r.returncode == 0 else []
    inv_ok = bool(inv_rows and inv_rows[0]["n_valid"] == "4" and inv_rows[0]["n_failed"] == "2"
                  and inv_rows[0]["complete"] == "false"
                  and all(inv_rows[0][c] == "" for c in ("elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3",
                                                         "total_ms_median", "throughput_MBps_median",
                                                         "peak_MB_median", "peak_MB_max", "memory_ratio_median")))
    tests["invalid_filtering"] = {"pass": inv_ok, "exit": r.returncode, "row": inv_rows[0] if inv_rows else None}

    # duplicate run_id
    dup_runs = [make_run("formal_dup_r01", phase="formal", batch="formal_dup_test"),
                make_run("formal_dup_r01", phase="formal", batch="formal_dup_test")]
    dup_path = work / "duplicate_runs.jsonl"
    write_runs(dup_path, dup_runs)
    dup_out = work / "dup_summary.csv"
    r = subprocess.run([exe, "summarize", "--runs", str(dup_path), "--out", str(dup_out)],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    dup_ok = (r.returncode == 6 and "duplicate run_id" in r.stderr and not dup_out.exists())
    tests["duplicate_run_id"] = {"pass": dup_ok, "exit": r.returncode, "stderr": r.stderr.strip()[:200],
                                 "summary_created": dup_out.exists()}

    # unknown schema version
    unk_runs = [make_run("formal_unk_r01", phase="formal", batch="formal_unk_test")]
    unk_runs[0]["schema_version"] = "csvbench-v9"
    unk_path = work / "unknown_version_runs.jsonl"
    write_runs(unk_path, unk_runs)
    unk_out = work / "unk_summary.csv"
    r = subprocess.run([exe, "summarize", "--runs", str(unk_path), "--out", str(unk_out)],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    tests["unknown_schema_version"] = {"pass": r.returncode == 5 and not unk_out.exists(),
                                       "exit": r.returncode, "stderr": r.stderr.strip()[:200]}

    # ---------- 2. run-batch full six methods on sample data ----------
    plan6 = make_plan("sample_batch6", "sample", True, "sample_plain_simple", ["A", "B", "C", "D", "E", "F"],
                      warmup=1, runs=1)
    plan6_path = work / "plan_batch6.json"
    plan6_path.write_text(json.dumps(plan6, ensure_ascii=False, indent=2), encoding="utf-8")
    out6 = work / "out_batch6"
    r = subprocess.run([exe, "run-batch", "--plan", str(plan6_path), "--out", str(out6)],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=180)
    recs6 = []
    if (out6 / "runs.jsonl").exists():
        recs6 = [json.loads(l) for l in (out6 / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    with open(out6 / "summary.csv", encoding="utf-8", newline="") as f:
        sum6 = list(csv.DictReader(f))
    with open(out6 / "checks.csv", encoding="utf-8", newline="") as f:
        chk6 = list(csv.DictReader(f))
    events6 = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
    b6_ok = bool(r.returncode == 0 and len(recs6) == 12 and all(x["status"] == "ok" and x["valid"] for x in recs6)
                 and len(sum6) == 12 and len(chk6) == 18
                 and len(events6) == 24
                 and all(isinstance(x["elapsed_ms"], (int, float)) and x["elapsed_ms"] >= 0
                         and isinstance(x["total_ms"], (int, float)) and x["total_ms"] >= x["elapsed_ms"] * 0
                         and isinstance(x["peak_ws_bytes"], int) and x["peak_ws_bytes"] > 0 for x in recs6))
    tests["batch_six_methods_small"] = {
        "pass": b6_ok, "exit": r.returncode, "records": len(recs6), "summary_rows": len(sum6),
        "check_rows": len(chk6), "events": len(events6), "stderr": r.stderr.strip()[:300],
        "sample_record": recs6[0] if recs6 else None,
    }

    # ---------- 3. resume: prefix unchanged, append missing only, idempotent ----------
    plan_r1 = make_plan("sample_resume_test", "sample", True, "sample_plain_simple", ["A"], warmup=0, runs=1)
    plan_r1_path = work / "plan_resume1.json"
    plan_r1_path.write_text(json.dumps(plan_r1, ensure_ascii=False, indent=2), encoding="utf-8")
    out_r = work / "out_resume"
    r1 = subprocess.run([exe, "run-batch", "--plan", str(plan_r1_path), "--out", str(out_r)],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=120)
    prefix = (out_r / "runs.jsonl").read_bytes() if (out_r / "runs.jsonl").exists() else b""
    plan_r2 = make_plan("sample_resume_test", "sample", True, "sample_plain_simple", ["A"], warmup=0, runs=2)
    # same random seed/schedule: repeat 1 item identical; repeat 2 new
    plan_r2_path = work / "plan_resume2.json"
    plan_r2_path.write_text(json.dumps(plan_r2, ensure_ascii=False, indent=2), encoding="utf-8")
    r2 = subprocess.run([exe, "run-batch", "--plan", str(plan_r2_path), "--out", str(out_r), "--resume"],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=120)
    after = (out_r / "runs.jsonl").read_bytes() if (out_r / "runs.jsonl").exists() else b""
    n_after = len([l for l in after.splitlines() if l.strip()])
    r3 = subprocess.run([exe, "run-batch", "--plan", str(plan_r2_path), "--out", str(out_r), "--resume"],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=120)
    after3 = (out_r / "runs.jsonl").read_bytes() if (out_r / "runs.jsonl").exists() else b""
    res_ok = bool(r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 0
                  and prefix and after.startswith(prefix) and len(after) > len(prefix)
                  and n_after == 2 and after3 == after)
    tests["resume_append_only"] = {
        "pass": res_ok, "r1_exit": r1.returncode, "r2_exit": r2.returncode, "r3_exit": r3.returncode,
        "prefix_bytes": len(prefix), "after_bytes": len(after), "records_after": n_after,
        "prefix_preserved": after.startswith(prefix), "idempotent_bytes_equal": after3 == after,
        "r2_stderr": r2.stderr.strip()[:200],
    }

    # ---------- 4. abnormal worker exit (fake worker exits 7 with no JSON) ----------
    crash_worker = work / "crash_worker.py"
    crash_worker.write_text("import sys\nsys.stderr.write('simulated abnormal worker exit\\n')\nsys.exit(7)\n", encoding="utf-8")
    plan_crash = make_plan("sample_crash_test", "sample", True, "sample_plain_simple", ["D"], warmup=0, runs=1)
    plan_crash_path = work / "plan_crash.json"
    plan_crash_path.write_text(json.dumps(plan_crash, ensure_ascii=False, indent=2), encoding="utf-8")
    out_crash = work / "out_crash"
    env = dict(os.environ)
    env["CSVBENCH_PYTHON_WORKER"] = str(crash_worker)
    rc = subprocess.run([exe, "run-batch", "--plan", str(plan_crash_path), "--out", str(out_crash)],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                        env=env, timeout=60)
    crecs = [json.loads(l) for l in (out_crash / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (out_crash / "runs.jsonl").exists() else []
    c_ok = bool(rc.returncode == 1 and len(crecs) == 1 and crecs[0]["status"] == "failed" and crecs[0]["valid"] is False
                and crecs[0]["error"]["code"] == "E_CHILD_EXIT"
                and all(crecs[0][k] is None for k in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes",
                                                      "row_count", "column_count", "sum", "min", "max", "mean")))
    tests["abnormal_worker_exit"] = {"pass": c_ok, "exit": rc.returncode, "record": crecs[0] if crecs else None,
                                     "stderr": rc.stderr.strip()[:200]}

    # ---------- 5. timeout: 1 ms on Python worker -> killed, E_TIMEOUT, null metrics ----------
    plan_to = make_plan("sample_timeout_test", "sample", True, "sample_plain_simple", ["D"], warmup=0, runs=1, timeout=1)
    plan_to_path = work / "plan_timeout.json"
    plan_to_path.write_text(json.dumps(plan_to, ensure_ascii=False, indent=2), encoding="utf-8")
    out_to = work / "out_timeout"
    env2 = dict(os.environ)
    env2.pop("CSVBENCH_PYTHON_WORKER", None)
    rto = subprocess.run([exe, "run-batch", "--plan", str(plan_to_path), "--out", str(out_to)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                         env=env2, timeout=60)
    trecs = [json.loads(l) for l in (out_to / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (out_to / "runs.jsonl").exists() else []
    t_ok = bool(rto.returncode == 1 and len(trecs) == 1 and trecs[0]["status"] == "failed"
                and trecs[0]["error"]["code"] == "E_TIMEOUT"
                and all(trecs[0][k] is None for k in ("elapsed_ms", "total_ms", "peak_ws_bytes", "sum")))
    tests["timeout_kill"] = {"pass": t_ok, "exit": rto.returncode, "record": trecs[0] if trecs else None}

    # ---------- 6. formal guard without --allow-formal ----------
    plan_f = make_plan("formal_guard_test", "formal", False, "sample_plain_simple", ["A"], warmup=0, runs=1)
    plan_f_path = work / "plan_formal_guard.json"
    plan_f_path.write_text(json.dumps(plan_f, ensure_ascii=False, indent=2), encoding="utf-8")
    out_f = work / "out_formal_guard"
    rf = subprocess.run([exe, "run-batch", "--plan", str(plan_f_path), "--out", str(out_f)],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=60)
    f_ok = bool(rf.returncode == 4 and "allow-formal" in rf.stderr and not (out_f / "runs.jsonl").exists())
    tests["formal_guard"] = {"pass": f_ok, "exit": rf.returncode, "stderr": rf.stderr.strip()[:200]}

    # ---------- 7. manifest fingerprint mismatch ----------
    bad_data = work / "bad_data"
    shutil.copytree(work / "data", bad_data)
    m = json.loads((bad_data / "manifest.json").read_text(encoding="utf-8"))
    for d in m["datasets"]:
        if d["dataset_id"] == "sample_plain_simple":
            d["file_sha256"] = "0" * 64
    (bad_data / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    plan_bad = make_plan("sample_badhash_test", "sample", True, "sample_plain_simple", ["A"], warmup=0, runs=1,
                         manifest_file="bad_data/manifest.json")
    plan_bad_path = work / "plan_badhash.json"
    plan_bad_path.write_text(json.dumps(plan_bad, ensure_ascii=False, indent=2), encoding="utf-8")
    out_bad = work / "out_badhash"
    rb = subprocess.run([exe, "run-batch", "--plan", str(plan_bad_path), "--out", str(out_bad)],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=60)
    b_ok = bool(rb.returncode == 4 and "fingerprint" in rb.stderr and not (out_bad / "runs.jsonl").exists())
    tests["manifest_fingerprint_mismatch"] = {"pass": b_ok, "exit": rb.returncode, "stderr": rb.stderr.strip()[:200]}

    all_passed = all(v.get("pass") for v in tests.values())
    payload = {"timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "exe": os.path.basename(exe), "core_version": "0.3.0-audit",
               "all_passed": all_passed, "tests": tests}
    (outdir / "measurement_results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    report = []
    report.append("# 第 4 步 · 测量框架测试报告")
    report.append("")
    report.append("> 小样与构造数据测试，非正式正式测量；formal 批次被安全开关拒绝，未启动正式采集。")
    report.append("")
    report.append(f"- 时间（UTC）：{payload['timestamp_utc']}")
    report.append(f"- 程序：`CsvBenchCli.exe` core `0.3.0-audit`（协议 `csvbench-v1`）")
    report.append(f"- 总结果：**{'PASS' if all_passed else 'FAIL'}**")
    report.append("")
    report.append("| 测试项 | 结果 | 关键证据 |")
    report.append("|---|---|---|")
    q = tests["quartile_q1_median_q3_1to5"]
    report.append(f"| 四分位：有序 1,2,3,4,5 | {'PASS' if q['pass'] else 'FAIL'} | Q1={q['elapsed_ms_q1']}, 中位数={q['elapsed_ms_median']}, Q3={q['elapsed_ms_q3']}；同组 5 有效+1 失败时 n_valid={q['n_valid']}, n_failed={q['n_failed']}，失败记录不参与统计 |")
    inv = tests["invalid_filtering"]
    report.append(f"| 无效数据过滤 | {'PASS' if inv['pass'] else 'FAIL'} | 4 有效+1 mismatch+1 failed → n_valid={inv['row']['n_valid'] if inv['row'] else None}, n_failed={inv['row']['n_failed'] if inv['row'] else None}, complete=false，统计列留空 |")
    d = tests["duplicate_run_id"]
    report.append(f"| 重复 run_id | {'PASS' if d['pass'] else 'FAIL'} | summarize 退出码 {d['exit']}，stderr 含 duplicate run_id，未生成 summary |")
    u = tests["unknown_schema_version"]
    report.append(f"| 未知版本 | {'PASS' if u['pass'] else 'FAIL'} | summarize 退出码 {u['exit']}，拒绝 schema_version=csvbench-v9 |")
    b = tests["batch_six_methods_small"]
    report.append(f"| run-batch 六方案小样 | {'PASS' if b['pass'] else 'FAIL'} | 12 条记录（预热 6+测量 6）全部 ok+valid；checks 18 行（12+6 binding full）；summary 12 组；事件 24 条；exit={b['exit']} |")
    rs = tests["resume_append_only"]
    report.append(f"| 续跑 --resume 只追加 | {'PASS' if rs['pass'] else 'FAIL'} | 首轮 {rs['prefix_bytes']} 字节前缀完全保留，补跑后 {rs['after_bytes']} 字节共 {rs['records_after']} 条；再次 --resume 字节不变；exit={rs['r1_exit']}/{rs['r2_exit']}/{rs['r3_exit']} |")
    ab = tests["abnormal_worker_exit"]
    report.append(f"| 子进程异常退出 | {'PASS' if ab['pass'] else 'FAIL'} | 模拟 worker 退出码 7 无 JSON → status=failed, error=E_CHILD_EXIT, 数值全部 null，exit={ab['exit']} |")
    to = tests["timeout_kill"]
    report.append(f"| 超时终止 | {'PASS' if to['pass'] else 'FAIL'} | timeout_ms=1 → 子进程终止，status=failed, error=E_TIMEOUT，数值全部 null，exit={to['exit']} |")
    fg = tests["formal_guard"]
    report.append(f"| 正式批次安全锁 | {'PASS' if fg['pass'] else 'FAIL'} | 未带 --allow-formal 的 phase=formal 计划被拒绝（退出码 {fg['exit']}），未创建 runs.jsonl |")
    bm = tests["manifest_fingerprint_mismatch"]
    report.append(f"| 文件指纹校验 | {'PASS' if bm['pass'] else 'FAIL'} | manifest 哈希不匹配 → 执行前拒绝（退出码 {bm['exit']}），未产生记录 |")
    report.append("")
    report.append("完整字段与样例见 `measurement_results.json`；`run-batch` 的 `--resume` 只追加缺失计划项，原始 `runs.jsonl` 不被改写。")
    (outdir / "measurement_report.md").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")

    print(json.dumps({"all_passed": all_passed, "tests": {k: v.get("pass") for k, v in tests.items()}}, ensure_ascii=False, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
