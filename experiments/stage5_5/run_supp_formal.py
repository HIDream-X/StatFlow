#!/usr/bin/env python3
"""Run one approved supplementary FORMAL batch (stage 5.5).

- Independent directory per batch: D:\\csvbench_work\\supp_20261221\\formal\\<batch_id>\\
- New batch_id (supp_*_20261221_b), new auto environment_id, --allow-formal.
- Old batch formal_20261221_a is never written; its runs.jsonl hash is checked before start.
- Full resource monitoring (CPU %, frequency, available memory, AC status).
"""
import argparse, ctypes, hashlib, json, os, shutil, statistics, subprocess, sys, time
from pathlib import Path
import psutil

EXE = r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe"
MANIFEST = r"D:\csvbench_work\supp_20261221\data\manifest.json"
OLD_RUNS = r"D:\csvbench_work\formal_20261221\results\formal_20261221_a\runs.jsonl"
OLD_RUNS_SHA = "0274f2475b22d205961c4862dd99e3622fdb6498bb795d9a056f6bc69f6f59d0"
ROOT = Path(r"D:\csvbench_work\supp_20261221\formal")

DTYPE = {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"}


def cfg(cid, method, mode, lib, ver, thr, chunk, fp):
    t = "na" if thr is None else str(thr)
    c = "na" if chunk is None else str(chunk)
    return {"config_id": cid, "method": method, "mode": mode, "library": lib, "library_version": ver,
            "threads_requested": thr, "chunk_rows": chunk, "fixed_params": fp,
            "config_key": f"{method}|{mode}|{lib}@{ver}|t={t}|c={c}|p=" + json.dumps(fp, sort_keys=True, separators=(",", ":"))}


def configs_named(names):
    out = []
    for name in names:
        if name == "A":
            out.append(cfg("A_native_v1", "A", "native_stream", "csvbench-native", "core-0.1.0", 1, None, {"parser": "native_streaming"}))
        elif name == "B":
            out.append(cfg("B_sync_csvparser_v5.10.1", "B", "sync", "vincentlaucsb/csv-parser", "5.10.1", 1, None, {"threading": False}))
        elif name == "C2buf":
            out.append(cfg("C_par2_buf20m_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 2, None,
                           {"chunk_size": 20000000, "speculative_parallel_min_bytes": 1, "threading": True}))
        elif name.startswith("C_buf"):
            n = int(name.replace("C_buf", ""))
            out.append(cfg(f"C_par{n}_buf20m_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", n, None,
                           {"chunk_size": 20000000, "speculative_parallel_min_bytes": 1, "threading": True}))
        elif name == "D":
            out.append(cfg("D_py3.13.5_csv", "D", "py_stream", "CPython-stdlib-csv", "3.13.5", 1, None, {"encoding": "utf-8", "newline": ""}))
        elif name == "Ev2":
            out.append(cfg("E_pandas3.0.1_full_v2", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, None,
                           {"dtype": DTYPE, "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False}))
        elif name == "F50v2":
            out.append(cfg("F_pandas3.0.1_c50000_v2", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 50000,
                           {"chunksize": 50000, "dtype": DTYPE, "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False}))
        elif name.startswith("F"):
            n = int(name.replace("F", "").replace("v2", ""))
            out.append(cfg(f"F_pandas3.0.1_c{n}_v2", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, n,
                           {"chunksize": n, "dtype": DTYPE, "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False}))
        else:
            raise ValueError(name)
    return out


CANON = ["A", "B", "C2buf", "D", "Ev2", "F50v2"]
D10 = "plain_10mb_300000_20261220"
D100 = "plain_100mb_3000000_20261220"
D200 = "plain_200mb_6000000_20261220"
D500 = "plain_500mb_14000000_20261220"
ALL6 = ["plain_1mb_30000_20261220", D10, "plain_50mb_1500000_20261220", D100,
        "quoted_50mb_1500000_20261220", "multiline_50mb_1500000_20261220"]


def build_spec(batch):
    if batch == "thread":
        return {"batch_id": "supp_thread_20261221_b", "datasets": [D10, D100],
                "config_names": ["B", "C_buf1", "C_buf2", "C_buf4", "C_buf8"], "runs": 5, "warmup": 3,
                "timeout_ms": 120000, "thread_evidence": True, "min_free_gb": 4.0,
                "cases": [{"dataset_id": d, "config_ids": [c["config_id"] for c in configs_named(["B", "C_buf1", "C_buf2", "C_buf4", "C_buf8"])]} for d in [D10, D100]]}
    if batch == "stability":
        return {"batch_id": "supp_stability_20261221_b", "datasets": [D10, D100], "config_names": CANON,
                "runs": 12, "warmup": 3, "timeout_ms": 120000, "thread_evidence": False, "min_free_gb": 4.0,
                "cases": [{"dataset_id": d, "config_ids": [c["config_id"] for c in configs_named(CANON)]} for d in [D10, D100]]}
    if batch == "large":
        return {"batch_id": "supp_large_20261221_b", "datasets": [D200, D500], "config_names": CANON,
                "runs": 5, "warmup": 3, "timeout_ms": 180000, "thread_evidence": False, "min_free_gb": 6.0,
                "cases": [{"dataset_id": d, "config_ids": [c["config_id"] for c in configs_named(CANON)]} for d in [D200, D500]]}
    if batch == "pandas_v2":
        cids = [c["config_id"] for c in configs_named(["Ev2", "F50v2"])]
        extra = [c["config_id"] for c in configs_named(["F1000", "F10000", "F100000", "F500000"])]
        cases = [{"dataset_id": d, "config_ids": cids} for d in ALL6]
        cases.append({"dataset_id": D100, "config_ids": extra})
        return {"batch_id": "supp_pandas_v2_20261221_b", "datasets": ALL6,
                "config_names": ["Ev2", "F50v2", "F1000", "F10000", "F100000", "F500000"],
                "runs": 5, "warmup": 3, "timeout_ms": 120000, "thread_evidence": False, "min_free_gb": 4.0,
                "cases": cases}
    raise ValueError(batch)


class PI(ctypes.Structure):
    _fields_ = [("Number", ctypes.c_ulong), ("MaxMhz", ctypes.c_ulong), ("CurrentMhz", ctypes.c_ulong),
                ("MhzLimit", ctypes.c_ulong), ("MaxIdleState", ctypes.c_ulong), ("CurrentIdleState", ctypes.c_ulong)]


class SPS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def cpu_freq_mhz():
    try:
        arr = (PI * 16)()
        r = ctypes.windll.powrprof.CallNtPowerInformation(11, None, 0, ctypes.byref(arr), ctypes.sizeof(arr))
        vals = [x.CurrentMhz for x in arr if x.CurrentMhz > 0]
        return round(sum(vals) / len(vals), 1) if r == 0 and vals else None
    except Exception:
        return None


def power():
    s = SPS()
    ok = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    return {"on_ac": bool(s.ACLineStatus == 1) if ok else None, "battery": int(s.BatteryLifePercent) if ok else None}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True, choices=["thread", "stability", "large", "pandas_v2"])
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    spec = build_spec(args.batch)
    batch_id = spec["batch_id"]
    out = ROOT / batch_id
    if out.exists() and not args.resume:
        print("batch dir already exists, refusing:", out)
        return 3

    # guards
    if sha256_file(OLD_RUNS) != OLD_RUNS_SHA:
        print("OLD BATCH HASH CHANGED - abort")
        return 4
    pw = power()
    vm = psutil.virtual_memory()
    avail_gb = vm.available / 1e9
    disk_free_gb = shutil.disk_usage("D:/").free / 1e9
    pr = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True)
    scheme = pr.stdout.decode("mbcs", errors="replace").strip() if pr.stdout else ""
    if not pw["on_ac"]:
        print("NOT ON AC POWER - abort", pw)
        return 4
    if avail_gb < spec["min_free_gb"]:
        print(f"available memory {avail_gb:.2f} GB < required {spec['min_free_gb']} GB - abort")
        return 4
    if disk_free_gb < 2.0:
        print(f"disk free {disk_free_gb:.2f} GB < 2 GB - abort")
        return 4

    configs_l = configs_named(spec["config_names"])
    plan = {"schema_version": "csvbench-v1", "batch_id": batch_id, "phase": "formal",
            "sample_only": False, "environment_id": "auto", "manifest_file": MANIFEST,
            "runs_per_config": spec["runs"], "warmup_per_config": spec["warmup"],
            "random_seed": 20261220, "timeout_ms": spec["timeout_ms"],
            "thread_evidence": spec["thread_evidence"],
            "datasets": [{"dataset_id": d} for d in spec["datasets"]],
            "configs": configs_l, "cases": spec["cases"]}
    plan_path = out / "plan.json"
    plan_text = json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
    resume_prev_records = 0
    resume_prev_wall = 0.0
    if args.resume:
        if not plan_path.exists() or plan_path.read_text(encoding="utf-8") != plan_text:
            print("resume refused: existing plan differs from spec")
            return 4
        rp0 = out / "results" / batch_id / "runs.jsonl"
        if not rp0.exists():
            print("resume refused: no existing runs.jsonl")
            return 4
        resume_prev_records = sum(1 for l in rp0.read_text(encoding="utf-8").splitlines() if l.strip())
        ms0 = out / "monitor_samples.jsonl"
        if ms0.exists():
            prev_s = [l for l in ms0.read_text(encoding="utf-8").splitlines() if l.strip()]
            if prev_s:
                resume_prev_wall = float(json.loads(prev_s[-1])["t"])
        print(f"resuming {batch_id}: existing records={resume_prev_records}, prev monitored t={resume_prev_wall}s")
    else:
        (out / "results" / batch_id).mkdir(parents=True)
        plan_path.write_text(plan_text, encoding="utf-8")

    meta = {"batch_id": batch_id, "plan_path": str(plan_path), "started_local": time.strftime("%Y-%m-%d %H:%M:%S"),
            "on_ac_start": pw, "avail_gb_start": round(avail_gb, 3), "disk_free_gb_start": round(disk_free_gb, 3),
            "power_scheme": scheme, "exe": EXE, "exe_sha256": sha256_file(EXE),
            "exe_size": os.path.getsize(EXE), "cases": len(spec["cases"]),
            "configs": len(configs_l), "runs_per_config": spec["runs"], "warmup_per_config": spec["warmup"],
            "expected_records": len(spec["cases"]) * (spec["runs"] + spec["warmup"]),
            "thermal_sensor": "unavailable (WMI MSAcpi_ThermalZoneTemperature empty in stage 5.5)"}
    meta_name = ("run_meta_resume_%s.json" % time.strftime("%H%M%S")) if args.resume else "run_meta.json"
    (out / meta_name).write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    samples = []
    if args.resume and (out / "monitor_samples.jsonl").exists():
        samples = [json.loads(l) for l in (out / "monitor_samples.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    t0 = time.time()
    psutil.cpu_percent(None)
    t_base = resume_prev_wall if args.resume else 0.0
    cmd = [EXE, "run-batch", "--plan", str(plan_path), "--out", str(out / "results" / batch_id), "--allow-formal"]
    if args.resume:
        cmd.append("--resume")
    mode = "ab" if args.resume else "wb"
    with open(out / "events.jsonl", mode) as fo, open(out / "stderr.txt", mode) as fe:
        proc = subprocess.Popen(cmd, stdout=fo, stderr=fe)
        aborted_mem = False
        while proc.poll() is None:
            vm2 = psutil.virtual_memory()
            s = {"t": round(t_base + (time.time() - t0), 2), "cpu_pct": psutil.cpu_percent(None),
                 "freq_mhz": cpu_freq_mhz(), "mem_available_gb": round(vm2.available / 1e9, 3),
                 "power": power()}
            samples.append(s)
            if vm2.available / 1e9 < 1.5:
                aborted_mem = True
                proc.terminate()
                try:
                    proc.wait(10)
                except Exception:
                    proc.kill()
                break
            time.sleep(0.5)
        rc = proc.wait()
    wall = t_base + (time.time() - t0)
    (out / "monitor_samples.jsonl").write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in samples) + "\n", encoding="utf-8")
    cpus = [s["cpu_pct"] for s in samples if s["cpu_pct"] is not None]
    freqs = [s["freq_mhz"] for s in samples if s["freq_mhz"]]
    mems = [s["mem_available_gb"] for s in samples]
    summary = {"exit": rc, "wall_s": round(wall, 1), "samples": len(samples), "aborted_mem_guard": aborted_mem,
               "cpu_pct_median": round(statistics.median(cpus), 1) if cpus else None,
               "cpu_pct_max": round(max(cpus), 1) if cpus else None,
               "freq_mhz_min": min(freqs) if freqs else None, "freq_mhz_max": max(freqs) if freqs else None,
               "mem_available_start_gb": round(mems[0], 3) if mems else None,
               "mem_available_min_gb": round(min(mems), 3) if mems else None,
               "on_ac_all": all(s["power"]["on_ac"] for s in samples),
               "finished_local": time.strftime("%Y-%m-%d %H:%M:%S")}
    (out / "monitor_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # immediate raw backup (copy, never move)
    res_dir = out / "results" / batch_id
    if res_dir.exists():
        bak = out / "raw_backup"
        if bak.exists():
            shutil.rmtree(bak)
        shutil.copytree(res_dir, bak)

    # verify old batch untouched
    old_ok = sha256_file(OLD_RUNS) == OLD_RUNS_SHA
    summary["old_batch_runs_unchanged"] = old_ok
    (out / "monitor_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    n_runs = 0
    rp = res_dir / "runs.jsonl"
    if rp.exists():
        n_runs = sum(1 for l in open(rp, encoding="utf-8") if l.strip())
    print(json.dumps({"batch": batch_id, "exit": rc, "wall_s": round(wall, 1), "records": n_runs,
                      "old_batch_unchanged": old_ok, **{k: summary[k] for k in
                      ("cpu_pct_median", "cpu_pct_max", "mem_available_start_gb", "mem_available_min_gb", "on_ac_all")}},
                     ensure_ascii=False))
    err = (out / "stderr.txt").read_text(encoding="utf-8", errors="replace").strip()
    if err:
        print("stderr tail:", err[-400:])
    return 0 if rc in (0, 1) else rc


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
