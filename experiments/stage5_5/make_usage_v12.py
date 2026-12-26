#!/usr/bin/env python3
from pathlib import Path

WS = Path(r"D:\StatFlow")
old = (WS / "接口与数据使用说明_v1.1.md").read_text(encoding="utf-8")

new = old
new = new.replace("# CsvBench 接口与数据使用说明 v1.1（第 5.5 步修订）",
                  "# CsvBench 接口与数据使用说明 v1.2（第 5.5 步补充正式测量后）")
new = new.replace(
    "- 对应协议：`docs/protocol.md`（`csvbench-v1`，2026-12-21 第 5.5 步修订；`schema_version` 字符串仍为 `csvbench-v1`，字段向后兼容，新增可选命令/文件与澄清语义）",
    "- 对应协议：`docs/protocol.md`（`csvbench-v1`，2026-12-21 第 5.5 步修订；`schema_version` 字符串仍为 `csvbench-v1`，字段向后兼容，新增可选命令/文件与澄清语义）\n- 版本说明：v1.2 在 v1.1 基础上补充 **2026-12-21 晚执行的 4 个补充正式批次**清单、使用规则与交付索引（§8、§9）；v1.1 的接口/配置/统计规则保持不变。", 1)
new = new.replace(
    "- 原则：**旧封存批次 `formal_20261221_a` 及旧包原件不改**；新验证/预跑/补充正式批次使用独立目录与独立 `batch_id`；正式测量仍需组长明确口令。",
    "- 原则：**旧封存批次 `formal_20261221_a` 及旧包原件不改**；新验证/预跑/补充正式批次使用独立目录与独立 `batch_id`；正式测量仍需组长明确口令（第 5.5 步的“开始补充正式测量”口令已使用完毕，4 个补充正式批次已封存）。", 1)

appendix = """

---

## 8. 补充正式批次清单与使用规则（2026-12-21 晚执行，已封存）

| 批次 ID | 用途 | 数据集/配置 | R/预热 | 记录（全部 ok+valid） | 正式完整组 | 墙钟（实际） | 独立核对 |
|---|---|---|---:|---:|---:|---|---|
| `supp_thread_20261221_b` | 固定 20 MB 总缓冲线程对比（`thread_evidence=true`） | 10/100 MB plain × {`B_sync_csvparser_v5.10.1`, `C_par1/2/4/8_buf20m_csvparser_v5.10.1`} = 10 case | 5/3 | 80 | 10 | 80.7 s | PASS |
| `supp_stability_20261221_b` | 稳定性 R=12 | 10/100 MB plain × 6 规范配置 = 12 case | 12/3 | 180 | 12（R=12） | 412.9 s | PASS |
| `supp_large_20261221_b` | 大规模 200/500 MB | 200/500 MB plain × 6 规范配置 = 12 case | 5/3 | 96 | 12 | 前段约 803 s＋续跑段 467.2 s（见下） | PASS |
| `supp_pandas_v2_20261221_b` | E/F v2 及 F 块大小 v2 | 6 数据集 × {`E_pandas3.0.1_full_v2`, `F_pandas3.0.1_c50000_v2`} + plain_100mb × `F_pandas3.0.1_c{1000,10000,100000,500000}_v2` = 16 case | 5/3 | 128 | 16 | 739.2 s | PASS |

- 6 规范配置 = `A_native_v1`、`B_sync_csvparser_v5.10.1`、`C_par2_buf20m_csvparser_v5.10.1`、`D_py3.13.5_csv`、`E_pandas3.0.1_full_v2`、`F_pandas3.0.1_c50000_v2`。
- 4 批均 `phase=formal`/`warmup`、核心 `CsvBenchCli.exe 0.3.0-audit`（SHA-256 `503ac6226ae417fa85ae313672c6d041feecea84b0fd112541d9b5383598e91e`）、环境指纹 `env_3f76ab4b581a`、全程接电、电源方案“平衡”；每批独立目录/独立批次 ID/独立 `environment.json`；旧批次 `formal_20261221_a` 哈希保持 `0274f247…` 未变。
- 独立核对（`supplementary_formal/verification/`）：484 条记录、534 行 `checks.csv`（484 light + 50 binding+full 全 ok）、`dataset_checks.csv`、`method_full_checks.json`（50 case 全 ok）、100 组汇总（50 个正式完整组按各批 R 复算一致）全部通过，0 错误。
- **`supp_large_20261221_b` 中断与恢复**：18:56:26 在 53 条完整记录后被会话中断（f02_c009 仅写 started）；中断现场备份于该批 `partial_backup_1856/`；20:51:50 以原批次 `--resume` 新进程补齐剩余 43 条（续跑段 467.2 s），最终 96 条恰好覆盖计划、无重复；`events.jsonl` 为 started 97/finished 96（追加未清洗）；监控仅续跑段落盘（前段未落盘）。引用该批时须同时说明。
- 阅读/引用规则：
  1. 只按批内 `phase=formal` 且 `complete=true`（`n_valid==R`）的组引用数值；`warmup` 与不完整组不进入统计。
  2. 不同批次/R/环境/配置版本不得合并重算；`R=12` 的稳定性批次不进标准 R=5 排名；`E/F v2` 不能与旧 v1 比较绝对耗时。
  3. 线程加速比/并行效率只能用 `supp_thread_20261221_b` 内固定 20 MB 总缓冲、同数据、同环境且带 `thread_evidence.jsonl` 的组；`C_par1_buf20m` 作 N=1 基准；`B_sync` 仅作参考（库路径/默认块不同）；active 计数为下界。
  4. 大规模 200/500 MB 仅普通 plain 类型，1 GB 未测；`plain_200mb…`/`plain_500mb…` 是新数据集 ID，不与 100 MB 组拼成连续外推序列。
  5. 新报告中的 E/F 结论使用 `supp_pandas_v2_20261221_b` 的 v2 数据；旧 `formal_20261221_a` 的 v1 E/F 仅作历史对照。
- 详细逐组表与哈希：`supplementary_formal/补充实验正式原始记录与独立汇总.md`；逐方案完整校验：`supplementary_pilots/各方案独立完整校验结果.md`（含补充正式批次一节）；核对结论：`supplementary_formal/verification/supp_formal_verification.md`。

## 9. 本轮交付索引（2026-12-21 晚）

| 交付物 | 位置 |
|---|---|
| 实验质量审查报告（含执行结果 §9） | `实验质量审查报告.md` |
| 各方案独立完整校验结果 | `supplementary_pilots/各方案独立完整校验结果.md` 与 `method_full_checks_*.csv` |
| 补充实验正式原始记录与独立汇总 | `supplementary_formal/补充实验正式原始记录与独立汇总.md`、`supplementary_formal/raw/`、分析 CSV、`verification/` |
| 新旧批次可比性说明 | `新旧批次可比性说明.md` |
| 更新后的接口与数据使用说明 | 本文件（v1.2） |
| 03 正式实验数据 v2 包 | `03_正式实验数据_v2.zip`（旧批次原件 + 4 新正式批次 + 证据 + 文档；替代 v1 `03_正式实验数据.zip`，v1 保留） |
| 修订交接包（未再变更核心，沿用） | `01_接口规范与示例数据_v2.zip`、`02_核心源码与技术说明_v3.zip`、`04_测试核心与运行环境_v2.zip` |

- 本阶段**未开始第 6 步报告**，未给出性能排序/推荐结论；第 6 步仍需收齐成员三复核单、成员四 06 后按口令进行。
"""

(WS / "接口与数据使用说明_v1.2.md").write_text(new.rstrip() + appendix, encoding="utf-8", newline="\n")
print("written v1.2", len(new) + len(appendix))
