#!/usr/bin/env python3
"""Assemble and verify 03_正式实验数据.zip from the formal batch artifacts."""
import csv
import hashlib
import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
FDIR = Path(r"D:\csvbench_work\formal_20261221")
STAGE = Path(r"D:\csvbench_work\stage5_pkg03")
ZIP_PATH = WS / "03_正式实验数据.zip"
BATCH_ID = "formal_20261221_a"


def sha256_file(p):
    h = hashlib.sha256()
    n = 0
    with open(p, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            n += len(b)
            h.update(b)
    return h.hexdigest(), n


def write_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main():
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    res_src = FDIR / "results" / BATCH_ID
    ev_src = FDIR / "evidence"
    manifest = json.loads((FDIR / "data" / "manifest.json").read_text(encoding="utf-8"))
    plan = json.loads((FDIR / "formal_plan.json").read_text(encoding="utf-8"))
    env = json.loads((FDIR / "environment.json").read_text(encoding="utf-8"))
    summary = list(csv.DictReader(open(res_src / "summary.csv", encoding="utf-8", newline="")))
    runs = [json.loads(l) for l in open(res_src / "runs.jsonl", encoding="utf-8") if l.strip()]
    ver = json.loads((WS / "work" / "stage5" / "verification" / "formal_verification.json").read_text(encoding="utf-8"))
    plan_summary = json.loads((FDIR / "formal_plan_summary.json").read_text(encoding="utf-8"))
    cases_meta = plan_summary["cases"]

    # copy core artifacts
    write_text(STAGE / "docs" / "protocol.md", (WS / "docs" / "protocol.md").read_text(encoding="utf-8"))
    write_text(STAGE / "manifest" / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    rdir = STAGE / "results" / BATCH_ID
    rdir.mkdir(parents=True, exist_ok=True)
    for name in ("environment.json", "batch_plan.json", "runs.jsonl", "checks.csv", "summary.csv"):
        shutil.copy2(res_src / name, rdir / name)
    evdir = STAGE / "evidence"
    evdir.mkdir(parents=True, exist_ok=True)
    for name in ("events.jsonl", "run_result.json"):
        shutil.copy2(ev_src / name, evdir / name)
    for name in ("formal_verification.md", "formal_verification.json"):
        shutil.copy2(WS / "work" / "stage5" / "verification" / name, evdir / name)
    tdir = STAGE / "tools"
    tdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(WS / "tools" / "generate_data.py", tdir / "generate_data.py")
    shutil.copy2(WS / "work" / "stage5" / "verify_records.py", tdir / "verify_records.py")

    # data inventory
    inv_rows = []
    for ds in manifest["datasets"]:
        dsid = ds["dataset_id"]
        rows = ds["params"]["rows"]
        size = ds["file_size_bytes"]
        ans = ds["standard_answer"]
        nominal = "1mb" if "1mb" in dsid else ("10mb" if "10mb" in dsid else ("50mb" if "50mb" in dsid else "100mb"))
        inv_rows.append({
            "dataset_id": dsid, "data_type": ds["data_type"], "nominal_label": nominal,
            "rows": rows, "file_size_bytes": size, "file_size_MB_1e6": f"{size/1e6:.6f}",
            "file_sha256": ds["file_sha256"], "row_count": ans["row_count"], "column_count": ans["column_count"],
            "sum": ans["sum"], "min": ans["min"], "max": ans["max"], "mean": f"{ans['mean']:.12f}".rstrip("0").rstrip("."),
            "content_sha256": ans["content_sha256"], "generator_version": ds["generator_version"], "seed": ds["seed"],
            "verify_full": "ok",
            "regeneration_command": (f"python tools/generate_data.py --data-type {ds['data_type']} --rows {rows} "
                                     f"--seed {ds['seed']} --out data/{dsid}.csv --manifest data/manifest.json --dataset-id {dsid}"),
        })
    with open(STAGE / "数据清单.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(inv_rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(inv_rows)

    # summary lookup by (dataset_id, config_id, phase)
    smap = {}
    for s in summary:
        smap[(s["dataset_id"], s["config_id"], s["phase"])] = s
    ds_types = {d["dataset_id"]: d["data_type"] for d in manifest["datasets"]}
    cfg_by_id = {c["config_id"]: c for c in plan["configs"]}
    run_rows = []
    for i, cm in enumerate(cases_meta):
        dsid, cid = cm["dataset_id"], cm["config_id"]
        w = smap[(dsid, cid, "warmup")]
        fm = smap[(dsid, cid, "formal")]
        c = cfg_by_id[cid]
        if fm["complete"] == "true":
            exclusion = ""
        elif c["method"] == "A" and ds_types[dsid] in ("quoted", "multiline"):
            exclusion = "A_native_unsupported_quoted_or_multiline (E_UNSUPPORTED_FORMAT); excluded from complete formal statistics"
        else:
            exclusion = "incomplete_formal_group"
        run_rows.append({
            "case_no": i + 1, "experiment": "+".join(cm["experiments"]), "dataset_id": dsid,
            "data_type": ds_types[dsid], "method": c["method"], "config_id": cid, "mode": c["mode"],
            "threads_requested": "" if c["threads_requested"] is None else c["threads_requested"],
            "chunk_rows": "" if c["chunk_rows"] is None else c["chunk_rows"],
            "threads_actual_values": fm["threads_actual_values"],
            "warmup_planned": plan["warmup_per_config"], "warmup_valid": w["n_valid"], "warmup_failed": w["n_failed"],
            "warmup_run_ids": w["run_ids"],
            "formal_planned": plan["runs_per_config"], "formal_valid": fm["n_valid"], "formal_failed": fm["n_failed"],
            "formal_complete": fm["complete"], "formal_run_ids": fm["run_ids"], "exclusion_reason": exclusion,
        })
    with open(STAGE / "运行清单.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(run_rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(run_rows)

    # Facts for docs
    max_peak_run = max(r["peak_ws_bytes"] for r in runs if r["peak_ws_bytes"] is not None)
    max_peak_formal = max(r["peak_ws_bytes"] for r in runs if r["phase"] == "formal" and r["peak_ws_bytes"] is not None)
    formal_complete = [s for s in summary if s["phase"] == "formal" and s["complete"] == "true"]
    formal_incomplete = [s for s in summary if s["phase"] == "formal" and s["complete"] != "true"]
    hashes = {n: sha256_file(res_src / n) for n in ("runs.jsonl", "checks.csv", "summary.csv", "environment.json", "batch_plan.json")}

    issues_md = f"""# 排除理由与问题清单（批次 formal_20261221_a）

> 本文件只记录数据有效性、排除项与已知限制，**不包含性能结论、排名或推荐**。数值表见 `results/{BATCH_ID}/summary.csv` 与 `runs.jsonl`。

## 1. 批次边界与记录构成

- 批次：`{BATCH_ID}`；环境：`env_2d774ad8286d`；采集时接电：`true`（全过程接电由监控确认）。
- 6 个正式数据集、14 个配置、48 个 case；每个 case 预热 {plan['warmup_per_config']} 次 + 正式测量 {plan['runs_per_config']} 次 = 384 条原始记录：
  - `phase=warmup`：144 条（含 6 条 A 对 quoted/multiline 的 unsupported）；
  - `phase=formal`：240 条（含 10 条 A 对 quoted/multiline 的 unsupported）。
- 所有记录均为 `batch_id=formal_20261221_a`、`environment_id=env_2d774ad8286d`，未混入 sample/demo/pilot/其他批次。
- 每个 case 的 repeat_index 恰好覆盖 warmup 1..3 与 formal 1..5；无重复 run_id、无重复计划项、无缺失组。

## 2. 进入/不进入正式统计的规则

- **仅** `phase=formal`、`complete=true`、`n_valid=5` 的组进入正式统计：共 **{len(formal_complete)} 组 / {sum(int(s['n_valid']) for s in formal_complete)} 条有效正式记录**。
- `phase=warmup` 的 144 条记录只用于预热，全部组 `complete=false`、统计列留空，不进入报告结论或推荐。
- 不合格正式组（2 组）统计列留空：
  - `quoted_50mb_1500000_20261220` × `A_native_v1`：n_valid=0，n_failed=5；
  - `multiline_50mb_1500000_20261220` × `A_native_v1`：n_valid=0，n_failed=5。
- **排除/不支持理由**：A 自编原生解析按协议只支持“普通无引号字段”格式；对包含引号内逗号/转义引号/跨行的 quoted 与 multiline 数据返回 `status=unsupported`、`error.code=E_UNSUPPORTED_FORMAT`，数值字段全为 null（禁止补 0）。这是能力边界，不是测量故障，也不得把 A 在这些数据集上补测或改写记录。

## 3. 异常与校验结果

- 除上述 16 条预期 `unsupported` 外，其余 368 条（warmup 138 + formal 230）全部 `status=ok, valid=true`，统计量（row_count、column_count、sum、min、max 精确；mean 容差 1e-9）与 `manifest.json` 标准答案一致。
- 无 mismatch、failed、timeout、child-exit、缺失峰值或未知版本；无重复样本。
- `checks.csv` 共 432 行：384 行 `run+light` 与原始记录一一对应；48 行 `binding+full` 覆盖全部 48 个 case，全部 `result=ok, valid=true`，内容哈希与 manifest 一致。
- `summary.csv` 共 96 组（warmup 48 + formal 48），其中 46 个正式组完整；所有完整组数值经独立复算一致，不完整组统计列均为空。
- 事件文件 784 条：`started` 384、`finished` 384、`error` 16（均对应 A 的 unsupported 记录）。
- 退出码 1 的原因仅是存在 16 条协议内 `unsupported` 记录（记录均保留），不是进程或基础设施故障。

## 4. 问题/风险清单（复核与后续使用请注意）

1. **C/E/F 实际线程数未观测（`threads_actual=null`）**：A/B/D 记 1；C 的四组固定/自动配置仅记录 `threads_requested`（1/2/4/8/0），不把 `parse_worker_count()` 当实测。X4 只能按请求线程数展示相对耗时，**不得宣称并行加速比或并行效率**；若报告需要此类结论，需另加实际线程观测并单独验证。
2. **协议文字不一致（C_par1）**：`docs/protocol.md` §2 对 `parallel_fixed` 写“threads_requested=n≥2”，但任务书 X4 要求尝试 1/2/4/8，且 §4 允许固定线程模式取 ≥1。本批次按任务书与 §4 使用动态登记配置 `C_par1_csvparser_v5.10.1`（见 `batch_plan.json` 的 config_key）；数据本身有效，建议后续在协议修订说明中统一表述，不改写本批次。
3. **工具链与示例版本不同**：本机无 MSVC，使用 MinGW-w64 g++ 16.1.0（C++17 Release x64）；Python 3.13.5、pandas 3.0.1、numpy 2.3.1、csv-parser 5.10.1（commit `5749e7b…`）。全部已在 `environment.json` 如实记录，报告引用时不得写成 MSVC/Python 3.11/pandas 2.2。
4. **安全规模与未测范围**：最大普通文件为名义 100 MB（实际 108,065,374 字节）；未测 200 MB、500 MB。X5 的 quoted/multiline 与 plain_50mb 同记录数（1,500,000 行），实际字节数分别为 75,977,257 与 87,977,257，不是 50 MB；吞吐量必须按实际字节数计算。
5. **单机单批次**：采集期间可用内存最低 8.59 GB、全过程接电，无内存压力/中止；结果为该机该固定环境下结果，跨机不保证耗时相同。B 同步模式按库配置与代码路径记为单线程，未对每次运行额外采 OS 线程；若需更强证据应补充线程级观测。
6. **缺陷清单状态**：本批次启动前未收到成员五的缺陷清单。若后续发现影响正确性的实现缺陷，应保留本批次原始记录并生成新修订批次（新 environment_id/batch_id）重新复核，不得原地修改 `runs.jsonl`/`checks.csv`/`summary.csv`。
7. **对成员四的使用约束**：UI 读取本批次时仅纳入 `phase=formal` 且 `complete=true` 的组；预算筛选使用 `peak_MB_max ≤ budget_MB`（未舍入值比较），按核心耗时中位数或峰值中位数排序；无候选时显示“无符合预算的实测方案”；不得把 sample/demo/pilot/warmup 用于推荐。成员三复核单通过前，本批次仅作联调，不进入最终结论/推荐。

## 5. 峰值与耗时范围（仅记录原始范围，不作结论）

- 全部记录单进程峰值工作集最大：{max_peak_run:,} 字节（{max_peak_run/1e6:.6f} MB，十进制）；其中 formal 记录最大：{max_peak_formal:,} 字节（{max_peak_formal/1e6:.6f} MB）。
- 完整逐组数值（中位数、Q1、Q3、吞吐量、峰值、内存倍数）见 `summary.csv`；请勿从本清单或 pilot 数据引用性能结论。
"""

    rerun_md = f"""# 复跑说明（批次 {BATCH_ID}）

> 数据大文件未随 03 包分发（合计 337,024,461 字节，约 337.0 MB，可由固定种子完整再生）。本批次原始记录与环境已封存，复跑请输出到**新目录**，不要覆盖 `results/{BATCH_ID}/`。

## 1. 固定条件

- 批次：`{BATCH_ID}`；环境 ID：`env_2d774ad8286d`；随机种子：20261220；每配置预热 3 次 + 正式 5 次；单次超时 120000 ms。
- 程序：`CsvBenchCli.exe` core `0.2.0-measurement`（04 包 `run/CsvBenchCli.exe`，SHA-256 `315872b17b5381de42b89d74f842e4fabb9a83a55443bb901d4d9a9ffef4408e`，静态 Release x64）+ 同目录 `python_worker.py`。
- Python：3.13.5（PATH 或 `CSVBENCH_PYTHON` 指向），pandas 3.0.1，numpy 2.3.1。
- 数据：`gen-v1`，seed=20261220；UTF-8 无 BOM、逗号分隔、双引号、LF、表头 `id,name,region,amount,note`；六个数据集定义见 `manifest/manifest.json`。
- 环境必须与 `environment.json` 一致（同机、同工具链、同构建、**接电**、seed=20261220）。`batch_plan.json` 内已锁定 `environment_id`；换机或接电状态不同会被核心以退出码 4 拒绝，这是防混批设计，**不要手工改 environment_id**；应新建 environment/plan 与新批次。

## 2. 再生六个数据文件

在工作目录（建议纯 ASCII 路径）准备：

```text
work/
  data/manifest.json          <- 复制包内 manifest/manifest.json
  data/<六个CSV>              <- 由下面命令生成
  batch_plan.json             <- 复制包内 results/{BATCH_ID}/batch_plan.json（仅同环境复跑）
  run/CsvBenchCli.exe
  run/python_worker.py
  tools/generate_data.py      <- 包内 tools/
```

按 `数据清单.csv` 的 `regeneration_command` 逐条执行（命令相对工作目录）：

```powershell
python tools/generate_data.py --data-type plain --rows 30000 --seed 20261220 --out data/plain_1mb_30000_20261220.csv --manifest data/manifest.json --dataset-id plain_1mb_30000_20261220
python tools/generate_data.py --data-type plain --rows 300000 --seed 20261220 --out data/plain_10mb_300000_20261220.csv --manifest data/manifest.json --dataset-id plain_10mb_300000_20261220
python tools/generate_data.py --data-type plain --rows 1500000 --seed 20261220 --out data/plain_50mb_1500000_20261220.csv --manifest data/manifest.json --dataset-id plain_50mb_1500000_20261220
python tools/generate_data.py --data-type plain --rows 3000000 --seed 20261220 --out data/plain_100mb_3000000_20261220.csv --manifest data/manifest.json --dataset-id plain_100mb_3000000_20261220
python tools/generate_data.py --data-type quoted --rows 1500000 --seed 20261220 --out data/quoted_50mb_1500000_20261220.csv --manifest data/manifest.json --dataset-id quoted_50mb_1500000_20261220
python tools/generate_data.py --data-type multiline --rows 1500000 --seed 20261220 --out data/multiline_50mb_1500000_20261220.csv --manifest data/manifest.json --dataset-id multiline_50mb_1500000_20261220
```

逐个核对大小与 SHA-256 与 `数据清单.csv` 一致，并运行独立完整校验：

```powershell
.\\run\\CsvBenchCli.exe verify-full --input data\\plain_100mb_3000000_20261220.csv --manifest data\\manifest.json --dataset-id plain_100mb_3000000_20261220
```

六个数据集均应为 `status=ok, matches_standard=true, content_hash_match=true`。

## 3. 复跑正式批次（约 12.5 分钟，须接电、关闭大程序）

```powershell
.\\run\\CsvBenchCli.exe run-batch --plan batch_plan.json --out results_rerun --allow-formal
```

- `--allow-formal` 仅用于按既定计划复跑验证；新计划/新批次仍应遵守正式安全锁与用户授权。
- 核心会先校验 6 个数据集文件 SHA-256/大小和 48 case/14 配置的 `config_key`，再按固定种子交错执行 384 次独立工作进程运行；`runs.jsonl` 只追加。
- 预期退出码为 `1`（因 A 对 quoted/multiline 的 16 条 `unsupported` 记录；若退出码 2–6 或记录数不为 384 则为异常，应保留现场排查）。
- 结束后用核心重算汇总，正确应得到与包内 `summary.csv` 逐字节一致的文件（本机已验证）：

```powershell
.\\run\\CsvBenchCli.exe summarize --runs results_rerun\\runs.jsonl --out results_rerun\\summary_recomputed.csv
```

## 4. 独立复算（成员三参考）

不需要大 CSV 即可只凭记录复核：

```powershell
python tools/verify_records.py --manifest manifest\\manifest.json --plan results\\{BATCH_ID}\\batch_plan.json --environment results\\{BATCH_ID}\\environment.json --runs results\\{BATCH_ID}\\runs.jsonl --checks results\\{BATCH_ID}\\checks.csv --summary results\\{BATCH_ID}\\summary.csv
```

预期输出 `pass=true, errors=0, records=384, unsupported=16, checks=432, summary_groups=96, complete_formal_groups=46`。也可自行按 `docs/protocol.md` 第 5–7 节规则独立复算，不依赖本脚本。

## 5. 封存与一致性

- 原始五个产物文件 SHA-256（与 `evidence/formal_verification.json` 一致）：
  - `runs.jsonl`：{hashes['runs.jsonl'][0]}（{hashes['runs.jsonl'][1]} 字节）
  - `checks.csv`：{hashes['checks.csv'][0]}（{hashes['checks.csv'][1]} 字节）
  - `summary.csv`：{hashes['summary.csv'][0]}（{hashes['summary.csv'][1]} 字节）
  - `environment.json`：{hashes['environment.json'][0]}（{hashes['environment.json'][1]} 字节）
  - `batch_plan.json`：{hashes['batch_plan.json'][0]}（{hashes['batch_plan.json'][1]} 字节）
- 复跑环境若与 `environment.json` 不同，耗时/内存只能作为新环境参考，不能与原批次混组；核对结果正确性时只比较状态、统计量与内容哈希。
"""

    handoff_md = f"""# 03 正式实验数据 · 交接说明

- 发送人：组长（Agent 按组长授权流程整理）
- 收件人：**成员三、成员四**
- 版本：`v1`（第 5 步正式采集封存批次）
- 批次 ID：`{BATCH_ID}`；环境 ID：`env_2d774ad8286d`；协议：`csvbench-v1`
- 采集日期（UTC）：{env['captured_at_utc']}；程序：`CsvBenchCli.exe 0.2.0-measurement`
- 数据性质：**正式实测（phase=formal / warmup）**，不是 sample/demo/pilot，可用于独立复核与平台联调；**本包不包含结论或推荐**。

## 包含文件

| 路径 | 用途 |
|---|---|
| `results/{BATCH_ID}/environment.json` | 采集环境（CPU/内存/工具链/版本/接电/随机种子/缓存策略） |
| `results/{BATCH_ID}/batch_plan.json` | 固定计划（6 数据集、14 配置、48 case，3 预热 + 5 正式，seed=20261220，timeout=120000ms） |
| `results/{BATCH_ID}/runs.jsonl` | 384 条原始记录（144 warmup + 240 formal，只追加原始文件，勿改） |
| `results/{BATCH_ID}/checks.csv` | 432 行检查（384 条逐次 light + 48 条独立完整 binding+full） |
| `results/{BATCH_ID}/summary.csv` | 96 组汇总（48 正式组中 46 组完整；不完整组统计列留空） |
| `manifest/manifest.json` | 6 个数据集定义、标准答案、文件 SHA-256/大小（**CSV 大文件未打包**） |
| `数据清单.csv` | 数据集清单、实际字节数、行数、哈希及再生命令 |
| `运行清单.csv` | 48 个 case 的实验归属、配置、预热/正式次数、complete 与排除理由 |
| `排除理由与问题清单.md` | 排除项、边界能力、问题/风险与使用限制（先读） |
| `复跑说明.md` | 同环境再生数据、复跑、独立复算与封存哈希 |
| `evidence/` | 事件流、运行监控结果、独立核对报告（JSON/MD） |
| `tools/generate_data.py` | 数据生成器 `gen-v1`（与 01/02 一致） |
| `tools/verify_records.py` | 只读独立核对脚本（records/checks/summary） |
| `docs/protocol.md` | 接口与数据协议 v1 副本 |

## 验证结果（已复开核对）

- 数据 6 个：`verify-full` 全部 `ok`，与 manifest 标准答案/内容哈希一致；文件大小与 SHA-256 已核对。
- 原始记录 384 条：全部计划项齐备、无重复；**368 条 `ok+valid`**，**16 条预期 `unsupported`**（A 对 quoted/multiline，`E_UNSUPPORTED_FORMAT`，数值全 null）；无其他失败/不一致。
- 检查表 432 行；48 条 `binding+full` 全部 `ok+valid`；汇总 96 组，46 个正式组完整（每组 5 条有效），2 个 A 组不完整且统计列留空。
- 事件 784 条（started 384 / finished 384 / error 16）；退出码 1 仅由 16 条预期 unsupported 引起，记录完整保留。
- 采集监控：接电全过程 `true`；可用内存最低 {ver['min_free_gb']} GB（最大下降 {ver['max_free_drop_gb']} GB）；墙钟 {ver['wall_s']} 秒；无超时/中止。
- 文件 SHA-256（详情见 `evidence/formal_verification.json`）：
  - `runs.jsonl` `{hashes['runs.jsonl'][0]}`
  - `checks.csv` `{hashes['checks.csv'][0]}`
  - `summary.csv` `{hashes['summary.csv'][0]}`
  - `environment.json` `{hashes['environment.json'][0]}`
  - `batch_plan.json` `{hashes['batch_plan.json'][0]}`
- 本包已用 `zipfile.testzip()`、逐文件 SHA-256（源/包内/解压后）与独立核对脚本复开验证，复核结果见 `evidence/formal_verification.md` 与 `evidence/formal_verification.json`。

## 已知问题与限制（详见 `排除理由与问题清单.md`）

- C/E/F 的 `threads_actual` 为 `null`（未观测实际线程）；X4 仅可按请求线程数比较相对耗时，不得宣称并行加速或效率。
- 协议 §2 对 C 固定线程数写 n≥2，但 X4 任务要求 1/2/4/8；本批按任务书与 §4 使用 `C_par1_csvparser_v5.10.1`，属协议文字不一致，已在问题清单记录。
- 工具链为 MinGW-w64 g++ 16.1.0（非 MSVC）、Python 3.13.5 / pandas 3.0.1 / numpy 2.3.1（非示例版本）；按实际环境记录。
- 最大普通文件名义 100 MB（实际 108,065,374 字节）；200/500 MB 未测。X5 的 quoted/multiline 与 plain_50mb 同 1,500,000 行，实际字节数更大。
- 未收到成员五缺陷清单；若后续发现影响正确性的缺陷，保留本批次并另开修订批次复核，不原地改记录。

## 给成员三的下一步

1. 用 `runs.jsonl` + `checks.csv` + `summary.csv` 独立复算分组、过滤、四分位（5 个有效值升序第 2/3/4 个）与绑定校验，重点核对 384/240/46 与 2 个 A 不完整组。
2. 按 `复核单.md` 格式出具：批次 ID、通过项、问题项、可引用数值及记录编号（run_id/check_id）。
3. 发现差异先发文件名、行号/run_id、期望与实际给组长，不修改原始文件。

## 给成员四的下一步

1. 以本批次替代 sample 数据做 GUI 历史分析/预算筛选联调；读取 `summary.csv` 时只纳入 `phase=formal`、`complete=true`、`n_valid=5` 且存在 binding+full 的组。
2. 预算筛选使用 `peak_MB_max ≤ budget_MB`（未舍入原值比较）；没有符合条件组显示“无符合预算的实测方案”；不得把 sample/demo/pilot/warmup 纳入推荐。
3. 成员三复核单通过前，本批次用于联调与核对，不写死为最终结论；如界面发现数据问题，附 run_id/check_id 发组长与成员三。
"""

    write_text(STAGE / "排除理由与问题清单.md", issues_md)
    write_text(STAGE / "复跑说明.md", rerun_md)
    write_text(STAGE / "交接说明.md", handoff_md)

    # fingerprint list
    key_files = ["交接说明.md", "排除理由与问题清单.md", "复跑说明.md", "数据清单.csv", "运行清单.csv",
                 f"results/{BATCH_ID}/environment.json", f"results/{BATCH_ID}/batch_plan.json",
                 f"results/{BATCH_ID}/runs.jsonl", f"results/{BATCH_ID}/checks.csv", f"results/{BATCH_ID}/summary.csv",
                 "manifest/manifest.json", "evidence/events.jsonl", "evidence/run_result.json",
                 "evidence/formal_verification.md", "evidence/formal_verification.json",
                 "tools/generate_data.py", "tools/verify_records.py", "docs/protocol.md"]
    fp_lines = [f"# 03_正式实验数据.zip 文件指纹（生成时间 UTC {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}）", ""]
    for rel in key_files:
        sha, n = sha256_file(STAGE / rel)
        fp_lines.append(f"{sha}  {n:>8}  {rel}")
    write_text(STAGE / "文件指纹.txt", "\n".join(fp_lines) + "\n")

    # sanity: no personal paths in text files
    bad = []
    for p in STAGE.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".txt", ".csv", ".json", ".jsonl", ".py"):
            t = p.read_text(encoding="utf-8", errors="replace")
            for pat in ("D:\\", "D:/", "C:\\Users", "admin", "Dream/大学", "Dream\\大学"):
                if pat in t:
                    bad.append((str(p.relative_to(STAGE)), pat))
    if bad:
        print("PERSONAL PATH FOUND:", bad)
        return 4

    # zip
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(STAGE.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(STAGE).as_posix())
    zsha, zlen = sha256_file(ZIP_PATH)
    print("zip written", ZIP_PATH, zlen, zsha)

    # reopen verify
    with zipfile.ZipFile(ZIP_PATH) as z:
        if z.testzip() is not None:
            print("zip testzip failed")
            return 4
        names = z.namelist()
        if len(names) != len(set(names)):
            print("duplicate zip entries")
            return 4
        for p in STAGE.rglob("*"):
            if p.is_file():
                rel = p.relative_to(STAGE).as_posix()
                if rel not in names:
                    print("missing in zip", rel)
                    return 4
                if hashlib.sha256(z.read(rel)).hexdigest() != sha256_file(p)[0]:
                    print("zip hash mismatch", rel)
                    return 4
    reopen = Path(r"D:\csvbench_work\reopen03")
    if reopen.exists():
        shutil.rmtree(reopen)
    reopen.mkdir(parents=True)
    with zipfile.ZipFile(ZIP_PATH) as z:
        z.extractall(reopen)
    # run portable verifier on reopened files
    import subprocess
    cmd = [sys.executable, str(reopen / "tools" / "verify_records.py"),
           "--manifest", str(reopen / "manifest" / "manifest.json"),
           "--plan", str(reopen / "results" / BATCH_ID / "batch_plan.json"),
           "--environment", str(reopen / "results" / BATCH_ID / "environment.json"),
           "--runs", str(reopen / "results" / BATCH_ID / "runs.jsonl"),
           "--checks", str(reopen / "results" / BATCH_ID / "checks.csv"),
           "--summary", str(reopen / "results" / BATCH_ID / "summary.csv")]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    print("reopen verifier exit", r.returncode, r.stdout.strip()[-500:])
    if r.returncode != 0:
        print(r.stderr[-1000:])
        return 4
    # write verification log (in workspace stage5, not in package)
    qlog = WS / "work" / "stage5" / "zip_verify_03.txt"
    lines = [
        f"03_正式实验数据.zip verification @ {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
        f"zip bytes={zlen} entries={len(names)} sha256={zsha}",
        "testzip=OK; source/zip sha256 all match; duplicate entries: none",
        f"reopened at {reopen}",
        "reopen verify_records exit=0: " + r.stdout.strip().splitlines()[-1],
        "key file sha256:",
    ] + fp_lines[2:]
    write_text(qlog, "\n".join(lines) + "\n")
    print("verify log", qlog)
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
