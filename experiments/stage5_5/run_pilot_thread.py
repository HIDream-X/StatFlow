#!/usr/bin/env python3
import json, subprocess, sys, time
from pathlib import Path

EXE = r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe"
DATA_MANIFEST = r"D:\csvbench_work\supp_20261221\data\manifest.json"
OUT = Path(r"D:\csvbench_work\supp_20261221\pilot_thread")


def cfg_c(n):
    fp = {"chunk_size": 20000000, "speculative_parallel_min_bytes": 1, "threading": True}
    cid = f"C_par{n}_buf20m_csvparser_v5.10.1"
    key = f"C|parallel_fixed|vincentlaucsb/csv-parser@5.10.1|t={n}|c=na|p=" + json.dumps(fp, sort_keys=True, separators=(",", ":"))
    return {"config_id": cid, "method": "C", "mode": "parallel_fixed", "library": "vincentlaucsb/csv-parser",
            "library_version": "5.10.1", "threads_requested": n, "chunk_rows": None, "fixed_params": fp, "config_key": key}


def cfg_b():
    fp = {"threading": False}
    return {"config_id": "B_sync_csvparser_v5.10.1", "method": "B", "mode": "sync",
            "library": "vincentlaucsb/csv-parser", "library_version": "5.10.1", "threads_requested": 1,
            "chunk_rows": None, "fixed_params": fp,
            "config_key": 'B|sync|vincentlaucsb/csv-parser@5.10.1|t=1|c=na|p={"threading":false}'}


def main():
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    configs = [cfg_b()] + [cfg_c(n) for n in (1, 2, 4, 8)]
    datasets = ["plain_10mb_300000_20261220", "plain_100mb_3000000_20261220"]
    cases = [{"dataset_id": d, "config_ids": [c["config_id"]]} for d in datasets for c in configs]
    plan = {"schema_version": "csvbench-v1", "batch_id": "pilot_thread_20261221_a", "phase": "pilot",
            "sample_only": False, "environment_id": "auto", "manifest_file": DATA_MANIFEST,
            "runs_per_config": 3, "warmup_per_config": 1, "random_seed": 20261220, "timeout_ms": 120000,
            "thread_evidence": True,
            "datasets": [{"dataset_id": d} for d in datasets], "configs": configs, "cases": cases}
    pp = OUT / "plan.json"
    pp.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    t0 = time.time()
    stdout_path = OUT / "events.jsonl"
    stderr_path = OUT / "stderr.txt"
    with open(stdout_path, "wb") as fo, open(stderr_path, "wb") as fe:
        p = subprocess.Popen([EXE, "run-batch", "--plan", str(pp), "--out", str(OUT / "results")], stdout=fo, stderr=fe)
        rc = p.wait()
    print("exit", rc, "wall_s", round(time.time() - t0, 1), (OUT / "stderr.txt").read_text(encoding="utf-8", errors="replace").strip()[-300:])
    return 0 if rc in (0, 1) else rc


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
