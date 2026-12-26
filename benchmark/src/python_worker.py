#!/usr/bin/env python3
"""CsvBench Python worker process for methods D (csv), E (pandas full), F (pandas chunk).

Writes exactly one JSON object to stdout. Exit code 0 when ok, 2 on classified data error,
3 on unexpected internal error. The parent core parses the JSON and builds the run record.
Timed runs never compute the full content hash; --full-verify runs a separate per-method
full parse/hash path outside timed measurement.

--profile v2 (new E/F config IDs ending with _v2) removes redundant header pre-reads for
normal inputs; legacy config IDs keep the original header-probe behavior for reproducibility.
"""
import argparse
import csv
import ctypes
from ctypes import wintypes
import hashlib
import json
import re
import struct
import sys
import time


class WorkerError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def memory_counters():
    if sys.platform != "win32":
        return None, None
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        ok = psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        if not ok:
            return None, None
        return int(pmc.WorkingSetSize), int(pmc.PeakWorkingSetSize)
    except Exception:
        return None, None


HEADER = ["id", "name", "region", "amount", "note"]
INT_RE = re.compile(r"^-?[0-9]+$")
TYPED_DTYPE = {"id": "int64", "name": "string", "region": "string", "amount": "int64", "note": "string"}


def check_header_values(cols):
    if list(cols) != HEADER:
        raise WorkerError("E_MISSING_COLUMN", "header does not match id,name,region,amount,note")


def check_bom_only(path):
    try:
        with open(path, "rb") as f:
            head = f.read(3)
    except OSError as e:
        raise WorkerError("E_IO", "cannot open input file: %s" % e)
    if head == b"\xef\xbb\xbf":
        raise WorkerError("E_ENCODING", "UTF-8 BOM is not allowed")


def validate_header_file(path):
    try:
        with open(path, "r", encoding="utf-8", newline="") as f:
            first = f.readline()
    except UnicodeDecodeError as e:
        raise WorkerError("E_ENCODING", "input is not valid UTF-8: %s" % e)
    except OSError as e:
        raise WorkerError("E_IO", "cannot open input file: %s" % e)
    if first.startswith("\ufeff"):
        raise WorkerError("E_ENCODING", "UTF-8 BOM is not allowed")
    if first == "":
        raise WorkerError("E_MISSING_COLUMN", "missing header record")
    try:
        rows = list(csv.reader([first], strict=True))
    except csv.Error as e:
        raise WorkerError("E_CSV_PARSE", "header parse error: %s" % e)
    if not rows or len(rows[0]) != 5:
        raise WorkerError("E_MISSING_COLUMN", "header does not have 5 columns")
    check_header_values(rows[0])


def parse_int_strict(text):
    if not INT_RE.match(text):
        raise WorkerError("E_BAD_INTEGER", "id or amount is not a strict decimal integer")
    try:
        return int(text)
    except ValueError:
        raise WorkerError("E_BAD_INTEGER", "integer out of range or invalid")


def sha_update_row(h, row):
    h.update(struct.pack("<Q", len(row)))
    for field in row:
        b = field.encode("utf-8")
        h.update(struct.pack("<Q", len(b)))
        h.update(b)


def run_D(path, full=False):
    h = hashlib.sha256() if full else None
    total_sum = 0
    rows = 0
    mn = None
    mx = None
    first = True
    try:
        with open(path, "r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f, strict=True)
            try:
                header = next(reader)
            except StopIteration:
                raise WorkerError("E_MISSING_COLUMN", "missing header record")
            except csv.Error as e:
                raise WorkerError("E_CSV_PARSE", "header parse error: %s" % e)
            if len(header) != 5:
                raise WorkerError("E_MISSING_COLUMN", "header does not have 5 columns")
            check_header_values(header)
            while True:
                try:
                    row = next(reader)
                except StopIteration:
                    break
                except csv.Error as e:
                    raise WorkerError("E_CSV_PARSE", "CSV parse error: %s" % e)
                if len(row) != 5:
                    raise WorkerError("E_COLUMN_COUNT", "data record does not have 5 columns")
                parse_int_strict(row[0])
                amt = parse_int_strict(row[3])
                total_sum += amt
                if first:
                    mn = mx = amt
                    first = False
                else:
                    if amt < mn:
                        mn = amt
                    if amt > mx:
                        mx = amt
                if full:
                    sha_update_row(h, row)
                rows += 1
    except UnicodeDecodeError as e:
        raise WorkerError("E_ENCODING", "input is not valid UTF-8: %s" % e)
    except OSError as e:
        raise WorkerError("E_IO", "cannot open input file: %s" % e)

    if rows == 0:
        res = {"row_count": 0, "column_count": 5, "sum": 0, "min": None, "max": None, "mean": None}
    else:
        res = {"row_count": rows, "column_count": 5, "sum": total_sum, "min": mn, "max": mx,
               "mean": total_sum / rows}
    if full:
        res["content_sha256"] = h.hexdigest()
    return res


def classify_pandas_error(e):
    msg = str(e)
    low = msg.lower()
    if "no columns to parse" in low or "empty data" in low:
        return "E_MISSING_COLUMN", "pandas empty input: %s" % msg[:240]
    if "convert" in low or "integer" in low or "int64" in low or "int()" in low:
        return "E_BAD_INTEGER", "pandas strict integer conversion failed: %s" % msg[:240]
    if "tokeniz" in low or "unterminated" in low or "quote" in low or "eof" in low and "inside string" in low:
        return "E_CSV_PARSE", "pandas parser error: %s" % msg[:240]
    if "field" in low or "column" in low:
        return "E_COLUMN_COUNT", "pandas column count error: %s" % msg[:240]
    if "utf-8" in low or "decode" in low:
        return "E_ENCODING", "encoding error: %s" % msg[:240]
    return "E_CSV_PARSE", "pandas read error: %s" % msg[:240]


def run_E(path, profile="legacy"):
    import pandas as pd
    try:
        if profile == "legacy":
            validate_header_file(path)
        else:
            check_bom_only(path)
        df = pd.read_csv(
            path,
            engine="c",
            dtype=TYPED_DTYPE,
            keep_default_na=False,
            skip_blank_lines=False,
        )
        if list(df.columns) != HEADER:
            raise WorkerError("E_MISSING_COLUMN", "pandas columns do not match header")
        rows = int(len(df))
        if rows == 0:
            return {"row_count": 0, "column_count": 5, "sum": 0, "min": None, "max": None, "mean": None}
        s = df["amount"]
        total_sum = int(s.sum())
        return {"row_count": rows, "column_count": 5, "sum": total_sum,
                "min": int(s.min()), "max": int(s.max()), "mean": total_sum / rows}
    except WorkerError:
        raise
    except UnicodeDecodeError as e:
        raise WorkerError("E_ENCODING", "input is not valid UTF-8: %s" % e)
    except OSError as e:
        raise WorkerError("E_IO", "cannot open input file: %s" % e)
    except Exception as e:
        code, msg = classify_pandas_error(e)
        raise WorkerError(code, msg)


def run_F(path, chunk_rows, profile="legacy"):
    if chunk_rows is None or chunk_rows <= 0:
        raise WorkerError("E_INTERNAL", "invalid chunk_rows")
    import pandas as pd
    try:
        total_sum = 0
        rows = 0
        mn = None
        mx = None
        if profile == "legacy":
            validate_header_file(path)
            probe = pd.read_csv(path, engine="c", nrows=0, keep_default_na=False, skip_blank_lines=False)
            if list(probe.columns) != HEADER:
                raise WorkerError("E_MISSING_COLUMN", "pandas columns do not match header")
        else:
            check_bom_only(path)
        checked = False
        reader = pd.read_csv(
            path,
            engine="c",
            dtype=TYPED_DTYPE,
            keep_default_na=False,
            skip_blank_lines=False,
            chunksize=chunk_rows,
        )
        for chunk in reader:
            if not checked:
                if list(chunk.columns) != HEADER:
                    raise WorkerError("E_MISSING_COLUMN", "pandas chunk columns do not match header")
                checked = True
            if len(chunk) == 0:
                continue
            s = chunk["amount"]
            total_sum += int(s.sum())
            cmin = int(s.min())
            cmax = int(s.max())
            mn = cmin if mn is None else min(mn, cmin)
            mx = cmax if mx is None else max(mx, cmax)
            rows += int(len(chunk))
        if not checked and profile != "legacy":
            # Header-only or zero-row input: validate the schema once through the same C engine.
            probe = pd.read_csv(path, engine="c", nrows=0, keep_default_na=False, skip_blank_lines=False)
            if list(probe.columns) != HEADER:
                raise WorkerError("E_MISSING_COLUMN", "pandas columns do not match header")
        if rows == 0:
            return {"row_count": 0, "column_count": 5, "sum": 0, "min": None, "max": None, "mean": None}
        return {"row_count": rows, "column_count": 5, "sum": total_sum, "min": mn, "max": mx,
                "mean": total_sum / rows}
    except WorkerError:
        raise
    except UnicodeDecodeError as e:
        raise WorkerError("E_ENCODING", "input is not valid UTF-8: %s" % e)
    except OSError as e:
        raise WorkerError("E_IO", "cannot open input file: %s" % e)
    except Exception as e:
        code, msg = classify_pandas_error(e)
        raise WorkerError(code, msg)


def _pandas_text_rows(path, chunksize):
    """Yield chunks of all-string decoded rows using pandas C engine (full verification only)."""
    import pandas as pd
    check_bom_only(path)
    try:
        reader = pd.read_csv(
            path,
            engine="c",
            dtype=str,
            keep_default_na=False,
            na_filter=False,
            skip_blank_lines=False,
            chunksize=chunksize,
        )
        checked = False
        produced = False
        for chunk in reader:
            if not checked:
                if list(chunk.columns) != HEADER:
                    raise WorkerError("E_MISSING_COLUMN", "pandas columns do not match header")
                checked = True
            if len(chunk) == 0:
                continue
            produced = True
            yield [chunk[c].tolist() for c in HEADER]
        if not checked or not produced:
            probe = pd.read_csv(path, engine="c", dtype=str, keep_default_na=False, na_filter=False,
                                nrows=0, skip_blank_lines=False)
            if list(probe.columns) != HEADER:
                raise WorkerError("E_MISSING_COLUMN", "pandas columns do not match header")
    except WorkerError:
        raise
    except UnicodeDecodeError as e:
        raise WorkerError("E_ENCODING", "input is not valid UTF-8: %s" % e)
    except OSError as e:
        raise WorkerError("E_IO", "cannot open input file: %s" % e)
    except Exception as e:
        code, msg = classify_pandas_error(e)
        raise WorkerError(code, msg)


def run_E_full(path):
    h = hashlib.sha256()
    rows = 0
    total_sum = 0
    mn = None
    mx = None
    for cols in _pandas_text_rows(path, 250000):
        n = len(cols[0])
        for i in range(n):
            row = [cols[0][i], cols[1][i], cols[2][i], cols[3][i], cols[4][i]]
            parse_int_strict(row[0])
            amt = parse_int_strict(row[3])
            total_sum += amt
            if mn is None or amt < mn:
                mn = amt
            if mx is None or amt > mx:
                mx = amt
            sha_update_row(h, row)
            rows += 1
    if rows == 0:
        res = {"row_count": 0, "column_count": 5, "sum": 0, "min": None, "max": None, "mean": None}
    else:
        res = {"row_count": rows, "column_count": 5, "sum": total_sum, "min": mn, "max": mx,
               "mean": total_sum / rows}
    res["content_sha256"] = h.hexdigest()
    return res


def run_F_full(path, chunk_rows):
    if chunk_rows is None or chunk_rows <= 0:
        raise WorkerError("E_INTERNAL", "invalid chunk_rows")
    h = hashlib.sha256()
    rows = 0
    total_sum = 0
    mn = None
    mx = None
    cs = max(250000, min(chunk_rows, 1000000))
    for cols in _pandas_text_rows(path, cs):
        n = len(cols[0])
        for i in range(n):
            row = [cols[0][i], cols[1][i], cols[2][i], cols[3][i], cols[4][i]]
            parse_int_strict(row[0])
            amt = parse_int_strict(row[3])
            total_sum += amt
            if mn is None or amt < mn:
                mn = amt
            if mx is None or amt > mx:
                mx = amt
            sha_update_row(h, row)
            rows += 1
    if rows == 0:
        res = {"row_count": 0, "column_count": 5, "sum": 0, "min": None, "max": None, "mean": None}
    else:
        res = {"row_count": rows, "column_count": 5, "sum": total_sum, "min": mn, "max": mx,
               "mean": total_sum / rows}
    res["content_sha256"] = h.hexdigest()
    return res


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--method", required=True, choices=["D", "E", "F"])
    parser.add_argument("--input", required=True)
    parser.add_argument("--chunk-rows", type=int, default=None)
    parser.add_argument("--profile", choices=["legacy", "v2"], default="legacy")
    parser.add_argument("--full-verify", action="store_true")
    args = parser.parse_args()
    # Warm up imports before timing for pandas methods.
    if args.method in ("E", "F"):
        try:
            import pandas  # noqa: F401
        except Exception as e:
            print(json.dumps({"ok": False, "error": {"code": "E_INTERNAL", "message": "pandas import failed: %s" % e}}))
            return 3
    baseline_ws, _ = memory_counters()
    t0 = time.perf_counter()
    try:
        if args.full_verify:
            if args.method == "D":
                ans = run_D(args.input, full=True)
            elif args.method == "E":
                ans = run_E_full(args.input)
            else:
                ans = run_F_full(args.input, args.chunk_rows)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            _, peak_ws = memory_counters()
            out = {"ok": True, "row_count": ans["row_count"], "column_count": ans["column_count"],
                   "sum": ans["sum"], "min": ans["min"], "max": ans["max"], "mean": ans["mean"],
                   "content_sha256": ans["content_sha256"],
                   "elapsed_ms": elapsed_ms, "baseline_ws_bytes": baseline_ws, "peak_ws_bytes": peak_ws}
            print(json.dumps(out, ensure_ascii=False))
            return 0
        if args.method == "D":
            ans = run_D(args.input)
        elif args.method == "E":
            ans = run_E(args.input, args.profile)
        else:
            ans = run_F(args.input, args.chunk_rows, args.profile)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        _, peak_ws = memory_counters()
        out = {"ok": True, "row_count": ans["row_count"], "column_count": ans["column_count"],
               "sum": ans["sum"], "min": ans["min"], "max": ans["max"], "mean": ans["mean"],
               "elapsed_ms": elapsed_ms, "baseline_ws_bytes": baseline_ws, "peak_ws_bytes": peak_ws}
        print(json.dumps(out, ensure_ascii=False))
        return 0
    except WorkerError as e:
        print(json.dumps({"ok": False, "error": {"code": e.code, "message": e.message}}, ensure_ascii=False))
        return 2
    except Exception as e:
        print(json.dumps({"ok": False, "error": {"code": "E_INTERNAL", "message": str(e)}}, ensure_ascii=False))
        return 3


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
