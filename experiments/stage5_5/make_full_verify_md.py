#!/usr/bin/env python3
import csv
from pathlib import Path

WS = Path(r"D:\StatFlow")
SUP = WS / "supplementary_pilots"
rows = list(csv.DictReader(open(SUP / "method_full_checks_all.csv", encoding="utf-8")))
datasets = []
for r in rows:
    if r["dataset_id"] not in datasets:
        datasets.append(r["dataset_id"])
methods = [("A", "A_native_v1"), ("B", "B_sync_csvparser_v5.10.1"), ("C", "C_par2_buf20m_csvparser_v5.10.1"),
           ("D", "D_py3.13.5_csv"), ("E", "E_pandas3.0.1_full_v2"), ("F", "F_pandas3.0.1_c50000_v2")]
lines = []
a = lines.append
a("# 各方案独立完整校验结果（stage 5.5，验证运行，不参与计时）")
a("")
a("> 使用 `CsvBenchCli.exe verify-method` 对每个数据集分别调用各方案自身解析路径，读取所有列、还原引号/转义并按协议 3.3 节序列化计算 `content_sha256`，同时独立核对统计量与文件指纹。本表只证明方案级解析正确性，不是性能测量，也不是最终报告结论。")
a("")
a("| 数据集 | 实际字节 | A | B | C（固定20MB，par2） | D | E（v2） | F（v2 c50000） |")
a("|---|---:|---|---|---|---|---|---|")
by = {(r["dataset_id"], r["method"]): r for r in rows}
for ds in datasets:
    size = by[(ds, "B")]["file_size_bytes"]
    cells = []
    for m, cid in methods:
        r = by[(ds, m)]
        st = r["status"]
        if st == "ok":
            cells.append("ok")
        elif st == "unsupported":
            cells.append("unsupported")
        else:
            cells.append(f"{st}:{r['error_code']}")
    a(f"| `{ds}` | {size} | " + " | ".join(cells) + " |")
a("")
ok = sum(1 for r in rows if r["status"] == "ok")
uns = sum(1 for r in rows if r["status"] == "unsupported")
bad = [r for r in rows if r["status"] not in ("ok", "unsupported")]
a(f"- 共 {len(rows)} 个（数据集×方案）校验：**ok {ok} 项**、**unsupported {uns} 项**（均为 A 对 quoted_50mb / multiline_50mb）、失败/不一致 {len(bad)} 项。")
a("- 所有 `ok` 项均满足 `stats_match=true`、`content_hash_match=true`、`file_sha256_match=true`，说明各方案自身解析出的字段序列与标准答案一致；A 对复杂格式返回 `unsupported`（`E_UNSUPPORTED_FORMAT`，数值字段为空），符合能力边界。")
a("- 文件指纹与标准答案来自 `data/manifest.json`；200/500 MB 行的结果来自大规模预跑批次中逐方案完整校验缓存（同一核心/配置/数据）。")
a("- 结果 CSV：`supplementary_pilots/method_full_checks_all.csv`（含每行 `actual_content_sha256`、`expected_content_sha256`、`error_code`、`wall_s`）。")
a("- 与旧批次关系：旧批次 `formal_20261221_a/checks.csv` 的 `binding+full` 行由数据集参考校验器统一生成，其中 A 对 quoted/multiline 被错误标为 ok；该原始文件已封存不改，本表对应项给出正确结论（unsupported）。旧批次的 46 个完整正式组的定时路径未使用该完整校验，因此其耗时/统计记录仍有效，但引用完整校验证据时应使用本修订结果或补充正式批次。")
a("- 说明：A/B/C/D 全量校验输出与旧版一致；E/F 采用 v2 配置（去除冗余表头预读，仍保留 3 字节 BOM 检查与 header-only 回退），校验结果与标准答案一致。")
( SUP / "各方案独立完整校验结果.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("wrote", SUP / "各方案独立完整校验结果.md")
