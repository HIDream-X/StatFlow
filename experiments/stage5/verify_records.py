#!/usr/bin/env python3
"""Portable independent record/check/summary verifier for a CsvBench formal batch.

Reads only the manifest, batch plan, environment, runs.jsonl, checks.csv and summary.csv.
It does NOT need the large raw CSV files (their SHA-256 and sizes are cross-checked
against the manifest and the batch plan).
"""
import argparse
import csv
import json
import sys
from collections import Counter, defaultdict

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
STAT_COLS = ["elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3", "total_ms_median",
             "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median"]


def fnum(s):
    return None if s in ("", None) else float(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--environment", required=True)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--checks", required=True)
    ap.add_argument("--summary", required=True)
    args = ap.parse_args()
    errors = []
    def err(msg):
        errors.append(msg)

    manifest = json.loads(open(args.manifest, encoding="utf-8").read())
    plan = json.loads(open(args.plan, encoding="utf-8").read())
    env = json.loads(open(args.environment, encoding="utf-8").read())
    batch_id = plan["batch_id"]
    env_id = env["environment_id"]
    if plan.get("phase") != "formal" or plan.get("sample_only") is not False:
        err("plan is not formal/non-sample")
    if env_id != plan.get("environment_id"):
        err("environment_id mismatch plan/environment")
    if env.get("power", {}).get("on_ac") is not True:
        err("environment not captured on AC")
    datasets = {d["dataset_id"]: d for d in manifest["datasets"]}
    configs = {c["config_id"]: c for c in plan["configs"]}
    cases = []
    for c in plan["cases"]:
        if len(c["config_ids"]) != 1:
            err("case must reference exactly one config in this batch")
            continue
        cases.append((c["dataset_id"], c["config_ids"][0]))
    if len(set(cases)) != len(cases):
        err("duplicate case pair")

    runs = [json.loads(l) for l in open(args.runs, encoding="utf-8") if l.strip()]
    if len(runs) != len(cases) * (plan["warmup_per_config"] + plan["runs_per_config"]):
        err(f"unexpected run count {len(runs)}")
    seen_ids, seen_keys = set(), set()
    repeat_map = defaultdict(set)
    unsupported = []
    for r in runs:
        rid = r.get("run_id")
        if rid in seen_ids:
            err(f"duplicate run_id {rid}")
        seen_ids.add(rid)
        if r.get("schema_version") != "csvbench-v1" or r.get("batch_id") != batch_id or r.get("environment_id") != env_id:
            err(f"run {rid} batch/env/schema mismatch")
        pair = (r.get("dataset_id"), r.get("config_id"))
        if pair not in set(cases):
            err(f"run {rid} not in planned cases")
        key = (r.get("phase"), r.get("repeat_index"), pair[0], pair[1])
        if key in seen_keys:
            err(f"duplicate planned item {key}")
        seen_keys.add(key)
        repeat_map[(r.get("phase"), pair[0], pair[1])].add(r.get("repeat_index"))
        d, c = datasets.get(pair[0]), configs.get(pair[1])
        if not d or not c:
            err(f"run {rid} unknown dataset/config")
            continue
        if r.get("file_sha256") != d["file_sha256"] or r.get("file_size_bytes") != d["file_size_bytes"] or r.get("data_type") != d["data_type"]:
            err(f"run {rid} dataset fingerprint/type mismatch")
        for fld in ("method", "mode", "threads_requested", "chunk_rows"):
            if r.get(fld) != c[fld]:
                err(f"run {rid} {fld} differs from config")
        is_unsup = c["method"] == "A" and d["data_type"] in ("quoted", "multiline")
        if is_unsup:
            unsupported.append(r)
            if r.get("status") != "unsupported" or r.get("valid") is not False or (r.get("error") or {}).get("code") != "E_UNSUPPORTED_FORMAT":
                err(f"run {rid} should be unsupported/E_UNSUPPORTED_FORMAT")
            for fld in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes", "row_count", "column_count", "sum", "min", "max", "mean"):
                if r.get(fld) is not None:
                    err(f"run {rid} unsupported field {fld} not null")
        else:
            if r.get("status") != "ok" or r.get("valid") is not True or r.get("error") is not None:
                err(f"run {rid} unexpected non-ok: {r.get('status')} valid={r.get('valid')} error={r.get('error')}")
                continue
            ans = d["standard_answer"]
            for fld in ("row_count", "column_count", "sum", "min", "max"):
                if r.get(fld) != ans[fld]:
                    err(f"run {rid} {fld} mismatch expected")
            if ans["mean"] is None:
                if r.get("mean") is not None:
                    err(f"run {rid} mean should be null")
            elif r.get("mean") is None or abs(r["mean"] - ans["mean"]) > max(1e-9, 1e-9 * max(1.0, abs(ans["mean"]))):
                err(f"run {rid} mean mismatch")
            if not (r.get("elapsed_ms", 0) > 0 and r.get("total_ms", 0) > 0 and r.get("peak_ws_bytes", 0) > 0):
                err(f"run {rid} non-positive timing/peak")
    for dsid, cid in cases:
        for phase, n in (("warmup", plan["warmup_per_config"]), ("formal", plan["runs_per_config"])):
            if repeat_map.get((phase, dsid, cid), set()) != set(range(1, n + 1)):
                err(f"case {dsid}/{cid} {phase} repeat coverage wrong")
    if len(unsupported) != 16:
        err(f"expected 16 unsupported records, got {len(unsupported)}")

    # checks.csv
    with open(args.checks, encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != CHECK_COLS:
            err("checks.csv header mismatch")
        checks = list(rd)
    run_checks = [c for c in checks if c["check_scope"] == "run"]
    binding = [c for c in checks if c["check_scope"] == "binding"]
    if len(run_checks) != len(runs) or len(binding) != len(cases):
        err(f"checks counts wrong: total={len(checks)} run={len(run_checks)} binding={len(binding)}")
    rc_by_run = {}
    for c in run_checks:
        if c["run_id"] in rc_by_run:
            err(f"duplicate run check {c['run_id']}")
        rc_by_run[c["run_id"]] = c
    binding_keys = set()
    for c in binding:
        if c["check_type"] != "full" or c["result"] != "ok" or c["valid"] != "true" or c["run_id"] != "":
            err(f"binding check {c['check_id']} bad")
        k = (c["batch_id"], c["environment_id"], c["dataset_id"], c["file_sha256"], c["method"], c["config_id"])
        if k in binding_keys:
            err(f"duplicate binding {k}")
        binding_keys.add(k)
        d = datasets.get(c["dataset_id"])
        if not d:
            err(f"binding unknown dataset {c['dataset_id']}")
        else:
            ans = d["standard_answer"]
            if c["actual_content_sha256"] != ans["content_sha256"] or c["expected_content_sha256"] != ans["content_sha256"]:
                err(f"binding {c['check_id']} content sha mismatch")
            if c["actual_sum"] != str(ans["sum"]) or c["actual_row_count"] != str(ans["row_count"]):
                err(f"binding {c['check_id']} stats mismatch")
    for r in runs:
        rid = r["run_id"]
        c = rc_by_run.get(rid)
        if not c:
            err(f"missing run check for {rid}")
            continue
        if c["check_id"] != r.get("check_id") or c["phase"] != r["phase"] or c["result"] != r["status"]:
            err(f"run check {rid} linkage mismatch")
        if c["valid"] != ("true" if r["valid"] else "false"):
            err(f"run check {rid} valid mismatch")
        ans = datasets[r["dataset_id"]]["standard_answer"]
        if c["expected_sum"] != str(ans["sum"]) or c["expected_row_count"] != str(ans["row_count"]):
            err(f"run check {rid} expected stats mismatch")
        if c["expected_content_sha256"] != "" or c["actual_content_sha256"] != "":
            err(f"light check {rid} should have blank content hashes")
        if r["status"] == "unsupported":
            if c["error_code"] != "E_UNSUPPORTED_FORMAT" or c["actual_sum"] != "":
                err(f"unsupported run check {rid} wrong")
        else:
            if c["error_code"] != "" or c["actual_sum"] != str(r["sum"]):
                err(f"ok run check {rid} wrong")
    # every complete formal group needs binding full
    with open(args.summary, encoding="utf-8", newline="") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != SUMMARY_COLS:
            err("summary.csv header mismatch")
        summaries = list(rd)
    groups = defaultdict(list)
    for r in runs:
        groups[(r["batch_id"], r["environment_id"], r["dataset_id"], r["file_sha256"], r["method"],
                r["config_id"], r["mode"], r["threads_requested"], r["chunk_rows"], r["phase"])].append(r)
    smap = {}
    complete_formal = 0
    for s in summaries:
        k = (s["batch_id"], s["environment_id"], s["dataset_id"], s["file_sha256"], s["method"],
             s["config_id"], s["mode"], int(s["threads_requested"]) if s["threads_requested"] != "" else None,
             int(s["chunk_rows"]) if s["chunk_rows"] != "" else None, s["phase"])
        if k in smap:
            err(f"duplicate summary group {k}")
        smap[k] = s
    for k, recs in groups.items():
        s = smap.get(k)
        if not s:
            err(f"missing summary group {k}")
            continue
        valid = [r for r in recs if r["status"] == "ok" and r["valid"] is True]
        nv, nf = len(valid), len(recs) - len(valid)
        want_complete = nv == 5
        if int(s["n_valid"]) != nv or int(s["n_failed"]) != nf or s["complete"] != ("true" if want_complete else "false"):
            err(f"summary {k} counts/complete mismatch")
        if s["run_ids"] != "|".join(r["run_id"] for r in recs):
            err(f"summary {k} run_ids mismatch")
        acts = sorted({r["threads_actual"] for r in recs if r["threads_actual"] is not None})
        if s["threads_actual_values"] != "|".join(str(x) for x in acts):
            err(f"summary {k} threads_actual_values mismatch")
        if not want_complete:
            for col in STAT_COLS:
                if s[col] != "":
                    err(f"incomplete summary {k} {col} not blank")
            continue
        if k[-1] == "formal":
            complete_formal += 1
            bk = (k[0], k[1], k[2], k[3], k[4], k[5])
            if bk not in binding_keys:
                err(f"complete group {k} lacks binding+full")
        el = sorted(r["elapsed_ms"] for r in valid)
        tot = sorted(r["total_ms"] for r in valid)
        thr = sorted(r["file_size_bytes"] / 1e6 / (r["elapsed_ms"] / 1000.0) for r in valid)
        pk = sorted(r["peak_ws_bytes"] for r in valid)
        ratio = sorted(r["peak_ws_bytes"] / r["file_size_bytes"] for r in valid)
        want = {"elapsed_ms_q1": el[1], "elapsed_ms_median": el[2], "elapsed_ms_q3": el[3],
                "total_ms_median": tot[2], "throughput_MBps_median": thr[2],
                "peak_MB_median": pk[2] / 1e6, "peak_MB_max": pk[4] / 1e6,
                "memory_ratio_median": ratio[2]}
        for col, val in want.items():
            got = fnum(s[col])
            if got is None or abs(got - val) > 2e-6 * max(1.0, abs(val)) + 1e-9:
                err(f"summary {k} {col}: got {got}, expected {val}")
    if len(smap) != len(groups):
        err("summary has extra groups not present in runs")
    print(json.dumps({"pass": not errors, "errors": len(errors), "records": len(runs),
                      "unsupported": len(unsupported), "checks": len(checks),
                      "summary_groups": len(summaries), "complete_formal_groups": complete_formal},
                     ensure_ascii=False))
    for e in errors[:30]:
        print("ERR", e)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
