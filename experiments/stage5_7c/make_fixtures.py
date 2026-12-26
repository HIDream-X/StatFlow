import hashlib
import shutil
from pathlib import Path

WS = Path(r"D:\StatFlow")
FX = WS / "statflow" / "tests" / "fixtures_5_7c"
FX.mkdir(parents=True, exist_ok=True)

HEADER = ["batch_id", "environment_id", "dataset_id", "file_sha256", "data_type", "file_size_bytes",
          "method", "config_id", "mode", "threads_requested", "threads_actual_values", "chunk_rows",
          "phase", "n_valid", "n_failed", "complete", "run_ids", "elapsed_ms_q1", "elapsed_ms_median",
          "elapsed_ms_q3", "total_ms_median", "throughput_MBps_median", "peak_MB_median", "peak_MB_max",
          "memory_ratio_median"]


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def row(batch, env, ds, file_sha, dtype, size, method, cfg, mode, thr_req, thr_act, chunk, phase,
        nv, nf, complete, run_ids, q1, med, q3, total, thr, peak_med, peak_max, ratio):
    vals = [batch, env, ds, file_sha, dtype, str(size), method, cfg, mode, thr_req, thr_act, chunk, phase,
            str(nv), str(nf), complete, run_ids, q1, med, q3, total, thr, peak_med, peak_max, ratio]
    return ",".join(vals)


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(",".join(HEADER) + "\n")
        for r in rows:
            f.write(r + "\n")


RUN5 = "|".join(f"run_{i}" for i in range(1, 6))
DS_SHA = sha("tests_ds_10mb_v1")
BATCH = "test_batch_57c"
ENV = "env_test_57c"
DS = "test_ds_10mb"

# 1) 甲乙 two test configs: 甲 faster & peak max 180 MB; 乙 slower & peak max 90 MB.
ab_rows = [
    row(BATCH, ENV, DS, DS_SHA, "plain", 10000000,
        "C", "test_jia_fast", "parallel_fixed", "4", "4", "", "formal",
        5, 0, "true", RUN5.replace("_", "_jia_"), "140", "100", "160", "150", "66.6667", "100.0", "180.0", "10.0"),
    row(BATCH, ENV, DS, DS_SHA, "plain", 10000000,
        "F", "test_yi_slow", "pandas_chunk", "", "", "50000", "formal",
        5, 0, "true", RUN5.replace("_", "_yi_"), "600", "500", "1000", "800", "12.5", "80.0", "90.0", "8.0"),
]
write_csv(FX / "rec_ab_summary.csv", ab_rows)

# 2) ties: two identical candidates (tie handling)
tie_a = row(BATCH, "env_test_ties", "test_ds_ties", sha("ties_ds"), "plain", 10000000,
            "B", "test_tie_a", "sync", "", "", "", "formal", 5, 0, "true",
            RUN5.replace("_", "_ta_"), "140", "100", "160", "150", "66.6667", "100.0", "180.0", "10.0")
tie_b = tie_a.replace("B,test_tie_a,sync", "C,test_tie_b,parallel_fixed").replace("_ta_", "_tb_")
write_csv(FX / "rec_ties_summary.csv", [tie_a, tie_b])

# 3) edge exclusions + one non-formal row
edge_rows = [
    row("b_edge", "env_edge", "ds_edge", sha("edge_ds"), "plain", 10000000,
        "C", "test_edge_ok", "parallel_fixed", "2", "2", "", "formal", 5, 0, "true",
        "ok_1|ok_2|ok_3|ok_4|ok_5", "140", "100", "160", "150", "66.6667", "100.0", "180.0", "10.0"),
    row("b_edge", "env_edge", "ds_edge", sha("edge_ds"), "plain", 10000000,
        "F", "test_edge_incomplete", "pandas_chunk", "", "", "50000", "formal", 3, 0, "false",
        "inc_1|inc_2|inc_3", "600", "500", "1000", "800", "12.5", "80.0", "90.0", "8.0"),
    row("b_edge", "env_edge", "ds_edge", sha("edge_ds"), "plain", 10000000,
        "F", "test_edge_failed", "pandas_chunk", "", "", "50000", "formal", 5, 1, "true",
        "fail_1|fail_2|fail_3|fail_4|fail_5", "600", "500", "1000", "800", "12.5", "80.0", "90.0", "8.0"),
    row("b_edge", "env_edge", "ds_edge", sha("edge_ds"), "plain", 10000000,
        "D", "test_edge_missing_peak", "py_stream", "1", "", "", "formal", 5, 0, "true",
        "mp_1|mp_2|mp_3|mp_4|mp_5", "100", "100", "120", "130", "76.92", "", "", ""),
    row("b_edge", "env_edge", "ds_edge", sha("edge_ds"), "plain", 10000000,
        "E", "test_edge_runmismatch", "pandas_full", "", "", "", "formal", 5, 0, "true",
        "rm_1|rm_2", "140", "100", "160", "150", "66.6667", "100.0", "180.0", "10.0"),
    row("b_edge", "env_edge", "ds_edge", sha("edge_ds"), "plain", 10000000,
        "A", "test_edge_pilot", "native", "", "", "", "pilot", 5, 0, "true",
        "pi_1|pi_2|pi_3|pi_4|pi_5", "140", "100", "160", "150", "66.6667", "100.0", "180.0", "10.0"),
]
write_csv(FX / "rec_edge_summary.csv", edge_rows)

# 4) snapshot of the sealed formal batch summary (for real-data recommendation test)
src = Path(r"D:\csvbench_work\formal_20261221\results\formal_20261221_a\summary.csv")
if src.exists():
    dst = FX / "formal_summary_snapshot.csv"
    shutil.copy2(src, dst)
    print("formal snapshot:", dst.stat().st_size, hashlib.sha256(dst.read_bytes()).hexdigest())

# 5) empty/no-formal summary generated as fixture too
write_csv(FX / "rec_no_formal_summary.csv", [
    row("b_pilot", "env_x", "ds_x", sha("ds_x"), "plain", 10000000,
        "E", "test_only_pilot", "pandas_full", "", "", "", "pilot", 5, 0, "true",
        "p1|p2|p3|p4|p5", "140", "100", "160", "150", "66.6667", "100.0", "180.0", "10.0")
])

for p in sorted(FX.glob("*.csv")):
    print(p.name, p.stat().st_size)
