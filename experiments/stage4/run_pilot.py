import argparse
import csv
import ctypes
import json
import os
import shutil
import statistics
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


def free_phys_bytes():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return int(m.ullAvailPhys)
    return None


def config_obj(which):
    table = {
        "A": ("A_native_v1", "A", "native_stream", "csvbench-native", "core-0.1.0", 1, None, {"parser": "native_streaming"}),
        "B": ("B_sync_csvparser_v5.10.1", "B", "sync", "vincentlaucsb/csv-parser", "5.10.1", 1, None, {"threading": False}),
        "C": ("C_par2_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 2, None,
              {"speculative_parallel_min_bytes": 1, "threading": True}),
        "D": ("D_py3.13.5_csv", "D", "py_stream", "CPython-stdlib-csv", "3.13.5", 1, None, {"encoding": "utf-8", "newline": ""}),
        "E": ("E_pandas3.0.1_full", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, None,
              {"dtype": {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"},
               "engine": "c", "keep_default_na": False}),
        "F": ("F_pandas3.0.1_c50000", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 50000,
              {"chunksize": 50000, "dtype": {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"},
               "engine": "c", "keep_default_na": False}),
    }
    cid, method, mode, lib, ver, thr, chunk, fp = table[which]
    t = "na" if thr is None else str(thr)
    ch = "na" if chunk is None else str(chunk)
    key = f"{method}|{mode}|{lib}@{ver}|t={t}|c={ch}|p=" + json.dumps(fp, sort_keys=True, separators=(",", ":"))
    return {"config_id": cid, "method": method, "mode": mode, "library": lib, "library_version": ver,
            "threads_requested": thr, "chunk_rows": chunk, "fixed_params": fp, "config_key": key}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--pilot-dir", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--analyze-only", action="store_true")
    args = ap.parse_args()
    exe = str(Path(args.exe).resolve())
    pdir = Path(args.pilot_dir).resolve()
    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((pdir / "data" / "manifest.json").read_text(encoding="utf-8"))
    datasets = [d["dataset_id"] for d in manifest["datasets"]]
    ds_by_id = {d["dataset_id"]: d for d in manifest["datasets"]}
    # environment capture
    env_path = pdir / "environment.json"
    e = subprocess.run([exe, "environment", "--seed", "20261220", "--out", str(env_path)],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    if e.returncode != 0:
        print(e.stderr, file=sys.stderr)
        return 1
    env = json.loads(env_path.read_text(encoding="utf-8"))
    env_id = env["environment_id"]
    print("environment_id", env_id, "on_ac", env["power"]["on_ac"])
    configs = [config_obj(k) for k in ("A", "B", "C", "D", "E", "F")]
    plan = {
        "schema_version": "csvbench-v1",
        "batch_id": "pilot_20261221_a",
        "phase": "pilot",
        "sample_only": False,
        "environment_id": env_id,
        "manifest_file": "data/manifest.json",
        "runs_per_config": 3,
        "warmup_per_config": 1,
        "random_seed": 20261220,
        "timeout_ms": 120000,
        "datasets": [{"dataset_id": d} for d in datasets],
        "configs": configs,
        "cases": [{"dataset_id": d, "config_ids": [c["config_id"] for c in configs]} for d in datasets],
    }
    plan_path = pdir / "pilot_plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    res_dir = pdir / "results" / plan["batch_id"]
    if not args.analyze_only and res_dir.exists():
        shutil.rmtree(res_dir)
    events_path = pdir / "events.jsonl"
    err_path = pdir / "stderr.txt"
    start = time.time()
    min_free = None
    max_free_drop = 0
    initial_free = free_phys_bytes()
    rc = 0
    if args.analyze_only:
        prev = json.loads((outdir / "pilot_result_summary.json").read_text(encoding="utf-8"))
        wall = prev.get("wall_s", 0.0)
        initial_free = int(prev["initial_free_gb"] * 1e9)
        min_free = int(prev["min_free_gb"] * 1e9)
        max_free_drop = int(prev["max_free_drop_gb"] * 1e9)
        rc = prev.get("exit", 0)
    else:
        with open(events_path, "wb") as evf, open(err_path, "wb") as errf:
            proc = subprocess.Popen([exe, "run-batch", "--plan", str(plan_path), "--out", str(res_dir)],
                                    stdout=evf, stderr=errf)
            while proc.poll() is None:
                f = free_phys_bytes()
                if f is not None:
                    if min_free is None or f < min_free:
                        min_free = f
                    if initial_free is not None and initial_free - f > max_free_drop:
                        max_free_drop = initial_free - f
                time.sleep(0.2)
            rc = proc.wait()
        wall = time.time() - start
    print("pilot batch exit", rc, "wall_s", round(wall, 1), "min_free_GB", None if min_free is None else round(min_free / 1e9, 2),
          "max_free_drop_GB", round(max_free_drop / 1e9, 2))

    # Copy artifacts of record
    for fn in ("environment.json", "pilot_plan.json", "events.jsonl", "stderr.txt"):
        if (pdir / fn).exists():
            shutil.copy2(pdir / fn, outdir / fn)
    if res_dir.exists():
        for fn in ("runs.jsonl", "checks.csv", "summary.csv", "environment.json", "batch_plan.json"):
            if (res_dir / fn).exists():
                shutil.copy2(res_dir / fn, outdir / fn)
    shutil.copy2(pdir / "data" / "manifest.json", outdir / "pilot_manifest.json")
    if rc != 0:
        print("PILOT FAILED exit", rc)
        print((err_path).read_text(encoding="utf-8", errors="replace")[-2000:])
        return 1
    runs = [json.loads(l) for l in (res_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    print("records", len(runs), "all ok", all(r["status"] == "ok" and r["valid"] for r in runs))

    # analysis
    groups = {}
    for r in runs:
        if r["phase"] != "pilot":
            continue
        key = (r["dataset_id"], r["method"])
        groups.setdefault(key, []).append(r)
    analysis = []
    for ds_id in datasets:
        d = ds_by_id[ds_id]
        for m in ("A", "B", "C", "D", "E", "F"):
            gr = sorted(groups.get((ds_id, m), []), key=lambda r: r["repeat_index"])
            if len(gr) != 3:
                print("missing measured group", ds_id, m, len(gr))
                return 1
            el = [r["elapsed_ms"] for r in gr]
            tot = [r["total_ms"] for r in gr]
            peaks = [r["peak_ws_bytes"] for r in gr]
            thr = [r["file_size_bytes"] / 1e6 / (r["elapsed_ms"] / 1000.0) for r in gr]
            ratios = [r["peak_ws_bytes"] / r["file_size_bytes"] for r in gr]
            med_el = statistics.median(el)
            spread = (max(el) - min(el)) / med_el if med_el > 0 else None
            analysis.append({
                "dataset_id": ds_id, "actual_file_MB": round(gr[0]["file_size_bytes"] / 1e6, 3),
                "method": m, "config_id": gr[0]["config_id"], "n": len(gr),
                "elapsed_ms_median": round(med_el, 3),
                "elapsed_ms_min": round(min(el), 3), "elapsed_ms_max": round(max(el), 3),
                "elapsed_spread_rel": round(spread, 3) if spread is not None else None,
                "total_ms_median": round(statistics.median(tot), 3),
                "throughput_MBps_median": round(statistics.median(thr), 3),
                "peak_MB_median": round(statistics.median(peaks) / 1e6, 3),
                "peak_MB_max": round(max(peaks) / 1e6, 3),
                "memory_ratio_median": round(statistics.median(ratios), 3),
                "peak_ws_bytes_max": max(peaks),
                "elapsed_values": [round(x, 3) for x in el],
            })
    cols = list(analysis[0].keys())
    with open(outdir / "pilot_analysis.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for row in analysis:
            w.writerow({k: ("|".join(str(x) for x in v) if isinstance(v, list) else v) for k, v in row.items()})

    total_free_gb = env["memory"]["total_bytes"] / 1e9
    max_peak_mb = max(a["peak_MB_max"] for a in analysis)
    # formal matrix proposal
    base = ("A", "B", "C", "D", "E", "F")
    formal_cases = []
    for size in ("1mb", "10mb", "50mb", "100mb"):
        for m in base:
            formal_cases.append((f"X2/X3", f"plain_{size}", m, 1.0))
    for m in ("C1", "C4", "C8", "CA"):
        for size in ("10mb", "100mb"):
            formal_cases.append(("X4", f"plain_{size}", m, None))
    for c in ("F1000", "F10000", "F100000", "F500000"):
        formal_cases.append(("X6", "plain_100mb", c, None))
    for t in ("quoted_50mb", "multiline_50mb"):
        for m in base:
            formal_cases.append(("X5", t, m, 1.5))

    def est_per_run(ds, m):
        # locate pilot medians by logical dataset size
        mapping = {"plain_1mb": "plain_1mb_30000_20261220", "plain_10mb": "plain_10mb_300000_20261220",
                   "plain_50mb": "plain_100mb_3000000_20261220", "plain_100mb": "plain_100mb_3000000_20261220",
                   "quoted_50mb": "plain_100mb_3000000_20261220", "multiline_50mb": "plain_100mb_3000000_20261220"}
        pm = {"A": "A", "B": "B", "C": "C", "C1": "C", "C4": "C", "C8": "C", "CA": "C", "D": "D", "E": "E",
              "F": "F", "F1000": "F", "F10000": "F", "F100000": "F", "F500000": "F"}[m]
        src = mapping[ds]
        row = next(a for a in analysis if a["dataset_id"] == src and a["method"] == pm)
        v = row["elapsed_ms_median"]
        if ds == "plain_50mb":
            # interpolate between 10mb and 100mb on log scale
            r10 = next(a for a in analysis if a["dataset_id"] == "plain_10mb_300000_20261220" and a["method"] == pm)["elapsed_ms_median"]
            r100 = next(a for a in analysis if a["dataset_id"] == "plain_100mb_3000000_20261220" and a["method"] == pm)["elapsed_ms_median"]
            v = 0.5 * r10 + 0.5 * r100
        if ds in ("quoted_50mb", "multiline_50mb"):
            r10 = next(a for a in analysis if a["dataset_id"] == "plain_10mb_300000_20261220" and a["method"] == pm)["elapsed_ms_median"]
            r100 = next(a for a in analysis if a["dataset_id"] == "plain_100mb_3000000_20261220" and a["method"] == pm)["elapsed_ms_median"]
            v = (0.5 * r10 + 0.5 * r100) * 1.5
        return v

    est_total_s = 0.0
    formal_rows = []
    for exp, ds, m, mult in formal_cases:
        per = est_per_run(ds, m)
        runs_case = 8
        est = per * runs_case / 1000.0
        est_total_s += est
        formal_rows.append({"experiment": exp, "dataset": ds, "method": m, "runs": runs_case,
                            "est_median_ms": round(per, 2), "est_total_s": round(est, 1)})
    # overhead ~15%
    est_total_s *= 1.15
    with open(outdir / "formal_matrix_estimate.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(formal_rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(formal_rows)

    # report
    lines = []
    lines.append("# 第 4 步 · Pilot 预跑报告与正式实验建议")
    lines.append("")
    lines.append("> 仅小规模 pilot 预跑（1 个预热 + 3 次测量），不是正式批次；所有测量为 `phase=pilot`/`warmup`，不进入正式汇总、报告结论或推荐。")
    lines.append("")
    lines.append(f"- 时间（UTC）：{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    lines.append(f"- 程序：`CsvBenchCli.exe` core `0.2.0-measurement`（协议 csvbench-v1）；环境 ID `{env_id}`；CPU {env['cpu']['model']}（{env['cpu']['physical_cores']} 核 {env['cpu']['logical_processors']} 线程）；内存 {total_free_gb:.2f} GB；Python {env['python']['version']} / pandas 3.0.1；csv-parser 5.10.1")
    lines.append(f"- **电源状态**：captured on_ac = **{env['power']['on_ac']}**（预跑时电池供电，电量约 83%）；**正式测量前必须接电**并重新采集 environment（environment_id 含电源状态与随机种子）。")
    lines.append(f"- 计划：`pilot_plan.json`（batch_id `pilot_20261221_a`，数据集 3 个、方案 6 个、每配置预热 1 次+测量 3 次，共 {len(runs)} 条原始记录）；退出码 {rc}；墙钟 {wall:.1f} 秒；全部记录 `ok+valid=true`：{all(r['status']=='ok' and r['valid'] for r in runs)}。")
    lines.append(f"- 内存监测（0.2 秒轮询系统可用物理内存）：预跑前约 {initial_free/1e9:.2f} GB，期间最低 {min_free/1e9:.2f} GB，最大下降 {max_free_drop/1e9:.2f} GB；单进程峰值工作集最大 {max_peak_mb:.1f} MB。")
    lines.append("")
    lines.append("## 预跑数据与结果")
    lines.append("")
    for ds_id in datasets:
        d = ds_by_id[ds_id]
        lines.append(f"- `{ds_id}`：实际 {d['file_size_bytes']/1e6:.3f} MB（十进制），{d['row_count']} 条，{d['column_count']} 列；文件 SHA-256 `{d['file_sha256'][:16]}…`；标准答案 sum={d['standard_answer']['sum']}、mean={d['standard_answer']['mean']:.6f}。")
    lines.append("")
    lines.append("| 数据集(实际MB) | 方案 | 核心中位 ms | 核心范围 ms | 相对波动 | 总耗时中位 ms | 吞吐 MB/s | 峰值中位 MB | 峰值最大 MB | 内存倍数中位 |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for a in analysis:
        lines.append(f"| {a['dataset_id']} ({a['actual_file_MB']}) | {a['method']} | {a['elapsed_ms_median']} | {a['elapsed_ms_min']}–{a['elapsed_ms_max']} | {a['elapsed_spread_rel']} | {a['total_ms_median']} | {a['throughput_MBps_median']} | {a['peak_MB_median']} | {a['peak_MB_max']} | {a['memory_ratio_median']} |")
    lines.append("")
    lines.append("## 结论与正式规模建议")
    lines.append("")
    lines.append(f"- **安全规模建议**：正式测量最大普通文件取名义 100 MB（实际生成 108.07 MB，已预跑验证），并纳入 1、10、50 MB；不纳入 200 MB 与 500 MB——当前系统可用内存约 {initial_free/1e9:.2f} GB、预跑最大峰值仅 {max_peak_mb:.1f} MB，但 200 MB 未实测且 108 MB 预跑时系统可用内存最低 {min_free/1e9:.2f} GB，保守不扩大；若后续释放内存并单独预跑 200 MB 再评估。")
    lines.append("- 预跑波动：见上表“相对波动”（3 次测量 max-min / 中位数）；少于 5 次仅用于估计与风险判断，不作为四分位或正式结论。F 分块与 E 全量在同一数据上对比仅供 pilot 参考。")
    lines.append("- 正式实验矩阵（建议，等待组长确认后以专用口令启动）：共 48 个 case × 8 次（3 预热 + 5 正式）= 384 次运行，见 `formal_matrix_estimate.csv`：")
    lines.append("  - X2/X3：`plain_1mb`、`plain_10mb`、`plain_50mb`、`plain_100mb`（名义） × 六方案 = 24 case；X3 复用 X2 记录。")
    lines.append("  - X4：`plain_10mb`、`plain_100mb` 另加 C_par1、C_par4、C_par8、C_auto 四个配置（B 同步与 C_par2 复用 X2）= 8 case；threads_actual 的实际观测口径仍待正式前确认（当前 C 记 null）。")
    lines.append("  - X5：与 `plain_50mb` 同记录数（1,500,000 行）的 `quoted_50mb`、`multiline_50mb` × 六方案（plain 复用 X2）= 12 case。")
    lines.append("  - X6：`plain_100mb` 上 F 另加 c1000、c10000、c100000、c500000（c50000 与 E_full 复用）= 4 case。")
    lines.append(f"- **预计正式采集时长**：按 pilot 实测单次中位数粗估约 **{est_total_s/60:.1f} 分钟**（384 次，含 15% 开销；quoted/multiline 按 1.5× 估计，实际可能偏差 ±30%）。正式前建议留出连续空闲 20～30 分钟并接电、关闭大型程序。")
    lines.append("")
    lines.append("## 风险与待确认")
    lines.append("")
    lines.append(f"1. **电源**：pilot 在电池供电下采集（on_ac=false）；正式测量必须插电并重新运行 `environment` 生成新 environment_id 与新批次计划（旧 pilot 不混用）。")
    lines.append(f"2. **内存余量**：pilot 开始前可用内存约 {initial_free/1e9:.2f} GB、期间最低 {min_free/1e9:.2f} GB；108 MB 文件峰值最大见上表。正式前关闭大程序；如可用内存低于约 2.5 GB，暂停并降级到最大 50 MB。")
    lines.append("3. **波动**：小文件（1 MB）受调度/启动/缓存影响可能波动大；正式每配置 3 预热 + 5 次测量、固定种子交错，5 次有效才进入统计。pilot 的 3 次仅用于估计。")
    lines.append("4. **C 实际线程**：pilot 中 `threads_actual=null`（未观测）；若正式 X4 要宣称并行加速，第 5 步前需补实际线程观测或按协议只报告请求值/对比相对耗时并说明局限。")
    lines.append("5. **X5 复杂度**：quoted/multiline 尚未生成与预跑；按同记录数 1,500,000 行生成，预计字节数大于 plain 50 MB；正式前需先生成并校验 manifest。")
    lines.append("6. **超时/失败**：timeout_ms=120000；若某配置失败保留记录并单列，不补 0、不挑最快 5 次；重新补测用新 run_id。")
    (outdir / "pilot_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    summary = {"exit": rc, "wall_s": round(wall, 1), "records": len(runs), "all_ok": all(r["status"] == "ok" and r["valid"] for r in runs),
               "min_free_gb": round(min_free / 1e9, 2), "initial_free_gb": round(initial_free / 1e9, 2),
               "max_free_drop_gb": round(max_free_drop / 1e9, 2), "max_peak_mb": round(max_peak_mb, 1),
               "est_formal_minutes": round(est_total_s / 60, 1), "formal_cases": len(formal_cases), "formal_runs": len(formal_cases) * 8}
    (outdir / "pilot_result_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
