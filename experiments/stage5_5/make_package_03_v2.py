#!/usr/bin/env python3
"""Assemble and reopen-verify 03_正式实验数据_v2.zip (old sealed batch + 4 supplementary formal batches)."""
import csv, hashlib, json, shutil, subprocess, sys, time, zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
OLD = Path(r"D:\csvbench_work\formal_20261221")
NEW = Path(r"D:\csvbench_work\supp_20261221\formal")
STAGE = Path(r"D:\csvbench_work\stage5_5_pkg03_v2")
ZIP_PATH = WS / "03_正式实验数据_v2.zip"
OLD_ID = "formal_20261221_a"
NEW_BIDS = ["supp_thread_20261221_b", "supp_stability_20261221_b", "supp_large_20261221_b", "supp_pandas_v2_20261221_b"]


def sha(p):
    h = hashlib.sha256(); n = 0
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b); n += len(b)
    return h.hexdigest(), n


def wt(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main():
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    manifest = json.loads((Path(r"D:\csvbench_work\supp_20261221\data\manifest.json")).read_text(encoding="utf-8"))
    ds_by_id = {d["dataset_id"]: d for d in manifest["datasets"]}
    wt(STAGE / "manifest" / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    # --- copy protocol/docs ---
    for src, dst in [
        (WS / "docs" / "protocol.md", "docs/protocol.md"),
        (WS / "新旧批次可比性说明.md", "docs/新旧批次可比性说明.md"),
        (WS / "接口与数据使用说明_v1.2.md", "docs/接口与数据使用说明_v1.2.md"),
        (WS / "实验质量审查报告.md", "docs/实验质量审查报告.md"),
        (WS / "supplementary_pilots" / "各方案独立完整校验结果.md", "docs/各方案独立完整校验结果.md"),
        (WS / "supplementary_formal" / "补充实验正式原始记录与独立汇总.md", "docs/补充实验正式原始记录与独立汇总.md"),
        (WS / "supplementary_pilots" / "method_full_checks_all.csv", "evidence/method_full_checks_all.csv"),
        (WS / "supplementary_pilots" / "method_full_checks_old_batch.csv", "evidence/old/method_full_checks_old_batch.csv"),
        (WS / "supplementary_formal" / "verification" / "supp_formal_verification.md", "evidence/supp_formal_verification.md"),
        (WS / "supplementary_formal" / "verification" / "supp_formal_verification.json", "evidence/supp_formal_verification.json"),
        (WS / "tools" / "generate_data.py", "tools/generate_data.py"),
        (WS / "work" / "stage5" / "verify_records.py", "tools/verify_records.py"),
        (WS / "work" / "stage5_5" / "verify_supp_batches.py", "tools/verify_supp_batches.py"),
    ]:
        dstp = STAGE / dst; dstp.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dstp)
    (STAGE / "evidence" / "analysis").mkdir(parents=True, exist_ok=True)
    for f in ["thread_formal_analysis.csv", "thread_formal_speedup.csv", "stability_formal_analysis.csv",
              "stability_formal_round_effects.csv", "large_formal_analysis.csv", "pandas_v2_formal_analysis.csv",
              "formal_analysis_facts.json"]:
        shutil.copy2(WS / "supplementary_formal" / f, STAGE / "evidence" / "analysis" / f)

    # --- old batch originals (verbatim) ---
    old_res = OLD / "results" / OLD_ID
    for f in ("environment.json", "batch_plan.json", "runs.jsonl", "checks.csv", "summary.csv"):
        shutil.copy2(old_res / f, STAGE / "results" / OLD_ID / f) if (STAGE / "results" / OLD_ID).mkdir(parents=True, exist_ok=True) is None else None
    for f in ("events.jsonl", "run_result.json"):
        (STAGE / "evidence" / "old").mkdir(parents=True, exist_ok=True)
        shutil.copy2(OLD / "evidence" / f, STAGE / "evidence" / "old" / f)
    for f in ("formal_verification.md", "formal_verification.json"):
        shutil.copy2(WS / "work" / "stage5" / "verification" / f, STAGE / "evidence" / "old" / f)

    # --- new batches ---
    new_meta = {}
    for bid in NEW_BIDS:
        res = NEW / bid / "results" / bid
        d = STAGE / "results" / bid; d.mkdir(parents=True, exist_ok=True)
        for f in ("environment.json", "batch_plan.json", "dataset_checks.csv", "method_full_checks.json",
                  "runs.jsonl", "checks.csv", "summary.csv", "thread_evidence.jsonl"):
            if (res / f).exists():
                shutil.copy2(res / f, d / f)
        evd = STAGE / "evidence" / "batches" / bid; evd.mkdir(parents=True, exist_ok=True)
        for f in ("events.jsonl", "monitor_summary.json", "monitor_samples.jsonl", "plan.json"):
            if (NEW / bid / f).exists():
                shutil.copy2(NEW / bid / f, evd / f)
        if bid == "supp_large_20261221_b":
            pb = NEW / bid / "partial_backup_1856"
            if pb.exists():
                pd = evd / "partial_backup_1856"; pd.mkdir(parents=True, exist_ok=True)
                shutil.copy2(pb / "events.jsonl", pd / "events.jsonl")
                shutil.copy2(pb / "results_supp_large_20261221_b" / "runs.jsonl", pd / "runs.jsonl")
                shutil.copy2(pb / "results_supp_large_20261221_b" / "runs.jsonl", pd / "runs.jsonl")
        runs = [json.loads(l) for l in (res / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        new_meta[bid] = {"runs": len(runs), "formal": sum(1 for r in runs if r["phase"] == "formal"),
                         "warmup": sum(1 for r in runs if r["phase"] == "warmup"),
                         "wall": json.loads((NEW / bid / "monitor_summary.json").read_text(encoding="utf-8"))["wall_s"],
                         "env": json.loads((res / "environment.json").read_text(encoding="utf-8"))["environment_id"],
                         "peak": max(r["peak_ws_bytes"] for r in runs) / 1e6}

    # --- 数据清单 ---
    inv = []
    for d in manifest["datasets"]:
        dsid = d["dataset_id"]; size = d["file_size_bytes"]; ans = d["standard_answer"]
        rows = d["params"]["rows"]
        used = []
        if dsid in ("plain_1mb_30000_20261220", "plain_10mb_300000_20261220", "plain_50mb_1500000_20261220",
                    "plain_100mb_3000000_20261220", "quoted_50mb_1500000_20261220", "multiline_50mb_1500000_20261220"):
            used.append(OLD_ID)
        for bid in NEW_BIDS:
            bplan = json.loads((NEW / bid / "results" / bid / "batch_plan.json").read_text(encoding="utf-8"))
            if any(x["dataset_id"] == dsid for x in bplan["datasets"]):
                used.append(bid)
        inv.append({
            "dataset_id": dsid, "data_type": d["data_type"], "rows": rows,
            "file_size_bytes": size, "file_size_MB_1e6": f"{size/1e6:.6f}",
            "file_sha256": d["file_sha256"], "row_count": ans["row_count"], "column_count": ans["column_count"],
            "sum": ans["sum"], "min": ans["min"], "max": ans["max"],
            "mean": f"{ans['mean']:.12f}".rstrip("0").rstrip("."),
            "content_sha256": ans["content_sha256"], "generator_version": d["generator_version"], "seed": d["seed"],
            "verify_full": "ok", "used_in_batches": ";".join(used),
            "regeneration_command": (f"python tools/generate_data.py --data-type {d['data_type']} --rows {rows} "
                                     f"--seed {d['seed']} --out data/{dsid}.csv --manifest data/manifest.json --dataset-id {dsid}"),
        })
    with open(STAGE / "数据清单.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(inv[0].keys()), lineterminator="\n"); w.writeheader(); w.writerows(inv)

    # --- 运行清单 ---
    cols = ["batch_id", "case_no", "experiment", "dataset_id", "data_type", "method", "config_id", "mode",
            "threads_requested", "chunk_rows", "threads_actual_values", "warmup_planned", "warmup_valid",
            "warmup_failed", "warmup_run_ids", "formal_planned", "formal_valid", "formal_failed", "formal_complete",
            "formal_run_ids", "exclusion_reason"]
    run_rows = []
    old_ri = list(csv.DictReader(open(r"D:\csvbench_work\stage5_pkg03\运行清单.csv", encoding="utf-8", newline="")))
    for r in old_ri:
        rr = {"batch_id": OLD_ID}; rr.update({k: r.get(k, "") for k in cols if k != "batch_id"})
        run_rows.append(rr)
    exp_tag = {"supp_thread_20261221_b": "X4-supp-fixedbuf", "supp_stability_20261221_b": "stability-R12",
               "supp_large_20261221_b": "X2/X3-supp-large", "supp_pandas_v2_20261221_b": "X6/fairness-v2"}
    for bid in NEW_BIDS:
        rdir = NEW / bid / "results" / bid
        summ = list(csv.DictReader((rdir / "summary.csv").open(encoding="utf-8", newline="")))
        smap = {(s["dataset_id"], s["config_id"], s["phase"]): s for s in summ}
        bplan = json.loads((rdir / "batch_plan.json").read_text(encoding="utf-8"))
        cfg = {c["config_id"]: c for c in bplan["configs"]}
        no = 0
        for case in bplan["cases"]:
            dsid = case["dataset_id"]
            for cid in case["config_ids"]:
                no += 1
                w = smap[(dsid, cid, "warmup")]; fm = smap[(dsid, cid, "formal")]; c = cfg[cid]
                run_rows.append({
                    "batch_id": bid, "case_no": no, "experiment": exp_tag[bid], "dataset_id": dsid,
                    "data_type": ds_by_id[dsid]["data_type"], "method": c["method"], "config_id": cid, "mode": c["mode"],
                    "threads_requested": "" if c["threads_requested"] is None else c["threads_requested"],
                    "chunk_rows": "" if c["chunk_rows"] is None else c["chunk_rows"],
                    "threads_actual_values": fm["threads_actual_values"],
                    "warmup_planned": bplan["warmup_per_config"], "warmup_valid": w["n_valid"], "warmup_failed": w["n_failed"],
                    "warmup_run_ids": w["run_ids"], "formal_planned": bplan["runs_per_config"], "formal_valid": fm["n_valid"],
                    "formal_failed": fm["n_failed"], "formal_complete": fm["complete"], "formal_run_ids": fm["run_ids"],
                    "exclusion_reason": "" if fm["complete"] == "true" else "incomplete_formal_group",
                })
    with open(STAGE / "运行清单.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n"); w.writeheader(); w.writerows(run_rows)

    # --- facts for docs ---
    old_hashes = {n: sha(old_res / n) for n in ("runs.jsonl", "checks.csv", "summary.csv", "environment.json", "batch_plan.json")}
    new_hashes = {}
    for bid in NEW_BIDS:
        rdir = NEW / bid / "results" / bid
        new_hashes[bid] = {n: sha(rdir / n) for n in ("runs.jsonl", "checks.csv", "summary.csv", "environment.json",
                                                      "batch_plan.json", "dataset_checks.csv", "method_full_checks.json")
                           if (rdir / n).exists()}
    ver = json.loads((WS / "supplementary_formal" / "verification" / "supp_formal_verification.json").read_text(encoding="utf-8"))
    max_peak_new = max(m["peak"] for m in new_meta.values())

    handoff = f"""# 03 正式实验数据 · 交接说明（v2）

- 发送人：组长（由 Agent 按组长授权流程整理）
- 收件人：**成员三、成员四**（成员二、成员五如用于核对，请按 `docs/` 中各文档分工阅读）
- 版本：`v2`（2026-12-21 晚，含旧封存批次原件 + 4 个补充正式批次）；替代 `v1` 的 `03_正式实验数据.zip`（旧包保留作历史，不删除）
- 协议：`csvbench-v1`；新批次核心：`CsvBenchCli.exe 0.3.0-audit`（SHA-256 `503ac6226ae417fa85ae313672c6d041feecea84b0fd112541d9b5383598e91e`）
- 数据性质：**正式实测（phase=formal / warmup）**，不是 sample/demo/pilot；**本包不含第 6 步结论、性能排序或推荐**。

## 1. 包含的批次

| 批次 ID | 用途 | 核心/环境 | R/预热 | 原始记录 | 正式完整组 | 采集（2026-12-21，GMT+8） | 独立核对 |
|---|---|---|---|---|---:|---:|---|---|
| `formal_20261221_a` | 旧封存标准批次（原件未修改） | 0.2.0-measurement / `env_2d774ad8286d` | 5/3 | 384（368 ok+valid，16 条 A 对 quoted/multiline unsupported） | 46 | 14:14–14:26 | 第 5 步 PASS（旧 `checks.csv` binding 缺陷见 §4 与 docs） |
| `supp_thread_20261221_b` | 固定 20 MB 总缓冲线程对比（`thread_evidence=true`） | 0.3.0-audit / `env_3f76ab4b581a` | 5/3 | 80（全部 ok+valid） | 10 | 18:21:39–18:23:00 | PASS |
| `supp_stability_20261221_b` | 稳定性复测 | 同上 | 12/3 | 180（全部 ok+valid） | 12 | 18:35:37–18:42:30 | PASS |
| `supp_large_20261221_b` | 200/500 MB 规模扩展 | 同上 | 5/3 | 96（全部 ok+valid；中途会话中断后同批 `--resume` 补齐，见 §4） | 12 | 18:42:38 起，20:59:37 完成 | PASS |
| `supp_pandas_v2_20261221_b` | E/F v2 公平性配置（含 F 块大小 v2） | 同上 | 5/3 | 128（全部 ok+valid） | 16 | 18:23:08–18:35:27 | PASS |

- 4 个补充正式批次合计 484 条全部 `status=ok, valid=true`，`checks.csv` 534 行（484 light + 50 binding+full 全 ok），`dataset_checks.csv` 全 ok，`method_full_checks.json` 50 case 全 ok，`summary.csv` 100 组中 50 个正式完整组；独立核对 0 错误（`evidence/supp_formal_verification.json`）。
- 旧批次 `formal_20261221_a` 的 5 个原件与第 5 步封存哈希完全一致（`runs.jsonl` `{old_hashes['runs.jsonl'][0]}`），未被修改；本包只原样收录。

## 2. 目录与文件

| 路径 | 用途 |
|---|---|
| `results/<batch_id>/environment.json` | 环境与版本（每批独立采集；新批次环境指纹均为 `env_3f76ab4b581a`） |
| `results/<batch_id>/batch_plan.json` | 批次计划（数据集、配置、case、R/预热、thread_evidence；新批次由核心写入计划副本） |
| `results/<batch_id>/runs.jsonl` | 原始记录（只追加；**勿修改**） |
| `results/<batch_id>/checks.csv` | 逐次 `run+light` 与每 case `binding+full`（逐方案自身解析路径完整校验；仅新批次具备正确语义，旧批次缺陷见 §4） |
| `results/<batch_id>/dataset_checks.csv` | 数据集完整性（参考校验器；新批次） |
| `results/<batch_id>/method_full_checks.json` | 新批次逐方案完整校验结果缓存（50 case 全 ok） |
| `results/<batch_id>/summary.csv` | 按 `(dataset_id, config_id, phase)` 分组汇总；`complete=true` 仅当 `phase=formal` 且 `n_valid==R`（R 从计划读） |
| `results/<batch_id>/thread_evidence.jsonl` | 仅 `supp_thread_20261221_b`：外部线程采样与库配置自报 |
| `manifest/manifest.json` | 8 个数据集定义、标准答案、文件 SHA-256/大小（**CSV 大文件未打包**） |
| `数据清单.csv` | 8 个数据集、字节数、行数、哈希、使用批次、再生命令 |
| `运行清单.csv` | 5 批共 98 个 case 的配置、预热/正式次数、`complete` 与排除理由 |
| `排除理由与问题清单.md` | 先读：排除项、问题/风险与使用限制 |
| `复跑说明.md` | 数据再生、复跑命令、核对方式与封存哈希 |
| `evidence/` | 旧批次事件/核对、补充批次事件与监控、分析 CSV、独立核对 JSON/MD、48 项完整校验矩阵、旧批补证、large 中断备份 |
| `docs/` | 协议、可比性说明、接口与数据使用说明 v1.2、实验质量审查报告、各方案独立完整校验结果、补充实验正式原始记录与独立汇总 |
| `tools/` | `generate_data.py`（gen-v1）、`verify_records.py`（旧批次独立核对）、`verify_supp_batches.py`（4 个补充批次独立核对） |

## 3. 验证结果

- 新批次每个批次：记录数与计划 case×(R+预热) 一致、无重复/缺失、状态全部 ok+valid、统计量/均值和标准答案一致、`0 < elapsed_ms ≤ total_ms`；checks/dataset_checks/method_full_checks/summary 全部经独立脚本复算一致；`raw_backup` 一致。
- 旧批次：384 条（368 ok+valid、16 unsupported）、432 checks、96 summary（46 完整正式组），与第 5 步一致；旧 `checks.csv` 中 2 行 A 的 `binding+full` 为旧实现缺陷（见 §4），补证文件 `evidence/old/method_full_checks_old_batch.csv`（46 ok + 2 unsupported + 0 失败）。
- 封存哈希（详 `evidence/` 与 `docs/`）：
""" + "\n".join(
        f"  - `{bid}`: " + "、".join(f"`{k}` `{v[0][:16]}…`" for k, v in new_hashes[bid].items()) for bid in NEW_BIDS) + f"""

## 4. 重点注意（成员三/四必读）

1. **旧批次完整校验缺陷**：旧 `results/{OLD_ID}/checks.csv` 的 48 行 `binding+full` 是数据集级参考校验结果的复制（其中 A 对 quoted/multiline 错标 `ok`）。原文件封存不改，**不得作为逐方案资格依据**；旧批次逐方案完整证据以 `evidence/old/method_full_checks_old_batch.csv` 为准（46 ok + 2 unsupported）。旧 46 个完整正式组的计时与逐次 light 校验仍有效。新 4 批的 `checks.csv` 由新核心按逐方案路径正确生成。
2. **线程结论边界**：只有 `supp_thread_20261221_b` 具备固定总缓冲（20,000,000 B）+ 同批同环境 + `thread_evidence.jsonl`；加速比/并行效率只能在该批内按 `docs/补充实验正式原始记录与独立汇总.md` 的定义使用（100 MB 相对 C_par1 加速比 N=2/4/8 为 2.50/2.37/2.10、效率 1.25/0.59/0.26；active 线程数为下界）。旧批次的 C 为自动缓冲且无证据，不得用于加速结论；`C_par2_buf20m` 与旧 `C_par2` 不可混组。
3. **E/F v2 与 v1**：新批 `supp_pandas_v2_20261221_b` 使用 `E_pandas3.0.1_full_v2` / `F_pandas3.0.1_c{{N}}_v2`（去掉冗余表头预读），与旧批 v1 计时路径不同，**绝对耗时不可直接比较/合并**；新报告 E/F 用 v2 数据。
4. **R 与批次隔离**：`supp_stability_20261221_b` 为 R=12，仅作稳定性分析，不进标准 R=5 排名；所有汇总按批次分别重算，禁止把多个 `runs.jsonl` 拼接后按同一组汇总；不同批次/环境/配置版本不可混为一条曲线或序列。
5. **`supp_large_20261221_b` 中断与恢复**：18:56:26 在 53 条完整记录后会话语义中断（f02_c009 仅写 started），现场备份于 `evidence/batches/supp_large_20261221_b/partial_backup_1856/`；20:51:50 同批 `--resume` 新进程补齐剩余 43 条，最终 96 条无重复。`events.jsonl` 为 started 97/finished 96（追加未清洗，多出者为中断的 f02_c009）；监控样本仅覆盖续跑段 467.2 s（前段样本未落盘）。引用该批时须同时说明。
6. **规模与数据范围**：200/500 MB 为普通 plain 单类（217.24/512.37 MB），不含大规模 quoted/multiline；1 GB 未测；峰值最大 1318.167 MB（含预热）/1318.064 MB（正式，500 MB E_v2）；最小可用内存 6.143 GB（续跑段）。
7. **路径说明**：新批次 `batch_plan.json`/`plan.json` 的 `manifest_file` 保留了采集工作目录绝对路径（`D:\\csvbench_work\\supp_20261221\\data\\manifest.json`，非个人路径）；复跑时请按 `复跑说明.md` 复制为工作目录计划并把该字段改为相对路径。包内其他文件无本机个人路径。
8. **其他**：工具链为 MinGW-w64 g++ 16.1.0（非 MSVC）、Python 3.13.5 / pandas 3.0.1 / numpy 2.3.1；电源方案“平衡”，温度传感器不可用；采集前未收到成员五缺陷清单；若后续发现影响正确性的缺陷，保留全部批次另开修订批次，不原地改记录。

## 5. 给成员三的下一步

1. 先读 `排除理由与问题清单.md` 与 `docs/新旧批次可比性说明.md`；按 `docs/protocol.md` 第 5–7 节独立复算。
2. 对 4 个补充正式批次分别核对：记录数 80/180/96/128、checks 90/192/108/144、summary 20/24/24/32、完整正式组 10（R=5）/12（R=12）/12（R=5）/16（R=5）；重点核对 `supp_thread` 的 `thread_evidence` 50 个正式记录、`supp_large` 的中断/续跑记录与 96 条唯一覆盖、`supp_pandas_v2` 的 E/F v2 与块大小组。
3. 旧批次按 §4.1 处理：计时/light 有效，完整证据以补证文件为准；如不接受补证文件则旧批次完整组不得进入新结论。
4. 发现差异请附 `batch_id`、`run_id`/`check_id`、字段、期望与实际，发组长与相关成员；**不要修改包内原件**。

## 6. 给成员四的下一步

1. 历史分析/预算筛选可接入 5 个批次（各自 `batch_id`/`environment_id` 单列显示）；只纳入 `phase=formal` 且 `complete=true`（`n_valid==R`）且有对应 `binding+full ok` 的组；`warmup`、sample/demo/pilot 不进入推荐。
2. 预算筛选使用 `peak_MB_max ≤ budget_MB`（未舍入原值比较）；无符合组显示“无符合预算的实测方案”；切换 R=12 稳定性批次时不得与 R=5 主表混算。
3. 线程页仅在 `supp_thread_20261221_b` 展示加速比/效率（并注明固定缓冲与 active 下界）；无 `thread_evidence` 的批次不展示加速比/效率。
4. 界面需能标注批次、环境、配置版本（v2/v1、buf20m/自动）、R 与中断/续跑说明；成员三复核前仅作联调。
"""
    wt(STAGE / "交接说明.md", handoff)

    issues = f"""# 排除理由与问题清单（03 v2：旧批次 + 4 个补充正式批次）

> 只记录数据有效性、排除项与已知限制，**不含性能结论、排名或推荐**。各批逐组数值见各自 `results/<batch_id>/summary.csv` 与 `runs.jsonl`。

## 1. 批次构成与资格口径

| 批次 | 状态 | 原始记录 | phase 构成 | 完整正式组 | 备注 |
|---|---|---:|---|---:|---|
| `formal_20261221_a` | 旧封存，原件不改 | 384 | warmup 144 / formal 240 | 46（R=5） | 16 条 A unsupported（warmup 6 + formal 10）；2 个 A×quoted/multiline 正式组不完整（n_valid=0） |
| `supp_thread_20261221_b` | 新正式 | 80 | warmup 30 / formal 50 | 10（R=5） | 全部 ok+valid；有 `thread_evidence.jsonl` |
| `supp_stability_20261221_b` | 新正式 | 180 | warmup 36 / formal 144 | 12（R=12） | 仅稳定性章节，不进 R=5 排名 |
| `supp_large_20261221_b` | 新正式（中断后同批续跑） | 96 | warmup 36 / formal 60 | 12（R=5） | events started 97/finished 96；详见 §4 |
| `supp_pandas_v2_20261221_b` | 新正式 | 128 | warmup 48 / formal 80 | 16（R=5） | E/F v2（含 F 块大小 v2） |

- 新 4 批 484 条全部 `ok+valid`，无 unsupported/mismatch/failed/timeout；旧批次 16 条 unsupported 均为 A 对 quoted/multiline（`E_UNSUPPORTED_FORMAT`，数值全部 null，禁止补 0）。
- 资格规则：仅 `phase=formal`、`complete=true`（`n_valid==R`）、对应 R 条 `run_ids` 全 `ok+valid`、存在同批逐方案 `binding+full ok`、`dataset_checks` 通过的组才可引用；`warmup` 与不完整组统计列留空。默认/标准 R=5；R=12 单独标注。

## 2. 排除与不支持

1. 旧批次 `quoted_50mb_1500000_20261220` × `A_native_v1`、`multiline_50mb_1500000_20261220` × `A_native_v1`：A 仅支持普通无引号字段，`status=unsupported`（`E_UNSUPPORTED_FORMAT`），两组 `complete=false`、统计列留空；16 条（warmup 6 + formal 10）保留不删。
2. 新 4 批无排除组（不含 A×quoted/multiline 组合；`supp_pandas_v2` 的 quoted/multiline 只跑 E/F v2）。
3. 旧 `results/formal_20261221_a/checks.csv` 的 `binding+full` 行（尤其 A 两行错标 `ok`）为旧实现缺陷：**不得作为逐方案完整校验资格依据**；改用 `evidence/old/method_full_checks_old_batch.csv`（46 ok + 2 unsupported + 0 失败）。旧 46 个完整组计时与 light 校验仍有效。

## 3. 问题/风险清单（报告与答辩须如实说明）

1. **线程**：C/E/F 的 `threads_actual` 为 `null`（未写入请求值）。仅 `supp_thread_20261221_b` 有外部采样证据：B 额外线程峰值 0；C_par1/2/4/8 为 1/3/5/9（=1 调度 + N 工作线程）；`library_parse_worker_count` 是库配置值不是 OS 实测；`observed_active_extra_threads` 为下界（15.6 ms 时间片、2 ms 级采样）；10 MB 组 active 多为 0–2，不宜单独据此宣称并发。旧批次 C 自动缓冲且无证据，不得用于加速比/效率；`C_parN_buf20m` 与旧 `C_parN` 不可混组。
2. **公平性配置版本**：E/F v2 去掉正常路径冗余表头预读（保留 BOM 检查、F header-only 回退）；旧 v1 保留为 legacy。v1 与 v2 绝对耗时不可直接比较/混入同一曲线；同一图并列只能标明两个配置版本。其余固有差异（pandas 向量化/文本列 string dtype、D 大整数范围、BOM/错误分类边缘差异）见 `docs/实验质量审查报告.md` §5。
3. **稳定性**：旧批 46 组中相对 IQR>10% 为 32/46（最大 30.27%）；新稳定性批（R=12）12 组中 >10% 为 1/12（最大 25.49%，10 MB E_v2），>30% 为 0；两者环境/配置版本/R 不同，不合并比较。新批无硬件性能计数器与温度（传感器不可用），频率接口读数有限，无法确定离散来源；不得归因于已证明的温度/降频。所有慢记录保留。
4. **大规模中断与恢复**：`supp_large_20261221_b` 前段（18:42:38–18:56:26）在 53 条完整记录后被会话中断（f02_c009 仅 started），现场备份 `partial_backup_1856/`；20:51:50 以原批次 `--resume` 新进程补齐（467.2 s），最终 96 条无重复。`events.jsonl` started 97/finished 96（追加未清洗）；监控样本仅续跑段（925 样本）；前段监控未落盘。记录有效但引用时必须说明。无超时、未触发内存保护（最低可用 6.143 GB）。
5. **规模范围**：200/500 MB 仅普通 plain（217.238/512.374 MB）；无大规模 quoted/multiline；1 GB 未测、本轮不纳入。峰值最大 1,318.167 MB（含预热）/1,318.064 MB（正式，500 MB E_v2）；内存倍数中位最大 2.7936（200 MB E_v2）；这些为单机观测，不保证其他程序占用下相同。
6. **环境与工具链**：MinGW-w64 g++ 16.1.0（无 MSVC）、Python 3.13.5、pandas 3.0.1、numpy 2.3.1、csv-parser v5.10.1（commit `5749e7bc…`）；小样/预跑/正式批次均按实际记录，不得写成 MSVC/Python 3.11/pandas 2.2。旧批次 env `env_2d774ad8286d`（core 0.2.0），新批次 env `env_3f76ab4b581a`（core 0.3.0-audit），不混组；新批次 4 个各独立批次/目录/环境采集（指纹相同），电源全程接电、“平衡”方案，温度传感器不可用。
7. **缺陷状态**：采集前未收到成员五缺陷清单；若后续发现影响正确性的缺陷，保留全部批次并另开修订批次，不原地修改任何原始记录。
8. **`supp_large` 事件与计划路径**：新批 `batch_plan.json` 的 `manifest_file` 为采集机工作目录绝对路径（非个人路径），复跑按 `复跑说明.md` 改为相对路径；`events.jsonl` 保留了中断的 started 事件。

## 4. `supp_large_20261221_b` 中断/恢复时间线（证据）

- 18:42:38 启动；先完成 12 case 逐方案完整校验缓存（约 5.7 min）与数据集校验；18:48:44 起开始计时运行；18:56:26 完成第 53 条（f02_c008）后、f02_c009 仅记录 started 时进程被会话中断；`runs.jsonl` 保留 53 条完整行（sha `eaf73e45…`），备份于 `partial_backup_1856/`。
- 20:51:50 续跑：核心校验已有 53 条与计划一致后只补缺失项；20:59:37 结束（exit 0）；最终 96 条恰好覆盖 12 case×(3 预热+5 正式)，逐条校验通过。

## 5. 给报告/答辩的使用约束

- 仅引用 `phase=formal` 且 `complete=true` 的组；跨批不合并；每处数值标注 `batch_id`、`environment_id`、`config_id`、`R`、`phase`。
- 线程加速比/效率仅在 `supp_thread_20261221_b` 固定缓冲配置内按定义使用，并注明下界与采样限制；E/F 用 `supp_pandas_v2_20261221_b` 的 v2 数据；旧批 E/F v1 仅历史对照。
- 预算推荐：`peak_MB_max ≤ budget_MB`（未舍入原值比较）；无候选显示“无符合预算的实测方案”；不得用 sample/demo/pilot/warmup 推荐。
- 本包不含第 6 步结论；成员三复核单、成员四 06 未收齐前仅作联调与核对。
"""
    wt(STAGE / "排除理由与问题清单.md", issues)

    regen = "\n".join(
        f"python tools/generate_data.py --data-type {d['data_type']} --rows {d['params']['rows']} --seed {d['seed']} "
        f"--out data/{d['dataset_id']}.csv --manifest data/manifest.json --dataset-id {d['dataset_id']}"
        for d in manifest["datasets"])
    rerun = f"""# 复跑说明（03 正式实验数据 v2）

> 数据大文件未随包分发（8 个 CSV 合计约 1,396.6 MB，可由固定种子完整再生）。包内 `results/` 是封存原件，复跑请输出到**新目录**，不要覆盖。

## 1. 固定条件

- 数据：`gen-v1`，seed=20261220，UTF-8 无 BOM、逗号分隔、双引号、LF，表头 `id,name,region,amount,note`；8 个数据集定义见 `manifest/manifest.json` 与 `数据清单.csv`。
- 程序：`CsvBenchCli.exe` core `0.3.0-audit`（新 4 批与旧批补证/校验用；静态 Release x64，SHA-256 `503ac6226ae417fa85ae313672c6d041feecea84b0fd112541d9b5383598e91e`，4,602,218 B）+ 同目录 `python_worker.py`（若仅复跑旧批次并核对旧记录，可用旧 `0.2.0-measurement`，其 exe SHA-256 `315872b17b5381de42b89d74f842e4fabb9a83a55443bb901d4d9a9ffef4408e`；但新批次计划必须使用 0.3.0-audit）。
- Python 3.13.5、pandas 3.0.1、numpy 2.3.1；csv-parser v5.10.1（commit `5749e7bc…`）。

| 批次 | 原环境 | 核心 | datasets × configs | R/预热 | timeout_ms | 备注 |
|---|---|---|---|---|---:|---:|---|
| `formal_20261221_a` | `env_2d774ad8286d` | 0.2.0-measurement | 6 数据集 × 14 配置 = 48 case | 5/3 | 120000 | 旧计划 `environment_id` 已写死；换环境会以退出码 4 拒绝 |
| `supp_thread_20261221_b` | `env_3f76ab4b581a` | 0.3.0-audit | 2 × 5 = 10 case | 5/3 | 120000 | `thread_evidence=true` |
| `supp_stability_20261221_b` | 同上 | 同上 | 2 × 6 = 12 case | 12/3 | 120000 | 6 规范配置 |
| `supp_large_20261221_b` | 同上 | 同上 | 2 × 6 = 12 case | 5/3 | 180000 | 200/500 MB；单次完整校验/运行较慢 |
| `supp_pandas_v2_20261221_b` | 同上 | 同上 | 16 case（6×2 + 1×4） | 5/3 | 120000 | E/F v2 |

- 新批 `batch_plan.json` 的 `environment_id` 为 `auto`（采集时自动写入环境 ID），`manifest_file` 为采集机工作目录绝对路径。复跑时：在纯 ASCII 工作目录建立 `data/` 与 `run/`，复制对应 `results/<batch_id>/batch_plan.json` 为工作目录计划，并**仅将该计划的 `manifest_file` 字段改为 `"data/manifest.json"`**（其余字段与 `config_key` 保持不变）；从 `results/formal_20261221_a/batch_plan.json` 复跑旧批时按其原有 `data/manifest.json` 放置即可。

## 2. 再生 8 个数据文件

```powershell
{regen}
```

逐个核对大小/SHA-256 与 `数据清单.csv` 一致，并做完整校验：

```powershell
.\\run\\CsvBenchCli.exe verify-full --input data\\plain_500mb_14000000_20261220.csv --manifest data\\manifest.json --dataset-id plain_500mb_14000000_20261220
```

8 个数据集均应为 `status=ok, matches_standard=true, content_hash_match=true`。

## 3. 复跑新正式批次（须 `--allow-formal`；建议接电并关闭大程序）

```powershell
# 例：线程批次（约 1.5 分钟）
.\\run\\CsvBenchCli.exe run-batch --plan batch_plan.json --out results_rerun_thread --allow-formal

# 其余批次将 batch_plan.json 换成对应批次，输出到新目录；预计 stability ~7 min、pandas_v2 ~12 min、large ~20 min
```

- 预期退出码 `0`、记录数分别为 80/180/96/128，`stderr` 末尾 `batch completed: records=..., groups=..., complete_groups=..., all_ok=true`。
- 分位数/汇总重算（R 从计划读取）：`.\\run\\CsvBenchCli.exe summarize --runs results_rerun_thread\\runs.jsonl --out summary_recomputed.csv --plan batch_plan.json`；结果应与包内 `summary.csv` 逐字节一致（同环境同计划）。
- 旧批次复跑：`.\\run\\CsvBenchCli.exe run-batch --plan batch_plan.json --out results_rerun_old --allow-formal`（预期退出码 1，仅因 16 条预期 unsupported；详见 v1 复跑说明的历史描述与 `docs/新旧批次可比性说明.md`）。

## 4. 独立核对（成员三）

不开计时即可只凭包内记录复核（Python 3，只读）：

```powershell
# 4 个补充批次（需把 manifest 路径与旧批 runs 路径换成当前包内实际相对路径）
python tools/verify_supp_batches.py --batch-root results --manifest manifest/manifest.json `
  --old-runs results/formal_20261221_a/runs.jsonl --out verification_out
```

- 预期输出 `"pass": true, "n_errors": 0`；4 批记录 80/180/96/128、checks 90/192/108/144、完整正式组 10/12/12/16，`old_batch_unchanged: true`。
- 旧批次独立核对（需先把 `results/formal_20261221_a` 与包内 `manifest` 按工作目录摆放，或参考第 5 步工具参数）可运行 `python tools/verify_records.py --manifest <manifest.json> --plan <batch_plan.json> --environment <environment.json> --runs <runs.jsonl> --checks <checks.csv> --summary <summary.csv>`；预期 `pass=true, errors=0, records=384, unsupported=16, checks=432, summary_groups=96, complete_formal_groups=46`（注意其检查旧 `checks.csv` 的 binding 行时按旧语义；逐方案完整证据请对照 `evidence/old/method_full_checks_old_batch.csv`）。
- 也可按 `docs/protocol.md` 独立实现复算，不依赖本包工具。

## 5. 封存哈希（结果文件）

- 旧批次 `formal_20261221_a`：
""" + "\n".join(f"  - `{n}` `{old_hashes[n][0]}`（{old_hashes[n][1]:,} B）" for n in old_hashes) + "\n" + "\n".join(
        f"- `{bid}`：" + "\n" + "\n".join(f"  - `{n}` `{v[0]}`（{v[1]:,} B）" for n, v in new_hashes[bid].items())
        for bid in NEW_BIDS) + """

- 复跑环境若与 `environment.json` 不同（换机、未接电、版本不同）会得到不同 `environment_id`，只能作为新环境参考，不得与原封存批次合并统计；正确性核对只比较状态、统计量与内容哈希。
"""
    wt(STAGE / "复跑说明.md", rerun)

    # fingerprint list
    key_files = ["交接说明.md", "排除理由与问题清单.md", "复跑说明.md", "数据清单.csv", "运行清单.csv",
                 "manifest/manifest.json", "docs/protocol.md", "docs/新旧批次可比性说明.md",
                 "docs/接口与数据使用说明_v1.2.md", "docs/实验质量审查报告.md",
                 "docs/各方案独立完整校验结果.md", "docs/补充实验正式原始记录与独立汇总.md",
                 "tools/generate_data.py", "tools/verify_records.py", "tools/verify_supp_batches.py",
                 "evidence/supp_formal_verification.json", "evidence/supp_formal_verification.md",
                 "evidence/method_full_checks_all.csv", "evidence/old/method_full_checks_old_batch.csv"]
    for bid in NEW_BIDS:
        for f in ("environment.json", "batch_plan.json", "dataset_checks.csv", "method_full_checks.json",
                  "runs.jsonl", "checks.csv", "summary.csv", "thread_evidence.jsonl"):
            rel = f"results/{bid}/{f}"
            if (STAGE / rel).exists():
                key_files.append(rel)
    for f in ("environment.json", "batch_plan.json", "runs.jsonl", "checks.csv", "summary.csv"):
        key_files.append(f"results/{OLD_ID}/{f}")

    fp = [f"# 03_正式实验数据_v2.zip 文件指纹（生成时间 UTC {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}）", ""]
    for rel in key_files:
        h, n = sha(STAGE / rel)
        fp.append(f"{h}  {n:>8}  {rel}")
    wt(STAGE / "文件指纹.txt", "\n".join(fp) + "\n")

    # personal-info scan (allow documented build working dir path D:\csvbench_work)
    bad = []
    for p in STAGE.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".txt", ".csv", ".json", ".jsonl", ".py"):
            t = p.read_text(encoding="utf-8", errors="replace")
            for pat in ("C:\\Users", "Dream\\大学", "Dream/大学"):
                if pat in t:
                    bad.append((str(p.relative_to(STAGE)), pat))
            if "admin" in t:
                bad.append((str(p.relative_to(STAGE)), "admin-substr"))
    if bad:
        print("PERSONAL IDENTIFIER FOUND:", bad[:10])
        return 4
    # count occurrences of build workdir path and list files
    path_hits = []
    for p in STAGE.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".txt", ".csv", ".json", ".jsonl"):
            t = p.read_text(encoding="utf-8", errors="replace")
            if "D:\\csvbench_work" in t or "D:/csvbench_work" in t:
                path_hits.append(str(p.relative_to(STAGE)))
    print("build-workdir path occurrences in:", path_hits)

    # zip
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(STAGE.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(STAGE).as_posix())
    zsha, zlen = sha(ZIP_PATH)
    print("zip written", ZIP_PATH.name, zlen, zsha)

    # reopen verify
    with zipfile.ZipFile(ZIP_PATH) as z:
        if z.testzip() is not None:
            print("zip testzip failed"); return 4
        names = z.namelist()
        if len(names) != len(set(names)):
            print("duplicate entries"); return 4
        for p in STAGE.rglob("*"):
            if p.is_file():
                rel = p.relative_to(STAGE).as_posix()
                if rel not in names:
                    print("missing in zip", rel); return 4
                if hashlib.sha256(z.read(rel)).hexdigest() != sha(p)[0]:
                    print("zip hash mismatch", rel); return 4
    reopen = Path(r"D:\csvbench_work\reopen03_v2")
    if reopen.exists():
        shutil.rmtree(reopen)
    reopen.mkdir(parents=True)
    with zipfile.ZipFile(ZIP_PATH) as z:
        z.extractall(reopen)
    # run portable verifiers
    cmd = [sys.executable, str(reopen / "tools" / "verify_supp_batches.py"),
           "--batch-root", str(reopen / "results"), "--manifest", str(reopen / "manifest" / "manifest.json"),
           "--old-runs", str(reopen / "results" / OLD_ID / "runs.jsonl"), "--out", str(reopen / "_verify_out")]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    print("reopen verify_supp_batches exit", r.returncode, r.stdout.strip()[-400:])
    if r.returncode != 0:
        print(r.stderr[-1000:]); return 4
    # old batch verifier: arrange expected relative manifest "data/manifest.json"? It takes explicit args, just point to package manifest
    cmd2 = [sys.executable, str(reopen / "tools" / "verify_records.py"),
            "--manifest", str(reopen / "manifest" / "manifest.json"),
            "--plan", str(reopen / "results" / OLD_ID / "batch_plan.json"),
            "--environment", str(reopen / "results" / OLD_ID / "environment.json"),
            "--runs", str(reopen / "results" / OLD_ID / "runs.jsonl"),
            "--checks", str(reopen / "results" / OLD_ID / "checks.csv"),
            "--summary", str(reopen / "results" / OLD_ID / "summary.csv")]
    r2 = subprocess.run(cmd2, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    print("reopen verify_records(old) exit", r2.returncode, r2.stdout.strip()[-400:])
    if r2.returncode != 0:
        print(r2.stderr[-1000:]); return 4
    # write verification log in workspace (not in package)
    qlog = WS / "work" / "stage5_5" / "zip_verify_03_v2.txt"
    lines = [
        f"03_正式实验数据_v2.zip verification @ {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
        f"zip bytes={zlen} entries={len(names)} sha256={zsha}",
        "testzip=OK; source/zip sha256 all match; duplicate entries: none",
        f"reopened at {reopen}",
        "reopen verify_supp_batches exit=0: " + r.stdout.strip().splitlines()[-1][:400],
        "reopen verify_records(old) exit=0: " + r2.stdout.strip().splitlines()[-1][:400],
        f"personal identifier scan: none; D:\\csvbench_work path occurrences only in: {path_hits}",
        "key file sha256:",
    ] + fp[2:]
    wt(qlog, "\n".join(lines) + "\n")
    print("verify log", qlog)
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
