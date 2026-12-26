#!/usr/bin/env python3
"""Independent verification of the stage-5 formal batch (read-only on results)."""
import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

RUN_FIELDS = [
    "schema_version", "batch_id", "run_id", "phase", "repeat_index", "environment_id",
    "dataset_id", "file_sha256", "file_size_bytes", "data_type", "method", "config_id",
    "mode", "threads_requested", "threads_actual", "chunk_rows", "elapsed_ms", "total_ms",
    "baseline_ws_bytes", "peak_ws_bytes", "row_count", "column_count", "sum", "min", "max",
    "mean", "check_id", "status", "valid", "error",
]
CHECK_COLS = [
    "check_id", "check_scope", "batch_id", "environment_id", "phase", "run_id", "dataset_id",
    "file_sha256", "method", "config_id", "check_type", "expected_row_count", "expected_column_count",
    "expected_sum", "expected_min", "expected_max", "expected_mean", "expected_content_sha256",
    "actual_row_count", "actual_column_count", "actual_sum", "actual_min", "actual_max", "actual_mean",
    "actual_content_sha256", "result", "valid", "error_code", "error_message",
]
SUMMARY_COLS = [
    "batch_id", "environment_id", "dataset_id", "file_sha256", "data_type", "file_size_bytes",
    "method", "config_id", "mode", "threads_requested", "threads_actual_values", "chunk_rows", "phase",
    "n_valid", "n_failed", "complete", "run_ids", "elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3",
    "total_ms_median", "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median",
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def num(s):
    return None if s == "" or s is None else float(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--formal-dir", default=r"D:\csvbench_work\formal_20261221")
    ap.add_argument("--outdir", default=r"D:\StatFlow\work\stage5\verification")
    args = ap.parse_args()
    fdir = Path(args.formal_dir).resolve()
    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    errors = []
    warnings = []

    deferr = []
    def err(msg):
        errors.append(msg)

    manifest = json.loads((fdir / "data" / "manifest.json").read_text(encoding="utf-8"))
    plan = json.loads((fdir / "formal_plan.json").read_text(encoding="utf-8"))
    env = json.loads((fdir / "environment.json").read_text(encoding="utf-8"))
    result = json.loads((fdir / "evidence" / "run_result.json").read_text(encoding="utf-8"))
    batch_id = plan["batch_id"]
    env_id = env["environment_id"]
    res_dir = fdir / "results" / batch_id

    if plan["schema_version"] != "csvbench-v1" or manifest["schema_version"] != "csvbench-v1" or env["schema_version"] != "csvbench-v1":
        err("schema_version not csvbench-v1")
    if plan["phase"] != "formal" or plan["sample_only"] is not False or manifest.get("sample_only") is not False:
        err("formal/sample_only flags wrong")
    if env_id != plan["environment_id"]:
        err("environment_id mismatch plan/environment")
    if env.get("power", {}).get("on_ac") is not True:
        err("environment captured on battery")
    if result.get("on_ac_throughout") is not True:
        err("power dropped during formal run")
    if result.get("abort_reason"):
        err(f"runner aborted: {result['abort_reason']}")
    if result.get("exit_code") not in (0, 1):
        err(f"unexpected exit code {result.get('exit_code')}")

    # raw file hashes
    raw_files = {}
    for name in ("runs.jsonl", "checks.csv", "summary.csv", "environment.json", "batch_plan.json"):
        p = res_dir / name
        if not p.exists():
            err(f"missing {name}")
            continue
        raw_files[name] = {"bytes": p.stat().st_size, "sha256": sha256_file(p)}
    # plan/env copies match
    if (res_dir / "environment.json").exists():
        e2 = json.loads((res_dir / "environment.json").read_text(encoding="utf-8"))
        if e2["environment_id"] != env_id:
            err("batch environment.json id mismatch")
    if (res_dir / "batch_plan.json").exists():
        if (res_dir / "batch_plan.json").read_bytes() != (fdir / "formal_plan.json").read_bytes():
            err("batch_plan.json is not identical to formal_plan.json")

    # datasets/manifest
    datasets = {d["dataset_id"]: d for d in manifest["datasets"]}
    ds_in_plan = [d["dataset_id"] for d in plan["datasets"]]
    if sorted(datasets) != sorted(ds_in_plan):
        err("plan datasets differ from manifest")
    for dsid, d in datasets.items():
        p = fdir / "data" / d["path"]
        if not p.exists():
            err(f"missing dataset file {dsid}")
            continue
        if p.stat().st_size != d["file_size_bytes"]:
            err(f"dataset size mismatch {dsid}")
        if sha256_file(p) != d["file_sha256"]:
            err(f"dataset sha mismatch {dsid}")
        ans = d["standard_answer"]
        if ans["row_count"] != d["row_count"] or ans["column_count"] != d["column_count"]:
            err(f"manifest answer counts mismatch {dsid}")

    # configs
    configs = {c["config_id"]: c for c in plan["configs"]}
    if len(configs) != len(plan["configs"]):
        err("duplicate config_id in plan")
    if len({c["config_key"] for c in plan["configs"]}) != len(plan["configs"]):
        err("duplicate config_key in plan")
    case_pairs = []
    for c in plan["cases"]:
        if len(c["config_ids"]) != 1:
            err("case should have one config in this formal matrix")
            continue
        case_pairs.append((c["dataset_id"], c["config_ids"][0]))
    if len(set(case_pairs)) != len(case_pairs):
        err("duplicate case pair")
    if len(case_pairs) != 48:
        err(f"expected 48 cases, got {len(case_pairs)}")
    plan_pairs = set(case_pairs)

    # runs
    runs = []
    with open(res_dir / "runs.jsonl", "r", encoding="utf-8", newline="") as f:
        for ln, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception as e:
                err(f"runs.jsonl line {ln} invalid JSON: {e}")
                continue
            runs.append(r)
    if len(runs) != 384:
        err(f"expected 384 runs, got {len(runs)}")
    run_by_id = {}
    seen_keys = set()
    repeat_map = defaultdict(set)
    phase_counts = Counter()
    status_counts = Counter()
    unexpected_failures = []
    unsupported_records = []
    for r in runs:
        missing = [k for k in RUN_FIELDS if k not in r]
        if missing:
            err(f"record {r.get('run_id')} missing fields {missing}")
            continue
        rid = r["run_id"]
        if rid in run_by_id:
            err(f"duplicate run_id {rid}")
        run_by_id[rid] = r
        phase_counts[r["phase"]] += 1
        status_counts[(r["phase"], r["status"], r["valid"])] += 1
        if r["schema_version"] != "csvbench-v1" or r["batch_id"] != batch_id or r["environment_id"] != env_id:
            err(f"record {rid} batch/env/schema mismatch")
        pair = (r["dataset_id"], r["config_id"])
        if pair not in plan_pairs:
            err(f"record {rid} not in planned cases: {pair}")
        key = (r["phase"], r["repeat_index"], r["dataset_id"], r["config_id"])
        if key in seen_keys:
            err(f"duplicate planned item {key}")
        seen_keys.add(key)
        repeat_map[(r["phase"], r["dataset_id"], r["config_id"])].add(r["repeat_index"])
        d = datasets.get(r["dataset_id"])
        c = configs.get(r["config_id"])
        if not d or not c:
            err(f"record {rid} unknown dataset/config")
            continue
        for fld in ("file_sha256", "file_size_bytes", "data_type"):
            if r[fld] != d[fld]:
                err(f"record {rid} {fld} mismatch manifest")
        for fld in ("method", "mode", "threads_requested", "chunk_rows"):
            if r[fld] != c[fld]:
                err(f"record {rid} {fld} mismatch config")
        # expected statuses
        is_unsupported = (c["method"] == "A" and d["data_type"] in ("quoted", "multiline"))
        if is_unsupported:
            unsupported_records.append(r)
            if r["status"] != "unsupported" or r["valid"] is not False:
                err(f"record {rid}: A on {d['data_type']} should be unsupported")
            if not r["error"] or r["error"].get("code") != "E_UNSUPPORTED_FORMAT":
                err(f"record {rid}: expected E_UNSUPPORTED_FORMAT")
            for fld in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes", "row_count",
                        "column_count", "sum", "min", "max", "mean"):
                if r[fld] is not None:
                    err(f"record {rid}: unsupported record has non-null {fld}")
        else:
            if r["status"] != "ok" or r["valid"] is not True or r["error"] is not None:
                unexpected_failures.append((rid, r["status"], r["valid"], r["error"]))
                err(f"record {rid}: expected ok+valid, got {r['status']} valid={r['valid']} error={r['error']}")
                continue
            for fld in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes"):
                if not isinstance(r[fld], (int, float)) or r[fld] is None or r[fld] < 0:
                    err(f"record {rid}: bad {fld}={r[fld]}")
            if not (r["elapsed_ms"] > 0 and r["total_ms"] > 0 and r["peak_ws_bytes"] > 0):
                err(f"record {rid}: non-positive timing/peak")
            ans = d["standard_answer"]
            for fld in ("row_count", "column_count", "sum", "min", "max"):
                if r[fld] != ans[fld]:
                    err(f"record {rid}: {fld} actual {r[fld]} != expected {ans[fld]}")
            if ans["mean"] is None:
                if r["mean"] is not None:
                    err(f"record {rid}: mean should be null")
            else:
                if r["mean"] is None:
                    err(f"record {rid}: mean missing")
                else:
                    diff = abs(r["mean"] - ans["mean"])
                    tol = 1e-9 * max(1.0, abs(r["mean"]), abs(ans["mean"]))
                    if not (diff <= 1e-9 or diff <= tol):
                        err(f"record {rid}: mean diff {diff}")
            # threads_actual expectations for this build/config
            if c["method"] in ("A", "B", "D"):
                if r["threads_actual"] != 1:
                    err(f"record {rid}: threads_actual {r['threads_actual']} != 1 for {c['method']}")
            elif c["method"] in ("C", "E", "F"):
                if r["threads_actual"] is not None:
                    err(f"record {rid}: threads_actual should be null for {c['config_id']} in this build, got {r['threads_actual']}")
    # per-case repeat coverage
    for (dsid, cid) in plan_pairs:
        for phase, n in (("warmup", 3), ("formal", 5)):
            got = repeat_map.get((phase, dsid, cid), set())
            if got != set(range(1, n + 1)):
                err(f"case {dsid}/{cid} phase {phase} repeat indices {sorted(got)} != 1..{n}")
    if phase_counts != Counter({"warmup": 144, "formal": 240}):
        err(f"phase counts wrong: {phase_counts}")
    expected_unsupported = 16
    if len(unsupported_records) != expected_unsupported:
        err(f"expected {expected_unsupported} unsupported records, got {len(unsupported_records)}")
    if unexpected_failures:
        err(f"{len(unexpected_failures)} unexpected non-ok records")

    # checks.csv
    checks = []
    with open(res_dir / "checks.csv", "r", encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != CHECK_COLS:
            err(f"checks.csv header mismatch: {rd.fieldnames}")
        for row in rd:
            checks.append(row)
    run_checks = [c for c in checks if c["check_scope"] == "run"]
    binding_checks = [c for c in checks if c["check_scope"] == "binding"]
    if len(checks) != 384 + 48:
        err(f"expected 432 check rows, got {len(checks)}")
    if len(run_checks) != 384 or len(binding_checks) != 48:
        err(f"check scope counts run={len(run_checks)} binding={len(binding_checks)}")
    check_ids = set()
    for c in checks:
        if c["check_id"] in check_ids:
            err(f"duplicate check_id {c['check_id']}")
        check_ids.add(c["check_id"])
        if c["batch_id"] != batch_id or c["environment_id"] != env_id:
            err(f"check {c['check_id']} batch/env/phase mismatch")
        if c["check_scope"] == "binding" and c["phase"] != "formal":
            err(f"binding check {c['check_id']} phase {c['phase']} != formal")
        if c["check_scope"] == "run" and c["phase"] not in ("warmup", "formal"):
            err(f"run check {c['check_id']} phase {c['phase']} invalid")
    run_check_by_run = {}
    for c in run_checks:
        if c["check_type"] != "light":
            err(f"run check {c['check_id']} type {c['check_type']}")
        if c["run_id"] in run_check_by_run:
            err(f"duplicate run check for {c['run_id']}")
        run_check_by_run[c["run_id"]] = c
    for r in runs:
        rid = r["run_id"]
        c = run_check_by_run.get(rid)
        if not c:
            err(f"missing run check for {rid}")
            continue
        if r["check_id"] != c["check_id"]:
            err(f"record {rid} check_id mismatch")
        for fld_r, fld_c in (("phase", "phase"), ("dataset_id", "dataset_id"), ("file_sha256", "file_sha256"), ("method", "method"),
                             ("config_id", "config_id"), ("status", "result"), ("valid", "valid"),
                             ("row_count", "actual_row_count"), ("column_count", "actual_column_count"),
                             ("sum", "actual_sum"), ("min", "actual_min"), ("max", "actual_max"),
                             ("mean", "actual_mean")):
            rv = r[fld_r]
            cv = c[fld_c]
            if isinstance(rv, bool):
                rvs = "true" if rv else "false"
                if cv != rvs:
                    err(f"check {rid} {fld_c} {cv!r} != {rvs!r}")
            elif rv is None:
                if cv not in ("", None):
                    err(f"check {rid} {fld_c} should be blank, got {cv!r}")
            elif isinstance(rv, float):
                if cv == "" or abs(float(cv) - rv) > 1e-6:
                    err(f"check {rid} {fld_c} {cv!r} != {rv!r}")
            else:
                if str(rv) != cv:
                    err(f"check {rid} {fld_c} {cv!r} != {rv!r}")
        # expected fields present from manifest
        ans = datasets[r["dataset_id"]]["standard_answer"]
        for fld, key in (("expected_row_count", "row_count"), ("expected_column_count", "column_count"),
                         ("expected_sum", "sum"), ("expected_min", "min"), ("expected_max", "max")):
            if str(ans[key]) != c[fld]:
                err(f"check {rid} {fld} mismatch")
        if c["expected_content_sha256"] != "" or c["actual_content_sha256"] != "":
            err(f"light check {rid} should have blank hash columns")
        if c["result"] != r["status"]:
            err(f"check {rid} result mismatch")
        if r["status"] == "unsupported":
            if c["valid"] != "false" or c["error_code"] != "E_UNSUPPORTED_FORMAT":
                err(f"check {rid} unsupported fields wrong")
            for fld in ("actual_row_count", "actual_column_count", "actual_sum", "actual_min", "actual_max", "actual_mean"):
                if c[fld] != "":
                    err(f"check {rid} unsupported actual {fld} not blank")
        elif r["status"] == "ok":
            if c["valid"] != "true" or c["error_code"] != "":
                err(f"check {rid} ok fields wrong")
    binding_by_key = {}
    for c in binding_checks:
        if c["check_type"] != "full" or c["run_id"] != "" or c["result"] != "ok" or c["valid"] != "true":
            err(f"binding check {c['check_id']} fields wrong")
        key = (c["dataset_id"], c["file_sha256"], c["method"], c["config_id"], c["batch_id"], c["environment_id"])
        if key in binding_by_key:
            err(f"duplicate binding check for {key}")
        binding_by_key[key] = c
        d = datasets.get(c["dataset_id"])
        if not d:
            err(f"binding check unknown dataset {c['dataset_id']}")
            continue
        ans = d["standard_answer"]
        if c["actual_content_sha256"] != ans["content_sha256"] or c["expected_content_sha256"] != ans["content_sha256"]:
            err(f"binding check {c['check_id']} content sha mismatch")
        for fld, key2 in (("actual_row_count", "row_count"), ("actual_column_count", "column_count"),
                          ("actual_sum", "sum"), ("actual_min", "min"), ("actual_max", "max")):
            if str(ans[key2]) != c[fld] or c[fld] != c["expected_" + key2]:
                err(f"binding check {c['check_id']} {fld} mismatch")
    for (dsid, cid) in plan_pairs:
        d = datasets[dsid]
        key = (dsid, d["file_sha256"], configs[cid]["method"], cid, batch_id, env_id)
        if key not in binding_by_key:
            err(f"missing binding full check for case {dsid}/{cid}")

    # summary.csv
    summaries = []
    with open(res_dir / "summary.csv", "r", encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != SUMMARY_COLS:
            err(f"summary.csv header mismatch: {rd.fieldnames}")
        for row in rd:
            summaries.append(row)
    if len(summaries) != 96:
        err(f"expected 96 summary groups, got {len(summaries)}")
    groups = defaultdict(list)
    for r in runs:
        gk = (r["batch_id"], r["environment_id"], r["dataset_id"], r["file_sha256"], r["method"],
              r["config_id"], r["mode"], r["threads_requested"], r["chunk_rows"], r["phase"])
        groups[gk].append(r)
    summary_by_key = {}
    for s in summaries:
        gk = (s["batch_id"], s["environment_id"], s["dataset_id"], s["file_sha256"], s["method"],
              s["config_id"], s["mode"], int(s["threads_requested"]) if s["threads_requested"] != "" else None,
              int(s["chunk_rows"]) if s["chunk_rows"] != "" else None, s["phase"])
        if gk in summary_by_key:
            err(f"duplicate summary key {gk}")
        summary_by_key[gk] = s
    complete_formal = 0
    for gk, recs in groups.items():
        s = summary_by_key.get(gk)
        if not s:
            err(f"missing summary group {gk}")
            continue
        valid_recs = [r for r in recs if r["status"] == "ok" and r["valid"] is True]
        n_valid = len(valid_recs)
        n_failed = len(recs) - n_valid
        want_complete = (n_valid == 5)
        if int(s["n_valid"]) != n_valid or int(s["n_failed"]) != n_failed:
            err(f"summary {gk} n_valid/n_failed mismatch")
        if s["complete"] != ("true" if want_complete else "false"):
            err(f"summary {gk} complete flag mismatch")
        want_ids = "|".join(r["run_id"] for r in recs)
        if s["run_ids"] != want_ids:
            err(f"summary {gk} run_ids mismatch")
        # threads_actual_values
        acts = sorted({r["threads_actual"] for r in recs if r["threads_actual"] is not None})
        want_acts = "|".join(str(x) for x in acts)
        if s["threads_actual_values"] != want_acts:
            err(f"summary {gk} threads_actual_values mismatch: {s['threads_actual_values']!r} vs {want_acts!r}")
        stat_cols = ["elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3", "total_ms_median",
                     "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median"]
        if not want_complete:
            for col in stat_cols:
                if s[col] != "":
                    err(f"summary {gk} incomplete but {col} not blank")
            continue
        if gk[-1] == "formal":
            complete_formal += 1
        el = sorted(r["elapsed_ms"] for r in valid_recs)
        tot = sorted(r["total_ms"] for r in valid_recs)
        thr = sorted(r["file_size_bytes"] / 1e6 / (r["elapsed_ms"] / 1000.0) for r in valid_recs)
        peak = sorted(r["peak_ws_bytes"] for r in valid_recs)
        ratio = sorted(r["peak_ws_bytes"] / r["file_size_bytes"] for r in valid_recs)
        expect = {
            "elapsed_ms_q1": el[1], "elapsed_ms_median": el[2], "elapsed_ms_q3": el[3],
            "total_ms_median": tot[2], "throughput_MBps_median": thr[2],
            "peak_MB_median": peak[2] / 1e6, "peak_MB_max": peak[4] / 1e6,
            "memory_ratio_median": ratio[2],
        }
        for col, val in expect.items():
            got = num(s[col])
            if got is None:
                err(f"summary {gk} {col} blank but should have value {val}")
            elif abs(got - val) > 2e-6 * max(1.0, abs(val)) and abs(got - val) > 2e-6:
                err(f"summary {gk} {col} got {got} expected {val}")
        # qualification: binding full exists
        key = (gk[2], gk[3], gk[4], gk[5], gk[0], gk[1])
        if key not in binding_by_key:
            err(f"complete group {gk} lacks binding full check")
    if complete_formal != 46:
        err(f"expected 46 complete formal groups, got {complete_formal}")

    # events
    events_path = fdir / "evidence" / "events.jsonl"
    ev_counts = Counter()
    ev_run_events = defaultdict(list)
    if not events_path.exists():
        err("missing events.jsonl")
    else:
        with open(events_path, "r", encoding="utf-8") as f:
            for ln, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    e = json.loads(line)
                except Exception as ex:
                    err(f"event line {ln} invalid JSON: {ex}")
                    continue
                for k in ("run_id", "event", "method"):
                    if k not in e:
                        err(f"event line {ln} missing {k}")
                ev_counts[e.get("event")] += 1
                ev_run_events[e.get("run_id")].append(e.get("event"))
    if ev_counts.get("started") != 384 or ev_counts.get("finished") != 384:
        err(f"event counts wrong: {dict(ev_counts)}")
    if ev_counts.get("error") != expected_unsupported:
        err(f"expected {expected_unsupported} error events, got {ev_counts.get('error')}")
    for rid in run_by_id:
        if ev_run_events.get(rid) != ["started", "finished"] and not (
                run_by_id[rid]["status"] == "unsupported" and ev_run_events.get(rid) == ["started", "error", "finished"]):
            err(f"event sequence for {rid} wrong: {ev_run_events.get(rid)}")

    # report
    report = {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "batch_id": batch_id,
        "environment_id": env_id,
        "on_ac": env["power"]["on_ac"],
        "exit_code": result.get("exit_code"),
        "wall_s": result.get("wall_s"),
        "min_free_gb": result.get("min_free_gb"),
        "max_free_drop_gb": result.get("max_free_drop_gb"),
        "records_total": len(runs),
        "phase_counts": dict(phase_counts),
        "status_counts": {f"{k[0]}|{k[1]}|{str(k[2]).lower()}": v for k, v in status_counts.items()},
        "unsupported_count": len(unsupported_records),
        "unexpected_failures": unexpected_failures,
        "checks_total": len(checks),
        "run_checks": len(run_checks),
        "binding_checks": len(binding_checks),
        "summary_groups": len(summaries),
        "complete_formal_groups": complete_formal,
        "event_counts": dict(ev_counts),
        "raw_files": raw_files,
        "datasets": {k: {"file_size_bytes": v["file_size_bytes"], "file_sha256": v["file_sha256"],
                         "row_count": v["row_count"], "data_type": v["data_type"]}
                     for k, v in datasets.items()},
    }
    (outdir / "formal_verification.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                                      encoding="utf-8", newline="\n")
    lines = [
        "# 第 5 步 · 正式批次独立核对报告",
        "",
        f"- 批次：`{batch_id}`；环境：`{env_id}`；接电：`{env['power']['on_ac']}`",
        f"- 结果：**{'PASS' if not errors else 'FAIL'}**（错误 {len(errors)} 项）",
        f"- 原始记录 {len(runs)} 条（预热 {phase_counts.get('warmup', 0)}、正式 {phase_counts.get('formal', 0)}），"
        f"`unsupported` {len(unsupported_records)} 条（均为 A 对 quoted/multiline 的协议边界），其余 {len(runs)-len(unsupported_records)} 条全部 ok+valid。",
        f"- `checks.csv` {len(checks)} 行（run light {len(run_checks)}、binding full {len(binding_checks)}）；"
        f"`summary.csv` {len(summaries)} 组（正式完整组 {complete_formal} 组，均为 5 次有效）。",
        f"- 采集墙钟 {result.get('wall_s')} 秒；可用内存最低 {result.get('min_free_gb')} GB（最大下降 {result.get('max_free_drop_gb')} GB）；"
        f"运行期间接电：{result.get('on_ac_throughout')}；进程退出码 {result.get('exit_code')}（1 因预期 unsupported）。",
        "",
        "## 文件指纹",
        "",
    ]
    for name, info in raw_files.items():
        lines.append(f"- `{name}`：{info['bytes']} 字节，SHA-256 `{info['sha256']}`")
    if errors:
        lines += ["", "## 错误明细", ""] + [f"- {e}" for e in errors[:100]]
    (outdir / "formal_verification.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"pass": len(errors) == 0, "errors": len(errors), "records": len(runs),
                      "unsupported": len(unsupported_records), "complete_formal_groups": complete_formal},
                     ensure_ascii=False))
    if errors:
        for e in errors[:20]:
            print("ERR", e)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
