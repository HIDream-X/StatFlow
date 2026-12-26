#!/usr/bin/env python3
"""StatFlow P1 reference implementation of the frozen `preview` operation.

This is a Python REFERENCE tool for fixture generation / contract checking only.
It is NOT the product CLI (`StatFlowCli.exe`); product operations are 待接入 and
will be implemented in C++ in stages 5.7a–5.7c. The preview semantics, JSON
fields, error codes and event stream here are the P1 contract.

Usage:
  python tools/statflow_ref.py preview --input <csv> --out <json> [--max-records 20]
         [--request-id ID] [--fixed-time ISO8601Z]

Exit codes (same contract as product): 0 ok; 2 args; 3 IO; 4 data; 7 cancelled; 8 internal.
"""
import argparse, hashlib, json, re, sys, time
from pathlib import Path

SCHEMA = "statflow-v1"
REF_VERSION = "reference-p1"
MAX_RECORDS_LIMIT = 100
ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
INT_RE = re.compile(r"^-?(0|[1-9][0-9]*)$")
DEC_RE = re.compile(r"^-?(0|[1-9][0-9]*)\.[0-9]+$")


class RefError(Exception):
    def __init__(self, code, message, details=None, exit_code=4):
        super().__init__(message)
        self.code = code; self.message = message; self.details = details or {}; self.exit_code = exit_code


class EventLog:
    def __init__(self, operation, request_id, fixed_time=None):
        self.operation = operation; self.request_id = request_id; self.seq = 0; self.fixed_time = fixed_time
        self.lines = []

    def now(self):
        if self.fixed_time:
            return self.fixed_time
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def emit(self, event, stage=None, message=None, records_processed=None, records_total=None,
             status=None, exit_code=None, error_code=None, valid=None, result_file=None, warning_code=None,
             engine_id=None, config_id=None):
        self.seq += 1
        obj = {
            "schema_version": SCHEMA, "operation": self.operation, "request_id": self.request_id,
            "sequence": self.seq, "timestamp_utc": self.now(), "event": event, "stage": stage,
            "message": message, "engine_id": engine_id, "config_id": config_id,
            "records_processed": records_processed, "records_total": records_total,
            "status": status, "exit_code": exit_code, "error_code": error_code, "valid": valid,
            "result_file": result_file, "warning_code": warning_code,
        }
        line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        self.lines.append(line)
        sys.stdout.write(line + "\n"); sys.stdout.flush()


def parse_next_record(text, pos):
    """Parse one logical CSV record starting at pos. Returns (fields, new_pos, had_newline)."""
    n = len(text)
    if pos >= n:
        return None, pos, False
    fields = []; i = pos; field_start = pos
    while True:
        if i < n and text[i] == '"':
            # quoted field
            i += 1; buf = []
            while True:
                if i >= n:
                    raise RefError("E_UNCLOSED_QUOTE", "未闭合的引号：字段在文件结束前没有闭合",
                                   {"reason": "EOF inside quoted field", "line": text.count("\n", 0, field_start) + 1})
                ch = text[i]
                if ch == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        buf.append('"'); i += 2; continue
                    i += 1; break
                buf.append(ch); i += 1
            if i < n and text[i] not in ",\r\n":
                raise RefError("E_QUOTE_SYNTAX", "引号闭合后存在非法字符",
                               {"position": i, "char": text[i], "line": text.count("\n", 0, i) + 1})
            fields.append("".join(buf))
            if i >= n:
                return fields, n, False
            ch = text[i]
            if ch == ",":
                i += 1
                continue
            if ch == "\r":
                if i + 1 < n and text[i + 1] == "\n":
                    return fields, i + 2, True
                raise RefError("E_BAD_LINE_ENDING", "孤立的 CR 换行（仅支持 LF 或 CRLF）", {"position": i})
            if ch == "\n":
                return fields, i + 1, True
        else:
            # unquoted field
            start = i
            while i < n and text[i] not in ",\r\n":
                if text[i] == '"':
                    raise RefError("E_QUOTE_SYNTAX", "非引号起始字段中出现引号",
                                   {"position": i, "line": text.count("\n", 0, i) + 1})
                i += 1
            fields.append(text[start:i])
            if i >= n:
                return fields, n, False
            ch = text[i]
            if ch == ",":
                i += 1
                # if trailing comma at EOF -> next iteration: quoted/unquoted empty at EOF
                if i >= n:
                    fields.append("")
                    return fields, n, False
                continue
            if ch == "\r":
                if i + 1 < n and text[i + 1] == "\n":
                    return fields, i + 2, True
                raise RefError("E_BAD_LINE_ENDING", "孤立的 CR 换行（仅支持 LF 或 CRLF）", {"position": i})
            if ch == "\n":
                return fields, i + 1, True


def type_hints(columns, records):
    hints = {}
    for col in columns:
        cid = col["column_id"]
        vals = [f["raw"] for r in records for f in r["fields"] if f["column_id"] == cid and not f["is_empty"]]
        distinct = sorted(set(vals))
        if not vals:
            sug, reason = "unknown_empty", "预览范围内无非空值"
        elif any(len(v) > 1 and v.startswith("0") and v.isdigit() for v in vals):
            sug, reason = "code_text_preserve_leading_zeros", "存在带前导零的数字文本，必须按文本保留"
        elif any("|" in v for v in vals):
            sug, reason = "multi_select_text_hint", "存在以 | 分隔的多值文本，多选分隔符需字典确认"
        elif set(vals) <= {"1", "2", "3", "4", "5"} and 2 <= len(distinct) <= 5:
            sug, reason = "ordinal_1_5_hint", "取值仅在 1..5，可能是量表题；不得未经确认求均值"
        elif all(INT_RE.match(v) for v in vals):
            sug, reason = "numeric_integer_text", "全部非空值为十进制整数文本"
        elif all(DEC_RE.match(v) for v in vals):
            sug, reason = "numeric_decimal_text", "全部非空值为十进制小数文本"
        else:
            sug, reason = "text_hint", "自由文本或混合格式"
        hints[cid] = {"suggested": sug, "reason": reason,
                      "observed_non_empty": len(vals), "distinct_non_empty": len(distinct)}
    return hints


def do_preview(input_path, out_path, max_records, request_id, fixed_time):
    ev = EventLog("preview", request_id, fixed_time)
    ev.emit("started", stage="init", message="preview started")
    p = Path(input_path)
    if not p.is_file():
        raise RefError("E_IO_READ", f"输入文件不存在或不可读: {input_path}", {"input": input_path}, 3)
    raw = p.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    bom = raw.startswith(b"\xef\xbb\xbf")
    body = raw[3:] if bom else raw
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as e:
        raise RefError("E_INVALID_UTF8", "输入不是合法 UTF-8", {"position": e.start}, 4)
    if text == "":
        raise RefError("E_EMPTY_INPUT", "输入为空文件（无表头）", {"size_bytes": len(raw)}, 4)
    if "\r\n" in text:
        line_ending = "crlf_or_mixed"
    else:
        line_ending = "lf"
    # parse first logical record = header
    try:
        header_fields, pos, _ = parse_next_record(text, 0)
    except RefError as e:
        e.details.update({"logical_record_number": 1, "record_id": None, "column_index": None, "column_id": None})
        raise
    if header_fields is None:
        raise RefError("E_EMPTY_INPUT", "输入为空文件（无表头）", {"size_bytes": len(raw)}, 4)
    columns = [{"column_id": f"col{i:02d}", "ordinal": i, "name": name} for i, name in enumerate(header_fields, 1)]
    col_count = len(columns)
    records = []; warnings = []
    # warnings for header names
    empty_cols = [c["column_id"] for c in columns if c["name"] == ""]
    if empty_cols:
        warnings.append({"code": "W_EMPTY_COLUMN_NAME", "column_ids": empty_cols,
                         "message": "存在空列名；列 ID 仍按位置稳定生成"})
    seen = {}
    for c in columns:
        if c["name"] != "":
            seen.setdefault(c["name"], []).append(c["column_id"])
    dups = {k: v for k, v in seen.items() if len(v) > 1}
    if dups:
        flat = sorted(cid for v in dups.values() for cid in v)
        warnings.append({"code": "W_DUPLICATE_COLUMN", "duplicate_names": sorted(dups.keys()),
                         "column_ids": flat, "message": "存在重复列名；按列 ID 区分，不自动改名"})
    # parse up to max_records data records
    eof = False
    try:
        rec_idx = 0
        while rec_idx < max_records:
            if pos >= len(text):
                eof = True; break
            rec_start = pos
            fields, npos, _ = parse_next_record(text, pos)
            if fields is None:
                eof = True; break
            rec_idx += 1
            rid = f"rec_{rec_idx:06d}"
            if len(fields) != col_count:
                raise RefError("E_COLUMN_COUNT", f"第 {rec_idx} 条逻辑记录列数异常：期望 {col_count}，实际 {len(fields)}",
                               {"record_id": rid, "logical_record_number": rec_idx + 1,
                                "expected_columns": col_count, "actual_columns": len(fields)})
            frecs = []
            for j, val in enumerate(fields):
                frecs.append({"column_id": columns[j]["column_id"], "name": columns[j]["name"],
                              "raw": val, "is_empty": val == ""})
            records.append({"record_id": rid, "logical_index": rec_idx, "fields": frecs})
            pos = npos
        # determine scan_complete: not stopped by max_records unless EOF/whitespace left
        if not eof:
            rest = text[pos:]
            scan_complete = (rest == "" or rest == "\n" or rest == "\r\n")
        else:
            scan_complete = True
    except RefError as e:
        # attach locator for unclosed quote / quote syntax if not already set
        if e.code == "E_UNCLOSED_QUOTE":
            # count logical record number at error by locating the lone starting quote: approximate via rec_idx+2
            data_rec = rec_idx + 1
            rid = f"rec_{data_rec:06d}"
            e.details.setdefault("record_id", rid)
            e.details.setdefault("logical_record_number", data_rec + 1)
            # column index from last quote start: infer by scanning record text
            rec_start = None
            tmp = 0; recnum = 0; inside = False
            # simple locator: count how many logical records precede the faulty quote via detail line; compute field index by parsing from the record start
            # find start of the record containing e.details position is not stored; compute by searching the last newline before error line
            line = e.details.get("line", 1)
            start = 0
            for _ in range(line - 1):
                nl = text.find("\n", start)
                if nl < 0: break
                start = nl + 1
            # parse field count before opening quote on that line
            try:
                partial, _, _ = parse_next_record(text[:start] + "x", start)  # not used
            except Exception:
                pass
            seg = text[start:]
            quote_pos = seg.find('"')
            if quote_pos > 0:
                col_idx = seg[:quote_pos].count(",") + 1
                e.details.setdefault("column_index", col_idx)
                if 1 <= col_idx <= col_count:
                    e.details.setdefault("column_id", columns[col_idx - 1]["column_id"])
        raise

    shown = len(records)
    total = shown if scan_complete else None
    if scan_complete and shown == 0:
        warnings.append({"code": "W_NO_DATA_ROWS", "message": "输入只有表头，没有数据记录",
                         "column_ids": []})
    result = {
        "schema_version": SCHEMA, "operation": "preview", "request_id": request_id,
        "status": "ok", "ok": True, "result_kind": "preview",
        "generated_at_utc": ev.now(),
        "producer": {"name": "statflow_ref.py", "version": REF_VERSION, "role": "reference_not_product"},
        "request": {"input": input_path, "max_records": max_records},
        "input": {"file_sha256": sha, "size_bytes": len(raw), "encoding": "utf-8", "bom_present": bom,
                  "line_ending_detected": line_ending},
        "header": {"columns": columns, "column_count": col_count,
                   "duplicate_names": sorted(dups.keys()), "empty_names": empty_cols},
        "scan_complete": scan_complete, "data_record_count_total": total,
        "records_shown": shown, "records": records,
        "type_hints": type_hints(columns, records),
        "type_hint_policy": "hint_only_requires_confirmation",
        "warnings": warnings, "error": None,
    }
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    ev.emit("progress", stage="preview", records_processed=shown, records_total=total, message=f"preview records={shown}")
    for w in warnings:
        ev.emit("warning", stage="header", warning_code=w["code"], message=w["message"],
                records_processed=shown, records_total=total)
    ev.emit("completed", stage="done", records_processed=shown, records_total=total, status="ok",
            exit_code=0, valid=True, result_file=str(out_path), message="preview completed")
    return 0, ev.lines, result


def do_error(input_path, out_path, max_records, request_id, fixed_time, err):
    ev = EventLog("preview", request_id, fixed_time)
    ev.seq = 1  # "started" (sequence 1) was already emitted by do_preview(); failed is sequence 2
    # "started" was already emitted by do_preview() before the failure; only emit terminal failed here.
    result = {
        "schema_version": SCHEMA, "operation": "preview", "request_id": request_id,
        "status": "failed", "ok": False, "result_kind": "preview",
        "generated_at_utc": ev.now(),
        "producer": {"name": "statflow_ref.py", "version": REF_VERSION, "role": "reference_not_product"},
        "request": {"input": input_path, "max_records": max_records},
        "warnings": [],
        "error": {"code": err.code, "message": err.message, "details": err.details,
                  "hint": "检查输入 CSV 的引号转义（字段内双引号写成两个双引号）、换行与列数"},
    }
    try:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        rf = str(out_path)
    except Exception:
        rf = None
    ev.emit("failed", stage="parse", status="failed", exit_code=err.exit_code, error_code=err.code,
            valid=False, result_file=rf, message=err.message)
    return err.exit_code, ev.lines, result


def main():
    ap = argparse.ArgumentParser(prog="statflow_ref.py")
    ap.add_argument("--version", action="store_true")
    sub = ap.add_subparsers(dest="command")
    pv = sub.add_parser("preview")
    pv.add_argument("--input", required=True)
    pv.add_argument("--out", required=True)
    pv.add_argument("--max-records", type=int, default=20)
    pv.add_argument("--request-id", default="ref_preview")
    pv.add_argument("--fixed-time", default=None)
    args = ap.parse_args()
    if args.version:
        print(f"statflow_ref {REF_VERSION} (reference only, not the product CLI)")
        return 0
    if args.command != "preview":
        print("usage: statflow_ref.py preview ...", file=sys.stderr); return 2
    if not ID_RE.match(args.request_id) or not (1 <= args.max_records <= MAX_RECORDS_LIMIT):
        print("invalid request-id or max-records (1..100)", file=sys.stderr); return 2
    try:
        rc, lines, result = do_preview(args.input, args.out, args.max_records, args.request_id, args.fixed_time)
        return rc
    except RefError as e:
        rc, lines, result = do_error(args.input, args.out, args.max_records, args.request_id, args.fixed_time, e)
        return rc
    except Exception as e:  # internal
        print("internal error:", e, file=sys.stderr)
        return 8


if __name__ == "__main__":
    sys.exit(main())
