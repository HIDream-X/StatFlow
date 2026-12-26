#!/usr/bin/env python3
"""StatFlow 5.9 product validation measurement runner (design + pre-run + formal).

Default phase is pilot. Formal phase requires the exact leader authorization
string and refuses to overwrite an existing formal output directory.

The runner drives the StatFlow CLI embedded in the fixed P3 candidate package
(same binary the GUI invokes as a subprocess), measures wall time externally,
records product internal analysis_elapsed_ms, probes read-only trial time,
samples whole process-tree working set for separate memory probes, verifies
results with an independent stdlib reference, and checks cross-path equality.
"""
import argparse, csv, ctypes, gzip, hashlib, json, math, os, platform, shutil, statistics, subprocess, sys, time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_5_9 as V

WORKSPACE = HERE.parents[2]
DEFAULT_INPUTS = WORKSPACE / "statflow" / "evidence_5_9" / "inputs"
DEFAULT_SUMMARY = WORKSPACE / "statflow" / "tests" / "fixtures_5_7c" / "formal_summary_snapshot.csv"
DEFAULT_P3_RUN = Path(r"D:\csvbench_work\statflow_5_8\p3\P3_联调候选版\程序\data\live\p2\run")
AUTH_PHRASE = "开始问卷正式验证"

PATHS = ["default_direct", "recommend_then_execute", "manual_fastest"]
PATH_ENGINE = {"default_direct": "C", "recommend_then_execute": "F", "manual_fastest": "B"}
PATH_CN = {"default_direct": "默认直接(C)", "recommend_then_execute": "试读推荐后执行(F)", "manual_fastest": "手选最快合格(B)"}
RECO_SUGGESTED_ENGINE = "F"
RECO_SUGGESTED_CONFIG = "F_pandas3.0.1_c50000_v2"
MANUAL_ENGINE = "B"
DEFAULT_ENGINE = "C"


def now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def qtype7(sorted_vals, p):
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    h = (n - 1) * p
    lo = int(math.floor(h)); fr = h - lo
    if lo + 1 >= n:
        return float(sorted_vals[lo])
    return float(sorted_vals[lo] + fr * (sorted_vals[lo + 1] - sorted_vals[lo]))


def summarize(vals):
    vals = [float(x) for x in vals if x is not None]
    if not vals:
        return {"n": 0, "min": None, "q1": None, "median": None, "q3": None, "max": None, "mean": None}
    s = sorted(vals)
    return {"n": len(s), "min": s[0], "q1": qtype7(s, 0.25), "median": qtype7(s, 0.5),
            "q3": qtype7(s, 0.75), "max": s[-1], "mean": sum(s) / len(s)}


# ---------------- memory sampler (Windows process tree working set) ----------------
if os.name == "nt":
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260)]

    class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                    ("PrivateUsage", ctypes.c_size_t)]

    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    def _snapshot_procs():
        h = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)
        if h == INVALID_HANDLE_VALUE or not h:
            return []
        out = []
        try:
            e = PROCESSENTRY32W()
            e.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            ok = kernel32.Process32FirstW(h, ctypes.byref(e))
            while ok:
                out.append((int(e.th32ProcessID), int(e.th32ParentProcessID), e.szExeFile))
                ok = kernel32.Process32NextW(h, ctypes.byref(e))
        finally:
            kernel32.CloseHandle(h)
        return out

    def _proc_mem(pid):
        h = kernel32.OpenProcess(0x0410, False, pid)
        if not h:
            h = kernel32.OpenProcess(0x1010, False, pid)
        if not h:
            return None
        try:
            pmc = PROCESS_MEMORY_COUNTERS_EX()
            pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
            if not psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                return None
            return {"ws": int(pmc.WorkingSetSize), "peak_ws": int(pmc.PeakWorkingSetSize), "private": int(pmc.PrivateUsage)}
        finally:
            kernel32.CloseHandle(h)

    def _sample_tree(root_pid, state):
        procs = _snapshot_procs()
        kids = {}
        exe = {}
        for pid, ppid, name in procs:
            kids.setdefault(ppid, []).append(pid)
            exe[pid] = name
        tree = []
        stack = [root_pid]
        seen = set()
        while stack:
            pid = stack.pop()
            if pid in seen:
                continue
            seen.add(pid); tree.append(pid)
            stack.extend(kids.get(pid, []))
        total = 0
        total_workload = 0
        for pid in tree:
            m = _proc_mem(pid)
            if not m:
                continue
            total += m["ws"]
            ex = exe.get(pid, "")
            role = "infra" if ex.lower() in ("conhost.exe", "openconsole.exe") else "workload"
            if role == "workload":
                total_workload += m["ws"]
            st = state["per_pid"].setdefault(pid, {"exe": ex, "ppid": None, "role": role, "max_ws": 0, "max_peak_ws": 0, "ticks": 0})
            ppid_map = {p[0]: p[1] for p in procs}
            st["ppid"] = ppid_map.get(pid)
            st["role"] = role
            st["ticks"] += 1
            st["max_ws"] = max(st["max_ws"], m["ws"])
            st["max_peak_ws"] = max(st["max_peak_ws"], m["peak_ws"])
            st["max_private"] = max(st.get("max_private", 0), m["private"])
        return total, total_workload, len(tree)


def run_with_memory_sampler(cmd, cwd, timeout=120, interval=0.002):
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    state = {"per_pid": {}}
    tick_times = []
    sum_series = []
    workload_series = []
    tick = 0
    timed_out = False
    while True:
        ts = time.perf_counter()
        try:
            total, total_wl, nproc = _sample_tree(p.pid, state)
            sum_series.append(total)
            workload_series.append(total_wl)
            tick_times.append((ts - t0) * 1000)
            tick += 1
        except Exception:
            pass
        rc = p.poll()
        if rc is not None:
            break
        if (time.perf_counter() - t0) > timeout:
            timed_out = True
            p.kill()
            break
        time.sleep(interval)
    so, se = p.communicate()
    wall_ms = (time.perf_counter() - t0) * 1000
    rc = p.returncode
    per_pid = []
    for pid, st in state["per_pid"].items():
        per_pid.append({"pid": pid, "ppid": st.get("ppid"), "exe": st["exe"], "role": st.get("role", "workload"),
                        "ticks": st["ticks"],
                        "max_ws_MB": round(st["max_ws"] / 1048576.0, 4),
                        "max_peak_ws_from_os_MB": round(st["max_peak_ws"] / 1048576.0, 4),
                        "max_private_MB": round(st.get("max_private", 0) / 1048576.0, 4)})
    intervals = [(tick_times[i] - tick_times[i - 1]) for i in range(1, len(tick_times))]
    return {
        "wall_ms": wall_ms, "returncode": rc, "stdout": so.decode("utf-8", "replace"),
        "stderr": se.decode("utf-8", "replace"), "timed_out": timed_out,
        "mem": {
            "method": "Win32 CreateToolhelp32Snapshot + GetProcessMemoryInfo sampler on root process tree (WorkingSetSize, PeakWorkingSetSize, PrivateUsage)",
            "interval_requested_ms": interval * 1000.0, "ticks": tick,
            "first_tick_ms": round(tick_times[0], 3) if tick_times else None,
            "last_tick_ms": round(tick_times[-1], 3) if tick_times else None,
            "median_tick_interval_ms": round(statistics.median(intervals), 3) if intervals else None,
            "max_tick_interval_ms": round(max(intervals), 3) if intervals else None,
            "ws_sum_peak_MB": round(max(workload_series) / 1048576.0, 4) if workload_series else None,
            "ws_sum_peak_including_infra_MB": round(max(sum_series) / 1048576.0, 4) if sum_series else None,
            "ws_sum_last_MB": round(workload_series[-1] / 1048576.0, 4) if workload_series else None,
            "processes_observed": len(per_pid),
            "workload_processes": [x for x in per_pid if x["role"] == "workload"],
            "infra_processes": [x for x in per_pid if x["role"] == "infra"],
            "per_pid": sorted(per_pid, key=lambda x: -x["max_peak_ws_from_os_MB"]),
            "notes": "ws_sum_peak_MB = max over ticks of simultaneous WorkingSetSize sum of alive workload tree processes (CLI + descendant worker python; Windows conhost/openconsole infra excluded and reported separately as ws_sum_peak_including_infra_MB). 1 MB=1048576 B. Sampling is discrete (requested 2 ms; observed median interval recorded); very short processes may exit between ticks, so values are lower bounds; per-pid peaks are separate and not simultaneous.",
        },
    }


# ---------------- generic command execution ----------------
def run_cmd(cmd, cwd, timeout=120):
    t0 = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, timeout=timeout)
        wall = (time.perf_counter() - t0) * 1000
        return {"wall_ms": wall, "returncode": p.returncode,
                "stdout": p.stdout.decode("utf-8", "replace"), "stderr": p.stderr.decode("utf-8", "replace"),
                "timed_out": False}
    except subprocess.TimeoutExpired as e:
        wall = (time.perf_counter() - t0) * 1000
        return {"wall_ms": wall, "returncode": -9, "stdout": (e.stdout or b"").decode("utf-8", "replace"),
                "stderr": (e.stderr or b"").decode("utf-8", "replace"), "timed_out": True}


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def result_ok(j):
    return isinstance(j, dict) and j.get("status") == "ok" and j.get("ok") is True


def norm_results_hash(j):
    rr = {k: v for k, v in (j.get("results") or {}).items() if k != "analysis_meta"}
    blob = json.dumps({"results": rr, "warnings": j.get("warnings")}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def stats_digest(j):
    r = j.get("results") or {}
    flow = r.get("sample_flow") or {}
    ra = r.get("reliability_alpha") or {}
    ms = (r.get("coding") or {}).get("multi_select") or {}
    desc = []
    for d in (r.get("descriptive") or []):
        desc.append({k: d.get(k) for k in ("column_id", "n", "missing", "skipped", "sum", "mean", "sample_variance", "sample_sd", "min", "max", "q1", "median", "q3")})
    multi = {}
    for cid, m in ms.items():
        multi[cid] = {
            "valid_respondents_answered": m.get("valid_respondents_answered"),
            "missing_respondents": m.get("missing_respondents"),
            "skipped_respondents": m.get("skipped_respondents"),
            "total_selections": m.get("total_selections"),
            "unknown_tokens_selected": m.get("unknown_tokens_selected"),
            "options": {o: {k: v.get(k) for k in ("selected_by", "case_percent", "response_percent")} for o, v in (m.get("options") or {}).items()},
        }
    freq = {}
    for cid, q in (r.get("frequencies") or {}).items():
        freq[cid] = {"valid_answered": q.get("valid_answered"), "missing": q.get("missing"), "skipped": q.get("skipped"),
                     "categories": [{"value": c.get("value"), "count": c.get("count"), "valid_percent": c.get("valid_percent")} for c in (q.get("categories") or [])]}
    return {
        "status": j.get("status"), "ok": j.get("ok"),
        "engine": j.get("engine"), "input": j.get("input"),
        "dictionary_version": (j.get("dictionary") or {}).get("dictionary_version"),
        "flow": {"total": flow.get("total"), "active": flow.get("active"), "excluded": flow.get("excluded"),
                 "pending_review": flow.get("pending_review"), "excluded_ids": flow.get("excluded_ids"),
                 "pending_ids": (r.get("screening") or {}).get("review_state", {}).get("pending_ids")},
        "screening": {"rule_hits": (r.get("screening") or {}).get("rule_hits"),
                      "skip_rules": (r.get("screening") or {}).get("skip_rules")},
        "descriptive": desc, "reliability_alpha": {k: ra.get(k) for k in ("status", "reason_code", "k", "n_in_file", "n_used", "n_excluded_missing", "item_variances", "total_variance", "alpha", "alpha_exact", "deleted_item_alpha")},
        "multi_select": multi, "frequencies": freq,
        "warnings": j.get("warnings"),
    }


def collect_env(exe, worker, summary_path, inputs_dir):
    info = {
        "timestamp_utc": now_utc(),
        "os": platform.platform(), "system": platform.system(), "release": platform.release(), "version": platform.version(),
        "machine": platform.machine(), "processor": platform.processor(), "cpu_count_logical": os.cpu_count(),
        "python_version": sys.version, "python_executable": sys.executable,
        "python_on_path": shutil.which("python"),
        "exe": str(exe), "exe_sha256": sha256_file(exe) if exe.exists() else None,
        "worker": str(worker), "worker_sha256": sha256_file(worker) if worker.exists() else None,
        "formal_summary_snapshot": str(summary_path), "formal_summary_sha256": sha256_file(summary_path) if summary_path.exists() else None,
    }
    try:
        ver = subprocess.run([str(exe), "--version"], capture_output=True, text=True, encoding="utf-8", timeout=30)
        info["cli_version_line"] = ver.stdout.strip()
    except Exception as e:
        info["cli_version_line"] = f"error: {e}"
    try:
        pyv = subprocess.run([shutil.which("python") or "python", "-c",
                              "import sys; print(sys.version.split()[0]); import pandas, numpy; print(pandas.__version__); print(numpy.__version__)"],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        lines = pyv.stdout.strip().splitlines()
        info["path_python_version"] = lines[0] if len(lines) > 0 else None
        info["pandas_version"] = lines[1] if len(lines) > 1 else None
        info["numpy_version"] = lines[2] if len(lines) > 2 else None
    except Exception as e:
        info["path_python_check_error"] = str(e)
    if os.name == "nt":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            ms = MEMORYSTATUSEX(); ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
            info["total_ram_MB"] = round(ms.ullTotalPhys / 1048576.0, 1)
            info["avail_ram_MB_at_start"] = round(ms.ullAvailPhys / 1048576.0, 1)
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            info["cpu_name"] = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
            winreg.CloseKey(k)
        except Exception as e:
            info["env_extra_error"] = str(e)
    info["inputs"] = []
    for p in sorted(inputs_dir.glob("*")):
        if p.is_file():
            info["inputs"].append({"file": p.name, "size_bytes": p.stat().st_size, "sha256": sha256_file(p)})
    return info


# ---------------- main runner ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["pilot", "formal"], default="pilot")
    ap.add_argument("--authorization", default="", help="formal phase requires exact phrase")
    ap.add_argument("--product-run", default=str(DEFAULT_P3_RUN))
    ap.add_argument("--inputs", default=str(DEFAULT_INPUTS))
    ap.add_argument("--summary", default=str(DEFAULT_SUMMARY))
    ap.add_argument("--work", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--warmup", type=int, default=None)
    ap.add_argument("--repeats", type=int, default=None)
    ap.add_argument("--trial-warmup", type=int, default=None)
    ap.add_argument("--trial-repeats", type=int, default=None)
    ap.add_argument("--mem-warmup", type=int, default=None)
    ap.add_argument("--mem-repeats", type=int, default=None)
    ap.add_argument("--datasets", default="")
    ap.add_argument("--skip-memory", action="store_true")
    ap.add_argument("--skip-trial", action="store_true")
    args = ap.parse_args()

    is_formal = args.phase == "formal"
    if is_formal:
        if args.authorization != AUTH_PHRASE:
            print(json.dumps({"error": "formal phase requires exact authorization phrase", "expected": AUTH_PHRASE}, ensure_ascii=False))
            return 2
        warmup = 3 if args.warmup is None else args.warmup
        repeats = 5 if args.repeats is None else args.repeats
        trial_warmup = 1 if args.trial_warmup is None else args.trial_warmup
        trial_repeats = 3 if args.trial_repeats is None else args.trial_repeats
        mem_warmup = 1 if args.mem_warmup is None else args.mem_warmup
        mem_repeats = 2 if args.mem_repeats is None else args.mem_repeats
        default_work = Path(r"D:\csvbench_work\statflow_5_9\formal")
        default_out = WORKSPACE / "statflow" / "evidence_5_9" / "formal"
    else:
        warmup = 1 if args.warmup is None else args.warmup
        repeats = 1 if args.repeats is None else args.repeats
        trial_warmup = 0 if args.trial_warmup is None else args.trial_warmup
        trial_repeats = 1 if args.trial_repeats is None else args.trial_repeats
        mem_warmup = 0 if args.mem_warmup is None else args.mem_warmup
        mem_repeats = 1 if args.mem_repeats is None else args.mem_repeats
        default_work = Path(r"D:\csvbench_work\statflow_5_9\pilot")
        default_out = WORKSPACE / "statflow" / "evidence_5_9" / "prep"

    work = Path(args.work) if args.work else default_work
    out = Path(args.out) if args.out else default_out
    if is_formal and out.exists() and any(out.iterdir()):
        print(json.dumps({"error": "formal output dir exists and is not empty; use a fresh dir", "out": str(out)}, ensure_ascii=False))
        return 2
    if work.exists():
        shutil.rmtree(work)
    if out.exists() and not is_formal:
        shutil.rmtree(out)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "product_results").mkdir(parents=True, exist_ok=True)

    # copy fixed P3 run dir to ASCII work path; verify source hash recorded
    src_run = Path(args.product_run)
    run_dir = work / "run"
    shutil.copytree(src_run, run_dir)
    exe = run_dir / "StatFlowCli.exe"
    worker = run_dir / "statflow_worker.py"

    # copy inputs to ASCII work path; verify hashes against manifest
    src_inputs = Path(args.inputs)
    inputs = work / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    manifest = load_json(src_inputs / "manifest.json")
    for item in manifest["datasets"]:
        shutil.copy2(src_inputs / item["file"], inputs / item["file"])
    shutil.copy2(src_inputs / "ai_survey_dict.json", inputs / "ai_survey_dict.json")
    shutil.copy2(src_inputs / "review_log_exclude_0088.jsonl", inputs / "review_log_exclude_0088.jsonl")
    shutil.copy2(Path(args.summary), inputs / "formal_summary_snapshot.csv")
    dict_path = inputs / "ai_survey_dict.json"
    review_path = inputs / "review_log_exclude_0088.jsonl"
    summary_path = inputs / "formal_summary_snapshot.csv"
    for item in manifest["datasets"]:
        got = sha256_file(inputs / item["file"])
        assert got == item["sha256"], f"input hash mismatch {item['file']}"
    assert sha256_file(dict_path) == manifest["dictionary"]["sha256"]

    env_start = collect_env(exe, worker, summary_path, inputs)
    print(json.dumps({"phase": args.phase, "exe_sha256": env_start["exe_sha256"], "worker_sha256": env_start["worker_sha256"],
                      "warmup": warmup, "repeats": repeats, "trial_warmup": trial_warmup, "trial_repeats": trial_repeats,
                      "mem_warmup": mem_warmup, "mem_repeats": mem_repeats}, ensure_ascii=False), flush=True)

    dataset_list = manifest["datasets"]
    if args.datasets:
        wanted = set(args.datasets.split(","))
        dataset_list = [d for d in dataset_list if d["dataset_id"] in wanted]
    out_root = work / "out"
    out_root.mkdir(parents=True, exist_ok=True)

    raw_runs_path = out / "raw_runs.jsonl"
    mem_path = out / "memory_probes.jsonl"
    trial_path = out / "trial_probes.jsonl"
    digest_path = out / "stats_digests.jsonl"
    hashes_csv = out / "result_hashes.csv"
    raw_runs = open(raw_runs_path, "w", encoding="utf-8", newline="\n")
    mem_f = open(mem_path, "w", encoding="utf-8", newline="\n")
    trial_f = open(trial_path, "w", encoding="utf-8", newline="\n")
    digest_f = open(digest_path, "w", encoding="utf-8", newline="\n")
    hashes_f = open(hashes_csv, "w", encoding="utf-8", newline="\n")
    hashes_f.write("dataset_id,path,kind,block,repeat,status,rc,result_sha256,result_size_bytes,norm_results_sha256,internal_ms\n")

    seq = {"timing": 0, "memory": 0, "trial": 0}

    def base_fields(ds):
        return {"dataset_id": ds["dataset_id"], "distribution": ds["distribution"], "rows": ds["rows"],
                "size_bytes": ds["size_bytes"], "input_sha256": ds["sha256"]}

    def recommend_cmd(ds, out_json, req):
        return [str(exe), "recommend", "--summary", str(summary_path), "--input", str(inputs / ds["file"]),
                "--priority", "balanced", "--weights", "50,30,20", "--budget-mb", "200",
                "--out", str(out_json), "--request-id", req]

    def analyze_cmd(ds, engine, out_json, req):
        return [str(exe), "analyze", "--input", str(inputs / ds["file"]), "--dict", str(dict_path),
                "--engine", engine, "--review-log", str(review_path), "--out", str(out_json), "--request-id", req]

    def export_cmd(an_json, html, env_json, req):
        return [str(exe), "export", "--analysis", str(an_json), "--format", "html", "--out", str(html),
                "--result-json", str(env_json), "--request-id", req]

    PATH_ABBR = {"default_direct": "d", "recommend_then_execute": "r", "manual_fastest": "m"}

    def execute_path(ds, path_key, di, block, kind, order):
        """Execute one path sample: optional recommend then analyze then export."""
        seq["timing"] += 1
        ds_dir = out_root / ds["dataset_id"] / path_key
        ds_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{kind}_b{block}_{path_key}"
        rec_out = ds_dir / f"{stem}_recommend.json"
        an_out = ds_dir / f"{stem}_analysis.json"
        html_out = ds_dir / f"{stem}_report.html"
        exp_env = ds_dir / f"{stem}_export_env.json"
        pa = PATH_ABBR[path_key]; kb = "w" if kind == "warmup" else "f"
        rec = None
        t_path0 = time.perf_counter()
        if path_key == "recommend_then_execute":
            req = f"{args.phase[0]}{di}_{pa}_{kb}{block}_r"
            r = run_cmd(recommend_cmd(ds, rec_out, req), run_dir)
            rec = {"cmd": recommend_cmd(ds, rec_out, req), "req": req, "wall_ms": r["wall_ms"], "rc": r["returncode"],
                   "stdout": r["stdout"], "stderr": r["stderr"], "out": str(rec_out)}
        engine = PATH_ENGINE[path_key]
        req_a = f"{args.phase[0]}{di}_{pa}_{kb}{block}_a"
        cmd_a = analyze_cmd(ds, engine, an_out, req_a)
        ra = run_cmd(cmd_a, run_dir)
        path_wall = (time.perf_counter() - t_path0) * 1000.0
        j = load_json(an_out) if an_out.exists() else None
        ok = bool(ra["returncode"] == 0 and result_ok(j))
        internal = j["results"]["analysis_meta"]["analysis_elapsed_ms"] if ok else None
        actual_engine = (j.get("engine") or {}) if j else {}
        # export timed separately; after first usable result is captured
        export = {"wall_ms": None, "rc": None}
        if ok and ra["returncode"] == 0:
            req_e = f"{args.phase[0]}{di}_{pa}_{kb}{block}_e"
            ce = export_cmd(an_out, html_out, exp_env, req_e)
            re_ = run_cmd(ce, run_dir)
            export = {"wall_ms": re_["wall_ms"], "rc": re_["returncode"], "cmd": ce, "req": req_e,
                      "html_size_bytes": html_out.stat().st_size if html_out.exists() else None,
                      "ok": re_["returncode"] == 0 and html_out.exists() and exp_env.exists()}
        rec_checks = None
        if rec is not None:
            rj = load_json(rec_out) if rec_out.exists() else None
            adv = ((rj or {}).get("estimate_advice") or {}) if isinstance(rj, dict) else {}
            sug = adv.get("suggested_trial") or {}
            rec_checks = {"rc_ok": rec["rc"] == 0, "status": (rj or {}).get("status"),
                          "mode": (rj or {}).get("mode"),
                          "is_formal_recommendation": (rj or {}).get("is_formal_recommendation"),
                          "estimated": adv.get("estimated"), "suggested_engine": sug.get("engine_id"),
                          "suggested_config_id": sug.get("config_id"),
                          "recommended": (rj or {}).get("recommended"),
                          "advice_ok": bool((rj or {}).get("status") == "ok" and (rj or {}).get("mode") == "unknown_survey_estimate_only"
                                            and (rj or {}).get("is_formal_recommendation") is False and sug.get("engine_id") == RECO_SUGGESTED_ENGINE
                                            and sug.get("config_id") == RECO_SUGGESTED_CONFIG)}
        row = {
            "seq": seq["timing"], "phase": args.phase, "run_kind": kind, "block": block, "repeat": 0,
            "path": path_key, "path_cn": PATH_CN[path_key], "engine_requested": engine, "order": order,
            **base_fields(ds),
            "path_wall_ms": path_wall, "reco_wall_ms": (rec["wall_ms"] if rec else None),
            "reco_rc": (rec["rc"] if rec else None), "reco_checks": rec_checks,
            "analyze_wall_ms": ra["wall_ms"], "analyze_rc": ra["returncode"],
            "analyze_internal_ms": internal, "ok": ok,
            "actual_engine": actual_engine, "result_file": str(an_out), "cmd_analyze": cmd_a,
            "stdout_analyze": ra["stdout"], "stderr_analyze": ra["stderr"],
            "export_wall_ms": export.get("wall_ms"), "export_rc": export.get("rc"),
            "export_ok": export.get("ok"), "export_html_size_bytes": export.get("html_size_bytes"),
            "result_sha256": sha256_file(an_out) if an_out.exists() else None,
            "result_size_bytes": an_out.stat().st_size if an_out.exists() else None,
            "norm_results_sha256": norm_results_hash(j) if ok else None,
        }
        raw_runs.write(json.dumps(row, ensure_ascii=False) + "\n")
        raw_runs.flush()
        hashes_f.write(f"{ds['dataset_id']},{path_key},{kind},{block},0,{'ok' if ok else 'failed'},{ra['returncode']},"
                       f"{row['result_sha256']},{row['result_size_bytes']},{row['norm_results_sha256']},{internal}\n")
        hashes_f.flush()
        return row, j

    # startup baseline: --version wall times before and after session
    def measure_startup(n=20):
        vals = []
        for _ in range(n):
            r = run_cmd([str(exe), "--version"], run_dir)
            vals.append(r["wall_ms"])
        return {"n": n, "samples_ms": vals, "summary": summarize(vals)}

    startup_before = measure_startup(20)
    print(json.dumps({"startup_version_median_ms": startup_before["summary"]["median"]}, ensure_ascii=False), flush=True)

    refs = {}
    verification = {}
    canonical = {}

    for di, ds in enumerate(dataset_list):
        print(f"[{now_utc()}] dataset {ds['dataset_id']} ({ds['rows']} rows, {ds['size_bytes']} B)", flush=True)
        refs[ds["dataset_id"]] = V.compute_reference(inputs / ds["file"], dict_path, review_path)
        verification[ds["dataset_id"]] = {"rows": ds["rows"], "size_bytes": ds["size_bytes"], "input_sha256": ds["sha256"],
                                          "paths": {}, "errors": []}
        # ---- timing blocks: warmup then formal, interleaved order across paths ----
        for kind, total_blocks in (("warmup", warmup), ("formal", repeats)):
            for block in range(total_blocks):
                order = [PATHS[(block + di) % 3], PATHS[(block + di + 1) % 3], PATHS[(block + di + 2) % 3]]
                for pos, path_key in enumerate(order):
                    row, j = execute_path(ds, path_key, di, block, kind, pos)
                    if kind == "warmup":
                        continue
                    # formal: verify + digest + canonical
                    checks = 0; errs = []
                    if row["ok"]:
                        digest_f.write(json.dumps({"seq": row["seq"], **base_fields(ds), "path": path_key, "block": block,
                                                   "repeat": 0, "engine": row["actual_engine"],
                                                   "norm_results_sha256": row["norm_results_sha256"],
                                                   "digest": stats_digest(j)}, ensure_ascii=False) + "\n")
                        digest_f.flush()
                        if path_key == "default_direct" and block == 0:
                            gz = out / "product_results" / f"{ds['dataset_id']}_canonical.json.gz"
                            with open(out_root / ds["dataset_id"] / path_key / f"formal_b{block}_{path_key}_analysis.json", "rb") as fsrc, gzip.open(gz, "wb", compresslevel=6) as fdst:
                                shutil.copyfileobj(fsrc, fdst)
                            canonical[ds["dataset_id"]] = {"file": gz.name, "size_bytes": gz.stat().st_size,
                                                           "sha256": sha256_file(gz), "source_path": f"out/{ds['dataset_id']}/{path_key}/formal_b{block}_{path_key}_analysis.json",
                                                           "note": "full analyze JSON of first formal default_direct run; all paths/repeats have identical normalized results (hash checked)"}
                    else:
                        verification[ds["dataset_id"]]["errors"].append({"path": path_key, "block": block, "check": "status", "actual": row.get("analyze_rc")})
        # ---- memory probes ----
        if not args.skip_memory:
            for mk in range(mem_warmup + mem_repeats):
                kind = "memory_warmup" if mk < mem_warmup else f"memory_probe_{mk - mem_warmup}"
                order = [PATHS[(mk + di) % 3], PATHS[(mk + di + 1) % 3], PATHS[(mk + di + 2) % 3]]
                for path_key in order:
                    md = out_root / ds["dataset_id"] / "memory"
                    md.mkdir(parents=True, exist_ok=True)
                    stem = f"{kind}_{path_key}"
                    parts = []
                    if path_key == "recommend_then_execute":
                        rec_out = md / f"{stem}_rec.json"
                        req = f"mem_{ds['dataset_id']}_{path_key}_{mk}_rec"
                        cmd = recommend_cmd(ds, rec_out, req)
                        r = run_with_memory_sampler(cmd, run_dir)
                        rj = load_json(rec_out) if rec_out.exists() else None
                        parts.append({"stage": "recommend", "cmd": cmd, "wall_ms": r["wall_ms"], "rc": r["returncode"],
                                      "ok": rj is not None and rj.get("status") == "ok", "mem": r["mem"]})
                    engine = PATH_ENGINE[path_key]
                    an_out = md / f"{stem}_an.json"
                    req = f"mem_{ds['dataset_id']}_{path_key}_{mk}_an"
                    cmd = analyze_cmd(ds, engine, an_out, req)
                    r = run_with_memory_sampler(cmd, run_dir)
                    j = load_json(an_out) if an_out.exists() else None
                    parts.append({"stage": "analyze", "cmd": cmd, "wall_ms": r["wall_ms"], "rc": r["returncode"],
                                  "ok": result_ok(j), "internal_ms": (j["results"]["analysis_meta"]["analysis_elapsed_ms"] if result_ok(j) else None),
                                  "mem": r["mem"]})
                    ws_peaks = [p["mem"]["ws_sum_peak_MB"] for p in parts if p["mem"].get("ws_sum_peak_MB") is not None]
                    rec = {"seq": seq["memory"], "kind": kind, "path": path_key, "path_cn": PATH_CN[path_key],
                           "engine": engine, "order": mk, **base_fields(ds), "parts": parts,
                           "path_ws_sum_peak_MB": (max(ws_peaks) if ws_peaks else None),
                           "all_ok": all(p["ok"] for p in parts)}
                    seq["memory"] += 1
                    mem_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    mem_f.flush()

        # ---- trial read-only probes (B, C, F) ----
        if not args.skip_trial:
            for engine in ["B", "C", "F"]:
                for tk in range(trial_warmup + trial_repeats):
                    kind = "trial_warmup" if tk < trial_warmup else f"trial_probe_{tk - trial_warmup}"
                    td = out_root / ds["dataset_id"] / "trial"
                    td.mkdir(parents=True, exist_ok=True)
                    tout = td / f"{kind}_{engine}.json"
                    req = f"tr_{ds['dataset_id']}_{engine}_{kind}"
                    cmd = [str(exe), "trial", "--input", str(inputs / ds["file"]), "--engine", engine,
                           "--max-records", "1000000", "--out", str(tout), "--request-id", req]
                    r = run_cmd(cmd, run_dir)
                    tj = load_json(tout) if tout.exists() else None
                    rec = {"seq": seq["trial"], "kind": kind, "engine_id": engine, **base_fields(ds),
                           "wall_ms": r["wall_ms"], "rc": r["returncode"],
                           "status": (tj or {}).get("status"), "ok": result_ok(tj),
                           "records_read": (tj or {}).get("records_read"), "records_total": (tj or {}).get("records_total"),
                           "timing": (tj or {}).get("timing"), "cmd": cmd,
                           "stdout": r["stdout"], "stderr": r["stderr"]}
                    seq["trial"] += 1
                    trial_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    trial_f.flush()
        print(f"[{now_utc()}] dataset {ds['dataset_id']} done (timing seq={seq['timing']}, mem={seq['memory']}, trial={seq['trial']})", flush=True)

    startup_after = measure_startup(20)
    raw_runs.close(); mem_f.close(); trial_f.close(); digest_f.close(); hashes_f.close()

    # ---- budget probes (formal + pilot; one set per phase) ----
    bp_out = out_root / "budget_probes"
    bp_out.mkdir(parents=True, exist_ok=True)
    budget_probes = []
    formal_ds = "plain_10mb_300000_20261220"
    for tag, extra in [
        ("budget_1MB_fail", ["--dataset-id", formal_ds, "--budget-mb", "1"]),
        ("budget_80MB_boundary", ["--dataset-id", formal_ds, "--budget-mb", "80"]),
        ("budget_200MB_default", ["--dataset-id", formal_ds, "--budget-mb", "200"]),
    ]:
        o = bp_out / f"recommend_{tag}.json"
        cmd = [str(exe), "recommend", "--summary", str(summary_path), "--priority", "balanced", "--weights", "50,30,20",
               "--out", str(o), "--request-id", f"bp_{tag}"] + extra
        r = run_cmd(cmd, run_dir)
        j = load_json(o) if o.exists() else {}
        budget_probes.append({"tag": tag, "cmd": cmd, "wall_ms": r["wall_ms"], "rc": r["returncode"],
                              "status": j.get("status"), "mode": j.get("mode"), "eligible_count": j.get("eligible_count"),
                              "excluded_count": j.get("excluded_count"),
                              "recommended": (j.get("recommended") or {}).get("config_id"),
                              "recommended_engine": (j.get("recommended") or {}).get("engine_id"),
                              "recommended_score": (j.get("recommended") or {}).get("score"),
                              "no_candidate": j.get("no_candidate"),
                              "candidates": [{"config_id": c.get("config_id"), "eligible": c.get("eligible"),
                                              "score": c.get("score"),
                                              "exclusion_codes": [x.get("code") for x in (c.get("exclusion_reasons") or [])],
                                              "peak_MB_max": (c.get("raw") or {}).get("peak_MB_max")} for c in (j.get("candidates") or [])]})
    (out / "budget_probes.json").write_text(json.dumps(budget_probes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # also record unknown-survey budget note: budget is not a filter when no formal evidence
    unknown_ds = dataset_list[0]
    uo = bp_out / "recommend_unknown_budget_1MB.json"
    ucmd = [str(exe), "recommend", "--summary", str(summary_path), "--input", str(inputs / unknown_ds["file"]),
            "--priority", "balanced", "--weights", "50,30,20", "--budget-mb", "1", "--out", str(uo), "--request-id", "bp_unknown_1mb"]
    ur = run_cmd(ucmd, run_dir)
    uj = load_json(uo) if uo.exists() else {}
    unknown_note = {"tag": "unknown_survey_budget_1MB", "cmd": ucmd, "wall_ms": ur["wall_ms"], "rc": ur["returncode"],
                    "mode": uj.get("mode"), "recommended": uj.get("recommended"),
                    "estimate_advice": uj.get("estimate_advice"),
                    "note": "未知问卷模式没有正式候选，预算不构成候选过滤/失败；仅返回估计性试读建议"}

    # ---- verify formal consistency across blocks/repeats and paths ----
    raw_rows = [json.loads(l) for l in raw_runs_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    for ds in dataset_list:
        did = ds["dataset_id"]
        v = verification[did]
        # realize verification from actual rows (re-read files for full verify on all formal formal runs)
        formal_rows = [r for r in raw_rows if r["dataset_id"] == did and r["run_kind"] == "formal"]
        first_hash = {}
        base_checks = None
        errs = []
        for path_key in PATHS:
            prows = [r for r in formal_rows if r["path"] == path_key]
            v["paths"].setdefault(path_key, {})
            v["paths"][path_key]["planned_repeats"] = len(prows)
            v["paths"][path_key]["valid"] = sum(1 for r in prows if r.get("ok"))
            if len(prows) != repeats:
                errs.append({"path": path_key, "check": "planned_count", "expected": repeats, "actual": len(prows)})
            for r in sorted(prows, key=lambda x: x["block"]):
                if not r.get("ok"):
                    errs.append({"path": path_key, "block": r["block"], "check": "status", "rc": r.get("analyze_rc")})
                    continue
                if not r.get("export_ok"):
                    errs.append({"path": path_key, "block": r["block"], "check": "export_ok", "export_rc": r.get("export_rc")})
                if path_key == "recommend_then_execute":
                    rc_ = r.get("reco_checks") or {}
                    if not rc_.get("advice_ok"):
                        errs.append({"path": path_key, "block": r["block"], "check": "recommend_advice", "actual": rc_})
                    ae = r.get("actual_engine") or {}
                    if ae.get("engine_id") != RECO_SUGGESTED_ENGINE or ae.get("config_id") != RECO_SUGGESTED_CONFIG:
                        errs.append({"path": path_key, "block": r["block"], "check": "recommended_config_used", "actual": ae})
                if path_key not in first_hash:
                    first_hash[path_key] = r["norm_results_sha256"]
                    j = load_json(r["result_file"])
                    checks, e = V.verify_result(j, refs[did])
                    v["paths"][path_key]["checks"] = checks
                    v["paths"][path_key]["verified_blocks"] = [r["block"]]
                    for x in e[:30]:
                        errs.append({"path": path_key, "block": r["block"], **x})
                else:
                    if r["norm_results_sha256"] != first_hash[path_key]:
                        errs.append({"path": path_key, "block": r["block"], "check": "norm_hash_repeat_mismatch",
                                     "expected": first_hash[path_key], "actual": r["norm_results_sha256"]})
            if path_key in first_hash:
                v["paths"][path_key]["sha256"] = first_hash[path_key]
        # cross path equality
        if len(set(first_hash.values())) != 1:
            errs.append({"check": "cross_path_results_mismatch", "hashes": first_hash})
        else:
            v["cross_path_equal"] = True
            v["cross_path_sha256"] = next(iter(first_hash.values()))
        v["errors"] = errs
        v["pass"] = (len(errs) == 0)
        v["verification_gate"] = "PASS" if v["pass"] else "FAIL"

    # ---- budget probe checks ----
    bchk = []
    def bcheck(cond, name, detail=None):
        bchk.append({"check": name, "pass": bool(cond), "detail": detail})
    by_tag = {b["tag"]: b for b in budget_probes}
    b1 = by_tag.get("budget_1MB_fail", {})
    b80 = by_tag.get("budget_80MB_boundary", {})
    b200 = by_tag.get("budget_200MB_default", {})
    bcheck(b1.get("rc") == 0 and b1.get("status") == "ok" and b1.get("mode") == "formal_comparable_set" and b1.get("eligible_count") == 0
           and b1.get("excluded_count") == 10 and b1.get("recommended") is None and isinstance(b1.get("no_candidate"), dict)
           and all(c["exclusion_codes"] == ["budget_exceeded"] for c in (b1.get("candidates") or [])),
           "budget_1MB_all_excluded_no_candidate", {"eligible": b1.get("eligible_count"), "excluded": b1.get("excluded_count"), "no_candidate": bool(b1.get("no_candidate"))})
    bcheck(b80.get("rc") == 0 and b80.get("eligible_count") == 8 and b80.get("excluded_count") == 2
           and b80.get("recommended") == "B_sync_csvparser_v5.10.1" and b80.get("recommended_engine") == "B"
           and sorted([c["config_id"] for c in (b80.get("candidates") or []) if not c["eligible"]]) == ["E_pandas3.0.1_full", "F_pandas3.0.1_c50000"],
           "budget_80MB_boundary_EF_excluded_B_recommended", {"eligible": b80.get("eligible_count"), "recommended": b80.get("recommended")})
    bcheck(b200.get("rc") == 0 and b200.get("eligible_count") == 10 and b200.get("excluded_count") == 0
           and b200.get("recommended") == "B_sync_csvparser_v5.10.1",
           "budget_200MB_all_eligible_B_recommended", {"eligible": b200.get("eligible_count"), "recommended": b200.get("recommended")})
    bcheck(unknown_note.get("rc") == 0 and unknown_note.get("mode") == "unknown_survey_estimate_only" and unknown_note.get("recommended") is None
           and ((unknown_note.get("estimate_advice") or {}).get("suggested_trial") or {}).get("engine_id") == "F",
           "unknown_survey_ignores_budget_returns_estimate_advice", {"mode": unknown_note.get("mode")})
    budget_checks_pass = all(x["pass"] for x in bchk)

    # canonical meta (per dataset, one result)
    verification_doc = {
        "phase": args.phase, "reference": "independent Python stdlib reimplementation (verify_5_9.py); does not call product",
        "tolerances": {"counts_ids_lists": "exact", "floats": "|actual-expected| <= 1e-9*max(1,|expected|)"},
        "normalization_for_cross_path": "results minus results.analysis_meta; warnings included; request/engine/call_evidence excluded by construction",
        "datasets": verification, "all_datasets_pass": all(v["pass"] for v in verification.values()),
        "budget_checks": bchk, "budget_checks_pass": budget_checks_pass,
        "all_pass": all(v["pass"] for v in verification.values()) and budget_checks_pass,
    }
    (out / "verification.json").write_text(json.dumps(verification_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # ---- aggregate summaries ----
    mem_rows = [json.loads(l) for l in mem_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    trial_rows = [json.loads(l) for l in trial_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    trial_edge = {}
    mem_edge = {}
    for ds in dataset_list:
        did = ds["dataset_id"]
        trial_edge[did] = {}
        for eng in ["B", "C", "F"]:
            tr = [r for r in trial_rows if r["dataset_id"] == did and r["engine_id"] == eng and r["kind"].startswith("trial_probe")]
            vals = [r["timing"]["elapsed_ms"] for r in tr if r.get("ok") and r.get("timing")]
            trial_edge[did][eng] = summarize(vals)
        mem_edge[did] = {}
        for path_key in PATHS:
            mr = [r for r in mem_rows if r["dataset_id"] == did and r["path"] == path_key and r["kind"].startswith("memory_probe")]
            ws = [r["path_ws_sum_peak_MB"] for r in mr if r.get("path_ws_sum_peak_MB") is not None]
            mem_edge[did][path_key] = {"probes": len(mr), "ws_sum_peak_MB_max": (max(ws) if ws else None),
                                       "all_ok": all(r.get("all_ok") for r in mr) if mr else None}

    summary_rows = []
    for ds in dataset_list:
        did = ds["dataset_id"]
        base_hash = verification[did].get("cross_path_sha256")
        for path_key in PATHS:
            fr = [r for r in raw_rows if r["dataset_id"] == did and r["path"] == path_key and r["run_kind"] == "formal" and r.get("ok")]
            fr = sorted(fr, key=lambda x: x["block"])
            path_ms = [r["path_wall_ms"] for r in fr]
            reco_ms = [r["reco_wall_ms"] for r in fr if r.get("reco_wall_ms") is not None]
            an_wall = [r["analyze_wall_ms"] for r in fr]
            internal = [r["analyze_internal_ms"] for r in fr if r.get("analyze_internal_ms") is not None]
            exp_ms = [r["export_wall_ms"] for r in fr if r.get("export_wall_ms") is not None]
            read_med = trial_edge[did][PATH_ENGINE[path_key]]["median"]
            int_med = summarize(internal)["median"]
            stats_est = ((int_med - read_med) if (int_med is not None and read_med is not None) else None)
            summary_rows.append({
                **base_fields(ds), "path": path_key, "path_cn": PATH_CN[path_key], "engine": PATH_ENGINE[path_key],
                "checksum_equal": bool(base_hash and all(r["norm_results_sha256"] == base_hash for r in fr)),
                "n_valid": len(fr), "planned_repeats": repeats,
                "path_first_usable_ms": summarize(path_ms),
                "recommend_ms": summarize(reco_ms) if reco_ms else None,
                "analyze_wall_ms": summarize(an_wall),
                "analysis_internal_ms": summarize(internal),
                "trial_read_est_ms": trial_edge[did][PATH_ENGINE[path_key]],
                "stats_est_ms": stats_est,
                "export_ms": summarize(exp_ms) if exp_ms else None,
                "memory": mem_edge[did][path_key],
                "engine_actual": (fr[0].get("actual_engine") if fr else None),
            })
    (out / "summary.json").write_text(json.dumps({"phase": args.phase, "startup_baseline_before": startup_before,
                                                  "startup_baseline_after": startup_after,
                                                  "rows": summary_rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    # compact CSV
    with open(out / "summary.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["dataset_id", "distribution", "rows", "size_bytes", "input_sha256", "path", "engine", "n_valid",
                    "path_median_ms", "path_min_ms", "path_max_ms", "reco_median_ms", "analyze_wall_median_ms",
                    "internal_median_ms", "trial_read_median_ms", "stats_est_ms", "export_median_ms",
                    "memory_ws_sum_peak_MB", "checksum_equal"])
        for r in summary_rows:
            w.writerow([r["dataset_id"], r["distribution"], r["rows"], r["size_bytes"], r["input_sha256"], r["path"],
                        r["engine"], r["n_valid"], r["path_first_usable_ms"]["median"], r["path_first_usable_ms"]["min"],
                        r["path_first_usable_ms"]["max"], (r["recommend_ms"] or {}).get("median"),
                        r["analyze_wall_ms"]["median"], r["analysis_internal_ms"]["median"],
                        r["trial_read_est_ms"]["median"], r["stats_est_ms"], (r["export_ms"] or {}).get("median"),
                        r["memory"]["ws_sum_peak_MB_max"], r["checksum_equal"]])

    # comparisons/ratios per dataset (using medians)
    comparisons = []
    for ds in dataset_list:
        did = ds["dataset_id"]
        rows = {r["path"]: r for r in summary_rows if r["dataset_id"] == did}
        d = rows.get("default_direct", {}); rec = rows.get("recommend_then_execute", {}); man = rows.get("manual_fastest", {})
        dm = (d.get("path_first_usable_ms") or {}).get("median")
        rm = (rec.get("path_first_usable_ms") or {}).get("median")
        mm = (man.get("path_first_usable_ms") or {}).get("median")
        reco_ms = (rec.get("recommend_ms") or {}).get("median") or 0.0
        min_cb = min(dm, mm) if (dm is not None and mm is not None) else None
        fastest_cb = ("C" if dm < mm else ("B" if mm < dm else "tie")) if (dm is not None and mm is not None) else None
        comparisons.append({
            "dataset_id": did, "distribution": ds["distribution"], "rows": ds["rows"],
            "median_default_ms": dm, "median_recommended_path_ms": rm, "median_manual_fastest_ms": mm,
            "recommend_command_median_ms": reco_ms,
            "recommended_extra_vs_manual_ms": (rm - mm) if (rm is not None and mm is not None) else None,
            "recommended_extra_vs_manual_pct": ((rm - mm) / mm * 100.0) if (rm is not None and mm not in (None, 0)) else None,
            "recommended_path_vs_manual_ratio": (rm / mm) if (rm is not None and mm not in (None, 0)) else None,
            "manual_b_vs_default_c_pct": ((mm - dm) / dm * 100.0) if (mm is not None and dm not in (None, 0)) else None,
            "default_vs_manual_ms": (dm - mm) if (dm is not None and mm is not None) else None,
            "default_vs_manual_pct": ((dm - mm) / mm * 100.0) if (dm is not None and mm not in (None, 0)) else None,
            "fastest_qualified_control_median_ms": min_cb,
            "fastest_qualified_control_engine": fastest_cb,
            "fastest_qualified_basis": "min of measured default C and pre-run-selected manual B medians; pre-run all-engine selection on main sizes chose B; if C is faster on a dataset this is recorded as a negative/nuance result",
            "recommended_extra_vs_fastest_qualified_ms": ((rm - min_cb) if (rm is not None and min_cb is not None) else None),
            "recommended_extra_vs_fastest_qualified_pct": (((rm - min_cb) / min_cb * 100.0) if (rm is not None and min_cb not in (None, 0)) else None),
            "recommended_path_vs_fastest_qualified_ratio": ((rm / min_cb) if (rm is not None and min_cb not in (None, 0)) else None),
            "recommended_engine": PATH_ENGINE["recommend_then_execute"],
            "manual_engine": PATH_ENGINE["manual_fastest"],
            "recommended_engine_is_fastest_qualified": (PATH_ENGINE["recommend_then_execute"] == fastest_cb),
            "recommended_path_slower_than_manual": ((rm > mm) if (rm is not None and mm is not None) else None),
            "recommended_path_slower_than_fastest_qualified": ((rm > min_cb) if (rm is not None and min_cb is not None) else None),
            "checksum_equal": all(rows[p].get("checksum_equal") for p in PATHS if p in rows),
        })
    (out / "comparisons.json").write_text(json.dumps(comparisons, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    meta = {
        "phase": args.phase, "start_utc": env_start["timestamp_utc"], "end_utc": now_utc(),
        "authorization_phrase_used": (args.authorization if is_formal else None),
        "formal_authorized": is_formal,
        "warmup_blocks": warmup, "formal_blocks": repeats,
        "trial_warmup": trial_warmup, "trial_repeats": trial_repeats,
        "memory_warmup": mem_warmup, "memory_repeats": mem_repeats,
        "input_manifest": manifest, "formal_summary_snapshot": {"source": str(DEFAULT_SUMMARY), "sha256": sha256_file(summary_path), "size_bytes": summary_path.stat().st_size},
        "exe": str(exe), "exe_sha256": sha256_file(exe), "worker_sha256": sha256_file(worker),
        "source_product_run_dir": str(src_run),
        "work_dir": str(work), "out_dir": str(out),
        "startup_baseline_before": startup_before, "startup_baseline_after": startup_after,
        "verification_all_pass": verification_doc["all_pass"],
        "verification_gate": "PASS" if verification_doc["all_pass"] else "FAIL",
        "unknown_survey_budget_note": unknown_note,
        "canonical_results": canonical,
        "environment": env_start,
        "limitations": [
            "P3 GUI exposes only two built-in sample files (O6); 500-10000 row surveys cannot be imported via GUI. Product batches use the same P3-embedded StatFlowCli.exe subprocess that GUI buttons invoke; GUI click latency/render is not measured here (covered functionally by 5.8).",
            "Timing samples are wall-clock on a shared Windows desktop; warmups and interleaved path order reduce but do not eliminate drift.",
            "Startup baseline is measured separately via --version; do not algebraically combine medians of startup/trial/analyze/export to reproduce path_first_usable_ms (only path_first_usable_ms is directly measured per sample; internal/read/stats estimates are separate probes).",
            "stats_est_ms = median(analysis_elapsed_ms) - median(trial.timing.elapsed_ms) across separate runs; it is a derived signed estimate, not a same-run decomposition; when <= 0 the stats share is below noise/worker-startup variance and cannot be resolved by this subtraction.",
            "Memory probes are separate from timing runs to avoid sampler overhead; working-set sampling is discrete (requested 2 ms) and per-pid peaks are not simultaneous; ws_sum_peak is a sampled lower bound of simultaneous whole-tree working set.",
            "Simulated questionnaires are for function/performance validation only, not market inference; 500 responses is a typical survey size, not big data.",
            "Exports are timed after first usable result and excluded from path_first_usable_ms.",
        ],
    }
    (out / "phase_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"done": True, "phase": args.phase, "out": str(out),
                      "verification_gate": meta["verification_gate"],
                      "verification_all_pass": verification_doc["all_pass"],
                      "datasets": len(dataset_list), "timing_runs": seq["timing"], "mem_probes": seq["memory"],
                      "trial_probes": seq["trial"]}, ensure_ascii=False), flush=True)
    return 0 if verification_doc["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
