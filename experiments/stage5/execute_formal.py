#!/usr/bin/env python3
"""Stage 5 formal batch execution with resource/power monitoring.

Protects raw records: refuses to run if runs.jsonl already exists in the target
batch directory.  Never edits/truncates raw records after the batch starts.
"""
import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]


def free_phys_bytes():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return int(m.ullAvailPhys)
    return None


def power_state():
    s = SYSTEM_POWER_STATUS()
    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return {"ac_line_status": int(s.ACLineStatus), "on_ac": int(s.ACLineStatus) == 1,
                "battery_percent": int(s.BatteryLifePercent)}
    return {"ac_line_status": None, "on_ac": None, "battery_percent": None}


def taskkill_tree(pid):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe")
    ap.add_argument("--plan", default=r"D:\csvbench_work\formal_20261221\formal_plan.json")
    ap.add_argument("--out", default=r"D:\csvbench_work\formal_20261221\results\formal_20261221_a")
    ap.add_argument("--evidence", default=r"D:\csvbench_work\formal_20261221\evidence")
    ap.add_argument("--min-free-gb", type=float, default=1.0)
    args = ap.parse_args()

    exe = Path(args.exe).resolve()
    plan = Path(args.plan).resolve()
    out = Path(args.out).resolve()
    ev = Path(args.evidence).resolve()
    ev.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    runs_path = out / "runs.jsonl"
    if runs_path.exists():
        print("REFUSE: runs.jsonl already exists; raw records are never overwritten:", runs_path)
        return 3

    plan_data = json.loads(plan.read_text(encoding="utf-8"))
    if plan_data.get("phase") != "formal" or plan_data.get("sample_only") is not False:
        print("REFUSE: not a formal plan")
        return 4

    events_path = ev / "events.jsonl"
    stderr_path = ev / "stderr.txt"
    progress_path = ev / "runner_progress.log"
    result_path = ev / "run_result.json"

    initial = {"free_gb": None if free_phys_bytes() is None else round(free_phys_bytes() / 1e9, 3),
               "power": power_state(), "disk_free_gb": round(shutil.disk_usage(str(out)).free / 1e9, 3)}
    print("start", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "plan", plan_data["batch_id"], initial, flush=True)

    min_free = None
    max_free_drop = 0
    max_event_bytes = 0
    min_ac = True
    ac_drop = 0
    abort_reason = None
    t0 = time.time()
    last_log = 0.0
    with open(events_path, "wb") as evf, open(stderr_path, "wb") as errf, open(progress_path, "w", encoding="utf-8", newline="\n") as plog:
        proc = subprocess.Popen([str(exe), "run-batch", "--plan", str(plan), "--out", str(out), "--allow-formal"],
                                stdout=evf, stderr=errf)
        while True:
            rc = proc.poll()
            now = time.time()
            f = free_phys_bytes()
            if f is not None:
                if min_free is None or f < min_free:
                    min_free = f
                if initial["free_gb"] is not None and (initial["free_gb"] * 1e9 - f) / 1e9 > max_free_drop:
                    max_free_drop = (initial["free_gb"] * 1e9 - f) / 1e9
            ps = power_state()
            if ps["on_ac"] is False:
                min_ac = False
                ac_drop += 1
            else:
                ac_drop = 0
            try:
                eb = events_path.stat().st_size
                if eb > max_event_bytes:
                    max_event_bytes = eb
            except OSError:
                pass
            if ac_drop >= 3 and abort_reason is None:
                abort_reason = "AC power lost"
                taskkill_tree(proc.pid)
            if f is not None and f / 1e9 < args.min_free_gb and abort_reason is None:
                abort_reason = f"free physical memory below {args.min_free_gb} GB"
                taskkill_tree(proc.pid)
            if now - last_log >= 15 or rc is not None:
                line = (f"[{now - t0:7.1f}s] free={None if f is None else round(f/1e9,2)}GB "
                        f"min_free={None if min_free is None else round(min_free/1e9,2)}GB "
                        f"on_ac={ps['on_ac']} events_bytes={max_event_bytes} rc={rc}")
                plog.write(line + "\n")
                plog.flush()
                print(line, flush=True)
                last_log = now
            if rc is not None:
                break
            time.sleep(0.3)
        rc = proc.wait()
    wall = time.time() - t0
    try:
        disk_free_after = round(shutil.disk_usage(str(out)).free / 1e9, 3)
    except OSError:
        disk_free_after = None
    result = {
        "batch_id": plan_data["batch_id"],
        "exit_code": rc,
        "wall_s": round(wall, 1),
        "abort_reason": abort_reason,
        "initial_free_gb": initial["free_gb"],
        "min_free_gb": None if min_free is None else round(min_free / 1e9, 3),
        "max_free_drop_gb": round(max_free_drop, 3),
        "disk_free_gb_before": initial["disk_free_gb"],
        "disk_free_gb_after": disk_free_after,
        "power_before": initial["power"],
        "on_ac_throughout": min_ac,
        "events_bytes": max_event_bytes,
        "events_sha256": __import__("hashlib").sha256(events_path.read_bytes()).hexdigest() if events_path.exists() else None,
        "runs_exists": runs_path.exists(),
        "runs_size": runs_path.stat().st_size if runs_path.exists() else 0,
        "stderr_tail": stderr_path.read_text(encoding="utf-8", errors="replace")[-2000:] if stderr_path.exists() else "",
    }
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    return 0 if abort_reason is None else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
