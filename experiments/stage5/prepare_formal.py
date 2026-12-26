#!/usr/bin/env python3
"""Stage 5 preparation: build formal datasets, manifest, environment and formal plan.

Does NOT start measurement.  All artifacts live under --formal-dir (default
D:\\csvbench_work\\formal_20261221) in a pure ASCII path.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

PY = r"python"
WS = Path(r"D:\StatFlow")
PILOT_DATA = Path(r"D:\csvbench_work\pilot\data")

TARGET_EXE_SHA256 = "315872b17b5381de42b89d74f842e4fabb9a83a55443bb901d4d9a9ffef4408e"

# dataset_id -> (data_type, rows, source)
DATASETS = [
    ("plain_1mb_30000_20261220", "plain", 30000, "copy"),
    ("plain_10mb_300000_20261220", "plain", 300000, "copy"),
    ("plain_50mb_1500000_20261220", "plain", 1500000, "generate"),
    ("plain_100mb_3000000_20261220", "plain", 3000000, "copy"),
    ("quoted_50mb_1500000_20261220", "quoted", 1500000, "generate"),
    ("multiline_50mb_1500000_20261220", "multiline", 1500000, "generate"),
]

BASE_DTYPE = {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"}


def config_defs():
    def params(chunk=None):
        p = {"dtype": BASE_DTYPE, "engine": "c", "keep_default_na": False}
        if chunk is not None:
            p["chunksize"] = chunk
        return p

    rows = [
        ("A", "A_native_v1", "native_stream", "csvbench-native", "core-0.1.0", 1, None, {"parser": "native_streaming"}),
        ("B", "B_sync_csvparser_v5.10.1", "sync", "vincentlaucsb/csv-parser", "5.10.1", 1, None, {"threading": False}),
        ("C1", "C_par1_csvparser_v5.10.1", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 1, None,
         {"speculative_parallel_min_bytes": 1, "threading": True}),
        ("C2", "C_par2_csvparser_v5.10.1", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 2, None,
         {"speculative_parallel_min_bytes": 1, "threading": True}),
        ("C4", "C_par4_csvparser_v5.10.1", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 4, None,
         {"speculative_parallel_min_bytes": 1, "threading": True}),
        ("C8", "C_par8_csvparser_v5.10.1", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 8, None,
         {"speculative_parallel_min_bytes": 1, "threading": True}),
        ("CA", "C_auto_csvparser_v5.10.1", "parallel_auto", "vincentlaucsb/csv-parser", "5.10.1", 0, None,
         {"speculative_parallel_min_bytes": 1, "threading": True}),
        ("D", "D_py3.13.5_csv", "py_stream", "CPython-stdlib-csv", "3.13.5", 1, None,
         {"encoding": "utf-8", "newline": ""}),
        ("E", "E_pandas3.0.1_full", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, None, params()),
        ("F1k", "F_pandas3.0.1_c1000", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 1000, params(1000)),
        ("F10k", "F_pandas3.0.1_c10000", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 10000, params(10000)),
        ("F50k", "F_pandas3.0.1_c50000", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 50000, params(50000)),
        ("F100k", "F_pandas3.0.1_c100000", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 100000, params(100000)),
        ("F500k", "F_pandas3.0.1_c500000", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 500000, params(500000)),
    ]
    out = {}
    for key, cid, mode, lib, ver, thr, chunk, fp in rows:
        method = key if key in ("A", "B", "D", "E") else key[0]
        t = "na" if thr is None else str(thr)
        ch = "na" if chunk is None else str(chunk)
        key_s = f"{method}|{mode}|{lib}@{ver}|t={t}|c={ch}|p=" + json.dumps(fp, sort_keys=True, separators=(",", ":"))
        out[key] = {
            "config_id": cid, "method": method, "mode": mode, "library": lib, "library_version": ver,
            "threads_requested": thr, "chunk_rows": chunk, "fixed_params": fp, "config_key": key_s,
        }
    return out


def case_spec():
    # 48 cases: (experiment labels, dataset_id, config keys)
    base = ["A", "B", "C2", "D", "E", "F50k"]
    c_extra = ["C1", "C4", "C8", "CA"]
    f_extra = ["F1k", "F10k", "F100k", "F500k"]
    plain = {
        "1": "plain_1mb_30000_20261220",
        "10": "plain_10mb_300000_20261220",
        "50": "plain_50mb_1500000_20261220",
        "100": "plain_100mb_3000000_20261220",
    }
    cases = []
    for size in ("1", "10", "50", "100"):
        for k in base:
            cases.append({"experiments": ["X2", "X3"], "dataset_id": plain[size], "config_key": k})
    for size in ("10", "100"):
        for k in c_extra:
            cases.append({"experiments": ["X4"], "dataset_id": plain[size], "config_key": k})
    for k in f_extra:
        cases.append({"experiments": ["X6"], "dataset_id": plain["100"], "config_key": k})
    for ds in ("quoted_50mb_1500000_20261220", "multiline_50mb_1500000_20261220"):
        for k in base:
            cases.append({"experiments": ["X5"], "dataset_id": ds, "config_key": k})
    return cases


def sha256_file(path, chunk=1024 * 1024):
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            n += len(b)
            h.update(b)
    return h.hexdigest(), n


def run(args, timeout=600, cwd=None):
    t0 = time.time()
    r = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return r, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe")
    ap.add_argument("--formal-dir", default=r"D:\csvbench_work\formal_20261221")
    ap.add_argument("--prepare-only", action="store_true")
    args = ap.parse_args()

    exe = Path(args.exe).resolve()
    fdir = Path(args.formal_dir).resolve()
    data_dir = fdir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    if not exe.exists():
        print("missing exe", exe)
        return 3
    exe_sha, exe_len = sha256_file(exe)
    if exe_sha != TARGET_EXE_SHA256:
        print("exe sha mismatch", exe_sha)
        return 4
    print("exe ok", exe, exe_len, exe_sha)

    # 1. manifest base from pilot (three plain datasets) and copy their files
    pilot_manifest = json.loads((PILOT_DATA / "manifest.json").read_text(encoding="utf-8"))
    pilot_by_id = {d["dataset_id"]: d for d in pilot_manifest["datasets"]}
    manifest_path = data_dir / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"schema_version": "csvbench-v1", "sample_only": False, "datasets": []}
    have = {d["dataset_id"]: d for d in manifest["datasets"]}
    for ds_id, dtype, rows, source in DATASETS:
        if source != "copy":
            continue
        if ds_id not in pilot_by_id:
            print("pilot manifest missing", ds_id)
            return 4
        entry = json.loads(json.dumps(pilot_by_id[ds_id]))
        p = data_dir / entry["path"]
        if not p.exists():
            print("copy", ds_id)
            shutil.copy2(PILOT_DATA / entry["path"], p)
        sha, size = sha256_file(p)
        if sha != entry["file_sha256"] or size != entry["file_size_bytes"]:
            print("copied file mismatch", ds_id, sha, size)
            return 4
        if ds_id not in have:
            manifest["datasets"].append(entry)
            have[ds_id] = entry
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # 2. generate the three new formal datasets (same gen-v1, seed 20261220, 1.5M rows)
    gen_script = WS / "tools" / "generate_data.py"
    for ds_id, dtype, rows, source in DATASETS:
        if source != "generate":
            continue
        entry = have.get(ds_id)
        out_csv = data_dir / f"{ds_id}.csv"
        if entry and out_csv.exists():
            sha, size = sha256_file(out_csv)
            if sha == entry.get("file_sha256") and size == entry.get("file_size_bytes"):
                print("already generated", ds_id, size, sha[:12])
                continue
        r, dt = run([PY, str(gen_script), "--data-type", dtype, "--rows", str(rows), "--seed", "20261220",
                     "--out", str(out_csv), "--manifest", str(manifest_path), "--dataset-id", ds_id], timeout=900)
        print(f"generate {ds_id}: exit={r.returncode} wall={dt:.1f}s {r.stdout.strip()[-300:]}")
        if r.returncode != 0:
            print(r.stderr[-1000:])
            return r.returncode or 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mby = {d["dataset_id"]: d for d in manifest["datasets"]}
    for ds_id, dtype, rows, source in DATASETS:
        if ds_id not in mby:
            print("manifest missing after generation", ds_id)
            return 4
    # normalise order: keep DATASETS order
    manifest["datasets"] = [mby[ds_id] for ds_id, *_ in DATASETS]
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("manifest datasets:", [(d["dataset_id"], d["file_size_bytes"], d["file_sha256"][:12]) for d in manifest["datasets"]])

    # 3. verify each dataset independently with verify-full and verify file hash/size
    verify_log = []
    for d in manifest["datasets"]:
        p = data_dir / d["path"]
        sha, size = sha256_file(p)
        if sha != d["file_sha256"] or size != d["file_size_bytes"]:
            print("final file mismatch", d["dataset_id"])
            return 4
        r, dt = run([str(exe), "verify-full", "--input", str(p), "--manifest", str(manifest_path),
                     "--dataset-id", d["dataset_id"]], timeout=600)
        try:
            v = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception:
            v = {"status": "PARSE_FAIL", "raw": r.stdout[-500:]}
        ok = (r.returncode == 0 and v.get("status") == "ok" and v.get("matches_standard") is True
              and v.get("stats_match") is True and v.get("content_hash_match") is True)
        print(f"verify-full {d['dataset_id']}: exit={r.returncode} ok={ok} wall={dt:.1f}s")
        verify_log.append({"dataset_id": d["dataset_id"], "exit": r.returncode, "ok": ok, "wall_s": round(dt, 2),
                           "result": v})
        if not ok:
            print("verify-full failed", r.stdout[-1000:], r.stderr[-1000:])
            return 4

    # 4. capture formal environment (fresh, must be on AC)
    env_path = fdir / "environment.json"
    if env_path.exists():
        env_path.unlink()
    r, dt = run([str(exe), "environment", "--seed", "20261220", "--out", str(env_path)], timeout=120)
    if r.returncode != 0:
        print("environment failed", r.stderr)
        return r.returncode or 1
    env = json.loads(env_path.read_text(encoding="utf-8"))
    print("environment_id", env["environment_id"], "on_ac", env["power"]["on_ac"], "captured", env["captured_at_utc"])
    if env["power"]["on_ac"] is not True:
        print("REFUSE: not on AC power; plug in and rerun preparation")
        return 4
    if env.get("sample_only") is not False:
        print("bad environment sample_only")
        return 4

    # 5. build formal plan
    configs_map = config_defs()
    cases_spec = case_spec()
    assert len(cases_spec) == 48, len(cases_spec)
    used_keys = []
    for c in cases_spec:
        if c["config_key"] not in used_keys:
            used_keys.append(c["config_key"])
    configs = [configs_map[k] for k in used_keys]
    cases = []
    for i, c in enumerate(cases_spec):
        cases.append({"dataset_id": c["dataset_id"], "config_ids": [configs_map[c["config_key"]]["config_id"]]})
    # group consecutive cases by dataset for readability? Keep explicit list exactly as cases_spec.
    # The core accepts one config per case. Build the plan's datasets list in DATASETS order.
    plan = {
        "schema_version": "csvbench-v1",
        "batch_id": "formal_20261221_a",
        "phase": "formal",
        "sample_only": False,
        "environment_id": env["environment_id"],
        "manifest_file": "data/manifest.json",
        "runs_per_config": 5,
        "warmup_per_config": 3,
        "random_seed": 20261220,
        "timeout_ms": 120000,
        "datasets": [{"dataset_id": ds_id} for ds_id, *_ in DATASETS],
        "configs": configs,
        "cases": cases,
    }
    plan_path = fdir / "formal_plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # 6. summary / sanity checks
    summary = {
        "batch_id": plan["batch_id"],
        "phase": plan["phase"],
        "environment_id": env["environment_id"],
        "environment_captured_at_utc": env["captured_at_utc"],
        "on_ac": env["power"]["on_ac"],
        "datasets": [{"dataset_id": d["dataset_id"], "data_type": d["data_type"],
                      "params": d["params"], "file_size_bytes": d["file_size_bytes"],
                      "file_sha256": d["file_sha256"], "standard_answer": d["standard_answer"]}
                     for d in manifest["datasets"]],
        "configs": configs,
        "cases": [{"case_no": i, "dataset_id": cases[i]["dataset_id"],
                   "config_id": cases[i]["config_ids"][0],
                   "experiments": cases_spec[i]["experiments"]} for i in range(len(cases))],
        "warmup_per_case": plan["warmup_per_config"],
        "formal_per_case": plan["runs_per_config"],
        "total_records": len(cases) * (plan["warmup_per_config"] + plan["runs_per_config"]),
        "verify_full": verify_log,
    }
    (fdir / "formal_plan_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8", newline="\n")
    print("plan written", plan_path, "configs", len(configs), "cases", len(cases),
          "total_records", summary["total_records"])
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
