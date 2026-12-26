#!/usr/bin/env python3
"""Build the readable supplementary-pilot summary markdown from copied pilot artifacts."""
import csv, json
from pathlib import Path

WS = Path(r"D:\StatFlow")
SUP = WS / "supplementary_pilots"


def read_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def main():
    lines = []
    a = lines.append
    a("# 补充实验预跑原始记录与独立汇总（阶段 5.5 · 全部为 phase=pilot，不是正式批次）")
    a("")
    a("> 本文件汇总 2026-12-21 第 5.5 步在独立目录/独立批次下完成的预跑。全部运行阶段为 `pilot`/`warmup`，不进入正式统计、结论或推荐；正式补充批次须等组长发送“开始补充正式测量”后单独执行并封存。")
    a("")
    a("## 1. 预跑清单与数据")
    a("")
    a("| 预跑 | 批次 ID | 内容 | 记录数 | 墙钟 | 原始记录/证据 |")
    a("|---|---|---|---:|---:|---|")
    a("| 线程预跑 | `pilot_thread_20261221_a` | 10/100 MB × B 同步 + C 固定 20 MB 总缓冲 1/2/4/8 工作线程；1 预热+3 测量 | 40 | 44.4 s | `supplementary_pilots/thread_pilot/`（含 `thread_evidence.jsonl`） |")
    a("| 稳定性预跑 | `pilot_stability_20261221_a` | 10/100 MB × 六种规范配置（E/F 为 v2）；1 预热+4 测量；含 CPU/内存/频率监控 | 60 | 168.3 s | `supplementary_pilots/stability_pilot/`（含 `monitor_summary.json`） |")
    a("| 大规模预跑 | `pilot_large_20261221_a` | 200/500 MB × 六种规范配置；1 预热+2 测量；含资源监控 | 36 | 646.4 s | `supplementary_pilots/large_pilot/`（含 `monitor_summary.json`） |")
    a("")
    a("- 预跑数据位于 `D:\\csvbench_work\\supp_20261221\\data`（由 gen-v1 生成；各 CSV 文件由固定种子可再生，仅小体量结果随交付目录拷贝）。")
    a("- 三批预跑共计 136 条 `phase=pilot/warmup` 记录，状态全部 `ok+valid=true`（线程预跑无 A 组，故无 unsupported；稳定性/大规模预跑仅使用普通 plain 数据）。")
    a("- 预跑使用核心 `CsvBenchCli.exe 0.3.0-audit`，Release x64 静态链接；环境 `environment_id` 以各预跑 `results/environment.json` 为准。")
    a("")

    # Thread table
    a("## 2. 线程预跑（固定总读取缓冲区 20,000,000 字节）")
    a("")
    a("| 数据集(实际MB) | config_id | 请求线程 | 库返回 parse_worker_count | 库采用 chunk_size | 实测最大额外线程 | 额外 CPU≥5ms 线程数（下界） | 核心耗时中位 ms（范围） | speculative_chunks |")
    a("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    prow = list(csv.DictReader(open(SUP / "thread_pilot" / "thread_pilot_analysis.csv", encoding="utf-8")))
    size_map = {"plain_10mb_300000_20261220": 10.507, "plain_100mb_3000000_20261220": 108.065}
    def uniq(s):
        try:
            v = json.loads(s)
            if isinstance(v, list):
                u = []
                for x in v:
                    if x not in u:
                        u.append(x)
                return "/".join(str(x) for x in u)
        except Exception:
            pass
        return s
    for r in prow:
        el = (r["elapsed_min_ms"], r["elapsed_max_ms"])
        a(f"| {r['dataset_id']} ({size_map[r['dataset_id']]}) | `{r['config_id']}` | {r['threads_requested']} | {uniq(r['library_parse_worker_count'])} | {uniq(r['library_chunk_size'])} | {uniq(r['observed_extra_threads_max'])} | {uniq(r['observed_active_extra_threads'])} | {r['elapsed_median_ms']} ({el[0]}–{el[1]}) | {uniq(r['library_speculative_chunks'])} |")
    a("")
    a("- 观测事实：B 同步 `observed_extra_threads_max=0`；C_par1 固定缓冲为 1 个后台调度线程（额外=1，无解析线程池，active≥1）；C_par2/4/8 的额外线程峰值分别为 3/5/9（=1 调度线程 + N 解析工作线程），与 csv-parser 5.10.1 源码一致；`library_parse_worker_count` 分别返回 1/2/4/8（配置值，不是 OS 线程实测）。C_par2/4/8 的 `library_speculative_chunks>0` 表明进入并行分块路径。")
    a("- `observed_active_extra_threads` 使用 `GetThreadTimes` 累计 CPU ≥5 ms 计数；本机系统时间片约 15.6 ms、短任务的线程退出可能发生在两次采样之间，因此该列为**下界**（如 10 MB 组多数为 0–2，100 MB 组 C_par8 为 7–8）。原始证据见 `thread_evidence.jsonl`；报告不得把它当作精确并发度。")
    a("- 预跑仅用于验证证据链与计划；100 MB 的 3 次中位核心耗时（ms）为 B 703.4、C_par1 1872.6、C_par2 801.7、C_par4 742.8、C_par8 854.3，波动和采样开销均存在，**不得**据此下正式加速结论。")
    a("")

    # Stability table
    a("## 3. 稳定性预跑（10/100 MB × 六种规范配置，1 预热 + 4 测量）")
    a("")
    a("| 数据集 | config_id | 核心耗时中位 ms | 最小–最大 ms | 峰值最大 MB |")
    a("|---|---|---:|---:|---:|")
    srows = list(csv.DictReader(open(SUP / "stability_pilot" / "stability_pilot_analysis.csv", encoding="utf-8")))
    for r in srows:
        a(f"| {r['dataset_id']} | `{r['config_id']}` | {r['elapsed_median_ms']} | {r['elapsed_min_ms']}–{r['elapsed_max_ms']} | {r['peak_MB_max']} |")
    a("")
    ms = read_json(SUP / "stability_pilot" / "monitor_summary.json")
    a(f"- 监控摘要：墙钟 {ms['wall_s']} s；可用内存最低 {ms['mem_available_min_gb']} GB；过程 CPU 占用中位 {ms['cpu_pct_median']}%、最高 {ms['cpu_pct_max']}%；`CallNtPowerInformation` 采样 MHz 最小/最大 {ms['freq_mhz_min']}/{ms['freq_mhz_max']}（该接口在本机只返回标称 2419 MHz，无法反映动态睿频）；全程接电 `{ms['on_ac_all']}`。温度传感器（WMI ThermalZone）不可用。")
    a("- 预跑仅 4 次有效测量，不能替代正式 12 次稳定性复测；它验证了监控与重复次数汇总路径。原始记录见 `stability_pilot/`。")
    a("")

    # Large table
    a("## 4. 大规模预跑（200 MB / 500 MB 普通 CSV，1 预热 + 2 测量）")
    a("")
    a("| 数据集(实际MB) | config_id | 核心中位 ms | 最小–最大 ms | 总耗时中位 ms | 吞吐中位 MB/s | 峰值中位 MB | 峰值最大 MB | 内存倍数中位 |")
    a("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    lrows = list(csv.DictReader(open(SUP / "large_pilot" / "large_pilot_analysis.csv", encoding="utf-8")))
    for r in lrows:
        a(f"| {r['dataset_id']} ({r['actual_MB']}) | `{r['config_id']}` | {r['elapsed_median_ms']} | {r['elapsed_min_ms']}–{r['elapsed_max_ms']} | {r['total_median_ms']} | {r['throughput_median_MBps']} | {r['peak_MB_median']} | {r['peak_MB_max']} | {r['memory_ratio_median']} |")
    a("")
    ml = read_json(SUP / "large_pilot" / "monitor_summary.json")
    a(f"- 监控摘要：墙钟 {ml['wall_s']} s（含每 case 一次的逐方案完整校验 {round(ml['wall_s'] - 303.0, 1)} s 估算）；系统可用内存开始 {ml['mem_available_start_gb']} GB、最低 {ml['mem_available_min_gb']} GB；CPU 占用中位 {ml['cpu_pct_median']}%、最高 {ml['cpu_pct_max']}%；全部 36 条预跑记录 `ok+valid`。")
    a("- 生成：200 MB 文件 217,238,299 字节（6,000,000 行，生成 30.1 s）；500 MB 文件 512,373,841 字节（14,000,000 行，生成 73.3 s）；`verify-full` 流式参考校验分别 5.73 s / 12.98 s，均通过。")
    a("- 500 MB 下最大单进程峰值 1,316.954 MB（E 全量）；当时系统可用内存最低 6.246 GB，未出现内存压力/中止。")
    a("")

    out = SUP / "补充实验预跑原始记录与独立汇总.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
