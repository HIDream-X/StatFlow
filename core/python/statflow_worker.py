#!/usr/bin/env python3
"""StatFlow record worker for engines D (stdlib csv), E (pandas full v2), F (pandas chunk v2).

Child process of StatFlowCli.exe. Machine data goes to stdout as UTF-8 JSON Lines (one object
per line); human-readable logs go to stderr only. Raw questionnaire text is preserved exactly:
no numeric conversion, no whitespace stripping, leading zeros kept, empty fields are "".

Messages (stdout):
  {"type":"header","columns":[...],"impl":{...}}
  {"type":"batch","rows":[[field,...],...]}
  {"type":"end","total_rows":N}
  {"type":"error","code":...,"message":...,"details":{...}}

Exit codes: 0 ok, 3 IO, 4 data format, 5 missing dependency, 8 internal.
"""
import argparse
import csv
import json
import os
import sys
import time


class WorkerError(Exception):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


def log(msg):
    try:
        sys.stderr.write(msg + "\n")
        sys.stderr.flush()
    except Exception:
        pass


def emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def fail(code, message, details=None):
    raise WorkerError(code, message, details)


def exit_code_for(code):
    if code in ("E_IO_READ", "E_IO_WRITE"):
        return 3
    if code in ("E_EMPTY_INPUT", "E_INVALID_UTF8", "E_UNCLOSED_QUOTE", "E_QUOTE_SYNTAX",
                "E_BAD_LINE_ENDING", "E_COLUMN_COUNT"):
        return 4
    if code in ("E_ENGINE_UNSUPPORTED", "E_MISSING_DEPENDENCY"):
        return 5
    if code == "E_CANCELLED":
        return 7
    return 8


def rec_id(n):
    return "rec_%06d" % n


def file_size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def run_D(path, batch_rows):
    """Engine D: CPython stdlib csv.reader over UTF-8 text (BOM stripped)."""
    try:
        f = open(path, "r", encoding="utf-8-sig", newline="")
    except FileNotFoundError:
        fail("E_IO_READ", "输入文件不存在或不可读: %s" % path, {"input": path})
    except OSError as e:
        fail("E_IO_READ", "输入文件不存在或不可读: %s (%s)" % (path, e), {"input": path})
    with f:
        reader = csv.reader(f, strict=True)
        try:
            header = next(reader)
        except StopIteration:
            fail("E_EMPTY_INPUT", "输入为空文件（无表头）", {"size_bytes": file_size(path)})
        except csv.Error as e:
            low = str(e).lower()
            fail("E_UNCLOSED_QUOTE" if "unexpected end of data" in low else "E_QUOTE_SYNTAX",
                 "CSV 解析错误: %s" % e, {"reason": str(e), "logical_record_number": 1})
        except UnicodeDecodeError as e:
            fail("E_INVALID_UTF8", "输入不是合法 UTF-8", {"position": e.start})
        header = list(header)
        emit({"type": "header", "columns": header,
              "impl": {"engine": "D", "library": "CPython stdlib csv", "python": sys.version.split()[0],
                       "reader": "csv.reader(strict=True)", "encoding": "utf-8-sig", "newline": ""}})
        batch = []
        n = 0
        while True:
            try:
                row = next(reader)
            except StopIteration:
                break
            except csv.Error as e:
                low = str(e).lower()
                fail("E_UNCLOSED_QUOTE" if "unexpected end of data" in low else "E_QUOTE_SYNTAX",
                     "CSV 解析错误: %s" % e,
                     {"record_id": rec_id(n + 1), "logical_record_number": n + 2, "reason": str(e)})
            except UnicodeDecodeError as e:
                fail("E_INVALID_UTF8", "输入不是合法 UTF-8", {"position": e.start})
            n += 1
            if len(row) != len(header):
                fail("E_COLUMN_COUNT",
                     "第 %d 条逻辑记录列数异常：期望 %d，实际 %d" % (n, len(header), len(row)),
                     {"record_id": rec_id(n), "logical_record_number": n + 1,
                      "expected_columns": len(header), "actual_columns": len(row)})
            batch.append(list(row))
            if len(batch) >= batch_rows:
                emit({"type": "batch", "rows": batch})
                batch = []
        if batch:
            emit({"type": "batch", "rows": batch})
        emit({"type": "end", "total_rows": n})


def import_pandas():
    try:
        import pandas as pd
        return pd
    except Exception as e:  # pragma: no cover - missing dependency path
        fail("E_MISSING_DEPENDENCY", "无法导入 pandas: %s" % e, {"dependency": "pandas"})


def classify_pandas_error(e):
    msg = str(e)
    low = msg.lower()
    if "eof inside string" in low or "unexpected end of data" in low or "unterminated" in low:
        return "E_UNCLOSED_QUOTE", "CSV 解析错误（引号未闭合）: %s" % msg[:200], {"reason": msg[:200]}
    if "expected" in low and "fields" in low:
        return "E_COLUMN_COUNT", "CSV 解析错误（列数不一致）: %s" % msg[:200], {"reason": msg[:200]}
    if "utf-8" in low or "decode" in low:
        return "E_INVALID_UTF8", "输入不是合法 UTF-8: %s" % msg[:200], {}
    if "error tokenizing" in low or "c parser" in low or "parsererror" in low:
        return "E_QUOTE_SYNTAX", "CSV 解析错误: %s" % msg[:200], {"reason": msg[:200]}
    return "E_QUOTE_SYNTAX", "pandas 读取错误: %s" % msg[:200], {"reason": msg[:200]}


def _pandas_read_kwargs():
    return dict(engine="c", dtype=str, keep_default_na=False, na_filter=False,
                skip_blank_lines=False, encoding="utf-8-sig")


def _pandas_kwargs_json():
    return dict(engine="c", dtype="str", keep_default_na=False, na_filter=False,
                skip_blank_lines=False, encoding="utf-8-sig")


def run_E(path, batch_rows):
    """Engine E: pandas full read (v2 profile: single read, no extra header pre-read)."""
    pd = import_pandas()
    if not os.path.exists(path):
        fail("E_IO_READ", "输入文件不存在或不可读: %s" % path, {"input": path})
    try:
        df = pd.read_csv(path, **_pandas_read_kwargs())
    except pd.errors.EmptyDataError:
        fail("E_EMPTY_INPUT", "输入为空文件（无表头）", {"size_bytes": file_size(path)})
    except UnicodeDecodeError as e:
        fail("E_INVALID_UTF8", "输入不是合法 UTF-8", {"position": e.start})
    except Exception as e:
        code, msg, details = classify_pandas_error(e)
        fail(code, msg, details)
    cols = [str(c) for c in df.columns]
    impl = {"engine": "E", "library": "pandas", "pandas": pd.__version__,
            "profile": "v2_single_read", "read_csv": _pandas_kwargs_json(),
            "note": "full read into memory, rows streamed back in batches"}
    emit({"type": "header", "columns": cols, "impl": impl})
    n = int(len(df))
    if n:
        data = df.values.tolist()
        for start in range(0, n, batch_rows):
            rows = [["" if v is None else str(v) for v in r] for r in data[start:start + batch_rows]]
            emit({"type": "batch", "rows": rows})
    emit({"type": "end", "total_rows": n})


def run_F(path, chunk_rows, batch_rows):
    """Engine F: pandas chunked read (v2 profile, chunksize=chunk_rows)."""
    pd = import_pandas()
    if not os.path.exists(path):
        fail("E_IO_READ", "输入文件不存在或不可读: %s" % path, {"input": path})
    kwargs = _pandas_read_kwargs()
    impl = {"engine": "F", "library": "pandas", "pandas": pd.__version__,
            "profile": "v2_single_read_chunked", "chunksize": chunk_rows,
            "read_csv": dict(_pandas_kwargs_json(), chunksize=chunk_rows)}
    header_sent = False
    total = 0
    chunks_seen = 0
    pending = []

    def send_header(cols):
        nonlocal header_sent
        emit({"type": "header", "columns": [str(c) for c in cols], "impl": dict(impl, header_from="chunk_columns")})
        header_sent = True

    try:
        reader = pd.read_csv(path, chunksize=chunk_rows, **kwargs)
        for chunk in reader:
            chunks_seen += 1
            if not header_sent:
                send_header(chunk.columns)
            m = int(len(chunk))
            if m == 0:
                continue
            for r in chunk.values.tolist():
                pending.append(["" if v is None else str(v) for v in r])
                if len(pending) >= batch_rows:
                    emit({"type": "batch", "rows": pending})
                    pending = []
            total += m
    except pd.errors.EmptyDataError:
        fail("E_EMPTY_INPUT", "输入为空文件（无表头）", {"size_bytes": file_size(path)})
    except UnicodeDecodeError as e:
        fail("E_INVALID_UTF8", "输入不是合法 UTF-8", {"position": e.start})
    except Exception as e:
        code, msg, details = classify_pandas_error(e)
        fail(code, msg, details)

    if not header_sent:
        # No chunks produced (e.g. header-only input): validate schema once via nrows=0 probe.
        try:
            probe = pd.read_csv(path, nrows=0, **kwargs)
        except pd.errors.EmptyDataError:
            fail("E_EMPTY_INPUT", "输入为空文件（无表头）", {"size_bytes": file_size(path)})
        except Exception as e:
            code, msg, details = classify_pandas_error(e)
            fail(code, msg, details)
        emit({"type": "header", "columns": [str(c) for c in probe.columns],
              "impl": dict(impl, header_from="nrows0_probe_no_chunks")})
        header_sent = True

    if pending:
        emit({"type": "batch", "rows": pending})
    emit({"type": "end", "total_rows": total,
          "impl": {"chunks_seen": chunks_seen}})


def main():
    ap = argparse.ArgumentParser(prog="statflow_worker.py")
    ap.add_argument("--engine", required=True, choices=["D", "E", "F"])
    ap.add_argument("--input", required=True)
    ap.add_argument("--chunk-rows", type=int, default=0)
    ap.add_argument("--batch-rows", type=int, default=1000)
    ap.add_argument("--profile", default="v2")
    args = ap.parse_args()
    batch_rows = max(1, args.batch_rows)
    log("statflow_worker start engine=%s batch_rows=%d python=%s" % (args.engine, batch_rows, sys.version.split()[0]))
    t0 = time.perf_counter()
    try:
        if args.engine == "D":
            run_D(args.input, batch_rows)
        elif args.engine == "E":
            run_E(args.input, batch_rows)
        else:
            if args.chunk_rows <= 0:
                fail("E_INTERNAL", "engine F requires --chunk-rows >= 1", {})
            run_F(args.input, args.chunk_rows, batch_rows)
        log("statflow_worker done engine=%s elapsed_ms=%.3f" % (args.engine, (time.perf_counter() - t0) * 1000.0))
        return 0
    except WorkerError as e:
        emit({"type": "error", "code": e.code, "message": e.message, "details": e.details})
        log("statflow_worker error code=%s message=%s" % (e.code, e.message))
        return exit_code_for(e.code)
    except BrokenPipeError:
        return 0
    except Exception as e:  # internal
        try:
            emit({"type": "error", "code": "E_INTERNAL", "message": "worker internal error: %s" % e, "details": {}})
        except Exception:
            pass
        log("statflow_worker internal error: %r" % (e,))
        return 8


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass
    try:
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
