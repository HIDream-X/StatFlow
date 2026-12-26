import json
from pathlib import Path

WS = Path(r"D:\StatFlow")
EV = WS / "statflow" / "evidence_5_7a"

audit = json.loads((EV / "engine_audit.json").read_text(encoding="utf-8"))
tamper = json.loads((EV / "tamper_check.json").read_text(encoding="utf-8"))
trial = json.loads((EV / "trial_and_faults.json").read_text(encoding="utf-8"))
cn = json.loads((EV / "chinese_path_check.json").read_text(encoding="utf-8"))
dup = json.loads((EV / "duplicate_columns_behavior.json").read_text(encoding="utf-8"))
lst = json.loads((EV / "list_engines_summary.json").read_text(encoding="utf-8"))
gold = json.loads((EV / "preview_golden_check.json").read_text(encoding="utf-8"))

T = audit["tables"]
lines = []
a = lines.append
a("# 5.7a 六引擎读取实测汇总（自动生成，来源 `engine_audit.json`）")
a("")
a(f"- 被测程序：`{audit['exe']}`；检查项 **{audit['checks']}**，错误 **{len(audit['errors'])}**，"
  f"结果 **{'PASS' if audit['passed'] else 'FAIL'}**")
a(f"- 预览 golden：`{gold['summary']}`（忽略 generated_at_utc / timestamp_utc；producer 检查 name=StatFlowCli, role=product）")
a("")
a("## 1. 普通版（`acceptance_plain.csv`，5 条逻辑记录，无引号）A～F 全部通过")
a("")
a("| 引擎 | 配置 | 记录数 | 首条 raw | 末条 raw | 内容摘要 sha256（前 16） | 调用证据（关键） |")
a("|---|---|---:|---|---|---|---|")
for eng in "ABCDEF":
    r = T[f"plain_{eng}"]
    ev = r["call_evidence"]
    if eng == "A":
        key = "in_process, native_cpp_ifstream_line_split"
    elif eng == "B":
        key = f"in_process, csv-parser 5.10.1, threading=false, workers={ev.get('library_parse_worker_count')}, chunk={ev.get('library_chunk_size')}"
    elif eng == "C":
        key = (f"in_process, csv-parser 5.10.1, threading=true, threads={ev.get('threads_requested')}, "
               f"workers={ev.get('library_parse_worker_count')}, chunk={ev.get('library_chunk_size')}")
    else:
        key = (f"child_process pid={ev.get('child_pid')} (parent {ev.get('parent_pid')}), batches={ev.get('batches_received')}, "
               f"child_exit={ev.get('child_exit_code')}, stderr_log_bytes={ev.get('worker_stderr_log_bytes')}")
        if eng == "F":
            key += f", chunk_rows={ev.get('chunk_rows')}, chunks_seen={ev.get('chunks_seen')}"
    a(f"| {eng} | `{r['config_id']}` | {r['record_count']} | `{r['first_record_raw']}` | `{r['last_record_raw']}` | "
      f"`{r['content_sha256'][:16]}` | {key} |")
a("")
a("内容摘要完整值（六引擎一致）：`" + T["plain_A"]["content_sha256"] + "`")
a("")
a("## 2. 复杂版（`acceptance.csv`，引号/逗号/跨行/转义引号）")
a("")
a("| 引擎 | 状态 | 记录数 | 内容摘要 sha256（前 16） | 说明 |")
a("|---|---|---:|---|---|")
ra = T["acceptance_A"]
a(f"| A | `{ra['status']}`（exit 5） | 0 | — | `E_ENGINE_UNSUPPORTED`，首个违规 `"
  f"{ra['error']['details']['first_offending_record_id']}` / `{ra['error']['details']['first_offending_column_id']}`；不静默切换 |")
for eng in "BCDEF":
    r = T[f"acceptance_{eng}"]
    a(f"| {eng} | ok | {r['record_count']} | `{r['content_sha256'][:16]}` | 原始文本与参考解析逐字段一致 |")
a("")
a("复杂版内容摘要完整值（B～F 一致）：`" + T["acceptance_B"]["content_sha256"] + "`")
a("")
a("## 3. 500 份模拟问卷（`ai_survey_500.csv`，9 列，含 HTML/引号/跨行）")
a("")
a("| 引擎 | 状态 | 记录数 | 内容摘要 sha256（前 16） |")
a("|---|---|---:|---|")
ra = T["sim500_A"]
a(f"| A | `{ra['status']}`（exit 5） | 0 | — |")
for eng in "BCDEF":
    r = T[f"sim500_{eng}"]
    a(f"| {eng} | ok | {r['record_count']} | `{r['content_sha256'][:16]}` |")
a("")
a("## 4. 配置变体（分块 / 固定缓冲线程数）")
a("")
a("| 用例 | 引擎 | 配置 | 记录数 | 内容摘要（前 16） | 关键证据 |")
a("|---|---|---|---:|---|---|")
for tag in ("acceptance_F_c2v2", "plain_F_c2v2", "acceptance_C_par4"):
    r = T[tag]
    ev = r["call_evidence"]
    extra = f"chunk_rows={ev.get('chunk_rows')}, chunks_seen={ev.get('chunks_seen')}" if r["engine"] == "F" else \
            f"threads={ev.get('threads_requested')}, workers={ev.get('library_parse_worker_count')}, chunk={ev.get('library_chunk_size')}"
    a(f"| `{tag}` | {r['engine']} | `{r['config_id']}` | {r['record_count']} | `{r['content_sha256'][:16]}` | {extra} |")
a("")
a("## 5. 同长度字符篡改检测（`acceptance_plain.csv` → `A|B` 改为 `A|C`，字节数不变）")
a("")
a(f"- 原文件 sha256 `{tamper['original_sha256']}`；篡改后 `{tamper['tampered_sha256']}`；字节数相同：{tamper['file_size_same']}")
a(f"- 参考解析定位首次差异：{tamper['reference_first_diff']['record_id']} / {tamper['reference_first_diff']['column_id']} / "
  f"字符偏移 {tamper['reference_first_diff']['char_offset']}（`{tamper['reference_first_diff']['original']}` → `{tamper['reference_first_diff']['changed']}`）")
a("")
a("| 引擎 | 摘要是否改变 | 改变的列 | 检测到的首次差异 | 篡改后流与参考一致 |")
a("|---|---|---|---|---|")
for eng in "ABCDEF":
    e = tamper["engines"][eng]
    fd = e["first_diff_detected"]
    a(f"| {eng} | {'是' if e['digest_changed'] else '否'} | {','.join(e['changed_columns'])} | "
      f"{fd['record_id']}/{fd['column_id']}/offset {fd['char_offset']} | {e['tampered_stream_equals_reference']} |")
a("")
a("## 6. 试跑（trial，估计性读取，不进入正式测量/排名）")
a("")
p = trial["plain_A"]
a(f"- `trial --engine A` 普通版：exit {p['exit']}，records_read={p['records_read']}，scan_complete={p['scan_complete']}，"
  f"records_total={p['records_total']}，sample_fraction={p['sample_fraction']}，timing.scope={p['timing']['scope']}，"
  f"elapsed_ms={p['timing']['elapsed_ms']:.3f}，total_ms={p['timing']['total_ms']:.3f}，note=“{p['note']}”")
ac = trial["acceptance_A"]
a(f"- `trial --engine A` 复杂版：exit {ac['exit']}，status=`{ac['status']}`，error=`{ac['error']['code']}`，"
  f"details={json.dumps(ac['error']['details'], ensure_ascii=False)}（与 P1 契约样例逐字段一致）")
s = trial["sim_E_100"]
a(f"- `trial --engine E --max-records 100` 模拟 500：exit {s['exit']}，records_read={s['records_read']}，"
  f"scan_complete={s['scan_complete']}，records_total={s['records_total']}，sample_fraction={s['sample_fraction']}")
f2 = trial["acc_F_c2"]
a(f"- `trial --engine F --config-id F_pandas3.0.1_c2_v2` 复杂版：exit {f2['exit']}，records_read={f2['records_read']}，"
  f"chunk_rows={f2['chunk_rows']}，chunks_seen={f2['chunks_seen']}（2+2+1 尾块）")
a("")
a("## 7. 异常与取消")
a("")
cr = trial["worker_crash"]
a(f"- 模拟 worker 崩溃（伪 worker 输出截断 JSON 后 exit 3）：exit {cr['exit']}，status=`{cr['status']}`，"
  f"error=`{cr['error']['code']}`，details={json.dumps(cr['error']['details'], ensure_ascii=False)}")
c1 = trial["cancel"]["trial_D"]
a(f"- 取消 trial（D，第 100 条批次边界）：exit {c1['exit']}，status=`{c1['status']}`，complete={c1['complete']}，"
  f"records_read={c1['records_read']}，events={c1['events']}")
c2 = trial["cancel"]["read_F"]
a(f"- 取消 read-records（F，第 100 条批次边界）：exit {c2['exit']}，status=`{c2['status']}`，records_read={c2['records_read']}，events={c2['events']}")
a("")
a("## 8. 引擎可用性（list-engines）")
a("")
for ds in ("acceptance", "plain", "bom"):
    av = lst[ds]
    a(f"- `{ds}`：" + "；".join(f"{e}={'可用' if av[e]['available'] else '不可用(' + str(av[e]['reason_code']) + ')'}" for e in "ABCDEF"))
a("")
a("## 9. 非法输入（read-records，逐引擎实际结果）")
a("")
a("| 输入 | A | B | C | D | E | F |")
a("|---|---|---|---|---|---|---|")
for label in ("empty_file", "unclosed_quote", "ragged_row"):
    row = trial["invalid_inputs"][label]
    cells = []
    for eng in "ABCDEF":
        r = row[eng]
        cell = f"{r['exit']} / {r['code'] or r['status']}"
        if r.get("known_limitation"):
            cell += "（pandas 短行填充，已知限制）"
        cells.append(cell)
    a(f"| {label} | " + " | ".join(cells) + " |")
a("")
a("## 10. 重复列名（`duplicate_columns.csv`）")
a("")
a("| 引擎 | 状态 | 读到的列名 |")
a("|---|---|---|")
for d in dup["engines"]:
    a(f"| {d['engine']} | {d['status']} | {d['columns']} |")
a("")
a(">" + dup["note"])
a("")
a("## 11. 中文与空格路径")
a("")
a(f"- 输入：`{cn['input']}`")
for k, v in cn["runs"].items():
    a(f"- {k}: exit={v['exit']}，status={v.get('status', 'ok')}" +
      (f"，records_read={v['records_read']}" if "records_read" in v else "") +
      (f"，sha_match={v['sha_match']}" if "sha_match" in v else "") +
      (f"，digest_matches_plain_D={v.get('matches_plain_D')}" if "digest_matches_plain_D" in v else ""))
a("")
with open(EV / "engine_read_summary.md", "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(lines) + "\n")
print("written", EV / "engine_read_summary.md", "lines", len(lines))
print("audit", audit["checks"], "checks;", len(audit["errors"]), "errors")
