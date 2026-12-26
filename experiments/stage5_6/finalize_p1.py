#!/usr/bin/env python3
"""Render readable result summaries and finalize fixtures/manifest.json for StatFlow P1."""
import hashlib, json, os
from pathlib import Path

WS = Path(r"D:\StatFlow")
P1 = WS / "statflow" / "p1"
FIX = P1 / "fixtures"
RES = P1 / "expected_results"
READ = RES / "readable"
READ.mkdir(parents=True, exist_ok=True)


def loadj(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def pj(x):
    return json.dumps(x, ensure_ascii=False)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


g = loadj(RES / "preview_success.json")
lines = ["# 可读结果 · 预览成功（验收 CSV）", "",
         "> 由 P1 参考实现 `tools/statflow_ref.py preview` 实际运行生成（`producer.role = reference_not_product`，**不是产品 CLI 输出**）；产品 `StatFlowCli.exe` 对应命令待 5.7a 接入，字段契约见 `docs/问卷接口规范_v1.md` §3。", "",
         "## 命令与退出", "",
         "```powershell",
         "python tools/statflow_ref.py preview --input fixtures/acceptance/acceptance.csv --out expected_results/preview_success.json --request-id p1_preview_success",
         "```", "",
         f"- 退出码：**0**；`status=ok`；`scan_complete=true`；`records_shown={g['records_shown']}`；`data_record_count_total={g['data_record_count_total']}`；`warnings=[]`。",
         f"- 输入：`{g['request']['input']}`，{g['input']['size_bytes']} 字节，SHA-256 `{g['input']['file_sha256']}`，`bom_present=false`，`line_ending_detected={g['input']['line_ending_detected']}`。", "",
         "## 列（稳定列 ID 按位置，重复列名不自动改名）", "",
         "| 列 ID | 序号 | 原始表头 | 预览题型提示（仅提示，须字典确认） |", "|---|---:|---|---|"]
for c, (cid, h) in enumerate([(c["column_id"], c) for c in g["header"]["columns"]], 1):
    lines.append(f"| `{cid}` | {h['ordinal']} | {h['name']} | `{g['type_hints'][cid]['suggested']}` — {g['type_hints'][cid]['reason']} |")
lines += ["", "## 前 20 条逻辑记录（本文件共 5 条，全部显示）", "",
          "| record_id | " + " | ".join(c["name"] for c in g["header"]["columns"]) + " |",
          "|---|" + "|".join(["---"] * len(g["header"]["columns"])) + "|"]
for r in g["records"]:
    cells = []
    for f in r["fields"]:
        raw = f["raw"]
        shown = "（空）" if raw == "" else raw.replace("\n", "\\n").replace("|", "\\|")
        cells.append(f"`{shown}`" if raw != "" else "（空）")
    lines.append(f"| `{r['record_id']}` | " + " | ".join(cells) + " |")
lines += ["", "- 说明：`rec_000003` 的备注 raw 为 `跨行\\n回答`（引号内 LF，保留原始换行）；`rec_000004` 的备注 raw 为 `他说\"好\"`（`\"\"` 转义）；`col04` 的空字段 `raw=\"\"` 标记 `is_empty=true`；`001…005` 编号保留前导零（未数值化）。",
          "- 事件（3 条，JSONL）：`started` → `progress(records_processed=5, records_total=5)` → `completed(status=ok, exit_code=0)`；逐行见 `expected_events/preview_success.jsonl`。",
          "- 题型提示仅为提示：多选 `col04` 需在字典中确认分隔符 `|`，量表 `col05–col07` 需确认 1–5 刻度与 T2 反向，`col01` 必须按文本，不得直接求均值。"]
(READ / "成功_预览.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

e = loadj(RES / "preview_empty.json")
(READ / "空数据_仅表头.md").write_text(f"""# 可读结果 · 预览空数据（仅表头）

> P1 参考实现实跑结果（非产品 CLI）；产品命令待 5.7a 接入。

- 输入：`{e['request']['input']}`（{e['input']['size_bytes']} 字节，只有表头、无数据行）
- 退出码：**0**（退出码 0 = 成功；空数据不是错误）
- `status=ok`；`header.column_count={e['header']['column_count']}`（编号/名称/金额）；`records_shown=0`；`scan_complete=true`；`data_record_count_total=0`；`records=[]`
- 警告：`W_NO_DATA_ROWS` — 输入只有表头，没有数据记录（结果 `warnings` 与事件 `warning` 各一条）
- 事件：`started → progress(records_processed=0, records_total=0) → warning(W_NO_DATA_ROWS) → completed(status=ok, exit_code=0)`；见 `expected_events/preview_empty.jsonl`
- 失败对比：真正 0 字节的空文件 `fixtures/invalid/empty_file.csv` 返回 `E_EMPTY_INPUT`（退出码 4），结果见 `expected_results/preview_failure_empty_file.json`
""", encoding="utf-8", newline="\n")

f = loadj(RES / "preview_failure_unclosed_quote.json")
(READ / "失败_未闭合引号.md").write_text(f"""# 可读结果 · 预览失败（未闭合引号）

> P1 参考实现实跑结果（非产品 CLI）；产品命令待 5.7a 接入。

- 输入：`{f['request']['input']}`（第 3 行 `002,\"未闭合,20` 引号开启后在文件结束前未闭合）
- 退出码：**4**（退出码 4 = 输入数据格式错误，可定位）；`status=failed`；`ok=false`
- 错误：`{f['error']['code']}` — {f['error']['message']}
- 定位（`error.details`）：`record_id={f['error']['details']['record_id']}`，`logical_record_number={f['error']['details']['logical_record_number']}`，`column_id={f['error']['details']['column_id']}`，`line={f['error']['details']['line']}`，`reason={f['error']['details']['reason']}`
- 提示：{f['error']['hint']}
- 事件：`started → failed(status=failed, exit_code=4, error_code=E_UNCLOSED_QUOTE, valid=false)`；见 `expected_events/preview_failure_unclosed_quote.jsonl`
- 其它失败样例：列数异常 `fixtures/invalid/ragged_row.csv` → `E_COLUMN_COUNT`（`rec_000002`，期望 3 列、实际 2 列）；空文件 `fixtures/invalid/empty_file.csv` → `E_EMPTY_INPUT`；结果见 `expected_results/preview_failure_*.json`
""", encoding="utf-8", newline="\n")

t = loadj(RES / "contracts/trial_unsupported_A_acceptance.json")
(READ / "不支持_试跑A.md").write_text(f"""# 可读结果 · 不支持（试跑引擎 A × 验收 CSV）— 契约样例

> **待接入契约样例，不是已执行的产品结果**（`contract_only: true, implementation_status: pending_5.7a`）。`trial` 在 5.7a 实现后，产品 `StatFlowCli.exe trial` 必须返回同结构结果与事件；当前没有产品可执行文件运行该命令。

- 计划命令：`StatFlowCli.exe trial --input fixtures/acceptance/acceptance.csv --engine A --out expected_results/contracts/trial_unsupported_A_acceptance.json`
- 预期退出码：**5**（退出码 5 = 引擎不支持当前输入）；`status=unsupported`；`ok=false`；`result_kind=estimate`；`supported=false`；`records_read=0`；`timing=null`
- 原因：`{t['error']['code']}` — {t['error']['message']}
- 细节：`first_offending_record_id={t['error']['details']['first_offending_record_id']}`，`first_offending_column_id={t['error']['details']['first_offending_column_id']}`，可选替代引擎 `{','.join(t['error']['details']['alternatives'])}`
- 规则：**禁止静默切换到其他引擎**；GUI 必须显示不可用原因并提供 B–F 供用户自行选择。
- 事件（2 条，契约）：`started → completed(status=unsupported, exit_code=5, error_code=E_ENGINE_UNSUPPORTED, valid=false)`；见 `expected_events/contract_trial_unsupported_A.jsonl`
- 对照：同输入 `list-engines` 契约中 A 的 `availability={{available:false, reason_code:E_ENGINE_UNSUPPORTED}}`，B–F `available:true`；普通版 `acceptance_plain.csv` 上 A 可用。
""", encoding="utf-8", newline="\n")

# ---------- fixtures manifest ----------
files = {}
for p in sorted(FIX.rglob("*")):
    if p.is_file() and p.name != "manifest.json":
        rel = p.relative_to(FIX).as_posix()
        b = p.read_bytes()
        files[rel] = {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
man = {
    "schema_version": "statflow-v1", "fixture_set": "p1-v1", "generated_local": "2026-12-21",
    "note": "P1 fixtures 仅用于接口验证与算法手算测试，不是真实调研数据；expected_analysis.json 为验收样例答案",
    "files": files,
}
(FIX / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print("readable + manifest written; fixture files:", len(files))
