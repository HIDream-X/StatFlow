#!/usr/bin/env python3
"""Copy raw formal-supplementary records into workspace and generate the independent summary markdown."""
import csv, hashlib, json, shutil, statistics
from pathlib import Path

WS = Path(r"D:\StatFlow")
OUT = WS / "supplementary_formal"
ROOT = Path(r"D:\csvbench_work\supp_20261221\formal")
FACTS = json.loads((OUT / "formal_analysis_facts.json").read_text(encoding="utf-8"))
VER = json.loads((OUT / "verification" / "supp_formal_verification.json").read_text(encoding="utf-8"))

BATCHES = [
    ("supp_thread_20261221_b", "固定缓冲多线程（B 同步 + C 固定 20 MB 缓冲 1/2/4/8 工作线程），thread_evidence=true",
     "10/100 MB plain × 5 配置 = 10 case", "5", "3", "线程对比与实际并发证据"),
    ("supp_stability_20261221_b", "稳定性复测（6 规范配置），R=12",
     "10/100 MB plain × 6 规范配置 = 12 case", "12", "3", "稳定性/方差分析"),
    ("supp_large_20261221_b", "大规模（200/500 MB 普通 CSV），6 规范配置",
     "200/500 MB plain × 6 规范配置 = 12 case", "5", "3", "规模扩展（X2/X3 补充规模）"),
    ("supp_pandas_v2_20261221_b", "E/F v2 公平性配置（含 F 块大小 v2）",
     "6 既有数据集 × {E_v2,F_c50000_v2} = 12 case + plain_100mb × F c1000/c10000/c100000/c500000_v2 = 4 case", "5", "3", "替换旧 v1 E/F 在新报告中的位置"),
]

CANON = ["A_native_v1", "B_sync_csvparser_v5.10.1", "C_par2_buf20m_csvparser_v5.10.1",
         "D_py3.13.5_csv", "E_pandas3.0.1_full_v2", "F_pandas3.0.1_c50000_v2"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def q7(v, p):
    v = sorted(v); n = len(v)
    h = (n - 1) * p; lo = int(h // 1); hi = min(lo + 1, n - 1)
    return v[lo] if lo == hi else v[lo] + (h - lo) * (v[hi] - v[lo])


# ---- copy raw originals for workspace viewing ----
for bid, *_ in BATCHES:
    src_d = ROOT / bid
    src = src_d / "results" / bid
    dst_r = OUT / "raw" / bid / "results" / bid
    if dst_r.exists():
        shutil.rmtree(dst_r)
    dst_r.mkdir(parents=True)
    for f in ("environment.json", "batch_plan.json", "dataset_checks.csv", "method_full_checks.json",
              "runs.jsonl", "checks.csv", "summary.csv", "thread_evidence.jsonl"):
        if (src / f).exists():
            shutil.copy2(src / f, dst_r / f)
    dst_e = OUT / "raw" / bid / "evidence"
    if dst_e.exists():
        shutil.rmtree(dst_e)
    dst_e.mkdir(parents=True)
    for f in ("events.jsonl", "monitor_summary.json", "monitor_samples.jsonl", "plan.json"):
        if (src_d / f).exists():
            shutil.copy2(src_d / f, dst_e / f)

# ---- batch summary rows ----
batch_rows = []
for bid, purpose, dsdesc, R, W, role in BATCHES:
    rdir = ROOT / bid / "results" / bid
    runs = [json.loads(l) for l in (rdir / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    m = FACTS[bid]["monitor"]
    fw = sum(1 for r in runs if r["phase"] == "warmup")
    ff = sum(1 for r in runs if r["phase"] == "formal")
    peak = max(r["peak_ws_bytes"] for r in runs) / 1e6
    exit_code = 0
    if bid == "supp_large_20261221_b":
        wall_txt = "前段约 803 s（18:42:38–18:56:26，53 条）＋续跑段 467.2 s（20:51:50–20:59:37，其余 43 条与汇总）"
    else:
        wall_txt = f"{m['wall_s']} s"
    batch_rows.append({
        "batch": f"`{bid}`", "purpose": purpose, "dsdesc": dsdesc, "R": R, "W": W,
        "n": f"{len(runs)}（formal {ff} / warmup {fw}）", "wall": wall_txt,
        "mem": f"{m['mem_available_start_gb']:.3f} / {m['mem_available_min_gb']:.3f}",
        "peak": f"{peak:.3f}", "env": FACTS[bid]["environment_id"], "exit": exit_code,
    })

# ---- thread tables ----
thread_rows = list(csv.DictReader((OUT / "thread_formal_analysis.csv").open(encoding="utf-8", newline="")))
speed_rows = list(csv.DictReader((OUT / "thread_formal_speedup.csv").open(encoding="utf-8", newline="")))
# compute per-config across datasets extra/active observed
th_extra = {}
for r in thread_rows:
    th_extra.setdefault((r["dataset_id"], r["config_id"]), []).append(r)

thread_table = ["| 数据集 | config_id | 请求线程 | 库配置自报 parse_worker_count | 库 chunk_size | 额外OS线程峰值 | 额外线程 active 范围（下界） | 核心耗时中位 ms（min–max） | speculative_chunks |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
for r in thread_rows:
    el = (float(r["elapsed_ms_min"]), float(r["elapsed_ms_max"]))
    thread_table.append(
        f"| {r['dataset_id']}（{10.507 if '10mb' in r['dataset_id'] else 108.065} MB） | `{r['config_id']}` | "
        f"{r['threads_requested']} | {r['library_parse_worker_count']} | {r['library_chunk_size']} | "
        f"{r['observed_extra_threads_max_values']} | {r['observed_active_extra_threads_min']}–{r['observed_active_extra_threads_max']} | "
        f"{float(r['elapsed_ms_median']):.1f}（{el[0]:.1f}–{el[1]:.1f}） | {r['library_speculative_chunks_values']} |")

speed_table = ["| 数据集 | config_id | 请求线程 N | 核心中位 ms | 相对 B（同步）比值 | 相对 C_par1_buf20m 加速比 | 并行效率（相对 C_par1，÷N） |",
               "|---|---|---:|---:|---:|---:|---:|"]
for r in speed_rows:
    speed_table.append(
        f"| {r['dataset_id']} | `{r['config_id']}` | {r['threads_requested']} | {float(r['elapsed_median_ms']):.1f} | "
        f"{r.get('speedup_vs_B_sync','') or '—'} | {r.get('speedup_vs_C_par1_buf20m','') or '—'} | {r.get('parallel_efficiency_vs_C_par1','') or '—'} |")

# ---- stability tables ----
st_rows = list(csv.DictReader((OUT / "stability_formal_analysis.csv").open(encoding="utf-8", newline="")))
rd_rows = list(csv.DictReader((OUT / "stability_formal_round_effects.csv").open(encoding="utf-8", newline="")))
st_tbl = ["| 数据集 | config_id | n | min | Q1 | 中位 | Q3 | max | 相对 IQR（IQR/中位） | CV（总体σ/均值） | 峰值最大 MB |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for r in st_rows:
    st_tbl.append(
        f"| {r['dataset_id']} | `{r['config_id']}` | {r['n']} | {float(r['elapsed_ms_min']):.1f} | {float(r['elapsed_ms_q1']):.1f} | "
        f"{float(r['elapsed_ms_median']):.1f} | {float(r['elapsed_ms_q3']):.1f} | {float(r['elapsed_ms_max']):.1f} | "
        f"{r['rel_iqr_pct']}% | {r['cv_pct']}% | {float(r['peak_MB_max']):.3f} |")
rd_tbl = ["| 重复序号 | 样本数（组数） | 归一化耗时中位（各 run / 本组中位） | 均值 | Q1 | Q3 |",
          "|---:|---:|---:|---:|---:|---:|"]
for r in rd_rows:
    rd_tbl.append(f"| {r['repeat_index']} | {r['n']} | {r['median_normalized_elapsed']} | {r['mean_normalized_elapsed']} | {r['q1']} | {r['q3']} |")
sf = FACTS["supp_stability_20261221_b"]
rel10 = [r for r in st_rows if float(r["rel_iqr_pct"]) > 10.0]

# ---- large table ----
lg_rows = list(csv.DictReader((OUT / "large_formal_analysis.csv").open(encoding="utf-8", newline="")))
lg_tbl = ["| 数据集（实际 MB） | config_id | n | min | Q1 | 中位 | Q3 | max | 总耗时中位 ms | 吞吐中位 MB/s | 峰值中位 MB | 峰值最大 MB | 内存倍数中位 |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for r in lg_rows:
    lg_tbl.append(
        f"| {r['dataset_id']}（{float(r['file_MB']):.3f}） | `{r['config_id']}` | {r['n']} | {float(r['elapsed_ms_min']):.1f} | "
        f"{float(r['elapsed_ms_q1']):.1f} | {float(r['elapsed_ms_median']):.1f} | {float(r['elapsed_ms_q3']):.1f} | {float(r['elapsed_ms_max']):.1f} | "
        f"{float(r['total_ms_median']):.1f} | {float(r['throughput_MBps_median']):.3f} | {float(r['peak_MB_median']):.3f} | "
        f"{float(r['peak_MB_max']):.3f} | {r['memory_ratio_median']} |")

# ---- pandas v2 table ----
pv_rows = list(csv.DictReader((OUT / "pandas_v2_formal_analysis.csv").open(encoding="utf-8", newline="")))
pv_tbl = ["| 数据集（类型/实际 MB） | config_id | 块行数 | n | min | Q1 | 中位 | Q3 | max | 吞吐中位 MB/s | 峰值中位 MB | 峰值最大 MB | 内存倍数中位 |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for r in pv_rows:
    pv_tbl.append(
        f"| {r['dataset_id']}（{r['data_type']}/{float(r['file_MB']):.3f}） | `{r['config_id']}` | {r['chunk_rows'] or '—'} | {r['n']} | "
        f"{float(r['elapsed_ms_min']):.1f} | {float(r['elapsed_ms_q1']):.1f} | {float(r['elapsed_ms_median']):.1f} | {float(r['elapsed_ms_q3']):.1f} | "
        f"{float(r['elapsed_ms_max']):.1f} | {float(r['throughput_MBps_median']):.3f} | {float(r['peak_MB_median']):.3f} | "
        f"{float(r['peak_MB_max']):.3f} | {r['memory_ratio_median']} |")

# ---- hashes ----
hash_lines = []
for bid, *_ in BATCHES:
    r = ROOT / bid / "results" / bid
    hash_lines.append(f"- `{bid}`：")
    for f in ("runs.jsonl", "checks.csv", "summary.csv", "environment.json", "batch_plan.json",
              "dataset_checks.csv", "method_full_checks.json", "thread_evidence.jsonl"):
        p = r / f
        if p.exists():
            hash_lines.append(f"  - `{f}` `{sha(p)}`（{p.stat().st_size:,} 字节）")

bmeta = {}
for bid, *_ in BATCHES:
    runs = [json.loads(l) for l in (ROOT / bid / "results" / bid / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    bmeta[bid] = {"donors": len(runs),
                  "formal": sum(1 for r in runs if r["phase"] == "formal"),
                  "warmup": sum(1 for r in runs if r["phase"] == "warmup")}

md = f"""# 补充实验正式原始记录与独立汇总（阶段 5.5 · 2026-12-21）

> 本文件汇总 2026-12-21 收到组长口令“开始补充正式测量”后执行的 **4 个补充正式批次**（全部 `phase=formal`/`warmup`、`batch_id=supp_*_20261221_b`、核心 `CsvBenchCli.exe 0.3.0-audit`）。旧封存批次 `formal_20261221_a` 原件未做任何修改（`runs.jsonl` SHA-256 仍为 `0274f2475b22d205961c4862dd99e3622fdb6498bb795d9a056f6bc69f6f59d0`）。
> 本文件只汇总原始记录、独立核对事实与按既定定义计算的数值，**不撰写第 6 步实验报告、不给出性能排序/推荐/因果结论**。原始文件在 `supplementary_formal/raw/<batch_id>/` 与 `03_正式实验数据_v2.zip` 的 `results/<batch_id>/`。

## 1. 批次清单、规模与资源

| 批次 ID | 用途 | 数据集/配置 | R（正式/预热） | 原始记录数 | 实际墙钟 | 可用内存起/最低 GB | 记录峰值最大 MB | 环境 ID | 退出码 |
|---|---|---|---:|---|---:|---|---:|---|---:|
""" + "\n".join(
    f"| {r['batch']} | {r['purpose']} | {r['dsdesc']} | {r['R']}/{r['W']} | {r['n']} | {r['wall']} | {r['mem']} | {r['peak']} | `{r['env']}` | {r['exit']} |"
    for r in batch_rows) + f"""

- 4 批共 **484 条**原始记录（{sum(v['formal'] for v in bmeta.values())} formal + {sum(v['warmup'] for v in bmeta.values())} warmup），**484 条全部 `status=ok, valid=true`**，统计量与 `manifest.json` 标准答案一致；无 unsupported/mismatch/failed/timeout。
- 全部批次 `on_ac_all=true`（采集期间全程接电；电池电量由约 66% 充至 100%）、电源方案为“平衡”、同一环境指纹 `env_3f76ab4b581a`、同一核心与 exe（`CsvBenchCli.exe 0.3.0-audit`，4,602,218 字节，SHA-256 `503ac6226ae417fa85ae313672c6d041feecea84b0fd112541d9b5383598e91e`）；采集前未收到成员五缺陷清单。
- 每批独立批次 ID/独立目录/独立 `environment.json` 记录（最终内容相同故环境 ID 相同）；无 sample/demo/pilot 记录混入；未执行 1 GB。

## 2. 独立核对结论（`supplementary_formal/verification/supp_formal_verification.json`）

- 独立脚本 `work/stage5_5/verify_supp_batches.py`（只读原始批次目录）结果：**PASS，0 个错误**，旧批次 `runs.jsonl` 哈希保持 `0274f247…` 未变。
- 逐批核对项与结果：
  - 原始记录：计划项全覆盖（无重复 run_id/重复 case、无缺失）、`schema_version/batch_id/environment_id` 一致、`threads_actual` 规则（A/B/D=1、C/E/F=null）、统计量/均值与标准答案一致、`0 < elapsed_ms ≤ total_ms`、工作集字节有效；**484/484 通过**。
  - `checks.csv`：逐次 `run+light` 行与记录一一对应（哈希列均为空，符合协议）；每 case 一行 `binding+full`，**全部 `result=ok, valid=true`**，内容哈希与标准答案一致；4 批共 534 行（484 light + 50 binding）。
  - `dataset_checks.csv`：每数据集一行全部 `ok, valid=true`（4 批分别 2/2/2/6 个数据集）；`method_full_checks.json`：全部 case `computed=true, ok=true, unsupported=false`，内容哈希与标准答案一致（50 case）。
  - `summary.csv`：分组数/完整组数按 `R` 重算一致（完整组 = `phase=formal` 且 `n_valid==R`；warmup 组不完整且 8 个统计列留空）；独立用线性插值（type 7）复算 Q1/中位/Q3、中位总耗时/吞吐/峰值、峰值最大、内存倍数全部一致；`run_ids` 与 `threads_actual_values` 一致。
  - 备份一致性：各批 `raw_backup/` 与 `results/` 逐文件哈希一致。
  - 线程证据（仅 `supp_thread_20261221_b`，80 条与运行一一对应）：B 全部 `observed_extra_threads_max=0`；C_par1/2/4/8 分别为 **1/3/5/9**（=1 调度线程 + N 解析工作线程；N=1 无解析池），`library_parse_worker_count=1/2/4/8` 与请求一致，`library_chunk_size=20,000,000`，`threads_actual_recorded=null`。
- 读数口径：`parse_worker_count` 是**库配置/采用值**，不是 OS 实测；`observed_extra_threads_max` 是采样期间额外 OS 线程峰值；`observed_active_extra_threads` 以累计 CPU≥5 ms 计线程数，为**下界**（本机约 15.6 ms 时间片，短任务线程可能在两次 2 ms 级采样间退出）。

## 3. 线程正式批次（`supp_thread_20261221_b`，R=5，固定总读取缓冲区 20,000,000 字节）

{chr(10).join(thread_table)}

- 各配置均 n=5 条有效正式记录；表中 10 MB 组额外线程 active 仅 0–2（短任务下界受限），100 MB 组 C_par8 为 6–9。
- 条件核对：同批、同输入、同环境、同核心、固定总缓冲 20,000,000 B、每 run 有外部线程采样 `thread_evidence.jsonl`；满足计算加速比/效率的前提条件。定义如下（`elapsed_ms` 中位数之比）：
  - 相对 `B_sync_csvparser_v5.10.1`（同步、无后台线程；库默认 chunk 10 MB、与 C 的代码路径不同）的比值 = B 中位 / 该配置中位（**仅作参考，不是同配置并行对比**）；
  - 相对 `C_par1_buf20m_csvparser_v5.10.1`（同库、同固定缓冲、请求 1 线程；额外实线仅 1 个后台调度线程）的加速比 = C_par1 中位 / C_parN 中位；并行效率 = 加速比 ÷ N（N≥2）。

{chr(10).join(speed_table)}

- 事实注记（不作结论）：C 固定缓冲配置下 `C_par1` 中位耗时明显高于 B 同步（10 MB 228.0 vs 85.7 ms；100 MB 2203.2 vs 768.6 ms）；100 MB 上相对 C_par1 的加速比按 N=2/4/8 为 2.50/2.37/2.10，并行效率 1.25/0.59/0.26；10 MB 为 2.65/2.80/2.42 与 1.33/0.70/0.30。N=8 时额外线程 9 个均在 100 MB 组 active 下界 6–9 被观察到；N=2 active 为 1–3，说明部分采样窗口仍在下界。
- 上述数值仅属于本批本环境固定缓冲配置；**旧正式批次 `formal_20261221_a` 的 C 配置为自动缓冲（workers×10 MB）且无实际线程证据，不可与本批合并比较，亦不得用旧 C 数据宣称加速比/效率**。

## 4. 稳定性正式批次（`supp_stability_20261221_b`，R=12，10/100 MB × 6 规范配置）

{chr(10).join(st_tbl)}

- 12 个正式组（每组 n=12）中，相对 IQR（IQR/中位）>10% 的为 **{len(rel10)}/12**（最大 {sf['rel_iqr_max_pct']}%，为 10 MB `E_pandas3.0.1_full_v2`；>20% 为 {sf['rel_iqr_over_20']}/12，>30% 为 {sf['rel_iqr_over_30']}/12）；中位相对 IQR 为 **{sf['rel_iqr_median_pct']}%**。全部记录保留，无删除慢记录。
- 对照（仅陈述事实，不同批次/环境/配置版本不合并）：旧批次 `formal_20261221_a` 46 个完整组中相对 IQR>10% 为 32/46、>20% 7/46、>30% 1/46（最大 30.27%）。本批 10 MB 的 B、E、F 组和 100 MB 的 A 组相对 IQR 或 CV 仍偏高（如 10 MB B 相对 IQR 8.77%、CV 16.90%；E 25.49%/16.24%）。
- 轮次/顺序效应：按本组中位归一化后的各重复序号中位见下表（范围约 0.980–1.031，无单调上升/下降）；全部正式运行归一化耗时对全局开始顺序的相关：Pearson {sf['pearson_order_vs_norm']}、Spearman {sf['spearman_order_vs_norm']}。
- 资源与频率监控（`monitor_summary.json`，818 样本、每 0.5 s）：CPU 占用中位 {sf['monitor']['cpu_pct_median']}%、峰值 {sf['monitor']['cpu_pct_max']}%；单次运行窗口内平均 CPU 中位 {sf['cpu_within_run_median']}%、最大 {sf['cpu_within_run_max']}%；归一化耗时与运行窗口平均 CPU 的 Pearson 相关 {sf['pearson_cpu_vs_norm']}；采样频率均值范围（按运行窗口平均）{sf['freq_mean_min']}–{sf['freq_mean_max']} MHz（采样瞬时范围 {sf['monitor']['freq_mhz_min']}–{sf['monitor']['freq_mhz_max']} MHz，`CallNtPowerInformation` 在本机只反映 2419 MHz 标称及偶发降频读数，不能替代硬件计数器）；可用内存起/最低 {sf['monitor']['mem_available_start_gb']}/{sf['monitor']['mem_available_min_gb']} GB；全程接电 `true`；电源方案“平衡”；温度传感器不可用（WMI `MSAcpi_ThermalZoneTemperature` 为空），未记录温度。
- 判读限制：与旧批次不同配置版本（本批 E/F 为 v2、C 为固定缓冲）、不同环境 ID；无硬件性能计数器/温度，无法确定离散来源；不得把本批波动归因于已证明的温度/降频。

{chr(10).join(rd_tbl)}

## 5. 大规模正式批次（`supp_large_20261221_b`，R=5，200/500 MB 普通 CSV）

{chr(10).join(lg_tbl)}

- 数据实际大小：`plain_200mb_6000000_20261220` 217,238,299 字节（217.238 MB，6,000,000 行）；`plain_500mb_14000000_20261220` 512,373,841 字节（512.374 MB，14,000,000 行）；`verify-full` 均 ok。
- 峰值最大：正式 5 次记录最大 **1,318.064 MB**（500 MB 的 E_v2 全量；含预热的全部 96 条记录最大 1,318.167 MB）；正式记录峰值中位最大 606.9 MB（200 MB 的 E_v2）/1317.65 MB（500 MB 的 E_v2）。
- **执行中断与恢复（如实记录）**：该批次 18:42:38 启动，先完成 12 case 的逐方案完整校验缓存（约 5.7 min），随后开始计时运行；18:56:26 进行到第 53 条记录（f02_c008 完成后、f02_c009 已 started 未完成）时因会话/任务被中断，进程终止，`runs.jsonl` 保留 53 条完整记录，中断瞬间的 started 事件无对应 finished，前段监控样本未落盘。中断现场已先行备份到该批次目录下的 `partial_backup_1856/`（`runs.jsonl` SHA-256 `eaf73e45…`，53 条）。20:51:50 以**新进程**加 `--resume` 在原批次上续跑：核心按计划校验已有记录只补缺失项，不重写已写记录；剩余 43 条与缓存完整校验后生成 `checks.csv/summary.csv`，20:59:37 正常结束（续跑段 467.2 s，退出码 0，记录 96 条全部 `ok+valid`）。合并后 `runs.jsonl` 中每条计划项恰好一条，无重复 run_id；`events.jsonl` 中 `started` 97 条、`finished` 96 条多出的 1 条 `started` 即中断的 f02_c009（恢复后重新执行并正常完成）。原始事件文件保持追加未清洗。
- 续跑段监控：CPU 占用中位 {FACTS['supp_large_20261221_b']['monitor']['cpu_pct_median']}%、峰值 {FACTS['supp_large_20261221_b']['monitor']['cpu_pct_max']}%；可用内存起/最低 {FACTS['supp_large_20261221_b']['monitor']['mem_available_start_gb']}/{FACTS['supp_large_20261221_b']['monitor']['mem_available_min_gb']} GB（可用内存余量始终 >1.5 GB 保护线，未触发内存中止保护）；全程接电 `on_ac_all=true`；无超时（单次 timeout_ms=180000）。
- 1 GB：**未执行**；按审查报告评估不纳入本轮，如需要须单方案预跑后再评估。

## 6. E/F v2 公平性配置正式批次（`supp_pandas_v2_20261221_b`，R=5）

{chr(10).join(pv_tbl)}

- 16 个正式组每组 n=5 全部有效；使用 `E_pandas3.0.1_full_v2`、`F_pandas3.0.1_c{{N}}_v2`（正常路径已去掉 v1 的冗余表头预读，保留 3 字节 BOM 检查与 header-only 回退）。
- 说明：本批与旧批次 `formal_20261221_a` 的 E/F v1 计时路径不同，**不得与 v1 直接比较绝对耗时或混入同一排名/序列**；本批是第 6 步新报告中 E/F 的正式数据来源；旧 v1 仅作历史对照并须标注配置版本。
- 50 MB 块大小组（plain_100mb）：c1000/c10000/c50000/c100000/c500000 中位核心耗时 14,021.1/4,510.1/3,099.6/2,777.8/2,493.8 ms，峰值最大 83.714/87.425/100.033/111.772/181.641 MB；其中 c50000 与 c100000 的数值在本批内可直接比较（同批同数据同环境）。末块/全局均值口径已由 X1 小样验证（3 行 2+1 均值 5；4 行 2+2 块均值 5/20 的全局均值 8.75）。

## 7. 封存哈希（原始文件）

{chr(10).join(hash_lines)}

- 旧批次 `formal_20261221_a` 原件哈希保持与第 5 步一致（见 `03_正式实验数据_v2` 与 `新旧批次可比性说明.md`）；本阶段所有新增正式批次均为独立目录、独立批次号。

## 8. 文件位置

- 工作区原始记录副本：`supplementary_formal/raw/<batch_id>/results/<batch_id>/`、`supplementary_formal/raw/<batch_id>/evidence/`（monitor/events/plan）。
- 独立汇总表：`thread_formal_analysis.csv`、`thread_formal_speedup.csv`、`stability_formal_analysis.csv`、`stability_formal_round_effects.csv`、`large_formal_analysis.csv`、`pandas_v2_formal_analysis.csv`、`formal_analysis_facts.json`。
- 独立核对：`verification/supp_formal_verification.json`、`verification/supp_formal_verification.md`。
- 数据实体在采集机工作目录的 `supp_20261221/data/`（CSV 大文件不随包分发，可由 `tools/generate_data.py` 按固定种子再生）。
"""
(OUT / "补充实验正式原始记录与独立汇总.md").write_text(md, encoding="utf-8", newline="\n")
print("written", OUT / "补充实验正式原始记录与独立汇总.md", len(md))
