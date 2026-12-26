#!/usr/bin/env python3
"""Independent verification of the four supplementary FORMAL batches (stage 5.5).

Read-only on the batch dirs. Recomputes counts, medians/quantiles (type 7), throughput,
peak, memory ratio, checks linkage, full-verify hashes, and confirms old batch untouched.
"""
import argparse, csv, hashlib, json, math, os, statistics, sys
from collections import defaultdict
from pathlib import Path

OLD_RUNS = Path(r"D:\csvbench_work\formal_20261221\results\formal_20261221_a\runs.jsonl")
OLD_RUNS_SHA = "0274f2475b22d205961c4862dd99e3622fdb6498bb795d9a056f6bc69f6f59d0"
MANIFEST = Path(r"D:\csvbench_work\supp_20261221\data\manifest.json")
ROOT = Path(r"D:\csvbench_work\supp_20261221\formal")

RUN_KEYS = {"schema_version", "batch_id", "run_id", "phase", "repeat_index", "environment_id", "dataset_id",
            "file_sha256", "file_size_bytes", "data_type", "method", "config_id", "mode", "threads_requested",
            "threads_actual", "chunk_rows", "elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes",
            "row_count", "column_count", "sum", "min", "max", "mean", "check_id", "status", "valid", "error"}
NUM_FIELDS = ["elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes", "row_count", "column_count", "sum", "min", "max", "mean"]


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def q7(sorted_vals, p):
    """Linear interpolation between closest ranks (R type 7 / numpy default)."""
    n = len(sorted_vals)
    if n == 0:
        return None
    h = (n - 1) * p
    lo = int(math.floor(h)); hi = int(math.ceil(h))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (h - lo) * (sorted_vals[hi] - sorted_vals[lo])


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def verify_batch(batch_dir: Path, manifest_ds: dict, errors: list, info: dict):
    batch_dir = Path(batch_dir)
    bid = batch_dir.name
    nested = (batch_dir / "results" / bid).is_dir()
    res = (batch_dir / "results" / bid) if nested else batch_dir
    plan_file = (batch_dir / "plan.json") if (batch_dir / "plan.json").exists() else (res / "batch_plan.json")
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    env = json.loads((res / "environment.json").read_text(encoding="utf-8"))
    runs = [json.loads(l) for l in (res / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    checks = list(csv.DictReader((res / "checks.csv").open(encoding="utf-8", newline="")))
    dchecks = list(csv.DictReader((res / "dataset_checks.csv").open(encoding="utf-8", newline="")))
    summary = list(csv.DictReader((res / "summary.csv").open(encoding="utf-8", newline="")))
    mfull = json.loads((res / "method_full_checks.json").read_text(encoding="utf-8"))

    def err(msg):
        errors.append(f"[{bid}] {msg}")

    # plan / env
    if plan["phase"] != "formal" or plan["batch_id"] != bid or plan["sample_only"] is not False:
        err("plan phase/batch_id/sample_only wrong")
    if env["environment_id"] != plan.get("environment_id") and plan.get("environment_id") != "auto":
        err("environment_id mismatch in plan")
    if env.get("power", {}).get("on_ac") is not True:
        err("environment power.on_ac is not true")
    if env.get("build", {}).get("core_version") != "0.3.0-audit":
        err("core_version not 0.3.0-audit: " + str(env.get("build", {}).get("core_version")))
    if env.get("sample_only") is not False:
        err("environment sample_only not false")
    eid = env["environment_id"]
    R = int(plan["runs_per_config"]); W = int(plan["warmup_per_config"])
    configs = {c["config_id"]: c for c in plan["configs"]}
    cases = []
    for c in plan["cases"]:
        for cid in c["config_ids"]:
            cases.append((c["dataset_id"], cid))
    expected_keys = set()
    for d, cid in cases:
        for i in range(1, W + 1):
            expected_keys.add((d, cid, "warmup", i))
        for i in range(1, R + 1):
            expected_keys.add((d, cid, "formal", i))
    if len(expected_keys) != len(cases) * (R + W):
        err("plan duplicate case key")
    if len(runs) != len(expected_keys):
        err(f"run count {len(runs)} != expected {len(expected_keys)}")

    seen = set(); run_by_id = {}; ok_count = 0
    for r in runs:
        rid = r.get("run_id", "?")
        if set(r.keys()) != RUN_KEYS:
            err(f"run {rid} key set differs: missing={RUN_KEYS - set(r.keys())} extra={set(r.keys()) - RUN_KEYS}")
        if r.get("schema_version") != "csvbench-v1" or r.get("batch_id") != bid or r.get("environment_id") != eid:
            err(f"run {rid} schema/batch/env mismatch")
        key = (r["dataset_id"], r["config_id"], r["phase"], r["repeat_index"])
        if key in seen:
            err(f"duplicate run key {key}")
        seen.add(key)
        if key not in expected_keys:
            err(f"unexpected run key {key}")
        run_by_id[rid] = r
        cfg = configs.get(r["config_id"])
        if not cfg:
            err(f"run {rid} unknown config"); continue
        if (r["method"], r["mode"]) != (cfg["method"], cfg["mode"]):
            err(f"run {rid} method/mode differs from plan config")
        if r["threads_requested"] != cfg["threads_requested"] or r["chunk_rows"] != cfg["chunk_rows"]:
            err(f"run {rid} threads/chunk differs from plan config")
        mds = manifest_ds[r["dataset_id"]]
        ans = mds["standard_answer"]
        if r["file_sha256"] != mds["file_sha256"] or r["file_size_bytes"] != mds["file_size_bytes"]:
            err(f"run {rid} file fingerprint differs from manifest")
        if r["status"] != "ok" or r["valid"] is not True:
            err(f"run {rid} status={r['status']} valid={r['valid']} err={r.get('error')}")
            continue
        ok_count += 1
        for fld in ("row_count", "column_count", "sum", "min", "max"):
            if r[fld] != ans[fld]:
                err(f"run {rid} {fld}={r[fld]} expected {ans[fld]}")
        if not close(r["mean"], ans["mean"], 1e-9):
            err(f"run {rid} mean={r['mean']} expected {ans['mean']}")
        for fld in NUM_FIELDS:
            if r[fld] is None or (isinstance(r[fld], float) and not math.isfinite(r[fld])):
                err(f"run {rid} numeric field {fld} invalid")
        if not (r["elapsed_ms"] > 0 and r["total_ms"] >= r["elapsed_ms"] > 0):
            err(f"run {rid} elapsed/total invalid: {r['elapsed_ms']}/{r['total_ms']}")
        if not (r["peak_ws_bytes"] > 0 and r["baseline_ws_bytes"] > 0):
            err(f"run {rid} workspace bytes invalid")
        exp_ta = 1 if r["method"] in ("A", "B", "D") else None
        if r["threads_actual"] != exp_ta:
            err(f"run {rid} threads_actual={r['threads_actual']} expected {exp_ta}")
        if r["error"] is not None:
            err(f"run {rid} error not null for ok run")

    # checks.csv
    light_rows = [c for c in checks if c["check_scope"] == "run"]
    bind_rows = [c for c in checks if c["check_scope"] == "binding"]
    if len(light_rows) != len(runs):
        err(f"light check rows {len(light_rows)} != runs {len(runs)}")
    if len(bind_rows) != len(cases):
        err(f"binding check rows {len(bind_rows)} != cases {len(cases)}")
    if len(checks) != len(light_rows) + len(bind_rows):
        err("checks.csv has rows with unexpected check_scope")
    light_by_rid = {c["run_id"]: c for c in light_rows}
    for rid, r in run_by_id.items():
        cl = light_by_rid.get(rid)
        if not cl:
            err(f"no light check row for run {rid}"); continue
        if cl["check_id"] != r["check_id"] or cl["check_type"] != "light" or cl["phase"] != r["phase"]:
            err(f"light check {rid} id/type/phase mismatch")
        for f in ("batch_id", "environment_id", "dataset_id", "file_sha256", "method", "config_id"):
            if cl[f] != r[f]:
                err(f"light check {rid} {f} mismatch")
        if cl["result"] != r["status"] or (cl["valid"] == "true") != r["valid"]:
            err(f"light check {rid} result/valid mismatch")
        if r["status"] == "ok":
            if cl["actual_row_count"] != str(r["row_count"]) or cl["actual_sum"] != str(r["sum"]):
                err(f"light check {rid} actual stats mismatch")
            if cl["actual_content_sha256"] != "" or cl["expected_content_sha256"] != "":
                err(f"light check {rid} hash column rule violated (both must be empty)")
    bind_by_case = {}
    for c in bind_rows:
        bind_by_case[(c["dataset_id"], c["config_id"])] = c
        if c["run_id"] != "" or c["check_type"] != "full" or c["phase"] != "formal":
            err(f"binding check {c['check_id']} run_id/type/phase wrong")
        if c["batch_id"] != bid or c["environment_id"] != eid:
            err(f"binding check {c['check_id']} batch/env mismatch")
    for d, cid in cases:
        bc = bind_by_case.get((d, cid))
        if not bc:
            err(f"missing binding row for {d}/{cid}"); continue
        ans = manifest_ds[d]["standard_answer"]
        if bc["result"] != "ok" or bc["valid"] != "true":
            err(f"binding {d}/{cid} not ok/valid: {bc['result']}/{bc['valid']}")
        if bc["actual_content_sha256"] != ans["content_sha256"] or bc["expected_content_sha256"] != ans["content_sha256"]:
            err(f"binding {d}/{cid} content hash mismatch")
        if bc["actual_row_count"] != str(ans["row_count"]) or bc["actual_sum"] != str(ans["sum"]):
            err(f"binding {d}/{cid} actual stats mismatch")
        if bc["file_sha256"] != manifest_ds[d]["file_sha256"]:
            err(f"binding {d}/{cid} file sha mismatch")
        if bc["method"] != configs[cid]["method"]:
            err(f"binding {d}/{cid} method mismatch")

    # dataset_checks.csv
    ds_ids = sorted({d for d, _ in cases})
    if len(dchecks) != len(ds_ids):
        err(f"dataset_checks rows {len(dchecks)} != datasets {len(ds_ids)}")
    dc_map = {c["dataset_id"]: c for c in dchecks}
    for d in ds_ids:
        dc = dc_map.get(d)
        if not dc:
            err(f"dataset_checks missing {d}"); continue
        ans = manifest_ds[d]["standard_answer"]
        if dc["result"] != "ok" or dc["valid"] != "true":
            err(f"dataset_check {d} not ok/valid")
        if dc["actual_content_sha256"] != ans["content_sha256"] or dc["expected_content_sha256"] != ans["content_sha256"]:
            err(f"dataset_check {d} content hash mismatch")
        if dc["parsed_sum"] != str(ans["sum"]) or dc["parsed_row_count"] != str(ans["row_count"]):
            err(f"dataset_check {d} parsed stats mismatch")

    # method_full_checks.json
    mf_cases = mfull.get("cases", [])
    if len(mf_cases) != len(cases) or mfull.get("batch_id") != bid:
        err(f"method_full_checks batch/count mismatch: {len(mf_cases)} vs {len(cases)}")
    mf_map = {(c["dataset_id"], c["config_id"]): c for c in mf_cases}
    for d, cid in cases:
        mc = mf_map.get((d, cid))
        ans = manifest_ds[d]["standard_answer"]
        if not mc or not mc.get("ok") or not mc.get("computed") or mc.get("unsupported"):
            err(f"method_full {d}/{cid} not ok/computed")
            continue
        if mc["content_sha256"] != ans["content_sha256"] or mc["row_count"] != ans["row_count"] or mc["sum"] != ans["sum"]:
            err(f"method_full {d}/{cid} mismatch")

    # summary.csv independent recompute
    groups = defaultdict(list)
    for r in runs:
        groups[(r["dataset_id"], r["config_id"], r["phase"])].append(r)
    if len(summary) != len(groups):
        err(f"summary groups {len(summary)} != computed groups {len(groups)}")
    smap = {(s["dataset_id"], s["config_id"], s["phase"]): s for s in summary}
    stat_checked = 0
    for (d, cid, ph), recs in groups.items():
        s = smap.get((d, cid, ph))
        if not s:
            err(f"summary missing group {(d, cid, ph)}"); continue
        valid = [r for r in recs if r["status"] == "ok" and r["valid"] is True]
        n_failed = len(recs) - len(valid)
        req = R if ph == "formal" else R  # complete only counts against required R
        complete = (ph == "formal" and len(valid) == R)
        if s["batch_id"] != bid or s["environment_id"] != eid:
            err(f"summary {(d, cid, ph)} batch/env mismatch")
        if int(s["n_valid"]) != len(valid) or int(s["n_failed"]) != n_failed:
            err(f"summary {(d, cid, ph)} n_valid/n_failed mismatch: {s['n_valid']}/{s['n_failed']} vs {len(valid)}/{n_failed}")
        if (s["complete"] == "true") != complete:
            err(f"summary {(d, cid, ph)} complete={s['complete']} expected {complete}")
        if s["file_size_bytes"] != str(manifest_ds[d]["file_size_bytes"]):
            err(f"summary {(d, cid, ph)} file_size mismatch")
        if s["method"] != configs[cid]["method"] or s["mode"] != configs[cid]["mode"]:
            err(f"summary {(d, cid, ph)} method/mode mismatch")
        if not complete:
            for col in ("elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3", "total_ms_median",
                        "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median"):
                if s[col] != "":
                    err(f"summary {(d, cid, ph)} incomplete but {col}={s[col]}")
            continue
        ids = s["run_ids"].split("|")
        if sorted(ids) != sorted(r["run_id"] for r in valid):
            err(f"summary {(d, cid, ph)} run_ids mismatch")
        tvals = sorted({r["threads_actual"] for r in valid if r["threads_actual"] is not None})
        if s["threads_actual_values"] != ";".join(str(x) for x in tvals) and s["threads_actual_values"] != "|".join(str(x) for x in tvals):
            err(f"summary {(d, cid, ph)} threads_actual_values={s['threads_actual_values']} expected {tvals}")
        el = sorted(r["elapsed_ms"] for r in valid)
        tot = sorted(r["total_ms"] for r in valid)
        thr = sorted(manifest_ds[d]["file_size_bytes"] / 1e6 / (r["elapsed_ms"] / 1000.0) for r in valid)
        pk = sorted(r["peak_ws_bytes"] for r in valid)
        rat = sorted(r["peak_ws_bytes"] / manifest_ds[d]["file_size_bytes"] for r in valid)
        exp = {
            "elapsed_ms_q1": q7(el, 0.25), "elapsed_ms_median": q7(el, 0.5), "elapsed_ms_q3": q7(el, 0.75),
            "total_ms_median": statistics.median(tot), "throughput_MBps_median": statistics.median(thr),
            "peak_MB_median": statistics.median(pk) / 1e6, "peak_MB_max": max(pk) / 1e6,
            "memory_ratio_median": statistics.median(rat),
        }
        for k, v in exp.items():
            got = float(s[k])
            if not close(got, v, 2e-6):
                err(f"summary {(d, cid, ph)} {k}={got} expected {v}")
        stat_checked += 1
    # thread evidence
    te_path = res / "thread_evidence.jsonl"
    te_count = 0
    te_extra = {}
    if plan.get("thread_evidence"):
        if not te_path.exists():
            err("thread_evidence.jsonl missing for thread batch")
        else:
            te = [json.loads(l) for l in te_path.read_text(encoding="utf-8").splitlines() if l.strip()]
            te_count = len(te)
            if te_count != len(runs):
                err(f"thread_evidence count {te_count} != runs {len(runs)}")
            te_ids = {e["run_id"] for e in te}
            if te_ids != set(run_by_id.keys()):
                err("thread_evidence run_ids do not match runs")
            for e in te:
                r = run_by_id.get(e["run_id"])
                if not r:
                    continue
                if e["batch_id"] != bid or e["dataset_id"] != r["dataset_id"] or e["config_id"] != r["config_id"] \
                        or e["phase"] != r["phase"] or e["repeat_index"] != r["repeat_index"]:
                    err(f"thread_evidence {e['run_id']} metadata mismatch")
                cid_cfg = configs[r["config_id"]]
                n = cid_cfg["threads_requested"]
                if r["method"] == "B":
                    if e.get("observed_extra_threads_max") != 0:
                        err(f"thread_evidence B run {e['run_id']} extra threads {e.get('observed_extra_threads_max')} != 0")
                    if e.get("library_threading_enabled") not in (0, None):
                        err(f"thread_evidence B run {e['run_id']} threading enabled={e.get('library_threading_enabled')}")
                elif r["method"] == "C":
                    exp_extra = 1 if n == 1 else n + 1
                    if e.get("observed_extra_threads_max") != exp_extra:
                        err(f"thread_evidence C run {e['run_id']} extra={e.get('observed_extra_threads_max')} expected {exp_extra}")
                    if e.get("library_chunk_size") != 20000000:
                        err(f"thread_evidence C run {e['run_id']} chunk_size={e.get('library_chunk_size')}")
                    if e.get("library_parse_worker_count") != n:
                        err(f"thread_evidence C run {e['run_id']} parse_worker_count={e.get('library_parse_worker_count')} != {n}")
                    if e.get("threads_actual_recorded") is not None:
                        err(f"thread_evidence C run {e['run_id']} threads_actual_recorded not null")
                key = (r["dataset_id"], r["method"], r["config_id"])
                te_extra.setdefault(key, []).append((e.get("observed_extra_threads_max"), e.get("observed_active_extra_threads"),
                                                     e.get("observed_os_threads_max"), e.get("library_speculative_chunks")))
    # backup integrity (source layout only; packaged flat layout has no raw_backup)
    bak = batch_dir / "raw_backup"
    backup_ok = True
    if bak.exists():
        for f in ("runs.jsonl", "checks.csv", "summary.csv", "environment.json", "batch_plan.json",
                  "dataset_checks.csv", "method_full_checks.json", "thread_evidence.jsonl"):
            a = res / f; b = bak / f
            if a.exists() != b.exists():
                backup_ok = False; err(f"backup presence mismatch {f}")
            elif a.exists() and sha256_file(a) != sha256_file(b):
                backup_ok = False; err(f"backup hash mismatch {f}")
    info[bid] = {
        "batch_id": bid, "environment_id": eid, "core_version": env["build"]["core_version"],
        "on_ac": env["power"]["on_ac"], "records": len(runs), "ok_valid": ok_count,
        "formal": sum(1 for r in runs if r["phase"] == "formal"),
        "warmup": sum(1 for r in runs if r["phase"] == "warmup"),
        "cases": len(cases), "runs_per_config": R, "warmup_per_config": W,
        "checks_rows": len(checks), "light_rows": len(light_rows), "binding_rows": len(bind_rows),
        "datasets": len(ds_ids), "method_full_cases": len(mf_cases),
        "summary_groups": len(summary),
        "complete_formal_groups": sum(1 for s in summary if s["phase"] == "formal" and s["complete"] == "true"),
        "summary_groups_checked": stat_checked,
        "thread_evidence_rows": te_count,
        "thread_extra_max_values": {f"{k[0]}|{k[1]}|{k[2]}": sorted({x[0] for x in v}) for k, v in te_extra.items()},
        "thread_active_range": {f"{k[0]}|{k[1]}|{k[2]}": [min((x[1] or 0) for x in v), max((x[1] or 0) for x in v)] for k, v in te_extra.items()},
        "method_full_min_speculative_chunks": min((c.get("speculative_chunks", 0) or 0) for c in mf_cases) if mf_cases else None,
        "backup_integrity": backup_ok,
        "file_hashes": {f: sha256_file(res / f) for f in ("runs.jsonl", "checks.csv", "summary.csv",
                                                           "environment.json", "batch_plan.json",
                                                           "dataset_checks.csv", "method_full_checks.json")
                        if (res / f).exists()},
        "plan_sha256": sha256_file(plan_file),
        "monitor_summary": json.loads((batch_dir / "monitor_summary.json").read_text(encoding="utf-8"))
        if (batch_dir / "monitor_summary.json").exists() else None,
    }


def main():
    global ROOT, MANIFEST, OLD_RUNS
    ap = argparse.ArgumentParser()
    ap.add_argument("--batches", nargs="+", default=["supp_thread_20261221_b", "supp_stability_20261221_b",
                                                     "supp_large_20261221_b", "supp_pandas_v2_20261221_b"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--batch-root", default=str(ROOT))
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--old-runs", default=str(OLD_RUNS))
    args = ap.parse_args()
    ROOT = Path(args.batch_root); MANIFEST = Path(args.manifest); OLD_RUNS = Path(args.old_runs)
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest_ds = {d["dataset_id"]: d for d in m["datasets"]}
    errors = []; info = {}
    old_sha_before = sha256_file(OLD_RUNS)
    for b in args.batches:
        bd = ROOT / b
        if not bd.exists():
            errors.append(f"[{b}] batch dir missing")
            continue
        verify_batch(bd, manifest_ds, errors, info)
    old_unchanged = sha256_file(OLD_RUNS) == OLD_RUNS_SHA == old_sha_before
    if not old_unchanged:
        errors.append("OLD BATCH runs.jsonl hash changed!")
    result = {"pass": len(errors) == 0, "errors": errors, "old_batch_runs_unchanged": old_unchanged,
              "batches": info}
    (out / "supp_formal_verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"pass": result["pass"], "n_errors": len(errors), "old_batch_unchanged": old_unchanged,
                      "batches": {k: {"env": v["environment_id"], "records": v["records"], "ok": v["ok_valid"],
                                      "checks": v["checks_rows"], "groups": v["summary_groups"],
                                      "complete_formal": v["complete_formal_groups"]} for k, v in info.items()}},
                     ensure_ascii=False))
    for e in errors[:30]:
        print("ERR", e)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
