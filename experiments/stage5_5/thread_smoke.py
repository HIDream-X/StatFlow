#!/usr/bin/env python3
import json, subprocess, sys
from pathlib import Path

EXE = r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe"
FDIR = Path(r"D:\csvbench_work\formal_20261221")
OUT = Path(r"D:\csvbench_work\audit_pilots\thread_smoke")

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
    OUT.mkdir(parents=True, exist_ok=True)
    configs = [cfg_b()] + [cfg_c(n) for n in (1, 2, 4, 8)]
    cases = [{"dataset_id": "plain_10mb_300000_20261220", "config_ids": [c["config_id"]]} for c in configs]
    plan = {"schema_version": "csvbench-v1", "batch_id": "audit_thread_smoke", "phase": "pilot",
            "sample_only": False, "environment_id": "auto",
            "manifest_file": str(FDIR / "data" / "manifest.json"),
            "runs_per_config": 2, "warmup_per_config": 1, "random_seed": 20261220, "timeout_ms": 120000,
            "thread_evidence": True,
            "datasets": [{"dataset_id": "plain_10mb_300000_20261220"}],
            "configs": configs, "cases": cases}
    plan_path = OUT / "plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    r = subprocess.run([EXE, "run-batch", "--plan", str(plan_path), "--out", str(OUT / "results")],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    print("exit", r.returncode, "stderr", r.stderr.strip()[-300:])
    if (OUT / "results" / "thread_evidence.jsonl").exists():
        for line in (OUT / "results" / "thread_evidence.jsonl").read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            if e["phase"] == "formal" and e["repeat_index"] == 1:
                print(e["config_id"], "req", e["threads_requested"], "lib_parse", e["library_parse_worker_count"],
                      "chunks", e["library_speculative_chunks"], "lib_chunk", e["library_chunk_size"],
                      "max_os", e["observed_os_threads_max"], "extra", e["observed_extra_threads_max"],
                      "active_extra", e["observed_active_extra_threads"], "cpu", [round(x, 2) for x in e["extra_thread_cpu_ms"]],
                      "total", round(e["extra_cpu_total_ms"], 2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
