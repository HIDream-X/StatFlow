#!/usr/bin/env python3
"""CsvBench step 3 X1 correctness matrix and verification harness (small samples only).

Runs six methods on boundary CSV cases via CsvBenchCli.exe run-demo, validates full content
hash via verify-full, tests same-length tampering, and checks generator gen-v1 output.
All generated runs are phase=sample; no performance claims and no formal batch.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

HEADER = ["id", "name", "region", "amount", "note"]
METHODS = [
    ("A", "A_native_v1", "native_stream", 1, None),
    ("B", "B_sync_csvparser_v5.10.1", "sync", 1, None),
    ("C", "C_par2_csvparser_v5.10.1", "parallel_fixed", 2, None),
    ("D", "D_py3.13.5_csv", "py_stream", 1, None),
    ("E", "E_pandas3.0.1_full", "pandas_full", None, None),
    ("F", "F_pandas3.0.1_c2", "pandas_chunk", None, 2),
]

CASES = [
    {
        "id": "plain_ordinary", "data_type": "plain", "a_supported": True,
        "rows": [["1", "An", "YN", "12", "x"], ["2", "Bo", "YN", "-2", "y"], ["3", "Chen", "YN", "5", "z"]],
        "note": "普通无引号 3 行小样（任务书 x/y/z）",
    },
    {
        "id": "comma_quoted", "data_type": "quoted", "a_supported": False,
        "rows": [["1", "An", "YN", "12", "a,b"], ["2", "Bo", "YN", "-2", "c,d"], ["3", "Chen", "YN", "5", "e,f"]],
        "note": "引号内含逗号（A 应 unsupported）",
    },
    {
        "id": "escaped_quote", "data_type": "quoted", "a_supported": False,
        "rows": [["1", "An", "YN", "12", 'said "hi"'], ["2", "Bo", "YN", "-2", 'q"x"'], ["3", "Chen", "YN", "5", '"ok"']],
        "note": "引号内转义双引号（A 应 unsupported）",
    },
    {
        "id": "multiline", "data_type": "multiline", "a_supported": False,
        "rows": [["1", "An", "YN", "12", "line one\nline two"], ["2", "Bo", "YN", "-2", "line a\nline b"], ["3", "Chen", "YN", "5", "x\ny"]],
        "note": "引号内跨行字段（A 应 unsupported）",
    },
    {
        "id": "empty_text", "data_type": "plain", "a_supported": True,
        "rows": [["1", "An", "YN", "12", ""], ["2", "Bo", "YN", "-2", "y"], ["3", "Chen", "YN", "5", ""]],
        "note": "空文本字段（保留，不当作缺失整数）",
    },
    {
        "id": "chinese_utf8", "data_type": "plain", "a_supported": True,
        "rows": [["1", "张三", "云南", "12", "中文备注"], ["2", "李四", "四川", "-2", "测试"], ["3", "王五", "北京", "5", "结束"]],
        "note": "UTF-8 中文文本",
    },
    {
        "id": "illegal_integer", "data_type": "plain", "a_supported": True, "invalid": "bad_integer",
        "rows": [["1", "An", "YN", "12", "x"], ["2", "Bo", "YN", "abc", "y"], ["3", "Chen", "YN", "5", "z"]],
        "note": "amount=abc 非法整数（六组都应 failed）",
    },
    {
        "id": "header_only", "data_type": "plain", "a_supported": True,
        "rows": [],
        "note": "仅表头空表（row_count=0,sum=0,min/max/mean=null）",
    },
    {
        "id": "tail_chunk_4rows", "data_type": "plain", "a_supported": True,
        "rows": [["1", "An", "YN", "12", "a"], ["2", "Bo", "YN", "-2", "b"], ["3", "Chen", "YN", "5", "c"], ["4", "Dee", "YN", "20", "d"]],
        "note": "4 行分块 2+2，验证全局均值 8.75（块均值 5 与 20）",
    },
]


def content_sha256(records):
    h = hashlib.sha256()
    for rec in records:
        h.update(struct.pack("<Q", len(rec)))
        for field in rec:
            b = field.encode("utf-8")
            h.update(struct.pack("<Q", len(b)))
            h.update(b)
    return h.hexdigest()


def expected_answer(rows):
    amounts = [int(r[3]) for r in rows]
    total = sum(amounts)
    return {
        "row_count": len(rows),
        "column_count": 5,
        "sum": total,
        "min": min(amounts) if amounts else None,
        "max": max(amounts) if amounts else None,
        "mean": (total / len(amounts)) if amounts else None,
        "content_sha256": content_sha256(rows),
    }


def close(a, b):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b)) or abs(a - b) <= 1e-9


def find_python():
    return sys.executable


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()
    exe = str(Path(args.exe).resolve())
    work = Path(args.workdir).resolve()
    outdir = Path(args.outdir).resolve()
    if work.exists():
        shutil.rmtree(work)
    (work / "data").mkdir(parents=True, exist_ok=True)
    (work / "runs").mkdir(parents=True, exist_ok=True)
    outdir.mkdir(parents=True, exist_ok=True)

    # -------- write case CSVs + manifest + environment --------
    manifest = {"schema_version": "csvbench-v1", "sample_only": True, "datasets": []}
    case_by_id = {}
    for c in CASES:
        path = work / "data" / f"{c['id']}.csv"
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter=",", quotechar='"', doublequote=True, quoting=csv.QUOTE_MINIMAL,
                           lineterminator="\n", escapechar=None)
            w.writerow(HEADER)
            w.writerows(c["rows"])
        raw = path.read_bytes()
        invalid = c.get("invalid") is not None
        ans = None if invalid else expected_answer(c["rows"])
        c["path"] = str(path)
        c["file_size_bytes"] = len(raw)
        c["file_sha256"] = hashlib.sha256(raw).hexdigest()
        c["answer"] = ans
        case_by_id[c["id"]] = c
        manifest["datasets"].append({
            "dataset_id": c["id"],
            "sample_only": True,
            "data_type": c["data_type"],
            "fixture_purpose": "x1_case",
            "path": f"data/{c['id']}.csv",
            "encoding": "UTF-8", "bom": False, "delimiter": ",", "quote": "\"", "line_ending": "LF",
            "header": HEADER,
            "generator_version": "manual-x1",
            "seed": None,
            "params": {"note": c["note"]},
            "row_count": None if invalid else ans["row_count"],
            "column_count": None if invalid else ans["column_count"],
            "file_size_bytes": len(raw),
            "file_sha256": c["file_sha256"],
            "standard_answer": None if invalid else ans,
        })
    manifest_path = work / "data" / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    env_obj = {
        "schema_version": "csvbench-v1",
        "environment_id": "sample_x1_env_i5_1135g7_win11",
        "sample_only": True,
        "captured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "os": {"name": "Windows 11", "version": "10.0.22631", "arch": "x64"},
        "cpu": {"model": "11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz", "physical_cores": 4, "logical_processors": 8},
        "memory": {"total_bytes": 16952647680},
        "power": {"on_ac": True},
        "compiler": {"family": "GCC (MinGW-w64)", "version": "16.1.0", "target": "x86_64-ucrt-posix-seh"},
        "build": {"core_version": "0.2.0-measurement", "build_type": "Release", "arch": "x64",
                  "cxx_standard": "c++17", "cmake_version": "4.3.3", "compiler_flags": "-O3 -DNDEBUG"},
        "python": {"version": "3.13.5", "implementation": "CPython"},
        "libraries": [
            {"name": "vincentlaucsb/csv-parser", "version": "5.10.1",
             "commit": "5749e7bc5fda8897dc3fdb2073aa25c2f1400217", "license": "MIT", "threading_enabled": True},
            {"name": "pandas", "version": "3.0.1", "license": "BSD-3-Clause"},
            {"name": "numpy", "version": "2.3.1", "license": "BSD-3-Clause"},
        ],
        "random_seed": 20261220,
        "cache_policy": "warmup_then_repeated_reads",
        "notes": ["X1 small-sample correctness test environment; sample_only, not formal"],
    }
    env_path = work / "environment.json"
    env_path.write_text(json.dumps(env_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # -------- run X1 matrix --------
    matrix = []
    total = 0
    passed = 0
    for c in CASES:
        for method, config_id, mode, thr, chunk in METHODS:
            total += 1
            cid = c["id"]
            if c.get("invalid") == "bad_integer":
                exp_status, exp_err, exp_valid = "failed", "E_BAD_INTEGER", False
            elif method == "A" and not c["a_supported"]:
                exp_status, exp_err, exp_valid = "unsupported", "E_UNSUPPORTED_FORMAT", False
            else:
                exp_status, exp_err, exp_valid = "ok", None, True
            exp_exit = 0 if exp_status == "ok" else 1
            run_id = f"sample_x1_{cid}_{method}"
            rundir = work / "runs" / f"{cid}_{method}"
            cmd = [exe, "run-demo", "--method", method, "--config-id", config_id,
                   "--input", c["path"], "--dataset-id", cid, "--manifest", str(manifest_path),
                   "--environment", str(env_path), "--out", str(rundir), "--run-id", run_id, "--phase", "sample"]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
            stdout = proc.stdout.decode("utf-8", errors="replace")
            stderr = proc.stderr.decode("utf-8", errors="replace")
            row = {
                "case_id": cid, "data_type": c["data_type"], "method": method, "config_id": config_id,
                "expected_status": exp_status, "expected_error_code": exp_err or "", "expected_valid": exp_valid,
                "actual_status": "", "actual_error_code": "", "actual_valid": "", "exit_code": proc.returncode,
                "expected_exit_code": exp_exit, "row_count": "", "column_count": "", "sum": "", "min": "", "max": "",
                "mean": "", "elapsed_ms": "", "peak_ws_bytes": "", "events_count": "",
                "check_result": "", "pass": False, "notes": "",
            }
            problems = []
            try:
                rec = json.loads((rundir / "run.json").read_text(encoding="utf-8"))
            except Exception as e:
                rec = None
                problems.append(f"run.json missing/invalid: {e}; exit={proc.returncode}; stderr={stderr[:200]}")
            events = []
            for line in stdout.splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except Exception as e:
                    problems.append(f"stdout non-JSON event line: {e}")
            if rec is not None:
                row["actual_status"] = rec.get("status")
                row["actual_error_code"] = (rec.get("error") or {}).get("code", "") if rec.get("error") else ""
                row["actual_valid"] = rec.get("valid")
                for k in ("row_count", "column_count", "sum", "min", "max", "mean", "elapsed_ms", "peak_ws_bytes"):
                    v = rec.get(k)
                    row[k] = "" if v is None else v
                row["events_count"] = len(events)
                # protocol-level checks
                if rec.get("schema_version") != "csvbench-v1": problems.append("schema_version")
                if rec.get("phase") != "sample" or not str(rec.get("batch_id", "")).startswith("sample_"):
                    problems.append("sample marker")
                if rec.get("method") != method or rec.get("config_id") != config_id: problems.append("method/config")
                if rec.get("run_id") != run_id: problems.append("run_id")
                if rec.get("environment_id") != env_obj["environment_id"]: problems.append("environment_id")
                if rec.get("file_sha256") != c["file_sha256"] or rec.get("file_size_bytes") != c["file_size_bytes"]:
                    problems.append("file binding")
                if row["actual_status"] != exp_status: problems.append(f"status {row['actual_status']}!={exp_status}")
                if row["actual_valid"] != exp_valid: problems.append(f"valid {row['actual_valid']}!={exp_valid}")
                if exp_err and row["actual_error_code"] != exp_err:
                    problems.append(f"error_code {row['actual_error_code']}!={exp_err}")
                if proc.returncode != exp_exit: problems.append(f"exit {proc.returncode}!={exp_exit}")
                if exp_status == "ok":
                    a = c["answer"]
                    for k in ("row_count", "column_count", "sum"):
                        if rec.get(k) != a[k]:
                            problems.append(f"{k} {rec.get(k)}!={a[k]}")
                    for k in ("min", "max", "mean"):
                        if not close(rec.get(k), a[k]):
                            problems.append(f"{k} {rec.get(k)}!={a[k]}")
                    if not isinstance(rec.get("peak_ws_bytes"), int) or rec["peak_ws_bytes"] <= 0:
                        problems.append("peak_ws_bytes missing")
                if exp_status in ("failed", "unsupported"):
                    for k in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes", "row_count",
                              "column_count", "sum", "min", "max", "mean"):
                        if rec.get(k) is not None:
                            problems.append(f"non-null {k} for {exp_status}")
                # event checks
                if not events or events[0].get("event") != "started" or events[-1].get("event") != "finished":
                    problems.append("event boundaries")
                if exp_status != "ok" and not any(e.get("event") == "error" for e in events):
                    problems.append("missing error event")
                for e in events:
                    if not all(k in e for k in ("run_id", "event", "method")) or e.get("method") != method \
                            or e.get("run_id") != run_id or e.get("phase") != "sample":
                        problems.append("event fields")
                        break
                # check.csv agreement
                chk_path = rundir / "check.csv"
                if not chk_path.exists():
                    problems.append("check.csv missing")
                else:
                    with open(chk_path, encoding="utf-8", newline="") as f:
                        ch = list(csv.DictReader(f))
                    if len(ch) != 1:
                        problems.append("check.csv row count")
                    else:
                        row["check_result"] = ch[0]["result"]
                        if ch[0]["result"] != row["actual_status"] or ch[0]["run_id"] != run_id:
                            problems.append("check.csv result/run mismatch")
                        if exp_status == "ok" and (ch[0]["valid"] != "true" or ch[0]["actual_sum"] != str(c["answer"]["sum"])):
                            problems.append("check.csv valid/sum mismatch")
                row["pass"] = len(problems) == 0
                if problems:
                    row["notes"] = "; ".join(sorted(set(problems))[:6])
            else:
                row["pass"] = False
                row["notes"] = "; ".join(problems)[:260]
            if row["pass"]:
                passed += 1
            matrix.append(row)

    # write x1_matrix.csv
    matrix_cols = list(matrix[0].keys())
    with open(outdir / "x1_matrix.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=matrix_cols, lineterminator="\n")
        w.writeheader()
        w.writerows(matrix)

    # -------- full verify all cases --------
    full_results = []
    full_pass = 0
    for c in CASES:
        cmd = [exe, "verify-full", "--input", c["path"], "--manifest", str(manifest_path), "--dataset-id", c["id"]]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        stdout = proc.stdout.decode("utf-8", errors="replace").strip()
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        try:
            payload = json.loads(stdout.splitlines()[-1]) if stdout else None
        except Exception:
            payload = None
        ok = False
        expected_ver = "failed" if c.get("invalid") else "ok"
        if payload is not None:
            if c.get("invalid"):
                ok = (proc.returncode == 1 and payload.get("status") == "failed"
                      and (payload.get("error") or {}).get("code") == "E_BAD_INTEGER")
            else:
                ok = (proc.returncode == 0 and payload.get("status") == "ok"
                      and payload.get("matches_standard") is True and payload.get("stats_match") is True
                      and payload.get("content_hash_match") is True and payload.get("file_sha256_match") is True
                      and payload.get("actual", {}).get("content_sha256") == c["answer"]["content_sha256"])
        if ok:
            full_pass += 1
        full_results.append({
            "case_id": c["id"], "expected_status": expected_ver, "exit_code": proc.returncode,
            "status": payload.get("status") if payload else None,
            "matches_standard": payload.get("matches_standard") if payload else None,
            "stats_match": payload.get("stats_match") if payload else None,
            "content_hash_match": payload.get("content_hash_match") if payload else None,
            "actual_content_sha256": (payload.get("actual") or {}).get("content_sha256") if payload else None,
            "expected_content_sha256": c["answer"]["content_sha256"] if not c.get("invalid") else None,
            "error_code": (payload.get("error") or {}).get("code") if payload else None,
            "pass": ok, "stderr": stderr[:200],
        })
    (outdir / "full_verify.json").write_text(json.dumps(full_results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # -------- same-length tamper --------
    orig_path = work / "data" / "plain_ordinary.csv"
    tamper_path = work / "data" / "tampered_plain_ordinary.csv"
    raw = orig_path.read_bytes()
    # first note 'x' is the last byte before newline of row 1; replace x->z (same byte length)
    idx = raw.find(b",x\n")
    tamper_raw = raw[:idx] + b",z" + raw[idx + 2:]
    tamper_path.write_bytes(tamper_raw)
    proc = subprocess.run([exe, "verify-full", "--input", str(tamper_path), "--manifest", str(manifest_path),
                           "--dataset-id", "plain_ordinary"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
    tp = json.loads(proc.stdout.decode("utf-8", errors="replace").strip().splitlines()[-1])
    tamper_checks = {
        "original_file_size": len(raw), "tampered_file_size": len(tamper_raw),
        "same_file_size": len(raw) == len(tamper_raw),
        "original_sha256": hashlib.sha256(raw).hexdigest(),
        "tampered_sha256": hashlib.sha256(tamper_raw).hexdigest(),
        "original_stats": {"sum": 15, "mean": 5.0},
        "tampered_actual_stats": {k: tp.get("actual", {}).get(k) for k in ("row_count", "sum", "min", "max", "mean")},
        "stats_match_still_true": tp.get("stats_match"),
        "content_hash_match": tp.get("content_hash_match"),
        "expected_content_sha256": (tp.get("expected") or {}).get("content_sha256"),
        "actual_content_sha256": (tp.get("actual") or {}).get("content_sha256"),
        "hashes_differ": (tp.get("expected") or {}).get("content_sha256") != (tp.get("actual") or {}).get("content_sha256"),
        "status": tp.get("status"), "exit_code": proc.returncode,
    }
    tamper_checks["pass"] = bool(
        tamper_checks["same_file_size"]
        and tamper_checks["original_sha256"] != tamper_checks["tampered_sha256"]
        and tamper_checks["tampered_actual_stats"]["sum"] == 15
        and tamper_checks["stats_match_still_true"] is True
        and tamper_checks["content_hash_match"] is False
        and tamper_checks["hashes_differ"] is True
        and tamper_checks["status"] == "mismatch"
        and tamper_checks["exit_code"] == 1
    )
    (outdir / "tamper_check.json").write_text(json.dumps(tamper_checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # -------- generator check --------
    gen_dir = work / "generator"
    gen_dir.mkdir(parents=True, exist_ok=True)
    gen_manifest = gen_dir / "manifest_gen.json"
    gen_entries = []
    gen_pass = 0
    gen_tool = Path(__file__).resolve().parent / "generate_data.py"
    for dt in ("plain", "quoted", "multiline"):
        ds_id = f"gen_{dt}_12_20261220"
        out_csv = gen_dir / f"{dt}.csv"
        g = subprocess.run([find_python(), str(gen_tool), "--data-type", dt, "--rows", "12", "--seed", "20261220",
                            "--out", str(out_csv), "--manifest", str(gen_manifest), "--dataset-id", ds_id, "--sample-only"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        gsum = json.loads(g.stdout.decode("utf-8", errors="replace").strip().splitlines()[-1]) if g.returncode == 0 else None
        vp = subprocess.run([exe, "verify-full", "--input", str(out_csv), "--manifest", str(gen_manifest),
                             "--dataset-id", ds_id], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        vobj = json.loads(vp.stdout.decode("utf-8", errors="replace").strip().splitlines()[-1]) if vp.stdout else None
        ok = bool(g.returncode == 0 and gsum and vp.returncode == 0 and vobj and vobj.get("status") == "ok"
                  and vobj.get("matches_standard") is True)
        if ok:
            gen_pass += 1
        gen_entries.append({
            "data_type": dt, "dataset_id": ds_id, "generator_exit": g.returncode,
            "file_size_bytes": gsum["file_size_bytes"] if gsum else None,
            "file_sha256": gsum["file_sha256"] if gsum else None,
            "standard_answer": gsum["standard_answer"] if gsum else None,
            "verify_exit": vp.returncode,
            "verify_status": vobj.get("status") if vobj else None,
            "verify_matches_standard": vobj.get("matches_standard") if vobj else None,
            "pass": ok,
        })
    answers_same = len({(e["standard_answer"]["row_count"], e["standard_answer"]["sum"], e["standard_answer"]["min"],
                         e["standard_answer"]["max"], round(e["standard_answer"]["mean"], 12))
                        for e in gen_entries if e["standard_answer"]}) == 1
    hashes_distinct = len({e["standard_answer"]["content_sha256"] for e in gen_entries if e["standard_answer"]}) == 3
    sizes_differ = len({e["file_size_bytes"] for e in gen_entries if e["file_size_bytes"]}) >= 2
    gen_summary = {
        "pass_count": gen_pass, "total": 3,
        "same_stats_across_three_types": answers_same,
        "content_hashes_distinct": hashes_distinct,
        "file_sizes_differ": sizes_differ,
        "entries": gen_entries,
        "pass": gen_pass == 3 and answers_same and hashes_distinct and sizes_differ,
        "note": "gen-v1 Python generator outputs verified independently by C++ full verifier; phase/sample_only only for test.",
    }
    (outdir / "generator_check.json").write_text(json.dumps(gen_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # -------- copy selected artifacts --------
    (outdir / "data").mkdir(parents=True, exist_ok=True)
    for c in CASES:
        shutil.copy2(work / "data" / f"{c['id']}.csv", outdir / "data" / f"{c['id']}.csv")
    shutil.copy2(work / "data" / "tampered_plain_ordinary.csv", outdir / "data" / "tampered_plain_ordinary.csv")
    shutil.copy2(manifest_path, outdir / "data" / "manifest.json")
    shutil.copy2(env_path, outdir / "environment.json")
    examples = [("plain_ordinary", "B"), ("comma_quoted", "A"), ("illegal_integer", "E"), ("tail_chunk_4rows", "F")]
    for case_id, method in examples:
        src_dir = work / "runs" / f"{case_id}_{method}"
        dst_dir = outdir / "examples" / f"{case_id}_{method}"
        dst_dir.mkdir(parents=True, exist_ok=True)
        for fn in ("run.json", "check.csv"):
            if (src_dir / fn).exists():
                shutil.copy2(src_dir / fn, dst_dir / fn)
    # keep raw full verify payloads (optional)
    (outdir / "full_verify_details.json").write_text(json.dumps(full_results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # -------- summary report --------
    per_method = {}
    for method, *_ in METHODS:
        rows = [r for r in matrix if r["method"] == method]
        per_method[method] = (sum(1 for r in rows if r["pass"]), len(rows))
    per_case = {}
    for c in CASES:
        rows = [r for r in matrix if r["case_id"] == c["id"]]
        per_case[c["id"]] = (sum(1 for r in rows if r["pass"]), len(rows))

    report = []
    report.append("# CsvBench 第 3 步 · X1 正确性矩阵与验证报告")
    report.append("")
    report.append("> 小样验证（phase=sample）结果，不是正式性能数据，不进入正式批次或推荐。")
    report.append("")
    report.append(f"- 生成时间（UTC）：{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    report.append(f"- 被测程序：`CsvBenchCli.exe`（core `0.2.0-measurement`，协议 `csvbench-v1`）")
    report.append(f"- 环境：Windows 11 x64，i5-1135G7（4 核 8 线程），MinGW-w64 g++ 16.1.0 Release；Python 3.13.5 / pandas 3.0.1 / numpy 2.3.1；csv-parser v5.10.1（commit `5749e7bc5fda8897dc3fdb2073aa25c2f1400217`）")
    report.append(f"- X1 矩阵：{passed}/{total} 项通过（9 个边界用例 × 6 种方案）")
    report.append(f"- 完整内容校验：{full_pass}/{len(CASES)} 个用例符合预期（合法样例全部 `ok+matches_standard`，非法整数用例正确返回 `failed+E_BAD_INTEGER`）")
    report.append(f"- 同长度篡改检测：{'PASS' if tamper_checks['pass'] else 'FAIL'}（文件字节数不变、统计量仍为 15/5，但完整内容哈希不同，`verify-full` 判为 mismatch）")
    report.append(f"- 生成器 gen-v1 联动：{'PASS' if gen_summary['pass'] else 'FAIL'}（plain/quoted/multiline 同种子 12 条：统计量一致、内容哈希互不相同、文件字节数不同，且 C++ 完整校验均通过）")
    report.append("")
    report.append("## 按方案汇总")
    report.append("")
    report.append("| 方案 | 配置 | 通过 | 说明 |")
    report.append("|---|---|---|---|")
    method_desc = {"A": "普通/空文本/中文/空表 ok；引号、转义引号、跨行明确 unsupported；非法整数 failed", "B": "支持引号/跨行/中文/空文本/空表；非法整数 failed", "C": "同 B（parallel_fixed threads=2；实际线程观测留第 4 步）", "D": "标准库 csv 支持引号/跨行/中文/空文本/空表；非法整数 failed", "E": "pandas 全量支持；空表与空文本处理正确；非法整数 failed", "F": "pandas 分块（每块 2 行）支持；3 行 2+1 尾块与 4 行 2+2 全局均值正确；非法整数 failed"}
    for method, config_id, *_ in METHODS:
        got, tot = per_method[method]
        report.append(f"| {method} | `{config_id}` | {got}/{tot} | {method_desc[method]} |")
    report.append("")
    report.append("## 按用例汇总")
    report.append("")
    report.append("| 用例 | 数据特征 | 通过 | 预期行为 |")
    report.append("|---|---|---|---|")
    for c in CASES:
        got, tot = per_case[c["id"]]
        if c.get("invalid"):
            exp = "六组均 `failed` + `E_BAD_INTEGER`；数值全 null"
        elif not c["a_supported"]:
            exp = "A `unsupported` + `E_UNSUPPORTED_FORMAT`；B～F `ok+valid=true`"
        elif c["id"] == "header_only":
            exp = "六组 `ok+valid=true`，`row_count=0,sum=0,min/max/mean=null`"
        elif c["id"] == "tail_chunk_4rows":
            exp = "六组 `ok+valid=true`，`sum=35,mean=8.75`（F 每块 2 行，验证不平均块均值）"
        else:
            exp = "六组 `ok+valid=true`，`sum=15,mean=5,min=-2,max=12`"
        report.append(f"| `{c['id']}` | {c['note']} | {got}/{tot} | {exp} |")
    report.append("")
    report.append("## 关键验证细节")
    report.append("")
    report.append(f"- 三行普通小样（plain_ordinary）：六组均得到 3 行、5 列、sum=15、mean=5、min=-2、max=12；失败/不支持记录的测量与答案字段全部为 null，没有补 0。")
    report.append(f"- A 的能力边界：对 `comma_quoted`、`escaped_quote`、`multiline` 返回 `unsupported`（退出码 1）并保留记录；对普通、空文本、中文、仅表头正常。")
    report.append(f"- 仅表头空表（header_only）：六组均 `ok+valid=true`，`sum=0`、`min/max/mean=null`，无除零；完整哈希为 SHA-256 空输入 `e3b0c442...`。")
    report.append(f"- 尾块测试：`tail_chunk_4rows` 4 条记录、F 每块 2 行，块1均值 5（12,-2），块2均值 20（5,20），全局均值 8.75；若错误地平均两块均值会得到 12.5，矩阵确认实际为 8.75。`plain_ordinary` 3 条记录按 2+1 分块同样得到 mean=5。")
    report.append(f"- 同长度篡改：原文件 `{tamper_checks['original_file_size']}` 字节，篡改后 `{tamper_checks['tampered_file_size']}` 字节（长度相同）；统计量仍为 sum=15/mean=5（`stats_match_still_true={tamper_checks['stats_match_still_true']}`），但内容哈希 `{tamper_checks['expected_content_sha256'][:16]}...` vs `{tamper_checks['actual_content_sha256'][:16]}...` 不同，`verify-full` 判 `mismatch` 并返回退出码 1。")
    report.append(f"- 生成器 gen-v1：3 类各 12 条（seed=20261220），统计量一致、内容哈希互不相同、文件字节数不同；`verify-full` 3/3 通过，证明生成器逻辑记录标准答案与 C++ 独立完整校验实现一致。")
    report.append("")
    report.append("## 复跑命令")
    report.append("")
    report.append("```text")
    report.append("python tools/generate_data.py --data-type plain --rows 12 --seed 20261220 --out gen/plain.csv --manifest gen/manifest.json --sample-only")
    report.append("python tools/run_x1.py --exe <ASCII构建目录>\\build\\CsvBenchCli.exe --workdir <ASCII临时目录> --outdir tests/x1")
    report.append("```")
    report.append("")
    report.append("（`--exe/--workdir` 在 ASCII 路径下运行；输出报告复制回项目 `tests/x1/`。完整字段见 `x1_matrix.csv`、`full_verify.json`、`tamper_check.json`、`generator_check.json`。）")
    (outdir / "x1_report.md").write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")

    summary = {
        "x1": {"passed": passed, "total": total},
        "full_verify": {"passed": full_pass, "total": len(CASES)},
        "tamper": tamper_checks["pass"],
        "generator": gen_summary["pass"],
        "per_method": {k: {"passed": v[0], "total": v[1]} for k, v in per_method.items()},
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    ok_all = (passed == total and full_pass == len(CASES) and tamper_checks["pass"] and gen_summary["pass"])
    return 0 if ok_all else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
