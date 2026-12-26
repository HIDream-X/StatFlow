#!/usr/bin/env python3
"""CsvBench v1 fixtures format self-check.

用法（在任意目录均可）:
    python fixtures/demo/check_fixtures.py [--out 输出文件.txt]
退出码: 0 = 全部格式自检通过; 1 = 存在不一致。
本脚本只校验收到的 fixtures/demo 示例格式与内部一致性，不是核心程序、不运行正式测量。
"""
import csv
import hashlib
import io
import json
import struct
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
ERRORS = []
CHECKS = 0


def check(cond, msg):
    global CHECKS
    CHECKS += 1
    if not cond:
        ERRORS.append(msg)


def content_sha256(rows):
    h = hashlib.sha256()
    for rec in rows:
        h.update(struct.pack("<Q", len(rec)))
        for field in rec:
            b = field.encode("utf-8")
            h.update(struct.pack("<Q", len(b)))
            h.update(b)
    return h.hexdigest()


def calc_answer(path: Path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        r = csv.reader(f, strict=True)
        header = next(r)
        rows = [row for row in r]
    assert header == ["id", "name", "region", "amount", "note"]
    for row in rows:
        assert len(row) == 5, f"wrong column count: {len(row)}"
    amounts = [int(row[3]) for row in rows]
    s = sum(amounts)
    return {
        "row_count": len(rows), "column_count": 5, "sum": s,
        "min": min(amounts) if amounts else None,
        "max": max(amounts) if amounts else None,
        "mean": (s / len(amounts)) if amounts else None,
        "content_sha256": content_sha256(rows),
    }


def close(a, b, tol=1e-6):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def group_key(r):
    return (r["batch_id"], r["environment_id"], r["dataset_id"], r["file_sha256"], r["data_type"],
            r["file_size_bytes"], r["method"], r["config_id"], r["mode"], r["threads_requested"],
            r["chunk_rows"], r["phase"])


def main():
    out_path = None
    if len(sys.argv) >= 3 and sys.argv[1] == "--out":
        out_path = Path(sys.argv[2])
    lines = []
    def log(s):
        lines.append(s)

    # 1. manifest + datasets
    manifest = json.loads((BASE / "data" / "manifest.json").read_text(encoding="utf-8"))
    check(manifest.get("schema_version") == "csvbench-v1", "manifest schema_version")
    check(manifest.get("sample_only") is True, "manifest sample_only must be true for fixtures")
    ds_by_id = {}
    for d in manifest["datasets"]:
        ds_by_id[d["dataset_id"]] = d
        p = (BASE / "data" / d["path"]).resolve()
        check(p.exists(), f"dataset file exists {d['dataset_id']}")
        if not p.exists():
            continue
        check(p.stat().st_size == d["file_size_bytes"], f"size match {d['dataset_id']}")
        check(hashlib.sha256(p.read_bytes()).hexdigest() == d["file_sha256"], f"sha match {d['dataset_id']}")
        check(d.get("sample_only") is True, f"dataset sample_only {d['dataset_id']}")
        if d.get("standard_answer") is not None:
            ans = calc_answer(p)
            check(ans == d["standard_answer"], f"standard answer matches recompute {d['dataset_id']}")
            check(d["row_count"] == ans["row_count"] and d["column_count"] == ans["column_count"],
                  f"manifest counts {d['dataset_id']}")
    log("[PASS] manifest & dataset files: sha256/size/standard answer/content hash")

    # targeted negative inputs
    for bad_id in ("sample_corrupt_bad_integer",):
        p = (BASE / "data" / ds_by_id[bad_id]["path"]).resolve()
        rows = list(csv.reader(open(p, encoding="utf-8", newline="")))
        ok_int = all(len(r) == 5 and r[3].lstrip("-").isdigit() for r in rows[1:])
        check(not ok_int, "bad integer fixture indeed contains non-integer amount")
    p = (BASE / "data" / ds_by_id["sample_corrupt_unclosed_quote"]["path"]).resolve()
    raised = False
    try:
        list(csv.reader(open(p, encoding="utf-8", newline=""), strict=True))
    except csv.Error:
        raised = True
    check(raised, "unclosed quote fixture raises parse error under strict CSV")
    p = (BASE / "data" / ds_by_id["sample_corrupt_wrong_columns"]["path"]).resolve()
    rows = list(csv.reader(open(p, encoding="utf-8", newline=""), strict=True))
    check(any(len(r) != 5 for r in rows[1:]), "wrong columns fixture has non-5-column record")
    log("[PASS] negative CSV inputs verified: bad integer / unclosed quote / wrong column count")

    # 2. batch plan
    plan = json.loads((BASE / "batch_plan.json").read_text(encoding="utf-8"))
    check(plan["schema_version"] == "csvbench-v1", "plan schema_version")
    check(plan["phase"] == "sample" and plan["batch_id"].startswith("sample_") and plan["sample_only"] is True,
          "plan sample markers")
    cfg_by_id = {}
    for c in plan["configs"]:
        cfg_by_id[c["config_id"]] = c
        t = "na" if c["threads_requested"] is None else str(c["threads_requested"])
        ch = "na" if c["chunk_rows"] is None else str(c["chunk_rows"])
        fp = json.dumps(c["fixed_params"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        key = f"{c['method']}|{c['mode']}|{c['library']}@{c['library_version']}|t={t}|c={ch}|p={fp}"
        check(c["config_key"] == key, f"config_key formula {c['config_id']}")
    check(len(cfg_by_id) == len({c["config_id"] for c in plan["configs"]}), "config_id unique")
    check(len({c["config_key"] for c in plan["configs"]}) == len(plan["configs"]), "config_key unique")
    for case in plan["cases"]:
        check(case["dataset_id"] in ds_by_id, f"plan case dataset known {case['dataset_id']}")
        for cid in case["config_ids"]:
            check(cid in cfg_by_id, f"plan case config known {cid}")
    log("[PASS] batch_plan.json schema/config_key/cases")

    # 3. environment
    env = json.loads((BASE / "results" / "sample_demo_batch_001" / "environment.json").read_text(encoding="utf-8"))
    for k in ("schema_version", "environment_id", "captured_at_utc", "os", "cpu", "memory", "power",
              "compiler", "build", "python", "libraries", "random_seed", "cache_policy", "notes"):
        check(k in env, f"environment field {k}")
    check(env["schema_version"] == "csvbench-v1", "environment schema")
    check(env["sample_only"] is True and env["environment_id"].startswith("sample_"), "environment sample markers")
    check(env["environment_id"] == plan["environment_id"], "environment_id matches plan")
    check(any(l["name"] == "vincentlaucsb/csv-parser" and l["version"] == "5.10.1" for l in env["libraries"]),
          "csv-parser pinned version in environment")
    log("[PASS] environment.json required fields & platform/version pins")

    # 4. runs.jsonl
    results_dir = BASE / "results" / "sample_demo_batch_001"
    required_run_fields = [
        "schema_version", "batch_id", "run_id", "phase", "repeat_index", "environment_id",
        "dataset_id", "file_sha256", "file_size_bytes", "data_type", "method", "config_id",
        "mode", "threads_requested", "threads_actual", "chunk_rows",
        "elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes",
        "row_count", "column_count", "sum", "min", "max", "mean",
        "check_id", "status", "valid", "error",
    ]
    run_lines = [l for l in (results_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    runs = [json.loads(l) for l in run_lines]
    check(len(runs) == 27, "runs count 27")
    run_ids = [r["run_id"] for r in runs]
    check(len(run_ids) == len(set(run_ids)), "run_id unique")
    valid_statuses = {"ok", "unsupported", "mismatch", "failed", "skipped", "unverified"}
    methods = set("ABCDEF")
    for r in runs:
        rid = r.get("run_id", "?")
        check(list(r.keys()) == required_run_fields, f"run field order/set {rid}")
        check(r["schema_version"] == "csvbench-v1", f"run schema {rid}")
        check(r["phase"] == "sample" and r["batch_id"].startswith("sample_"), f"run sample marker {rid}")
        check(r["batch_id"] == plan["batch_id"], f"run batch_id {rid}")
        check(r["method"] in methods, f"run method {rid}")
        check(r["status"] in valid_statuses, f"run status enum {rid}")
        check(isinstance(r["valid"], bool), f"run valid bool {rid}")
        cfg = cfg_by_id.get(r["config_id"])
        check(cfg is not None, f"run config known {rid}")
        if cfg:
            check(r["method"] == cfg["method"] and r["mode"] == cfg["mode"]
                  and r["threads_requested"] == cfg["threads_requested"]
                  and r["chunk_rows"] == cfg["chunk_rows"], f"run config consistency {rid}")
        ds = ds_by_id.get(r["dataset_id"])
        check(ds is not None, f"run dataset known {rid}")
        if ds:
            check(r["file_sha256"] == ds["file_sha256"] and r["file_size_bytes"] == ds["file_size_bytes"]
                  and r["data_type"] == ds["data_type"], f"run file binding {rid}")
        check(r["environment_id"] == env["environment_id"], f"run env id {rid}")
        if r["status"] in ("failed", "unsupported", "skipped"):
            for k in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes",
                      "row_count", "column_count", "sum", "min", "max", "mean"):
                check(r[k] is None, f"null rule {rid}.{k}")
            check(r["error"] is not None and isinstance(r["error"], dict)
                  and set(r["error"].keys()) == {"code", "message"}, f"error object {rid}")
        if r["status"] == "ok":
            for k in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes",
                      "row_count", "column_count", "sum"):
                check(isinstance(r[k], (int, float)) and not isinstance(r[k], bool), f"ok numeric {rid}.{k}")
            if r["row_count"] == 0:
                check(r["sum"] == 0 and r["min"] is None and r["max"] is None and r["mean"] is None,
                      f"empty table rule {rid}")
            else:
                for k in ("min", "max", "mean"):
                    check(isinstance(r[k], (int, float)), f"ok answer present {rid}.{k}")
            check(r["error"] is None, f"ok error null {rid}")
        if r["status"] == "mismatch":
            check(r["valid"] is False and r["error"]["code"] == "E_MISMATCH", f"mismatch rule {rid}")
        check(r["valid"] is False or r["status"] == "ok", f"valid implies ok {rid}")
    log("[PASS] runs.jsonl: 27 records, fields/types/null rules/sample markers/config & file binding")

    # 5. checks.csv
    with open(results_dir / "checks.csv", encoding="utf-8", newline="") as f:
        chk_rows = list(csv.DictReader(f))
    expected_check_cols = [
        "check_id", "check_scope", "batch_id", "environment_id", "phase", "run_id", "dataset_id",
        "file_sha256", "method", "config_id", "check_type",
        "expected_row_count", "expected_column_count", "expected_sum", "expected_min", "expected_max",
        "expected_mean", "expected_content_sha256",
        "actual_row_count", "actual_column_count", "actual_sum", "actual_min", "actual_max",
        "actual_mean", "actual_content_sha256",
        "result", "valid", "error_code", "error_message",
    ]
    with open(results_dir / "checks.csv", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    check(header == expected_check_cols, "checks.csv header")
    checks_by_id = {}
    for c in chk_rows:
        check(c["check_id"] not in checks_by_id, f"check_id unique {c['check_id']}")
        checks_by_id[c["check_id"]] = c
        check(c["phase"] == "sample" and c["batch_id"].startswith("sample_"), f"check sample marker {c['check_id']}")
        check(c["valid"] in ("true", "false"), f"check valid literal {c['check_id']}")
        check(c["check_scope"] in ("run", "binding"), f"check scope {c['check_id']}")
        check(c["check_type"] in ("light", "full"), f"check type {c['check_id']}")
        if c["check_type"] == "light":
            check(c["expected_content_sha256"] == "" and c["actual_content_sha256"] == "",
                  f"light check hash empty {c['check_id']}")
        if c["check_type"] == "full" and c["result"] == "ok":
            check(len(c["expected_content_sha256"]) == 64 and c["expected_content_sha256"] == c["actual_content_sha256"],
                  f"full check hash equal {c['check_id']}")
        check((c["valid"] == "true") == (c["result"] == "ok"), f"check valid iff result ok {c['check_id']}")
        if c["result"] != "ok":
            check(c["error_code"] != "", f"check error_code present {c['check_id']}")
    # every run check linkage
    for r in runs:
        cid = r["check_id"]
        check(cid is not None and cid in checks_by_id, f"run check_id exists {r['run_id']}")
        if cid in checks_by_id:
            c = checks_by_id[cid]
            check(c["check_scope"] == "run" and c["run_id"] == r["run_id"], f"run check linkage {r['run_id']}")
            check(c["method"] == r["method"] and c["config_id"] == r["config_id"], f"run check config {r['run_id']}")
            check(c["result"] == r["status"], f"run check result equals status {r['run_id']}")
            if r["valid"]:
                check(c["valid"] == "true" and c["result"] == "ok", f"valid run check ok {r['run_id']}")
    # binding full checks required
    binding_required = [
        ("sample_plain_simple", "A_native_v1", "ok"),
        ("sample_plain_simple", "B_sync_csvparser_v5.10.1", "ok"),
        ("sample_plain_simple", "D_py3.13.5_csv", "ok"),
        ("sample_plain_simple", "E_pandas3.0.1_full", "ok"),
        ("sample_plain_simple", "F_pandas3.0.1_c2", "ok"),
        ("sample_plain_special", "A_native_v1", "unsupported"),
        ("sample_plain_special", "B_sync_csvparser_v5.10.1", "ok"),
        ("sample_plain_special", "C_par2_csvparser_v5.10.1", "ok"),
        ("sample_header_only", "A_native_v1", "ok"),
        ("sample_header_only", "E_pandas3.0.1_full", "ok"),
    ]
    for ds_id, cid, res in binding_required:
        found = [c for c in chk_rows if c["check_scope"] == "binding" and c["check_type"] == "full"
                 and c["dataset_id"] == ds_id and c["config_id"] == cid and c["run_id"] == ""]
        check(len(found) == 1 and found[0]["result"] == res, f"binding full row {ds_id}/{cid}={res}")
    log("[PASS] checks.csv: header/linkage/null rules/full binding rows")

    # 6. summary.csv recompute
    with open(results_dir / "summary.csv", encoding="utf-8", newline="") as f:
        summary_read = list(csv.DictReader(f))
        header_s = list(summary_read[0].keys()) if summary_read else []
    expected_summary_cols = [
        "batch_id", "environment_id", "dataset_id", "file_sha256", "data_type", "file_size_bytes",
        "method", "config_id", "mode", "threads_requested", "threads_actual_values", "chunk_rows", "phase",
        "n_valid", "n_failed", "complete", "run_ids",
        "elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3", "total_ms_median",
        "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median",
    ]
    with open(results_dir / "summary.csv", encoding="utf-8", newline="") as f:
        header_s = next(csv.reader(f))
    check(header_s == expected_summary_cols, "summary.csv header")
    groups = {}
    order = []
    for r in runs:
        k = group_key(r)
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(r)
    check(len(summary_read) == len(groups) == 11, "summary groups count 11")
    for row, k in zip(summary_read, order):
        tag = f"{k[2]}/{k[7]}"
        check(row["phase"] == "sample" and row["batch_id"].startswith("sample_"), f"summary sample marker {tag}")
        check(row["dataset_id"] == k[2] and row["config_id"] == k[7] and row["method"] == k[6]
              and row["mode"] == k[8], f"summary group key {tag}")
        gr = groups[k]
        valid_runs = [r for r in gr if r["valid"] is True and r["status"] == "ok"]
        check(int(row["n_valid"]) == len(valid_runs), f"n_valid {tag}")
        check(int(row["n_failed"]) == len(gr) - len(valid_runs), f"n_failed {tag}")
        check(row["run_ids"] == "|".join(r["run_id"] for r in gr), f"run_ids order {tag}")
        actuals = sorted({r["threads_actual"] for r in gr if r["threads_actual"] is not None})
        check(row["threads_actual_values"] == "|".join(str(x) for x in actuals), f"threads_actual_values {tag}")
        complete = (len(valid_runs) == 5)
        check((row["complete"] == "true") == complete, f"complete {tag}")
        stat_cols = ["elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3", "total_ms_median",
                     "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median"]
        if not complete:
            check(all(row[c] == "" for c in stat_cols), f"incomplete stats empty {tag}")
        else:
            fsz = int(row["file_size_bytes"])
            es = sorted(r["elapsed_ms"] for r in valid_runs)
            expect = {
                "elapsed_ms_q1": es[1], "elapsed_ms_median": es[2], "elapsed_ms_q3": es[3],
                "total_ms_median": sorted(r["total_ms"] for r in valid_runs)[2],
                "throughput_MBps_median": sorted(fsz / 1_000_000 / (r["elapsed_ms"] / 1000) for r in valid_runs)[2],
                "peak_MB_median": sorted(r["peak_ws_bytes"] for r in valid_runs)[2] / 1_000_000,
                "peak_MB_max": max(r["peak_ws_bytes"] for r in valid_runs) / 1_000_000,
                "memory_ratio_median": sorted(r["peak_ws_bytes"] / fsz for r in valid_runs)[2],
            }
            for c in stat_cols:
                got = float(row[c])
                check(close(got, expect[c]), f"summary stat {tag}.{c}: got {got} expect {expect[c]}")
    complete_count = sum(1 for r in summary_read if r["complete"] == "true")
    check(complete_count == 4, "complete groups count 4")
    check(any(r["threads_actual_values"] == "" for r in summary_read), "missing thread fixture represented with empty")
    log("[PASS] summary.csv: 11 groups, counts/complete/quartiles/medians/throughput/peak/memory ratio recomputed (4 complete)")

    # 7. empty summary
    empty_path = BASE / "results" / "sample_empty_batch" / "summary.csv"
    with open(empty_path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    check(len(rows) == 1 and rows[0] == expected_summary_cols, "empty summary header only")
    log("[PASS] empty summary fixture: header only, zero rows -> no qualifying result")

    # 8. events
    ev_lines = [l for l in (results_dir / "events.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    events = [json.loads(l) for l in ev_lines]
    ev_ids = []
    for e in events:
        for k in ("run_id", "event", "method"):
            check(k in e and e[k] is not None, f"event required key {k}")
        check(e["event"] in ("started", "progress", "finished", "error"), f"event enum {e['event']}")
        check(e["method"] in ("A", "B", "C", "D", "E", "F", "ALL"), f"event method {e['method']}")
        check(e.get("schema_version") == "csvbench-v1", "event schema")
        check(e.get("phase") == "sample" and e.get("batch_id", "").startswith("sample_"), "event sample marker")
        if e["event"] == "progress":
            check(e.get("stage") in ("open", "parse", "stats", "verify", "write"), "progress stage enum")
        if e["event"] == "error":
            check(e.get("error_code"), "error event has error_code")
        if e["run_id"] not in ev_ids:
            ev_ids.append(e["run_id"])
    for rid in ("sample_B_special_001", "sample_A_special_001", "sample_B_corrupt_badint_001"):
        seq = [e["event"] for e in events if e["run_id"] == rid]
        check(seq[0] == "started" and seq[-1] == "finished", f"event sequence boundaries {rid}")
        if rid != "sample_B_special_001":
            check("error" in seq, f"error event present {rid}")
    for rid in ev_ids:
        run = next((r for r in runs if r["run_id"] == rid), None)
        check(run is not None and run["method"] == next(e["method"] for e in events if e["run_id"] == rid),
              f"event run exists & method matches {rid}")
    log("[PASS] events.jsonl: required keys, enums, started/progress/finished/error sequences")

    # 9. unknown version negative fixtures
    unknown_plan = json.loads((BASE / "invalid" / "sample_unknown_version_plan.json").read_text(encoding="utf-8"))
    check(unknown_plan["schema_version"] != "csvbench-v1", "unknown version plan fixture has non-v1 version")
    check(unknown_plan.get("batch_id", "").startswith("sample_"), "unknown version plan sample marker")
    unk_runs = [json.loads(l) for l in (BASE / "invalid" / "sample_unknown_version_runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    check(len(unk_runs) == 1 and unk_runs[0]["schema_version"] != "csvbench-v1", "unknown version run fixture non-v1")
    check(unk_runs[0]["batch_id"].startswith("sample_"), "unknown version run sample marker")
    log("[PASS] negative fixtures: unknown schema_version plan/run ready for rejection tests (exit 5 expected)")

    # 10. no formal leakage
    for r in runs:
        check(r["phase"] != "formal", "no formal phase in sample runs")
    for c in chk_rows:
        check(c["phase"] != "formal", "no formal phase in sample checks")
    for row in summary_read:
        check(row["phase"] == "sample", "no formal phase in sample summary")
    log("[PASS] isolation: all fixture runs/checks/summary are phase=sample, batch_id sample_*")

    log("")
    log(f"RESULT: {'PASS' if not ERRORS else 'FAIL'} ({CHECKS} checks, {len(ERRORS)} errors)")
    for e in ERRORS[:30]:
        log("ERROR: " + e)
    text = "\n".join(lines) + "\n"
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(text, end="")
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8", newline="\n")
    return 0 if not ERRORS else 1


if __name__ == "__main__":
    sys.exit(main())
