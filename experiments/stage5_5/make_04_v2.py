#!/usr/bin/env python3
"""Build 04_测试核心与运行环境_v2.zip and reopen-verify in unicode+space path."""
import csv, hashlib, json, shutil, subprocess, sys, zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
EXE = Path(r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe")
STAGE = Path(r"D:\csvbench_work\stage5_5_pkg04\stage")
ZIP = WS / "04_测试核心与运行环境_v2.zip"
REOPEN = Path(r"D:\csvbench_work\stage5_5_reopen04")
LOG = WS / "work" / "stage5_5" / "zip_verify_04_v2.txt"


def cfg(cid, method, mode, lib, ver, thr, chunk, fp):
    t = "na" if thr is None else str(thr); c = "na" if chunk is None else str(chunk)
    return {"config_id": cid, "method": method, "mode": mode, "library": lib, "library_version": ver,
            "threads_requested": thr, "chunk_rows": chunk, "fixed_params": fp,
            "config_key": f"{method}|{mode}|{lib}@{ver}|t={t}|c={c}|p=" + json.dumps(fp, sort_keys=True, separators=(",", ":"))}


def main():
    if STAGE.exists():
        shutil.rmtree(STAGE)
    if REOPEN.exists():
        shutil.rmtree(REOPEN)
    STAGE.mkdir(parents=True)
    files = []

    def add(src, arc):
        files.append((Path(src), arc))

    add(WS / "work" / "stage5_5" / "交接说明_04_v2.md", "交接说明.md")
    add(WS / "work" / "stage5_5" / "运行说明_04_v2.md", "run/运行说明.md")
    add(EXE, "run/CsvBenchCli.exe")
    add(WS / "src" / "python_worker.py", "run/python_worker.py")
    add(WS / "docs" / "protocol.md", "docs/protocol.md")
    fx = WS / "fixtures" / "demo"
    for fn in ("sample_plain_simple.csv", "sample_plain_special.csv", "sample_header_only.csv", "manifest.json"):
        add(fx / "data" / fn, f"sample/data/{fn}")
    add(fx / "results" / "sample_demo_batch_001" / "environment.json", "sample/environment.json")
    add(WS / "work" / "stage5_5" / "预期结果_04_v2.md", "sample/预期结果.md")
    dtype = {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"}
    configs = [
        cfg("A_native_v1", "A", "native_stream", "csvbench-native", "core-0.1.0", 1, None, {"parser": "native_streaming"}),
        cfg("B_sync_csvparser_v5.10.1", "B", "sync", "vincentlaucsb/csv-parser", "5.10.1", 1, None, {"threading": False}),
        cfg("C_par2_buf20m_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 2, None,
            {"chunk_size": 20000000, "speculative_parallel_min_bytes": 1, "threading": True}),
        cfg("D_py3.13.5_csv", "D", "py_stream", "CPython-stdlib-csv", "3.13.5", 1, None, {"encoding": "utf-8", "newline": ""}),
        cfg("E_pandas3.0.1_full_v2", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, None,
            {"dtype": dtype, "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False}),
        cfg("F_pandas3.0.1_c50000_v2", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 50000,
            {"chunksize": 50000, "dtype": dtype, "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False}),
    ]
    sample_plan = {
        "schema_version": "csvbench-v1", "batch_id": "sample_04v2_batch", "phase": "sample",
        "sample_only": True, "environment_id": "auto", "manifest_file": "data/manifest.json",
        "runs_per_config": 1, "warmup_per_config": 0, "random_seed": 20261220, "timeout_ms": 60000,
        "datasets": [{"dataset_id": "sample_plain_simple"}],
        "configs": configs,
        "cases": [{"dataset_id": "sample_plain_simple", "config_ids": [c["config_id"] for c in configs]}],
    }
    tmp_plan = WS / "work" / "stage5_5" / "sample_04v2_batch_plan.json"
    tmp_plan.write_text(json.dumps(sample_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    add(tmp_plan, "sample/sample_batch_plan.json")

    for src, arc in files:
        dst = STAGE / arc
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    if ZIP.exists():
        ZIP.unlink()
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for src, arc in files:
            z.write(STAGE / arc, arcname=arc)
    zsha = hashlib.sha256(ZIP.read_bytes()).hexdigest()
    log = [f"zip: {ZIP.name}", f"zip_size_bytes: {ZIP.stat().st_size}", f"zip_sha256: {zsha}",
           f"exe_size_bytes: {EXE.stat().st_size} exe_sha256: {hashlib.sha256(EXE.read_bytes()).hexdigest()}"]
    with zipfile.ZipFile(ZIP) as z:
        assert z.testzip() is None
        names = z.namelist()
        assert names == [arc for _, arc in files], "entry order/name mismatch"
        for src, arc in files:
            assert hashlib.sha256(src.read_bytes()).hexdigest() == hashlib.sha256(z.read(arc)).hexdigest(), arc
        log.append(f"entries: {len(names)}; entry sha256 match: PASS")
        for src, arc in files:
            if arc.endswith("CsvBenchCli.exe"):
                continue
            try:
                t = src.read_text(encoding="utf-8")
            except Exception:
                continue
            for pat in ("D:\\", "D:/", "C:\\Users", "admin", "Dream/大学", "Dream\\大学"):
                assert pat not in t, f"path leak {pat} in {arc}"
        log.append("path leak scan: PASS")
        for req in ("交接说明.md", "run/运行说明.md", "run/CsvBenchCli.exe", "run/python_worker.py",
                    "sample/data/manifest.json", "sample/sample_batch_plan.json", "sample/预期结果.md",
                    "sample/environment.json", "docs/protocol.md"):
            assert req in names, req
        log.append("required entries: PASS")
        extract = REOPEN / "测试 目录" / "04_测试核心与运行环境"
        z.extractall(extract)
    log.append("extracted_to_unicode_space_path: PASS")

    def run(args, timeout=180):
        r = subprocess.run([str(extract / "run" / "CsvBenchCli.exe")] + args, cwd=str(extract),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return r

    r = run(["--version"])
    assert r.returncode == 0 and "0.3.0-audit" in r.stdout, (r.returncode, r.stdout, r.stderr)
    log.append("reopen --version: PASS " + r.stdout.strip())
    r = run(["list-methods"])
    meths = [json.loads(l)["method"] for l in r.stdout.splitlines() if l.strip()]
    assert r.returncode == 0 and meths == list("ABCDEF"), (r.returncode, meths)
    log.append("reopen list-methods: PASS A,B,C,D,E,F")
    r = run(["verify-full", "--input", r"sample\data\sample_plain_simple.csv",
             "--manifest", r"sample\data\manifest.json", "--dataset-id", "sample_plain_simple"])
    vf = json.loads(r.stdout.strip().splitlines()[-1])
    assert r.returncode == 0 and vf["status"] == "ok" and vf["matches_standard"] is True \
        and vf["actual"]["content_sha256"] == "32592ff14daf026f8b84fab7a9b98ef1a272a33f5dace6c8170ecb5a92153229"
    log.append("reopen verify-full: PASS content_sha256 matches")
    # verify-method A special unsupported + E v2 special ok
    r = run(["verify-method", "--method", "A", "--config-id", "A_native_v1",
             "--input", r"sample\data\sample_plain_special.csv", "--manifest", r"sample\data\manifest.json",
             "--dataset-id", "sample_plain_special"])
    j = json.loads(r.stdout.strip().splitlines()[-1])
    assert r.returncode == 1 and j["status"] == "unsupported" and j["supported"] is False \
        and j["error"]["code"] == "E_UNSUPPORTED_FORMAT", (r.returncode, j)
    log.append("reopen verify-method A special: PASS unsupported/E_UNSUPPORTED_FORMAT exit=1")
    r = run(["verify-method", "--method", "E", "--config-id", "E_pandas3.0.1_full_v2",
             "--input", r"sample\data\sample_plain_special.csv", "--manifest", r"sample\data\manifest.json",
             "--dataset-id", "sample_plain_special"])
    j = json.loads(r.stdout.strip().splitlines()[-1])
    assert r.returncode == 0 and j["status"] == "ok" and j["content_hash_match"] is True and j["stats_match"] is True
    log.append("reopen verify-method E_v2 special: PASS ok hash/stats")
    # run-demo B special ok
    r = run(["run-demo", "--method", "B", "--config-id", "B_sync_csvparser_v5.10.1",
             "--input", r"sample\data\sample_plain_special.csv", "--dataset-id", "sample_plain_special",
             "--manifest", r"sample\data\manifest.json", "--environment", r"sample\environment.json",
             "--out", r"sample\out_B_reopen", "--run-id", "sample_04v2_B_reopen", "--phase", "sample"])
    rec = json.loads((extract / "sample" / "out_B_reopen" / "run.json").read_text(encoding="utf-8"))
    assert r.returncode == 0 and rec["status"] == "ok" and rec["valid"] and rec["sum"] == 15 and rec["mean"] == 5
    log.append("reopen run-demo B special: PASS ok sum=15 mean=5")
    # run-demo A special unsupported
    r = run(["run-demo", "--method", "A", "--config-id", "A_native_v1",
             "--input", r"sample\data\sample_plain_special.csv", "--dataset-id", "sample_plain_special",
             "--manifest", r"sample\data\manifest.json", "--environment", r"sample\environment.json",
             "--out", r"sample\out_A_reopen", "--run-id", "sample_04v2_A_reopen", "--phase", "sample"])
    rec = json.loads((extract / "sample" / "out_A_reopen" / "run.json").read_text(encoding="utf-8"))
    assert r.returncode == 1 and rec["status"] == "unsupported" and rec["valid"] is False \
        and rec["error"]["code"] == "E_UNSUPPORTED_FORMAT" \
        and all(rec[k] is None for k in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes",
                                         "row_count", "column_count", "sum", "min", "max", "mean"))
    log.append("reopen run-demo A special: PASS unsupported/null/exit1")
    # run-demo D special ok (python child)
    r = run(["run-demo", "--method", "D", "--config-id", "D_py3.13.5_csv",
             "--input", r"sample\data\sample_plain_special.csv", "--dataset-id", "sample_plain_special",
             "--manifest", r"sample\data\manifest.json", "--environment", r"sample\environment.json",
             "--out", r"sample\out_D_reopen", "--run-id", "sample_04v2_D_reopen", "--phase", "sample"])
    rec = json.loads((extract / "sample" / "out_D_reopen" / "run.json").read_text(encoding="utf-8"))
    assert r.returncode == 0 and rec["status"] == "ok" and rec["valid"] and rec["sum"] == 15, (r.returncode, rec, r.stderr)
    log.append("reopen run-demo D special (Python child): PASS ok sum=15")
    # run-batch sample plan
    r = run(["run-batch", "--plan", r"sample\sample_batch_plan.json", "--out", r"sample\out_batch_reopen"])
    ob = extract / "sample" / "out_batch_reopen"
    recs = [json.loads(l) for l in (ob / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    chks = list(csv.DictReader(open(ob / "checks.csv", encoding="utf-8", newline="")))
    dchks = list(csv.DictReader(open(ob / "dataset_checks.csv", encoding="utf-8", newline="")))
    sums = list(csv.DictReader(open(ob / "summary.csv", encoding="utf-8", newline="")))
    ev = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
    assert r.returncode == 0 and len(recs) == 6 and all(x["status"] == "ok" and x["valid"] and x["sum"] == 15 for x in recs), (r.returncode, r.stderr)
    assert len(chks) == 12 and sum(1 for c in chks if c["check_scope"] == "binding" and c["check_type"] == "full" and c["result"] == "ok") == 6
    assert len(dchks) == 1 and dchks[0]["result"] == "ok" and dchks[0]["valid"] == "true"
    assert len(sums) == 6 and all(s["n_valid"] == "1" and s["complete"] == "false" for s in sums)
    assert len(ev) == 12 and (ob / "method_full_checks.json").exists()
    log.append("reopen run-batch sample plan: PASS 6 ok records, checks 12 (binding 6 ok), dataset_checks 1 ok, summary 6 incomplete, events 12, method_full_checks exists, exit 0")
    log.append(f"reopen sample batch environment_id: {json.loads((ob / 'environment.json').read_text(encoding='utf-8'))['environment_id']}")
    # summarize --plan recompute byte-identical summary?
    r2 = run(["summarize", "--runs", str(ob / "runs.jsonl"), "--out", str(ob / "summary_recomputed.csv"), "--plan", str(extract / "sample" / "sample_batch_plan.json")])
    same = hashlib.sha256((ob / "summary.csv").read_bytes()).hexdigest() == hashlib.sha256((ob / "summary_recomputed.csv").read_bytes()).hexdigest()
    assert r2.returncode == 0 and same
    log.append("reopen summarize --plan: PASS byte-identical summary")
    LOG.write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(log))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
