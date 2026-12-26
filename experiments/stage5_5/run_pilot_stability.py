#!/usr/bin/env python3
import ctypes, json, statistics, subprocess, sys, time
from pathlib import Path
import psutil

EXE = r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe"
DATA_MANIFEST = r"D:\csvbench_work\supp_20261221\data\manifest.json"
OUT = Path(r"D:\csvbench_work\supp_20261221\pilot_stability")


class PI(ctypes.Structure):
    _fields_ = [("Number", ctypes.c_ulong), ("MaxMhz", ctypes.c_ulong), ("CurrentMhz", ctypes.c_ulong),
                ("MhzLimit", ctypes.c_ulong), ("MaxIdleState", ctypes.c_ulong), ("CurrentIdleState", ctypes.c_ulong)]


class SPS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def cpu_freq_mhz():
    try:
        arr = (PI * 8)()
        r = ctypes.windll.powrprof.CallNtPowerInformation(11, None, 0, ctypes.byref(arr), ctypes.sizeof(arr))
        vals = [x.CurrentMhz for x in arr if x.CurrentMhz > 0]
        return round(sum(vals) / len(vals), 1) if r == 0 and vals else None
    except Exception:
        return None


def power():
    s = SPS()
    ok = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    return {"on_ac": bool(s.ACLineStatus == 1) if ok else None, "battery": int(s.BatteryLifePercent) if ok else None}


def cfg(cid, method, mode, lib, ver, thr, chunk, fp):
    t = "na" if thr is None else str(thr); c = "na" if chunk is None else str(chunk)
    return {"config_id": cid, "method": method, "mode": mode, "library": lib, "library_version": ver,
            "threads_requested": thr, "chunk_rows": chunk, "fixed_params": fp,
            "config_key": f"{method}|{mode}|{lib}@{ver}|t={t}|c={c}|p=" + json.dumps(fp, sort_keys=True, separators=(",", ":"))}


def configs():
    dtype = {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"}
    return [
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


def main():
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    configs_l = configs()
    datasets = ["plain_10mb_300000_20261220", "plain_100mb_3000000_20261220"]
    cases = [{"dataset_id": d, "config_ids": [c["config_id"]]} for d in datasets for c in configs_l]
    plan = {"schema_version": "csvbench-v1", "batch_id": "pilot_stability_20261221_a", "phase": "pilot",
            "sample_only": False, "environment_id": "auto", "manifest_file": DATA_MANIFEST,
            "runs_per_config": 4, "warmup_per_config": 1, "random_seed": 20261220, "timeout_ms": 120000,
            "datasets": [{"dataset_id": d} for d in datasets], "configs": configs_l, "cases": cases}
    pp = OUT / "plan.json"
    pp.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    samples = []
    t0 = time.time()
    psutil.cpu_percent(None)
    with open(OUT / "events.jsonl", "wb") as fo, open(OUT / "stderr.txt", "wb") as fe:
        proc = subprocess.Popen([EXE, "run-batch", "--plan", str(pp), "--out", str(OUT / "results")], stdout=fo, stderr=fe)
        while proc.poll() is None:
            samples.append({"t": round(time.time() - t0, 2), "cpu_pct": psutil.cpu_percent(None),
                            "freq_mhz": cpu_freq_mhz(), "mem_available_gb": round(psutil.virtual_memory().available / 1e9, 3),
                            "power": power()})
            time.sleep(0.5)
        rc = proc.wait()
    wall = time.time() - t0
    (OUT / "monitor_samples.jsonl").write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in samples) + "\n", encoding="utf-8")
    cpus = [s["cpu_pct"] for s in samples if s["cpu_pct"] is not None]
    freqs = [s["freq_mhz"] for s in samples if s["freq_mhz"]]
    mems = [s["mem_available_gb"] for s in samples]
    summary = {"exit": rc, "wall_s": round(wall, 1), "samples": len(samples),
               "cpu_pct_median": round(statistics.median(cpus), 1) if cpus else None,
               "cpu_pct_max": round(max(cpus), 1) if cpus else None,
               "freq_mhz_min": min(freqs) if freqs else None, "freq_mhz_max": max(freqs) if freqs else None,
               "mem_available_min_gb": min(mems) if mems else None,
               "on_ac_all": all(s["power"]["on_ac"] for s in samples)}
    (OUT / "monitor_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False), (OUT / "stderr.txt").read_text(encoding="utf-8", errors="replace").strip()[-200:])
    return 0 if rc in (0, 1) else rc


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
