import csv
import hashlib
import io
import json
import struct
from pathlib import Path

ROOT = Path(r"D:\StatFlow")
DEMO = ROOT / "fixtures" / "demo"


def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def write_json(path: Path, obj):
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def write_jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def content_sha256(rows):
    h = hashlib.sha256()
    for rec in rows:
        h.update(struct.pack("<Q", len(rec)))
        for field in rec:
            b = field.encode("utf-8")
            h.update(struct.pack("<Q", len(b)))
            h.update(b)
    return h.hexdigest()


def read_logical(path: Path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        header = next(r)
        rows = [row for row in r]
    assert header == ["id", "name", "region", "amount", "note"], header
    return rows


def standard_answer(path: Path):
    rows = read_logical(path)
    amounts = [int(row[3]) for row in rows]
    if rows:
        s = sum(amounts)
        mn = min(amounts)
        mx = max(amounts)
        mean = s / len(amounts)
    else:
        s = 0
        mn = mx = mean = None
    return {
        "row_count": len(rows),
        "column_count": 5,
        "sum": s,
        "min": mn,
        "max": mx,
        "mean": mean,
        "content_sha256": content_sha256(rows),
    }, rows


def fmt_num(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v == int(v):
            return str(int(v))
        return f"{v:.9f}".rstrip("0").rstrip(".")
    return str(v)


def fmt_csv_num(v):
    """Numeric CSV formatting with at most 6 fractional digits for derived values."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if abs(v - round(v)) < 1e-12 and abs(v) < 1e15:
            return str(int(round(v)))
        return f"{v:.6f}".rstrip("0").rstrip(".")
    return str(v)


# ---------- 1. datasets ----------
DATA = DEMO / "data"
INVALID = DEMO / "invalid"
DATA.mkdir(parents=True, exist_ok=True)
INVALID.mkdir(parents=True, exist_ok=True)

sample_plain_simple = (
    "id,name,region,amount,note\n"
    "1,An,YN,12,x\n"
    "2,Bo,YN,-2,y\n"
    "3,Chen,YN,5,z\n"
)
sample_plain_special = (
    "id,name,region,amount,note\n"
    "1,An,YN,12,\"a,b\"\n"
    "2,Bo,YN,-2,\"line one\n"
    "line two\"\n"
    "3,Chen,YN,5,\"said \"\"hi\"\"\"\n"
)
sample_header_only = "id,name,region,amount,note\n"

corrupt_bad_integer = (
    "id,name,region,amount,note\n"
    "1,An,YN,12,x\n"
    "2,Bo,YN,abc,y\n"
    "3,Chen,YN,5,z\n"
)
corrupt_unclosed_quote = (
    "id,name,region,amount,note\n"
    "1,An,YN,12,\"unclosed\n"
    "2,Bo,YN,-2,y\n"
)
corrupt_wrong_columns = (
    "id,name,region,amount,note\n"
    "1,An,YN,12\n"
    "2,Bo,YN,-2,y,z\n"
)

write_text(DATA / "sample_plain_simple.csv", sample_plain_simple)
write_text(DATA / "sample_plain_special.csv", sample_plain_special)
write_text(DATA / "sample_header_only.csv", sample_header_only)
write_text(INVALID / "sample_corrupt_bad_integer.csv", corrupt_bad_integer)
write_text(INVALID / "sample_corrupt_unclosed_quote.csv", corrupt_unclosed_quote)
write_text(INVALID / "sample_corrupt_wrong_columns.csv", corrupt_wrong_columns)

datasets_meta = [
    ("sample_plain_simple", "plain", "positive_plain_success", DATA / "sample_plain_simple.csv", "任务书三行小样（note 为 x/y/z；仅普通字段，A 应成功）"),
    ("sample_plain_special", "multiline", "positive_quoted_multiline", DATA / "sample_plain_special.csv", "任务书原样三行小样（引号内逗号、跨行、转义双引号；A 应 unsupported）"),
    ("sample_header_only", "plain", "empty_table_header_only", DATA / "sample_header_only.csv", "仅表头；row_count=0,sum=0,min/max/mean 为 null"),
]

invalid_meta = [
    ("sample_corrupt_bad_integer", "plain", "corrupt_bad_integer", INVALID / "sample_corrupt_bad_integer.csv", "amount=abc 非法整数"),
    ("sample_corrupt_unclosed_quote", "quoted", "corrupt_unclosed_quote", INVALID / "sample_corrupt_unclosed_quote.csv", "引号未闭合"),
    ("sample_corrupt_wrong_columns", "plain", "corrupt_wrong_columns", INVALID / "sample_corrupt_wrong_columns.csv", "数据行列数不是 5"),
]

manifest_datasets = []
answers = {}
for ds_id, dtype, purpose, path, desc in datasets_meta:
    ans, _ = standard_answer(path)
    answers[ds_id] = ans
    manifest_datasets.append({
        "dataset_id": ds_id,
        "sample_only": True,
        "data_type": dtype,
        "fixture_purpose": purpose,
        "path": path.name,
        "encoding": "UTF-8",
        "bom": False,
        "delimiter": ",",
        "quote": "\"",
        "line_ending": "LF",
        "header": ["id", "name", "region", "amount", "note"],
        "generator_version": "manual-sample",
        "seed": None,
        "params": {"source": desc},
        "row_count": ans["row_count"],
        "column_count": ans["column_count"],
        "file_size_bytes": path.stat().st_size,
        "file_sha256": sha256_file(path),
        "standard_answer": ans,
    })
for ds_id, dtype, purpose, path, desc in invalid_meta:
    manifest_datasets.append({
        "dataset_id": ds_id,
        "sample_only": True,
        "data_type": dtype,
        "fixture_purpose": purpose,
        "path": f"../invalid/{path.name}",
        "encoding": "UTF-8",
        "bom": False,
        "delimiter": ",",
        "quote": "\"",
        "line_ending": "LF",
        "header": ["id", "name", "region", "amount", "note"],
        "generator_version": "manual-sample",
        "seed": None,
        "params": {"source": desc},
        "row_count": None,
        "column_count": None,
        "file_size_bytes": path.stat().st_size,
        "file_sha256": sha256_file(path),
        "standard_answer": None,
    })

manifest = {
    "schema_version": "csvbench-v1",
    "sample_only": True,
    "datasets": manifest_datasets,
}
write_json(DATA / "manifest.json", manifest)
meta_by_id = {m["dataset_id"]: m for m in manifest_datasets}


# ---------- 2. configs ----------
def fixed_params_key(fp):
    return json.dumps(fp, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def make_config(config_id, method, mode, library, library_version, threads_requested, chunk_rows, fixed_params):
    t = "na" if threads_requested is None else str(threads_requested)
    c = "na" if chunk_rows is None else str(chunk_rows)
    key = f"{method}|{mode}|{library}@{library_version}|t={t}|c={c}|p={fixed_params_key(fixed_params)}"
    return {
        "config_id": config_id,
        "method": method,
        "mode": mode,
        "library": library,
        "library_version": library_version,
        "threads_requested": threads_requested,
        "chunk_rows": chunk_rows,
        "fixed_params": fixed_params,
        "config_key": key,
    }


configs = [
    make_config("A_native_v1", "A", "native_stream", "csvbench-native", "core-0.1.0", 1, None,
                {"parser": "native_streaming"}),
    make_config("B_sync_csvparser_v5.10.1", "B", "sync", "vincentlaucsb/csv-parser", "5.10.1", 1, None,
                {"threading": False}),
    make_config("C_par2_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", 2, None,
                {"speculative_parallel_min_bytes": 1, "threading": True}),
    make_config("D_py3.13.5_csv", "D", "py_stream", "CPython-stdlib-csv", "3.13.5", 1, None,
                {"encoding": "utf-8", "newline": ""}),
    make_config("E_pandas3.0.1_full", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, None,
                {"engine": "c", "keep_default_na": False, "dtype": {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"}}),
    make_config("F_pandas3.0.1_c2", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 2,
                {"chunksize": 2, "engine": "c", "keep_default_na": False, "dtype": {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"}}),
]
cfg_by_id = {c["config_id"]: c for c in configs}

batch_plan = {
    "schema_version": "csvbench-v1",
    "batch_id": "sample_demo_batch_001",
    "phase": "sample",
    "sample_only": True,
    "environment_id": "sample_env_i5_1135g7_win11",
    "manifest_file": "data/manifest.json",
    "runs_per_config": 5,
    "warmup_per_config": 0,
    "random_seed": 20261220,
    "timeout_ms": 60000,
    "datasets": [
        {"dataset_id": "sample_plain_simple"},
        {"dataset_id": "sample_plain_special"},
        {"dataset_id": "sample_header_only"},
    ],
    "configs": configs,
    "cases": [
        {"dataset_id": "sample_plain_simple", "config_ids": ["A_native_v1", "B_sync_csvparser_v5.10.1", "D_py3.13.5_csv", "E_pandas3.0.1_full", "F_pandas3.0.1_c2"]},
        {"dataset_id": "sample_plain_special", "config_ids": ["A_native_v1", "B_sync_csvparser_v5.10.1", "C_par2_csvparser_v5.10.1"]},
        {"dataset_id": "sample_header_only", "config_ids": ["A_native_v1", "E_pandas3.0.1_full"]},
    ],
}
write_json(DEMO / "batch_plan.json", batch_plan)


# ---------- 3. runs/checks ----------
BATCH = "sample_demo_batch_001"
ENV_ID = "sample_env_i5_1135g7_win11"
PHASE = "sample"


def run_record(run_id, dataset_id, config_id, repeat_index, *, elapsed_ms=None, total_ms=None,
               baseline_ws_bytes=None, peak_ws_bytes=None, answer=None, threads_actual=..., status="ok",
               valid=True, error=None, check_id=True):
    cfg = cfg_by_id[config_id]
    meta = meta_by_id[dataset_id]
    ans = answer if answer is not None else answers.get(dataset_id)
    rec = {
        "schema_version": "csvbench-v1",
        "batch_id": BATCH,
        "run_id": run_id,
        "phase": PHASE,
        "repeat_index": repeat_index,
        "environment_id": ENV_ID,
        "dataset_id": dataset_id,
        "file_sha256": meta["file_sha256"],
        "file_size_bytes": meta["file_size_bytes"],
        "data_type": meta["data_type"],
        "method": cfg["method"],
        "config_id": config_id,
        "mode": cfg["mode"],
        "threads_requested": cfg["threads_requested"],
        "threads_actual": (1 if cfg["threads_requested"] is not None else None) if threads_actual is ... else threads_actual,
        "chunk_rows": cfg["chunk_rows"],
        "elapsed_ms": elapsed_ms,
        "total_ms": total_ms,
        "baseline_ws_bytes": baseline_ws_bytes,
        "peak_ws_bytes": peak_ws_bytes,
        "row_count": None if ans is None else ans["row_count"],
        "column_count": None if ans is None else ans["column_count"],
        "sum": None if ans is None else ans["sum"],
        "min": None if ans is None else ans["min"],
        "max": None if ans is None else ans["max"],
        "mean": None if ans is None else ans["mean"],
        "check_id": None,
        "status": status,
        "valid": valid,
        "error": error,
    }
    if status in ("failed", "unsupported", "skipped"):
        for k in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes",
                  "row_count", "column_count", "sum", "min", "max", "mean"):
            rec[k] = None
    if check_id is True:
        rec["check_id"] = f"chk_run_{run_id}"
    elif check_id is None:
        rec["check_id"] = None
    else:
        rec["check_id"] = check_id
    return rec


runs = []
checks_run = []
checks_binding = []


def add_check(check_id, check_scope, run_id, dataset_id, config_id, check_type, expected, actual,
              result, valid, error_code="", error_message="", phase=PHASE):
    cfg = cfg_by_id[config_id]
    meta = meta_by_id[dataset_id]
    row = {
        "check_id": check_id, "check_scope": check_scope, "batch_id": BATCH,
        "environment_id": ENV_ID, "phase": phase, "run_id": run_id or "",
        "dataset_id": dataset_id, "file_sha256": meta["file_sha256"],
        "method": cfg["method"], "config_id": config_id, "check_type": check_type,
    }
    for prefix, src in (("expected", expected), ("actual", actual)):
        row[f"{prefix}_row_count"] = src.get("row_count") if src else None
        row[f"{prefix}_column_count"] = src.get("column_count") if src else None
        row[f"{prefix}_sum"] = src.get("sum") if src else None
        row[f"{prefix}_min"] = src.get("min") if src else None
        row[f"{prefix}_max"] = src.get("max") if src else None
        row[f"{prefix}_mean"] = src.get("mean") if src else None
        if check_type == "full":
            row[f"{prefix}_content_sha256"] = src.get("content_sha256") if src else None
        else:
            row[f"{prefix}_content_sha256"] = None
    row.update({"result": result, "valid": valid, "error_code": error_code or None, "error_message": error_message or None})
    return row


def add_ok_run(run_id, dataset_id, config_id, repeat_index, elapsed_ms, total_ms, baseline_ws_bytes,
               peak_ws_bytes, threads_actual=...):
    r = run_record(run_id, dataset_id, config_id, repeat_index, elapsed_ms=elapsed_ms, total_ms=total_ms,
                   baseline_ws_bytes=baseline_ws_bytes, peak_ws_bytes=peak_ws_bytes, status="ok", valid=True,
                   threads_actual=threads_actual)
    runs.append(r)
    ans = answers[dataset_id]
    checks_run.append(add_check(r["check_id"], "run", run_id, dataset_id, config_id, "light", ans, ans, "ok", True))


simple_runs = {
    "A_native_v1": {
        "elapsed": [11.2, 10.8, 11.6, 11.0, 11.4],
        "total": [27.4, 26.9, 28.1, 27.2, 27.7],
        "baseline": 3_600_000,
        "peak": [6_800_000, 6_950_000, 7_100_000, 6_900_000, 7_000_000],
        "run_prefix": "sample_A_simple_r",
    },
    "B_sync_csvparser_v5.10.1": {
        "elapsed": [10.9, 11.3, 10.7, 11.1, 11.0],
        "total": [26.4, 27.0, 26.1, 26.8, 26.5],
        "baseline": 3_600_000,
        "peak": [8_400_000, 8_600_000, 8_500_000, 8_700_000, 8_300_000],
        "run_prefix": "sample_B_simple_r",
    },
    "E_pandas3.0.1_full": {
        "elapsed": [15.4, 15.0, 15.8, 15.2, 15.6],
        "total": [88.2, 87.6, 89.0, 88.5, 88.8],
        "baseline": 71_000_000,
        "peak": [96_200_000, 96_800_000, 97_400_000, 96_500_000, 97_000_000],
        "run_prefix": "sample_E_simple_r",
    },
    "F_pandas3.0.1_c2": {
        "elapsed": [16.5, 16.1, 16.9, 16.3, 16.7],
        "total": [89.5, 89.0, 90.2, 89.7, 90.0],
        "baseline": 71_000_000,
        "peak": [95_000_000, 95_500_000, 96_000_000, 95_200_000, 95_800_000],
        "run_prefix": "sample_F_simple_r",
    },
}
for cid, spec in simple_runs.items():
    for i in range(5):
        add_ok_run(f"{spec['run_prefix']}{i+1:02d}", "sample_plain_simple", cid, i + 1,
                   spec["elapsed"][i], spec["total"][i], spec["baseline"], spec["peak"][i])

# single ok runs
add_ok_run("sample_A_header_only_001", "sample_header_only", "A_native_v1", 1, 8.4, 24.9, 3_500_000, 5_900_000)
add_ok_run("sample_E_header_only_001", "sample_header_only", "E_pandas3.0.1_full", 1, 12.0, 84.0, 71_000_000, 93_000_000)
add_ok_run("sample_B_special_001", "sample_plain_special", "B_sync_csvparser_v5.10.1", 1, 11.0, 26.5, 3_600_000, 8_450_000)
add_ok_run("sample_C_special_001", "sample_plain_special", "C_par2_csvparser_v5.10.1", 1, 9.8, 27.5, 3_900_000, 12_800_000, threads_actual=2)

# unsupported A on special
r = run_record("sample_A_special_001", "sample_plain_special", "A_native_v1", 1, status="unsupported", valid=False,
               error={"code": "E_UNSUPPORTED_FORMAT", "message": "A 只支持普通无引号字段，拒绝含引号或跨行字段的输入（sample 示例）"})
runs.append(r)
checks_run.append(add_check(r["check_id"], "run", r["run_id"], "sample_plain_special", "A_native_v1", "light",
                            answers["sample_plain_special"], None, "unsupported", False,
                            "E_UNSUPPORTED_FORMAT", "A 不支持该格式（sample 示例）"))

# failed corrupt bad integer
r = run_record("sample_B_corrupt_badint_001", "sample_corrupt_bad_integer", "B_sync_csvparser_v5.10.1", 1,
               status="failed", valid=False,
               error={"code": "E_BAD_INTEGER", "message": "amount 字段不是合法十进制整数：abc（sample 示例）"})
runs.append(r)
checks_run.append(add_check(r["check_id"], "run", r["run_id"], "sample_corrupt_bad_integer", "B_sync_csvparser_v5.10.1",
                            "light", None, None, "failed", False, "E_BAD_INTEGER", "amount=abc 非法整数（sample 示例）"))

# mismatch D on simple
wrong = dict(answers["sample_plain_simple"])
wrong["sum"] = 14
wrong["mean"] = 14 / 3
r = run_record("sample_D_simple_mismatch_001", "sample_plain_simple", "D_py3.13.5_csv", 1,
               elapsed_ms=24.0, total_ms=105.0, baseline_ws_bytes=22_000_000, peak_ws_bytes=23_200_000,
               answer=wrong, status="mismatch", valid=False,
               error={"code": "E_MISMATCH", "message": "示例：实际 sum=14 与标准答案 15 不一致（sample 示例，非实测）"})
runs.append(r)
checks_run.append(add_check(r["check_id"], "run", r["run_id"], "sample_plain_simple", "D_py3.13.5_csv",
                            "light", answers["sample_plain_simple"], wrong, "mismatch", False,
                            "E_MISMATCH", "sum 实际 14 != 期望 15（sample 示例）"))

# binding full checks
binding_specs = [
    ("sample_plain_simple", "A_native_v1", "ok", True, answers["sample_plain_simple"], answers["sample_plain_simple"], "", ""),
    ("sample_plain_simple", "B_sync_csvparser_v5.10.1", "ok", True, answers["sample_plain_simple"], answers["sample_plain_simple"], "", ""),
    ("sample_plain_simple", "D_py3.13.5_csv", "ok", True, answers["sample_plain_simple"], answers["sample_plain_simple"], "", ""),
    ("sample_plain_simple", "E_pandas3.0.1_full", "ok", True, answers["sample_plain_simple"], answers["sample_plain_simple"], "", ""),
    ("sample_plain_simple", "F_pandas3.0.1_c2", "ok", True, answers["sample_plain_simple"], answers["sample_plain_simple"], "", ""),
    ("sample_plain_special", "A_native_v1", "unsupported", False, answers["sample_plain_special"], None, "E_UNSUPPORTED_FORMAT", "A 不支持引号/跨行（sample 示例）"),
    ("sample_plain_special", "B_sync_csvparser_v5.10.1", "ok", True, answers["sample_plain_special"], answers["sample_plain_special"], "", ""),
    ("sample_plain_special", "C_par2_csvparser_v5.10.1", "ok", True, answers["sample_plain_special"], answers["sample_plain_special"], "", ""),
    ("sample_header_only", "A_native_v1", "ok", True, answers["sample_header_only"], answers["sample_header_only"], "", ""),
    ("sample_header_only", "E_pandas3.0.1_full", "ok", True, answers["sample_header_only"], answers["sample_header_only"], "", ""),
]
for ds_id, cid, result, valid, exp, act, ecode, emsg in binding_specs:
    checks_binding.append(add_check(f"chk_full_{ds_id}_{cid}", "binding", "", ds_id, cid, "full",
                                    exp, act, result, valid, ecode, emsg))

# write runs.jsonl
RESULTS = DEMO / "results" / "sample_demo_batch_001"
write_jsonl(RESULTS / "runs.jsonl", runs)

# ---------- 4. checks.csv ----------
check_cols = [
    "check_id", "check_scope", "batch_id", "environment_id", "phase", "run_id", "dataset_id",
    "file_sha256", "method", "config_id", "check_type",
    "expected_row_count", "expected_column_count", "expected_sum", "expected_min", "expected_max",
    "expected_mean", "expected_content_sha256",
    "actual_row_count", "actual_column_count", "actual_sum", "actual_min", "actual_max",
    "actual_mean", "actual_content_sha256",
    "result", "valid", "error_code", "error_message",
]
all_checks = checks_run + checks_binding


def write_checks(path: Path, rows):
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=",", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(check_cols)
    for r in rows:
        vals = []
        for c in check_cols:
            v = r.get(c)
            if c == "valid":
                vals.append("true" if v else "false")
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                vals.append(fmt_csv_num(v))
            elif v is None:
                vals.append("")
            else:
                vals.append(str(v))
        w.writerow(vals)
    write_text(path, buf.getvalue())


write_checks(RESULTS / "checks.csv", all_checks)

# ---------- 5. summary.csv ----------
summary_cols = [
    "batch_id", "environment_id", "dataset_id", "file_sha256", "data_type", "file_size_bytes",
    "method", "config_id", "mode", "threads_requested", "threads_actual_values", "chunk_rows", "phase",
    "n_valid", "n_failed", "complete", "run_ids",
    "elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3", "total_ms_median",
    "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median",
]


def median5(vals):
    return sorted(vals)[2]


def build_summary(rows):
    groups = {}
    order = []
    for r in rows:
        key = (r["batch_id"], r["environment_id"], r["dataset_id"], r["file_sha256"], r["data_type"],
               r["file_size_bytes"], r["method"], r["config_id"], r["mode"], r["threads_requested"],
               r["chunk_rows"], r["phase"])
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(r)
    out = []
    for key in order:
        gr = groups[key]
        valid_runs = [r for r in gr if r["valid"] is True and r["status"] == "ok"]
        n_valid = len(valid_runs)
        n_failed = len(gr) - n_valid
        complete = (n_valid == 5)
        actuals = sorted({r["threads_actual"] for r in gr if r["threads_actual"] is not None})
        row = {
            "batch_id": key[0], "environment_id": key[1], "dataset_id": key[2], "file_sha256": key[3],
            "data_type": key[4], "file_size_bytes": key[5], "method": key[6], "config_id": key[7],
            "mode": key[8], "threads_requested": key[9],
            "threads_actual_values": "|".join(str(x) for x in actuals),
            "chunk_rows": key[10], "phase": key[11], "n_valid": n_valid, "n_failed": n_failed,
            "complete": complete, "run_ids": "|".join(r["run_id"] for r in gr),
        }
        if complete:
            fsz = key[5]
            elapsed = [r["elapsed_ms"] for r in valid_runs]
            total = [r["total_ms"] for r in valid_runs]
            thr = [fsz / 1_000_000 / (r["elapsed_ms"] / 1000) for r in valid_runs]
            peaks = [r["peak_ws_bytes"] for r in valid_runs]
            ratios = [r["peak_ws_bytes"] / fsz for r in valid_runs]
            es = sorted(elapsed)
            row.update({
                "elapsed_ms_q1": es[1], "elapsed_ms_median": es[2], "elapsed_ms_q3": es[3],
                "total_ms_median": median5(total),
                "throughput_MBps_median": median5(thr),
                "peak_MB_median": median5(peaks) / 1_000_000,
                "peak_MB_max": max(peaks) / 1_000_000,
                "memory_ratio_median": median5(ratios),
            })
        else:
            for c in ("elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3", "total_ms_median",
                      "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median"):
                row[c] = None
        out.append(row)
    return out


summary_rows = build_summary(runs)


def write_summary(path: Path, rows):
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=",", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(summary_cols)
    for r in rows:
        vals = []
        for c in summary_cols:
            v = r.get(c)
            if c in ("complete",):
                vals.append("true" if v else "false")
            elif isinstance(v, bool):
                vals.append("true" if v else "false")
            elif isinstance(v, (int, float)):
                vals.append(fmt_csv_num(v))
            elif v is None:
                vals.append("")
            else:
                vals.append(str(v))
        w.writerow(vals)
    write_text(path, buf.getvalue())


write_summary(RESULTS / "summary.csv", summary_rows)

# empty summary fixture
EMPTY = DEMO / "results" / "sample_empty_batch"
write_summary(EMPTY / "summary.csv", [])
write_text(EMPTY / "README.md", """# sample_empty_batch（空结果样例，非实测）

- `summary.csv` 只有表头、没有任何数据行，表示没有可进入正式统计/推荐的分组。
- 界面或调用方在无候选时显示固定文案：**“无符合预算的实测方案”**。
- 该样例本身也是 `sample` 示例，不得把任何其他 sample/demo 记录补入结果。

预期用途：成员四测试空状态；成员五测试 T10 无匹配提示；成员三验证空表读表不崩溃。
""")

# ---------- 6. environment.json ----------
environment = {
    "schema_version": "csvbench-v1",
    "environment_id": ENV_ID,
    "sample_only": True,
    "captured_at_utc": "2026-12-20T15:04:49Z",
    "os": {"name": "Windows 11", "version": "10.0.22631", "arch": "x64"},
    "cpu": {"model": "11th Gen Intel(R) Core(TM) i5-1135G7 @ 2.40GHz", "physical_cores": 4, "logical_processors": 8},
    "memory": {"total_bytes": 16952647680},
    "power": {"on_ac": True},
    "compiler": {"family": "GCC (MinGW-w64)", "version": "16.1.0", "target": "x86_64-ucrt-posix-seh"},
    "build": {
        "core_version": "0.1.0-protocol-sample",
        "build_type": "Release",
        "arch": "x64",
        "cxx_standard": "c++17",
        "cmake_version": "4.3.3",
        "compiler_flags": "-O3 -DNDEBUG"
    },
    "python": {"version": "3.13.5", "implementation": "CPython"},
    "libraries": [
        {"name": "vincentlaucsb/csv-parser", "version": "5.10.1",
         "commit": "5749e7bc5fda8897dc3fdb2073aa25c2f1400217", "license": "MIT", "threading_enabled": True},
        {"name": "pandas", "version": "3.0.1", "license": "BSD-3-Clause"},
        {"name": "numpy", "version": "2.3.1", "license": "BSD-3-Clause"}
    ],
    "random_seed": 20261220,
    "cache_policy": "warmup_then_repeated_reads",
    "notes": [
        "sample 示例：仅展示 environment.json 字段格式",
        "环境值来自第 1 步只读检查；核心程序尚未构建，core_version 为图示占位",
        "不是正式测量环境记录，不得用于正式批次或推荐"
    ]
}
write_json(RESULTS / "environment.json", environment)

# ---------- 7. events.jsonl ----------
def ev(run_id, event, method, ts, stage=None, status=None, valid=None, error_code=None, message=None):
    return {
        "schema_version": "csvbench-v1",
        "batch_id": BATCH,
        "phase": PHASE,
        "run_id": run_id,
        "event": event,
        "method": method,
        "timestamp_utc": ts,
        "stage": stage,
        "status": status,
        "valid": valid,
        "error_code": error_code,
        "message": message,
    }


events = [
    ev("sample_B_special_001", "started", "B", "2026-12-20T15:00:00Z"),
    ev("sample_B_special_001", "progress", "B", "2026-12-20T15:00:01Z", stage="parse"),
    ev("sample_B_special_001", "finished", "B", "2026-12-20T15:00:01Z", stage="done", status="ok", valid=True),
    ev("sample_A_special_001", "started", "A", "2026-12-20T15:01:00Z"),
    ev("sample_A_special_001", "error", "A", "2026-12-20T15:01:01Z", status="unsupported", valid=False,
       error_code="E_UNSUPPORTED_FORMAT", message="A 只支持普通无引号字段（sample 示例）"),
    ev("sample_A_special_001", "finished", "A", "2026-12-20T15:01:01Z", stage="done", status="unsupported", valid=False),
    ev("sample_B_corrupt_badint_001", "started", "B", "2026-12-20T15:02:00Z"),
    ev("sample_B_corrupt_badint_001", "error", "B", "2026-12-20T15:02:01Z", status="failed", valid=False,
       error_code="E_BAD_INTEGER", message="amount 非法整数：abc（sample 示例）"),
    ev("sample_B_corrupt_badint_001", "finished", "B", "2026-12-20T15:02:01Z", stage="done", status="failed", valid=False),
]
write_jsonl(RESULTS / "events.jsonl", events)

# ---------- 8. unknown version invalid fixtures ----------
unknown_plan = json.loads(json.dumps(batch_plan, ensure_ascii=False))
unknown_plan["schema_version"] = "csvbench-v9"
unknown_plan["batch_id"] = "sample_unknown_version_plan"
unknown_plan["sample_only"] = True
write_json(INVALID / "sample_unknown_version_plan.json", unknown_plan)

first_r = dict(runs[0])
first_r["schema_version"] = "csvbench-v9"
first_r["batch_id"] = "sample_unknown_version_runs"
first_r["run_id"] = "sample_unknown_version_001"
write_jsonl(INVALID / "sample_unknown_version_runs.jsonl", [first_r])

print("fixtures built:", DEMO)
print("runs:", len(runs), "checks:", len(all_checks), "summary rows:", len(summary_rows))
print("file sizes:", {m["dataset_id"]: m["file_size_bytes"] for m in manifest_datasets})
print("answers:", {k: (v["row_count"], v["sum"], v["min"], v["max"], v["mean"], v["content_sha256"][:12]) for k, v in answers.items()})
