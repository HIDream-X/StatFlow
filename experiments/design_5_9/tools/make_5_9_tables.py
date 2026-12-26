#!/usr/bin/env python3
"""Build human-readable tables for StatFlow 5.9 formal evidence from raw outputs."""
import csv, json, statistics
from pathlib import Path

WS = Path(__file__).resolve().parents[3]
EV = WS / "statflow" / "evidence_5_9" / "formal"
T = EV / "tables"
T.mkdir(parents=True, exist_ok=True)


def load(name):
    return json.loads((EV / name).read_text(encoding="utf-8"))


def wcsv(name, header, rows):
    with open(T / name, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def wmd(name, title, header, rows):
    lines = [f"# {title}", "", "| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        lines.append("| " + " | ".join("" if x is None else str(x).replace("|", "\\|") for x in r) + " |")
    (T / name).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


summary = load("summary.json")
comparisons = load("comparisons.json")
verification = load("verification.json")
budget = load("budget_probes.json")
meta = load("phase_meta.json")
raw = [json.loads(l) for l in (EV / "raw_runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
mem = [json.loads(l) for l in (EV / "memory_probes.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
trials = [json.loads(l) for l in (EV / "trial_probes.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
digests = [json.loads(l) for l in (EV / "stats_digests.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

# key statistics table: one per dataset from default_direct rep0 digest
key_rows = []
seen = set()
for x in digests:
    if x["dataset_id"] in seen or x["path"] != "default_direct":
        continue
    seen.add(x["dataset_id"])
    d = x["digest"]; f = d["flow"]; a = d["reliability_alpha"]
    desc = {v["column_id"]: v for v in d["descriptive"]}
    ms = d["multi_select"]["col03"]
    key_rows.append([
        x["dataset_id"], x["rows"], x["size_bytes"], f["total"], f["active"], f["excluded"], f["pending_review"],
        f"{a['alpha']:.9f}" if a.get("alpha") is not None else "", a.get("alpha_exact", ""), a["k"], a["n_in_file"], a["n_used"], a["n_excluded_missing"],
        desc["col07"]["n"], f"{desc['col07']['mean']:.6f}", f"{desc['col07']['sample_variance']:.6f}",
        desc["col07"]["q1"], desc["col07"]["median"], desc["col07"]["q3"],
        desc["col09"]["n"], f"{desc['col09']['mean']:.6f}", f"{desc['col09']['sample_variance']:.6f}",
        ms["valid_respondents_answered"], ms["total_selections"], len(d.get("warnings") or []),
    ])
key_header = ["dataset_id", "rows", "bytes", "flow_total", "flow_active", "excluded", "pending", "alpha", "alpha_exact", "alpha_k", "alpha_n_in_file", "alpha_n_used", "alpha_n_excl_missing",
              "col07_n", "col07_mean", "col07_var", "col07_q1", "col07_med", "col07_q3", "col09_n", "col09_mean", "col09_var", "multi_answered", "multi_total_selections", "warnings"]
wcsv("key_statistics.csv", key_header, key_rows)
wmd("key_statistics.md", "5.9 formal key sample/statistics (all 120 runs exact-equal within dataset)", key_header, key_rows)

# timing per dataset/path
tp_rows = []
for r in summary["rows"]:
    p = r["path_first_usable_ms"]; a = r["analysis_internal_ms"]; e = r["export_ms"] or {}
    tp_rows.append([r["dataset_id"], r["rows"], r["path"], r["engine"], r["n_valid"], r["checksum_equal"],
                    round(p["median"], 3), round(p["q1"], 3), round(p["q3"], 3), round(p["min"], 3), round(p["max"], 3),
                    round((r["recommend_ms"] or {}).get("median"), 3) if r["recommend_ms"] else None,
                    round(a["median"], 3), round(a["q1"], 3), round(a["q3"], 3),
                    round(r["trial_read_est_ms"]["median"], 3),
                    round(r["stats_est_ms"], 3) if r["stats_est_ms"] is not None else None,
                    round(e.get("median"), 3) if e else None,
                    r["memory"]["ws_sum_peak_MB_max"]])
tp_header = ["dataset_id", "rows", "path", "engine", "n_valid", "checksum_equal", "path_median_ms", "path_q1_ms", "path_q3_ms", "path_min_ms", "path_max_ms",
             "recommend_cmd_median_ms", "analysis_internal_median_ms", "analysis_internal_q1_ms", "analysis_internal_q3_ms",
             "trial_read_median_ms", "stats_est_signed_ms", "export_median_ms", "ws_sum_peak_MB_max"]
wcsv("timing_paths.csv", tp_header, tp_rows)
wmd("timing_paths.md", "5.9 formal timing per dataset/path (R=5; direct/exports not combined)", tp_header, tp_rows)

# comparisons
c_rows = []
for x in comparisons:
    c_rows.append([x["dataset_id"], x["rows"], round(x["median_default_ms"], 3), round(x["median_recommended_path_ms"], 3),
                   round(x["median_manual_fastest_ms"], 3), round(x["recommend_command_median_ms"], 3),
                   round(x["recommended_extra_vs_manual_ms"], 3), round(x["recommended_path_vs_manual_ratio"], 3),
                   x["fastest_qualified_control_engine"], round(x["fastest_qualified_control_median_ms"], 3),
                   round(x["recommended_extra_vs_fastest_qualified_ms"], 3), round(x["recommended_path_vs_fastest_qualified_ratio"], 3),
                   round(x["manual_b_vs_default_c_pct"], 2), x["recommended_path_slower_than_fastest_qualified"], x["checksum_equal"]])
c_header = ["dataset_id", "rows", "default_C_median_ms", "recommended_path_median_ms", "manual_B_median_ms", "recommend_cmd_median_ms",
            "recommended_extra_vs_B_ms", "recommended_vs_B_ratio", "fastest_of_C_B", "fastest_median_ms", "recommended_extra_vs_fastest_ms",
            "recommended_vs_fastest_ratio", "B_vs_C_pct", "recommended_slower_than_fastest", "checksum_equal"]
wcsv("comparisons.csv", c_header, c_rows)
wmd("comparisons.md", "5.9 formal comparisons (medians; fastest qualified = min of measured C and B per dataset)", c_header, c_rows)

# raw formal runs
rf = [r for r in raw if r["run_kind"] == "formal"]
rr_rows = []
for r in sorted(rf, key=lambda x: (x["dataset_id"], x["block"], x["order"])):
    rr_rows.append([r["dataset_id"], r["block"], r["order"], r["path"], r["engine_requested"],
                    (r["actual_engine"] or {}).get("config_id"), r["ok"], r["export_ok"],
                    round(r["reco_wall_ms"], 3) if r.get("reco_wall_ms") is not None else None,
                    round(r["path_wall_ms"], 3), round(r["analyze_wall_ms"], 3),
                    round(r["analyze_internal_ms"], 3) if r.get("analyze_internal_ms") is not None else None,
                    round(r["export_wall_ms"], 3) if r.get("export_wall_ms") is not None else None,
                    r["norm_results_sha256"], (r["result_sha256"] or "")[:16]])
rr_header = ["dataset_id", "block", "order_in_block", "path", "engine", "config_id", "ok", "export_ok", "recommend_wall_ms", "path_wall_ms",
             "analyze_wall_ms", "analysis_internal_ms", "export_wall_ms", "norm_results_sha256", "full_result_sha256_prefix16"]
wcsv("raw_formal_runs.csv", rr_header, rr_rows)

# verification summary
v_rows = []
for did, d in verification["datasets"].items():
    for path, p in d["paths"].items():
        v_rows.append([did, path, p.get("planned_repeats"), p.get("valid"), p.get("checks"), p.get("errors", 0),
                       len(d["errors"]), d.get("cross_path_equal"), p.get("sha256")])
vh = ["dataset_id", "path", "planned_repeats", "valid", "independent_checks", "path_errors", "dataset_errors", "cross_path_equal", "norm_results_sha256"]
wcsv("verification_summary.csv", vh, v_rows)
wmd("verification_summary.md", "5.9 formal verification summary (170 independent checks per dataset/path first rep; other 4 reps hash-equal)", vh, v_rows)

# memory summary (max of 2 formal probes per dataset/path)
m_rows = []
for ds in [x[0] for x in key_rows]:
    for path in ["default_direct", "recommend_then_execute", "manual_fastest"]:
        probes = [m for m in mem if m["dataset_id"] == ds and m["path"] == path and m["kind"].startswith("memory_probe")]
        best = max((p["path_ws_sum_peak_MB"] for p in probes if p["path_ws_sum_peak_MB"] is not None), default=None)
        # per-process max OS peak across probes/parts (not simultaneous)
        parts = [pt for p in probes for pt in p["parts"]]
        cli_peak = max((x["max_peak_ws_from_os_MB"] for pt in parts for x in pt["mem"]["per_pid"] if x["exe"].lower() == "statflowcli.exe"), default=None)
        py_peak = max((x["max_peak_ws_from_os_MB"] for pt in parts for x in pt["mem"]["per_pid"] if x["exe"].lower().startswith("python")), default=None)
        infra_peak = max((pt["mem"]["ws_sum_peak_including_infra_MB"] for pt in parts), default=None)
        ticks = [pt["mem"]["ticks"] for pt in parts]
        med_int = [pt["mem"]["median_tick_interval_ms"] for pt in parts if pt["mem"].get("median_tick_interval_ms") is not None]
        m_rows.append([ds, path, len(probes), round(best, 4) if best is not None else None,
                       round(cli_peak, 4) if cli_peak is not None else None, round(py_peak, 4) if py_peak is not None else None,
                       round(infra_peak, 4) if infra_peak is not None else None, min(ticks) if ticks else None, max(ticks) if ticks else None,
                       round(statistics.median(med_int), 3) if med_int else None])
mh = ["dataset_id", "path", "formal_probes", "ws_sum_peak_MB_max", "cli_os_peak_MB_not_simultaneous", "python_os_peak_MB_not_simultaneous", "ws_sum_peak_incl_infra_MB_max", "ticks_min", "ticks_max", "median_tick_interval_ms"]
wcsv("memory_summary.csv", mh, m_rows)
wmd("memory_summary.md", "5.9 formal working-set probes (separate from timing; sampled simultaneous tree sum; per-pid OS peaks not simultaneous)", mh, m_rows)

# trial summary
t_rows = []
for ds in [x[0] for x in key_rows]:
    for eng in ["B", "C", "F"]:
        probes = [t for t in trials if t["dataset_id"] == ds and t["engine_id"] == eng and t["kind"].startswith("trial_probe")]
        vals = sorted(t["timing"]["elapsed_ms"] for t in probes if t.get("ok") and t.get("timing"))
        wall = sorted(t["wall_ms"] for t in probes if t.get("ok"))
        t_rows.append([ds, eng, len(probes), round(statistics.median(vals), 3) if vals else None,
                       round(vals[0], 3) if vals else None, round(vals[-1], 3) if vals else None,
                       round(statistics.median(wall), 3) if wall else None])
th = ["dataset_id", "engine", "formal_probes", "trial_internal_median_ms", "min_ms", "max_ms", "trial_wall_median_ms"]
wcsv("trial_summary.csv", th, t_rows)
wmd("trial_summary.md", "5.9 formal read-only trial probes (separate from analyze; not in path_first_usable_ms)", th, t_rows)

# budget probes
b_rows = []
for b in budget:
    b_rows.append([b["tag"], b["rc"], b["status"], b["mode"], b["eligible_count"], b["excluded_count"], b["recommended"], b["recommended_engine"],
                   round(b["recommended_score"], 6) if b.get("recommended_score") is not None else None,
                   bool(b.get("no_candidate")), round(b["wall_ms"], 2)])
bh = ["tag", "rc", "status", "mode", "eligible_count", "excluded_count", "recommended", "recommended_engine", "recommended_score", "has_no_candidate", "wall_ms"]
wcsv("budget_probes.csv", bh, b_rows)
wmd("budget_probes.md", "5.9 formal recommendation budget probes (formal snapshot, not survey timing)", bh, b_rows)

# metadata summary
meta_small = {k: meta[k] for k in ("phase", "start_utc", "end_utc", "authorization_phrase_used", "formal_authorized", "warmup_blocks", "formal_blocks",
                                   "trial_warmup", "trial_repeats", "memory_warmup", "memory_repeats", "exe_sha256", "worker_sha256",
                                   "verification_gate", "verification_all_pass") if k in meta}
meta_small["environment_summary"] = {k: meta["environment"].get(k) for k in ("os", "cpu_name", "cpu_count_logical", "total_ram_MB", "avail_ram_MB_at_start", "python_version", "path_python_version", "pandas_version", "numpy_version", "cli_version_line")}
meta_small["startup_before_median_ms"] = meta["startup_baseline_before"]["summary"]["median"]
meta_small["startup_after_median_ms"] = meta["startup_baseline_after"]["summary"]["median"]
(T / "formal_meta_small.json").write_text(json.dumps(meta_small, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"tables": sorted(p.name for p in T.iterdir()), "formal_runs": len(rf), "key_datasets": len(key_rows)}, ensure_ascii=False))
