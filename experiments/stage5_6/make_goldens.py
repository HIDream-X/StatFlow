#!/usr/bin/env python3
"""Generate P1 golden preview results/events with the reference tool, contract samples and readable summaries."""
import hashlib, json, shutil, subprocess, sys
from pathlib import Path

WS = Path(r"D:\StatFlow")
P1 = WS / "statflow" / "p1"
PY = sys.executable
FIXED = "2026-12-21T00:00:00Z"
( P1 / "expected_results" / "readable").mkdir(parents=True, exist_ok=True)
(P1 / "expected_results" / "contracts").mkdir(parents=True, exist_ok=True)
(P1 / "expected_events").mkdir(parents=True, exist_ok=True)

CASES = [
    ("preview_success", "fixtures/acceptance/acceptance.csv", 20, 0),
    ("preview_plain_success", "fixtures/acceptance/acceptance_plain.csv", 20, 0),
    ("preview_bom_success", "fixtures/acceptance/acceptance_bom.csv", 20, 0),
    ("preview_scope_limit", "fixtures/acceptance/acceptance.csv", 2, 0),
    ("preview_duplicate_warning", "fixtures/boundaries/duplicate_columns.csv", 20, 0),
    ("preview_empty", "fixtures/empty/header_only.csv", 20, 0),
    ("preview_failure_unclosed_quote", "fixtures/invalid/unclosed_quote.csv", 20, 4),
    ("preview_failure_ragged_row", "fixtures/invalid/ragged_row.csv", 20, 4),
    ("preview_failure_empty_file", "fixtures/invalid/empty_file.csv", 20, 4),
]
logs = []
for name, inp, maxr, exp_exit in CASES:
    out_rel = f"expected_results/{name}.json"
    cmd = [PY, "tools/statflow_ref.py", "preview", "--input", inp, "--out", out_rel,
           "--max-records", str(maxr), "--request-id", f"p1_{name}", "--fixed-time", FIXED]
    r = subprocess.run(cmd, cwd=str(P1), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    (P1 / "expected_events" / f"{name}.jsonl").write_text(r.stdout, encoding="utf-8", newline="\n")
    logs.append({"case": name, "exit": r.returncode, "expected_exit": exp_exit,
                 "events": len([l for l in r.stdout.splitlines() if l.strip()]), "stderr": r.stderr.strip()})
    if r.returncode != exp_exit:
        print("CASE FAILED", name, r.returncode, r.stderr); sys.exit(1)

# ---------- contracts (pending operations) ----------
acc = (P1 / "fixtures/acceptance/acceptance.csv")
acc_sha = hashlib.sha256(acc.read_bytes()).hexdigest()
dtype = {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"}
engines = [
    {"engine_id": "A", "name": "C++ 自编基础解析", "default_config_id": "A_native_v1", "mode": "native_stream",
     "capabilities": {"quoted_fields": False, "embedded_newline": False, "embedded_comma_in_quotes": False,
                      "utf8_bom": False, "preserves_raw_text": True},
     "declared_unsupported": ["引号字段", "字段内逗号", "跨行字段", "UTF-8 BOM 输入"]},
    {"engine_id": "B", "name": "C++ csv-parser 同步读取", "default_config_id": "B_sync_csvparser_v5.10.1", "mode": "sync",
     "capabilities": {"quoted_fields": True, "embedded_newline": True, "embedded_comma_in_quotes": True, "utf8_bom": True, "preserves_raw_text": True}, "declared_unsupported": []},
    {"engine_id": "C", "name": "C++ csv-parser 并行配置（固定总缓冲 20 MB）", "default_config_id": "C_par2_buf20m_csvparser_v5.10.1", "mode": "parallel_fixed",
     "capabilities": {"quoted_fields": True, "embedded_newline": True, "embedded_comma_in_quotes": True, "utf8_bom": True, "preserves_raw_text": True}, "declared_unsupported": []},
    {"engine_id": "D", "name": "Python 标准库 csv 逐条读取", "default_config_id": "D_py3.13.5_csv", "mode": "py_stream",
     "capabilities": {"quoted_fields": True, "embedded_newline": True, "embedded_comma_in_quotes": True, "utf8_bom": True, "preserves_raw_text": True}, "declared_unsupported": []},
    {"engine_id": "E", "name": "pandas 全量读取（v2）", "default_config_id": "E_pandas3.0.1_full_v2", "mode": "pandas_full",
     "capabilities": {"quoted_fields": True, "embedded_newline": True, "embedded_comma_in_quotes": True, "utf8_bom": True, "preserves_raw_text": True}, "declared_unsupported": []},
    {"engine_id": "F", "name": "pandas 分块读取（v2, c50000）", "default_config_id": "F_pandas3.0.1_c50000_v2", "mode": "pandas_chunk",
     "capabilities": {"quoted_fields": True, "embedded_newline": True, "embedded_comma_in_quotes": True, "utf8_bom": True, "preserves_raw_text": True}, "declared_unsupported": []},
]
list_engines = {
    "schema_version": "statflow-v1", "operation": "list-engines", "request_id": "p1_contract_list_engines_acceptance",
    "contract_only": True, "implementation_status": "pending_5.7a",
    "generated_at_utc": FIXED,
    "producer": {"name": "P1 contract sample (not a executed product result)", "version": "P1", "role": "contract_only"},
    "request": {"input": "fixtures/acceptance/acceptance.csv", "input_kind": "acceptance_with_quoted_and_multiline_fields"},
    "input": {"file_sha256": acc_sha, "size_bytes": acc.stat().st_size},
    "engines": engines,
    "availability": {
        "A": {"available": False, "status": "unsupported", "reason_code": "E_ENGINE_UNSUPPORTED",
              "reason": "输入含引号字段、字段内逗号与跨行；A 仅支持普通无引号格式，禁止静默切换",
              "first_offending_record_id": "rec_000002", "first_offending_column_id": "col08"},
        "B": {"available": True, "status": "available", "reason_code": None, "reason": None},
        "C": {"available": True, "status": "available", "reason_code": None, "reason": None},
        "D": {"available": True, "status": "available", "reason_code": None, "reason": None},
        "E": {"available": True, "status": "available", "reason_code": None, "reason": None},
        "F": {"available": True, "status": "available", "reason_code": None, "reason": None},
    },
    "default_input_note": "普通版 fixtures/acceptance/acceptance_plain.csv 上 A～F 全部 available；默认不自动切换引擎",
}
(P1 / "expected_results/contracts/list_engines_acceptance.json").write_text(
    json.dumps(list_engines, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

trial_uns = {
    "schema_version": "statflow-v1", "operation": "trial", "request_id": "p1_contract_trial_A_acceptance",
    "contract_only": True, "implementation_status": "pending_5.7a",
    "status": "unsupported", "ok": False, "result_kind": "estimate",
    "generated_at_utc": FIXED,
    "producer": {"name": "P1 contract sample (not a executed product result)", "version": "P1", "role": "contract_only"},
    "request": {"input": "fixtures/acceptance/acceptance.csv", "engine": "A", "max_records": 200},
    "engine": {"engine_id": "A", "name": "C++ 自编基础解析", "config_id": "A_native_v1", "mode": "native_stream"},
    "input": {"file_sha256": acc_sha, "size_bytes": acc.stat().st_size},
    "supported": False, "records_requested": 200, "records_read": 0,
    "timing": None,
    "error": {"code": "E_ENGINE_UNSUPPORTED",
              "message": "A 自编基础解析仅支持普通无引号字段；输入包含引号字段/字段内逗号/跨行，请改用 B～F",
              "details": {"reason": "quoted_or_multiline_field", "first_offending_record_id": "rec_000002",
                          "first_offending_column_id": "col08", "alternatives": ["B", "C", "D", "E", "F"]}},
    "warnings": [],
    "note": "试读结果是估计，不是全量测量；成功时也不进入正式性能排名或推荐",
}
(P1 / "expected_results/contracts/trial_unsupported_A_acceptance.json").write_text(
    json.dumps(trial_uns, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def evline(seq, event, stage=None, message=None, status=None, exit_code=None, error_code=None, valid=None, result_file=None):
    return json.dumps({
        "schema_version": "statflow-v1", "operation": "trial", "request_id": "p1_contract_trial_A_acceptance",
        "sequence": seq, "timestamp_utc": FIXED, "event": event, "stage": stage, "message": message,
        "engine_id": "A", "config_id": "A_native_v1", "records_processed": None, "records_total": None,
        "status": status, "exit_code": exit_code, "error_code": error_code, "valid": valid,
        "result_file": result_file, "warning_code": None}, ensure_ascii=False, separators=(",", ":"))


(P1 / "expected_events/contract_trial_unsupported_A.jsonl").write_text(
    evline(1, "started", "init", "trial started") + "\n" +
    evline(2, "completed", "done", "engine A unsupported on this input", "unsupported", 5, "E_ENGINE_UNSUPPORTED",
           False, "expected_results/contracts/trial_unsupported_A_acceptance.json") + "\n",
    encoding="utf-8", newline="\n")

print(json.dumps({"cases": logs}, ensure_ascii=False, indent=1))
