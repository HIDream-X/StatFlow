#!/usr/bin/env python3
"""Build stage-6 draft tables (benchmark + product) from sealed 03_v2 and P4."""
import csv, json, zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
OUT = WS / "work" / "stage6"
OUT.mkdir(parents=True, exist_ok=True)
Z03 = WS / "03_正式实验数据_v2.zip"
ZP4 = WS / "P4_问卷端到端验证.zip"


def read03(name):
    with zipfile.ZipFile(Z03) as z:
        return z.read(name).decode("utf-8-sig")


def rows03(name):
    return list(csv.DictReader(read03(name).splitlines()))


manifest = json.loads(read03("manifest/manifest.json"))
ds_meta = {d["dataset_id"]: d for d in manifest["datasets"]}
stab = rows03("evidence/analysis/stability_formal_analysis.csv")
large = rows03("evidence/analysis/large_formal_analysis.csv")

# ---- Table 1: benchmark task ----
config_order = ["A_native_v1", "B_sync_csvparser_v5.10.1", "C_par2_buf20m_csvparser_v5.10.1",
                "D_py3.13.5_csv", "E_pandas3.0.1_full_v2", "F_pandas3.0.1_c50000_v2"]
method_label = {"A_native_v1": "A 原生流式", "B_sync_csvparser_v5.10.1": "B csv-parser 同步",
                "C_par2_buf20m_csvparser_v5.10.1": "C csv-parser 并行2×20MB固定缓冲",
                "D_py3.13.5_csv": "D Python csv", "E_pandas3.0.1_full_v2": "E pandas 全量 v2",
                "F_pandas3.0.1_c50000_v2": "F pandas 分块50k v2"}
bench = []
# 10MB & 100MB from stability R=12
for ds in ["plain_10mb_300000_20261220", "plain_100mb_3000000_20261220"]:
    dm = ds_meta[ds]
    for cfg in config_order:
        r = next(x for x in stab if x["dataset_id"] == ds and x["config_id"] == cfg)
        bench.append({
            "dataset_id": ds, "file_bytes": dm["file_size_bytes"], "rows": dm["row_count"],
            "config_id": cfg, "label": method_label[cfg], "batch": "supp_stability_20261221_b",
            "R": r["n"], "elapsed_ms_q1": r["elapsed_ms_q1"], "elapsed_ms_median": r["elapsed_ms_median"],
            "elapsed_ms_q3": r["elapsed_ms_q3"], "elapsed_ms_min": r["elapsed_ms_min"], "elapsed_ms_max": r["elapsed_ms_max"],
            "peak_MB_max": r["peak_MB_max"], "total_ms_median": r["total_ms_median"],
            "source_file": "03_正式实验数据_v2.zip:evidence/analysis/stability_formal_analysis.csv",
        })
# 200MB & 500MB from large R=5
for ds in ["plain_200mb_6000000_20261220", "plain_500mb_14000000_20261220"]:
    dm = ds_meta[ds]
    for cfg in config_order:
        r = next(x for x in large if x["dataset_id"] == ds and x["config_id"] == cfg)
        bench.append({
            "dataset_id": ds, "file_bytes": dm["file_size_bytes"], "rows": dm["row_count"],
            "config_id": cfg, "label": method_label[cfg], "batch": "supp_large_20261221_b",
            "R": r["n"], "elapsed_ms_q1": r["elapsed_ms_q1"], "elapsed_ms_median": r["elapsed_ms_median"],
            "elapsed_ms_q3": r["elapsed_ms_q3"], "elapsed_ms_min": r["elapsed_ms_min"], "elapsed_ms_max": r["elapsed_ms_max"],
            "peak_MB_max": r["peak_MB_max"], "total_ms_median": r["total_ms_median"],
            "source_file": "03_正式实验数据_v2.zip:evidence/analysis/large_formal_analysis.csv",
        })

bench_header = ["dataset_id", "file_bytes", "rows", "config_id", "label", "batch", "R", "elapsed_ms_min", "elapsed_ms_q1",
                "elapsed_ms_median", "elapsed_ms_q3", "elapsed_ms_max", "total_ms_median", "peak_MB_max", "source_file"]
with open(OUT / "02_基准任务表_草稿_full.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=bench_header); w.writeheader(); w.writerows(bench)

# compact markdown table: 100MB R=12 + 500MB R=5, all 6 configs
md = ["# 基准任务表（草稿，待成员三复核单确认）", "",
      "来源：`03_正式实验数据_v2.zip`（SHA-256 `6e141b3e…b51ae`）的 `evidence/analysis/stability_formal_analysis.csv`（100 MB，R=12）与 `large_formal_analysis.csv`（500 MB，R=5）。",
      "口径：耗时中位数与 Q1/Q3（type 7），峰值最大为 `peak_MB_max`；单位按 03_v2 导出值（毫秒、MB）。预跑不列入本表。", "",
      "| 数据集（文件字节/行数） | 配置 | 耗时中位数 ms [Q1–Q3] | 峰值最大 MB | 中位总耗时 ms | 来源批次/R |",
      "|---|---|---:|---:|---:|---|"]
for ds, batch in [("plain_100mb_3000000_20261220", "supp_stability_20261221_b"), ("plain_500mb_14000000_20261220", "supp_large_20261221_b")]:
    for cfg in config_order:
        r = next(x for x in bench if x["dataset_id"] == ds and x["config_id"] == cfg)
        md.append(f"| {ds}（{r['file_bytes']:,} B / {r['rows']:,} 行） | {r['label']} | {float(r['elapsed_ms_median']):.1f} [{float(r['elapsed_ms_q1']):.1f}–{float(r['elapsed_ms_q3']):.1f}] | {float(r['peak_MB_max']):.2f} | {float(r['total_ms_median']):.1f} | {batch} / R={r['R']} |")
md += ["", "注：10 MB 与 200 MB 的六配置值见 `02_基准任务表_草稿_full.csv`；旧批次 `formal_20261221_a` 的 C 为自动缓冲、E/F 为 v1，不与本表固定缓冲/v2 混比（见《新旧批次可比性说明》）。"]
(OUT / "02_基准任务表_草稿.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")

# ---- Table 2: product task ----
with zipfile.ZipFile(ZP4) as zp:
    p4name = "P4_问卷端到端验证/"
    comp = json.loads(zp.read(p4name + "formal/comparisons.json").decode("utf-8"))
    summ = json.loads(zp.read(p4name + "formal/summary.json").decode("utf-8"))
prod = []
for c in comp:
    did = c["dataset_id"]
    rows = {r["path"]: r for r in summ["rows"] if r["dataset_id"] == did}
    prod.append({
        "dataset_id": did, "distribution": c["distribution"], "rows": c["rows"],
        "default_C_median_ms": round(c["median_default_ms"], 1),
        "recommended_path_median_ms": round(c["median_recommended_path_ms"], 1),
        "manual_B_median_ms": round(c["median_manual_fastest_ms"], 1),
        "recommend_cmd_median_ms": round(c["recommend_command_median_ms"], 1),
        "fastest_qualified_engine": c["fastest_qualified_control_engine"],
        "fastest_qualified_median_ms": round(c["fastest_qualified_control_median_ms"], 1),
        "recommended_extra_ms": round(c["recommended_extra_vs_fastest_qualified_ms"], 1),
        "recommended_vs_fastest_ratio": round(c["recommended_path_vs_fastest_qualified_ratio"], 2),
        "B_vs_C_pct": round(c["manual_b_vs_default_c_pct"], 1),
        "ws_peak_MB_C": rows["default_direct"]["memory"]["ws_sum_peak_MB_max"],
        "ws_peak_MB_F": rows["recommend_then_execute"]["memory"]["ws_sum_peak_MB_max"],
        "ws_peak_MB_B": rows["manual_fastest"]["memory"]["ws_sum_peak_MB_max"],
        "checksum_equal": c["checksum_equal"],
        "source": "P4_问卷端到端验证.zip:formal/comparisons.json + formal/summary.json (R=5 formal, 8 datasets)",
    })
pheader = list(prod[0].keys())
with open(OUT / "03_产品任务表_草稿.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=pheader); w.writeheader(); w.writerows(prod)
md2 = ["# 产品任务表（草稿，待成员三产品复核单确认）", "",
       "来源：`P4_问卷端到端验证.zip`（SHA-256 `8c06b8a1…bc4c`）`formal/summary.json`、`formal/comparisons.json`（正式 R=5，预热 3，交错顺序；P3 内嵌 `StatFlowCli 0.3.0-5.7c`）。",
       "口径：路径首个可用结果中位数（推荐路径含 `recommend`+`analyze` 一次计时；启动基线/只读读取/统计差值/导出均不相加）；最快合格对照＝该数据集实测 min(默认 C, 手选 B)。", "",
       "| 数据集（行数） | 默认 C ms | 推荐后执行 F ms | 手选 B ms | recommend 单列 ms | 最快合格（引擎）ms | 推荐额外 ms / 倍数 | B 相对 C | 工作集 C/F/B MB |",
       "|---|---:|---:|---:|---:|---|---:|---:|---|"]
for p in prod:
    md2.append(f"| {p['dataset_id']}（{p['rows']:,}） | {p['default_C_median_ms']:.1f} | {p['recommended_path_median_ms']:.1f} | {p['manual_B_median_ms']:.1f} | {p['recommend_cmd_median_ms']:.1f} | {p['fastest_qualified_engine']} {p['fastest_qualified_median_ms']:.1f} | +{p['recommended_extra_ms']:.1f} / {p['recommended_vs_fastest_ratio']:.2f}× | {p['B_vs_C_pct']:+.1f}% | {p['ws_peak_MB_C']:.1f} / {p['ws_peak_MB_F']:.1f} / {p['ws_peak_MB_B']:.1f} |")
md2 += ["", "注：三路径结果在同一数据集内逐项一致（P4 `verification.json`：4,080 项独立复算 0 错误、跨路径/跨轮哈希全等）；`recommend` 建议为未知问卷估计性试读建议 F，不是正式推荐。P3 界面不能导入这 8 个 CSV（O6），本轮为 P3 内嵌同一 CLI 子进程，不含界面耗时。"]
(OUT / "03_产品任务表_草稿.md").write_text("\n".join(md2) + "\n", encoding="utf-8", newline="\n")

print(json.dumps({"bench_rows_full": len(bench), "bench_md_rows": 12, "product_rows": len(prod)}, ensure_ascii=False))
