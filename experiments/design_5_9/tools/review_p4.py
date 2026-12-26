# -*- coding: utf-8 -*-
"""成员三 · P4 (StatFlow 5.9 问卷端到端验证) 独立复核脚本。

只读 P4 解压目录；不调用产品生成标准答案。
- 统计量：从 inputs/ CSV + 字典 + 复核日志用 Python 标准库独立重算，再与 formal/product_results/*_canonical.json.gz 对照。
- 计时/对照/预算/内存/试读：从 formal/ 原始 jsonl/json 独立重算，再与 tables/*.csv 对照。
- 预算探针：另用 P3 内嵌 StatFlowCli.exe 重跑 1/80/200 MB 与未知问卷 --budget-mb 1。
输出：review_p4_results.json
"""
import csv, gzip, hashlib, json, math, os, subprocess, sys, tempfile
from fractions import Fraction

P4 = os.environ.get("STATFLOW_P4",r"D:\csvbench_work\P4")
P3_CLI = os.environ.get("STATFLOW_P3_CLI",r"D:\csvbench_work\P3_CLI")
# P4 包内 inputs/ 实际未带 formal_summary_snapshot.csv；phase_meta 记录其 sha256=89ad8a2a…，与 P2 包内同名文件一致，这里用 P2 副本重跑
SNAP = os.environ.get("STATFLOW_SNAP",r"D:\csvbench_work\SNAP")
OUT = os.environ.get("STATFLOW_OUT",r"D:\csvbench_work\OUT")

TOL = 1e-9


def close(a, b, tol=TOL):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))


def q7(sorted_vals, p):
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    h = (n - 1) * p
    lo = int(math.floor(h))
    fr = h - lo
    if lo + 1 >= n:
        return float(sorted_vals[lo])
    return float(sorted_vals[lo] + fr * (sorted_vals[lo + 1] - sorted_vals[lo]))


def med7(vals):
    return q7(sorted(vals), 0.5)


def mean(vals):
    return sum(vals) / len(vals)


def svar(vals):
    n = len(vals)
    m = sum(vals) / n
    return sum((x - m) ** 2 for x in vals) / (n - 1)


def frac_svar(vals):
    n = len(vals)
    s = sum(vals)
    s2 = sum(x * x for x in vals)
    return Fraction(n * s2 - s * s, n * (n - 1))


# ---------------------------------------------------------------- hashes
def check_hashes():
    root = os.path.join(P4, "hashes", "SHA256SUMS.txt")
    ok = bad = miss = 0
    bad_list = []
    entries = []
    for line in open(root, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        h, rel = line.split(None, 1)
        rel = rel.lstrip("*").strip().replace("\\", "/")
        entries.append(rel)
        fp = os.path.join(P4, rel.replace("/", os.sep))
        if not os.path.exists(fp):
            miss += 1
            bad_list.append(("MISSING", rel))
            continue
        hh = hashlib.sha256(open(fp, "rb").read()).hexdigest()
        if hh.lower() == h.lower():
            ok += 1
        else:
            bad += 1
            bad_list.append(("BAD", rel))
    # all files in package except SHA256SUMS itself
    all_files = set()
    for dp, dn, fn in os.walk(P4):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), P4).replace("\\", "/")
            if rel == "hashes/SHA256SUMS.txt":
                continue
            all_files.add(rel)
    covered = set(entries)
    uncovered = sorted(all_files - covered)
    return {"entries": len(entries), "ok": ok, "bad": bad, "missing": miss,
            "bad_list": bad_list[:20], "uncovered_files": uncovered[:20],
            "uncovered_count": len(uncovered)}


# ---------------------------------------------------------------- stats
def read_dict():
    return json.load(open(os.path.join(P4, "inputs", "ai_survey_dict.json"), encoding="utf-8"))


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    header = rows[0]
    recs = []
    for r in rows[1:]:
        recs.append(dict(zip(header, r)))
    return header, recs


def excluded_ids():
    path = os.path.join(P4, "inputs", "review_log_exclude_0088.jsonl")
    ex = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        a = json.loads(line)
        if a["action"] == "exclude":
            ex.append(a["record_id"])
        elif a["action"] == "undo":
            if a["record_id"] in ex:
                ex.remove(a["record_id"])
    return ex


def load_records(ds, dct):
    """CSV 表头是中文列名；按字典 name 映射为 column_id。"""
    header, raw = read_csv(os.path.join(P4, "inputs", ds + ".csv"))
    pairs = [(c["column_id"], c["name"]) for c in dct["columns"]]
    missing = [n for _, n in pairs if n not in header]
    if missing:
        raise KeyError("header missing: %s" % missing)
    recs = [{cid: r.get(name, "") for cid, name in pairs} for r in raw]
    return header, recs


def compute_dataset(ds, dct):
    header, recs = load_records(ds, dct)
    cols = {c["column_id"]: c for c in dct["columns"]}
    idcol = dct.get("record_id_column", "col01")
    ids = [r[idcol] for r in recs]
    ex = excluded_ids()
    active = [r for r in recs if r[idcol] not in ex]

    # screening rules
    hits = {}
    for rule in dct["screening_rules"]:
        cid = rule["column_id"]
        assert rule["op"] == "lt"
        val = rule["value"]
        hit = []
        for r in recs:
            raw = r.get(cid, "")
            if raw == "":
                continue  # when_missing not_applicable
            if float(raw) < val:
                hit.append(r[idcol])
        hits[rule["rule_id"]] = hit
    distinct_hits = sorted(set(x for v in hits.values() for x in v))
    pending = [x for x in distinct_hits if x not in ex]

    # value state col07 (skip rule: col06 == '1' & col07 blank)
    vs07 = {"answered": 0, "missing": 0, "skipped": 0, "zero": 0}
    for r in active:
        v = r.get("col07", "")
        if v == "":
            if r.get("col06", "") == "1":
                vs07["skipped"] += 1
            else:
                vs07["missing"] += 1
        else:
            vs07["answered"] += 1
            if float(v) == 0:
                vs07["zero"] += 1

    # descriptive col07 / col09
    desc = {}
    for cid in ("col07", "col09"):
        vals = [int(r[cid]) for r in active if r.get(cid, "") != ""]
        sv = sorted(vals)
        desc[cid] = {
            "n": len(vals), "sum": sum(vals), "mean": mean(vals),
            "sample_variance": svar(vals), "min": min(vals), "max": max(vals),
            "q1": q7(sv, 0.25), "median": q7(sv, 0.5), "q3": q7(sv, 0.75),
        }

    # multi col03
    opts = cols["col03"]["options"]
    opt_counts = {o: 0 for o in opts}
    ans = 0
    total_sel = 0
    unknown = 0
    for r in active:
        v = r.get("col03", "")
        if v == "":
            continue
        ans += 1
        toks = v.split("|")
        total_sel += len(toks)
        for t in toks:
            if t in opt_counts:
                opt_counts[t] += 1
            else:
                unknown += 1

    # alpha: items col04, col05(reverse 6-raw), col06, complete cases in active
    items = [("col04", False), ("col05", True), ("col06", False)]
    rows = []
    n_excl_missing = 0
    for r in active:
        raw = [r.get(c, "") for c, _ in items]
        if any(x == "" for x in raw):
            n_excl_missing += 1
            continue
        row = []
        for (c, rev), x in zip(items, raw):
            v = int(x)
            if rev:
                v = 6 - v
            row.append(v)
        rows.append(row)
    k = len(items)
    n_used = len(rows)
    item_vars = [frac_svar([row[i] for row in rows]) for i in range(k)]
    totals = [sum(row) for row in rows]
    tot_var = frac_svar(totals)
    alpha_f = Fraction(k, k - 1) * (1 - sum(item_vars) / tot_var)
    alpha = float(alpha_f)
    deleted = {}
    for drop in range(k):
        keep = [i for i in range(k) if i != drop]
        iv = [frac_svar([row[i] for row in rows]) for i in keep]
        tv = frac_svar([sum(row[i] for i in keep) for row in rows])
        deleted["drop_" + items[drop][0]] = float(Fraction(k - 1, k - 2) * (1 - sum(iv) / tv)) if k > 2 else None

    return {
        "dataset_id": ds, "rows": len(recs), "size_bytes": os.path.getsize(os.path.join(P4, "inputs", ds + ".csv")),
        "input_sha256": hashlib.sha256(open(os.path.join(P4, "inputs", ds + ".csv"), "rb").read()).hexdigest(),
        "flow": {"total": len(recs), "active": len(active), "excluded": len(ex), "pending_review": len(pending),
                 "excluded_ids": ex, "pending_ids": pending, "hit_records_distinct": distinct_hits},
        "rule_hits": hits,
        "value_state_col07": vs07,
        "descriptive": desc,
        "multi": {"answered": ans, "total_selections": total_sel, "option_counts": opt_counts, "unknown": unknown},
        "alpha": {"k": k, "n_in_file": len(active), "n_used": n_used, "n_excluded_missing": n_excl_missing,
                  "alpha": alpha, "alpha_exact": f"{alpha_f.numerator}/{alpha_f.denominator}",
                  "deleted_item_alpha": deleted},
    }


def check_stats():
    dct = read_dict()
    datasets = sorted(f[:-4] for f in os.listdir(os.path.join(P4, "inputs")) if f.startswith("survey_") and f.endswith(".csv"))
    out = {"datasets": {}, "diffs": [], "summary": {}}
    for ds in datasets:
        mine = compute_dataset(ds, dct)
        can = json.load(gzip.open(os.path.join(P4, "formal", "product_results", ds + "_canonical.json.gz"), "rt", encoding="utf-8"))
        res = can["results"]
        diffs = []

        def cmp(label, a, b, tol=TOL):
            if isinstance(b, (int, float)) and not isinstance(b, bool) and isinstance(a, (int, float)):
                if not close(a, b, tol):
                    diffs.append({"dataset": ds, "field": label, "mine": a, "product": b})
            elif a != b:
                diffs.append({"dataset": ds, "field": label, "mine": a, "product": b})

        f = res["sample_flow"]
        for kk in ("total", "active", "excluded", "pending_review"):
            cmp("flow." + kk, mine["flow"][kk], f[kk])
        cmp("flow.excluded_ids", mine["flow"]["excluded_ids"], f.get("excluded_ids"))
        # active_ids exact
        prod_active = [i for i in f.get("active_ids", [])]
        _, recs = load_records(ds, dct)
        idcol = dct.get("record_id_column", "col01")
        my_active_ids = [r[idcol] for r in recs if r[idcol] not in mine["flow"]["excluded_ids"]]
        cmp("flow.active_ids", my_active_ids, prod_active)

        scr = res["screening"]
        for rid, lst in mine["rule_hits"].items():
            cmp("screening.rule_hits." + rid, lst, scr["rule_hits"].get(rid))
        cmp("screening.hit_records_distinct", mine["flow"]["hit_records_distinct"], scr.get("hit_records_distinct"))
        cmp("screening.pending_review_count", mine["flow"]["pending_review"], scr.get("pending_review_count"))
        cmp("screening.review_state.pending_ids", mine["flow"]["pending_ids"], scr.get("review_state", {}).get("pending_ids"))
        cmp("screening.review_state.excluded_ids", mine["flow"]["excluded_ids"], scr.get("review_state", {}).get("excluded_ids"))

        vs = res["value_state_counts"]["col07"]
        cmp("value_state.col07.answered", mine["value_state_col07"]["answered"], vs["answered"])
        cmp("value_state.col07.missing", mine["value_state_col07"]["missing"], vs["missing"])
        cmp("value_state.col07.skipped", mine["value_state_col07"]["skipped"], vs["skipped"])
        cmp("value_state.col07.zero", mine["value_state_col07"]["zero"], vs.get("zero_within_answered"))

        pdesc = {d["column_id"]: d for d in res["descriptive"]}
        for cid in ("col07", "col09"):
            m = mine["descriptive"][cid]
            p = pdesc[cid]
            for fld in ("n", "sum", "mean", "sample_variance", "min", "max", "q1", "median", "q3"):
                cmp(f"descriptive.{cid}.{fld}", m[fld], p[fld])

        mm = res["coding"]["multi_select"]["col03"]
        cmp("multi.answered", mine["multi"]["answered"], mm["valid_respondents_answered"])
        cmp("multi.total_selections", mine["multi"]["total_selections"], mm["total_selections"])
        cmp("multi.unknown", mine["multi"]["unknown"], mm["unknown_tokens_selected"])
        for o in mine["multi"]["option_counts"]:
            cmp("multi.option." + o, mine["multi"]["option_counts"][o], mm["options"][o]["selected_by"])

        al = res["reliability_alpha"]
        cmp("alpha.k", mine["alpha"]["k"], al["k"])
        cmp("alpha.n_in_file", mine["alpha"]["n_in_file"], al["n_in_file"])
        cmp("alpha.n_used", mine["alpha"]["n_used"], al["n_used"])
        cmp("alpha.n_excluded_missing", mine["alpha"]["n_excluded_missing"], al["n_excluded_missing"])
        cmp("alpha.alpha", mine["alpha"]["alpha"], al["alpha"])
        cmp("alpha.alpha_exact", mine["alpha"]["alpha_exact"], al.get("alpha_exact"))
        for dk, dv in mine["alpha"]["deleted_item_alpha"].items():
            cmp("alpha." + dk, dv, al.get("deleted_item_alpha", {}).get(dk))

        out["datasets"][ds] = {"rows": mine["rows"], "bytes": mine["size_bytes"], "sha256": mine["input_sha256"],
                               "flow": {k: mine["flow"][k] for k in ("total", "active", "excluded", "pending_review")},
                               "alpha": mine["alpha"]["alpha"], "alpha_exact": mine["alpha"]["alpha_exact"],
                               "n_used": mine["alpha"]["n_used"], "diffs": len(diffs)}
        out["diffs"].extend(diffs)
        out["summary"][ds] = mine
    return out


# ---------------------------------------------------------------- timing
def load_tables():
    t = {}
    for name in ("timing_paths", "comparisons", "memory_summary", "trial_summary", "budget_probes", "verification_summary"):
        with open(os.path.join(P4, "formal", "tables", name + ".csv"), encoding="utf-8-sig", newline="") as f:
            t[name] = list(csv.DictReader(f))
    return t


def check_timing(tables):
    runs = [json.loads(l) for l in open(os.path.join(P4, "formal", "raw_runs.jsonl"), encoding="utf-8") if l.strip()]
    formal = [r for r in runs if r["run_kind"] == "formal"]
    warm = [r for r in runs if r["run_kind"] == "warmup"]
    diffs = []
    groups = {}
    for r in formal:
        groups.setdefault((r["dataset_id"], r["path"]), []).append(r)
    prod = {(row["dataset_id"], row["path"]): row for row in tables["timing_paths"]}
    med = {}
    for (ds, path), rs in sorted(groups.items()):
        m = {"n": len(rs),
             "path": med7([r["path_wall_ms"] for r in rs]),
             "q1": q7(sorted(r["path_wall_ms"] for r in rs), 0.25),
             "q3": q7(sorted(r["path_wall_ms"] for r in rs), 0.75),
             "min": min(r["path_wall_ms"] for r in rs), "max": max(r["path_wall_ms"] for r in rs),
             "internal": med7([r["analyze_internal_ms"] for r in rs]),
             "export": med7([r["export_wall_ms"] for r in rs]),
             "reco": med7([r["reco_wall_ms"] for r in rs]) if path == "recommend_then_execute" else None}
        med[(ds, path)] = m
        p = prod.get((ds, path))
        if not p:
            diffs.append({"dataset": ds, "path": path, "field": "row_missing"})
            continue
        for fld, col in (("path", "path_median_ms"), ("q1", "path_q1_ms"), ("q3", "path_q3_ms"),
                         ("min", "path_min_ms"), ("max", "path_max_ms"), ("internal", "analysis_internal_median_ms"),
                         ("export", "export_median_ms")):
            if not close(m[fld], float(p[col]), 6e-4):
                diffs.append({"dataset": ds, "path": path, "field": col, "mine": m[fld], "table": float(p[col])})
        if path == "recommend_then_execute" and not close(m["reco"], float(p["recommend_cmd_median_ms"]), 6e-4):
            diffs.append({"dataset": ds, "path": path, "field": "recommend_cmd_median_ms", "mine": m["reco"], "table": float(p["recommend_cmd_median_ms"])})
        if int(p["n_valid"]) != len(rs):
            diffs.append({"dataset": ds, "path": path, "field": "n_valid", "mine": len(rs), "table": p["n_valid"]})

    # comparisons
    comps = {}
    for ds in sorted(set(k[0] for k in med)):
        C = med[(ds, "default_direct")]["path"]
        R = med[(ds, "recommend_then_execute")]["path"]
        B = med[(ds, "manual_fastest")]["path"]
        reco = med[(ds, "recommend_then_execute")]["reco"]
        fastest_engine = "C" if C <= B else "B"
        fastest = min(C, B)
        comps[ds] = {"C": C, "R": R, "B": B, "reco": reco, "fastest_engine": fastest_engine, "fastest": fastest,
                     "extra_vs_B": R - B, "ratio_vs_B": R / B,
                     "extra_vs_fastest": R - fastest, "ratio_vs_fastest": R / fastest,
                     "B_vs_C_pct": (B - C) / C * 100.0}
    ctab = {row["dataset_id"]: row for row in tables["comparisons"]}
    for ds, c in comps.items():
        row = ctab.get(ds)
        if not row:
            diffs.append({"dataset": ds, "field": "comparisons_row_missing"})
            continue
        for fld, col, tol in (("C", "default_C_median_ms", 1e-3), ("R", "recommended_path_median_ms", 1e-3),
                              ("B", "manual_B_median_ms", 1e-3), ("reco", "recommend_cmd_median_ms", 1e-3),
                              ("extra_vs_B", "recommended_extra_vs_B_ms", 2e-3), ("ratio_vs_B", "recommended_vs_B_ratio", 2e-3),
                              ("fastest", "fastest_median_ms", 1e-3), ("extra_vs_fastest", "recommended_extra_vs_fastest_ms", 2e-3),
                              ("ratio_vs_fastest", "recommended_vs_fastest_ratio", 2e-3), ("B_vs_C_pct", "B_vs_C_pct", 5e-3)):
            if not close(c[fld], float(row[col]), tol):
                diffs.append({"dataset": ds, "field": "comparisons." + col, "mine": c[fld], "table": float(row[col])})
        if c["fastest_engine"] != row["fastest_of_C_B"]:
            diffs.append({"dataset": ds, "field": "fastest_of_C_B", "mine": c["fastest_engine"], "table": row["fastest_of_C_B"]})

    # run-level checks
    rc = {"formal": len(formal), "warmup": len(warm), "ok_all": all(r["ok"] for r in formal),
          "analyze_rc0": all(r["analyze_rc"] == 0 for r in formal), "export_ok": all(r["export_ok"] and r["export_rc"] == 0 for r in formal),
          "per_group_n": sorted(set(len(v) for v in groups.values())),
          "engine_ok": True, "reco_advice_ok": True, "reco_fields": [], "path_sum_max_abs_diff": 0.0,
          "norm_hash_equal_per_dataset": {}, "norm_hash_vs_verification": True}
    ver = json.load(open(os.path.join(P4, "formal", "verification.json"), encoding="utf-8"))
    for r in formal:
        eng = r["actual_engine"]["engine_id"]
        want = {"default_direct": "C", "recommend_then_execute": "F", "manual_fastest": "B"}[r["path"]]
        if eng != want or r["engine_requested"] != want:
            rc["engine_ok"] = False
            rc["reco_fields"].append({"dataset": r["dataset_id"], "path": r["path"], "engine": eng, "want": want})
        if r["path"] == "recommend_then_execute":
            chk = r["reco_checks"] or {}
            if not (chk.get("advice_ok") is True and chk.get("mode") == "unknown_survey_estimate_only" and chk.get("estimated") is True
                    and chk.get("suggested_engine") == "F" and chk.get("recommended") is None and chk.get("is_formal_recommendation") is False):
                rc["reco_advice_ok"] = False
                rc["reco_fields"].append({"dataset": r["dataset_id"], "reco_checks": chk})
            diff = abs(r["path_wall_ms"] - (r["reco_wall_ms"] + r["analyze_wall_ms"]))
            rc["path_sum_max_abs_diff"] = max(rc["path_sum_max_abs_diff"], diff)
    # norm hashes
    for ds in sorted(set(r["dataset_id"] for r in formal)):
        rs = [r for r in formal if r["dataset_id"] == ds]
        hs = set(r["norm_results_sha256"] for r in rs)
        rc["norm_hash_equal_per_dataset"][ds] = (len(hs) == 1 and len(rs) == 15)
        vsha = ver["datasets"][ds]["cross_path_sha256"]
        if hs != {vsha}:
            rc["norm_hash_vs_verification"] = False
    return {"medians": {f"{k[0]}|{k[1]}": v for k, v in med.items()}, "comparisons": comps, "diffs": diffs, "runs": rc}


# ---------------------------------------------------------------- probes
def check_budget(tables):
    snap = SNAP
    bp = json.load(open(os.path.join(P4, "formal", "budget_probes.json"), encoding="utf-8"))
    bpmap = {x["tag"]: x for x in bp}
    res = {"cli": {}, "diffs": [], "snapshot": {"in_package": os.path.exists(os.path.join(P4, "inputs", "formal_summary_snapshot.csv")), "used": snap, "sha256": hashlib.sha256(open(snap, "rb").read()).hexdigest()}}
    tmp = tempfile.mkdtemp(prefix="p4_budget_")
    cases = [("budget_1MB_fail", ["--budget-mb", "1"]), ("budget_80MB_boundary", ["--budget-mb", "80"]),
             ("budget_200MB_default", ["--budget-mb", "200"])]
    for tag, extra in cases:
        out = os.path.join(tmp, tag + ".json")
        cmd = [P3_CLI, "recommend", "--summary", snap, "--priority", "balanced", "--weights", "50,30,20",
               "--dataset-id", "plain_10mb_300000_20261220", "--out", out, "--request-id", "m3_" + tag] + extra
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        d = json.load(open(out, encoding="utf-8"))
        rec = d.get("recommended") or {}
        mine = {"rc": p.returncode, "status": d.get("status"), "mode": d.get("mode"),
                "eligible": d.get("eligible_count"), "excluded": d.get("excluded_count"),
                "recommended": rec.get("config_id"), "engine": rec.get("engine_id"), "score": rec.get("score"),
                "no_candidate": bool(d.get("no_candidate"))}
        res["cli"][tag] = mine
        ref = bpmap[tag]
        for fld, val in (("rc", mine["rc"]), ("status", mine["status"]), ("mode", mine["mode"]),
                         ("eligible_count", mine["eligible"]), ("excluded_count", mine["excluded"]),
                         ("recommended", mine["recommended"]), ("recommended_engine", mine["engine"]),
                         ("recommended_score", mine["score"])):
            rv = ref.get(fld)
            if isinstance(rv, (int, float)) and not isinstance(rv, bool) and isinstance(val, (int, float)):
                if not close(val, rv, 1e-6):
                    res["diffs"].append({"tag": tag, "field": fld, "mine": val, "ref": rv})
            elif val != rv:
                res["diffs"].append({"tag": tag, "field": fld, "mine": val, "ref": rv})
        if mine["no_candidate"] != bool(ref.get("no_candidate")):
            res["diffs"].append({"tag": tag, "field": "no_candidate", "mine": mine["no_candidate"], "ref": ref.get("no_candidate")})
        # table row compare
        for row in tables["budget_probes"]:
            if row["tag"] == tag:
                for fld, col in (("rc", "rc"), ("status", "status"), ("mode", "mode"), ("eligible", "eligible_count"),
                                 ("excluded", "excluded_count"), ("recommended", "recommended"),
                                 ("engine", "recommended_engine"), ("score", "recommended_score")):
                    rv = row[col]
                    if rv == "":
                        rv = None
                    if fld in ("eligible", "excluded", "rc"):
                        rv = int(rv)
                    elif fld == "score" and rv is not None:
                        rv = float(rv)
                    if fld == "score":
                        if not close(mine[fld], rv, 1e-6):
                            res["diffs"].append({"tag": tag, "field": "table." + col, "mine": mine[fld], "ref": rv})
                    elif mine[fld] != rv:
                        res["diffs"].append({"tag": tag, "field": "table." + col, "mine": mine[fld], "ref": rv})
    # unknown survey with budget 1 MB
    out = os.path.join(tmp, "unknown.json")
    cmd = [P3_CLI, "recommend", "--summary", snap, "--input", os.path.join(P4, "inputs", "survey_main_500.csv"),
           "--budget-mb", "1", "--priority", "balanced", "--weights", "50,30,20",
           "--out", out, "--request-id", "m3_unknown_b1"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    d = json.load(open(out, encoding="utf-8"))
    res["unknown_budget1"] = {"rc": p.returncode, "status": d.get("status"), "mode": d.get("mode"),
                              "estimated": d.get("estimated"), "suggested_engine": d.get("suggested_engine"),
                              "recommended": d.get("recommended"), "is_formal": d.get("is_formal_recommendation"),
                              "no_candidate": bool(d.get("no_candidate"))}
    return res


def check_memory(tables):
    rows = [json.loads(l) for l in open(os.path.join(P4, "formal", "memory_probes.jsonl"), encoding="utf-8") if l.strip()]
    formal = [r for r in rows if r["kind"].startswith("memory_probe")]
    g = {}
    for r in formal:
        g.setdefault((r["dataset_id"], r["path"]), []).append(r)
    t = {(r["dataset_id"], r["path"]): r for r in tables["memory_summary"]}
    diffs = []
    for (ds, path), rs in g.items():
        mx = max(r["path_ws_sum_peak_MB"] for r in rs)
        row = t.get((ds, path))
        if not row:
            diffs.append({"dataset": ds, "path": path, "field": "row_missing"})
            continue
        if not close(mx, float(row["ws_sum_peak_MB_max"]), 1e-6):
            diffs.append({"dataset": ds, "path": path, "field": "ws_sum_peak_MB_max", "mine": mx, "table": float(row["ws_sum_peak_MB_max"])})
        if int(row["formal_probes"]) != len(rs):
            diffs.append({"dataset": ds, "path": path, "field": "formal_probes", "mine": len(rs), "table": row["formal_probes"]})
    return {"formal_probes": len(formal), "all_ok": all(r["all_ok"] for r in formal), "diffs": diffs,
            "ws_max_by_path": {f"{k[0]}|{k[1]}": max(r["path_ws_sum_peak_MB"] for r in v) for k, v in sorted(g.items())}}


def check_trial(tables):
    rows = [json.loads(l) for l in open(os.path.join(P4, "formal", "trial_probes.jsonl"), encoding="utf-8") if l.strip()]
    formal = [r for r in rows if r["kind"].startswith("trial_probe")]
    g = {}
    for r in formal:
        g.setdefault((r["dataset_id"], r["engine_id"]), []).append(r)
    t = {(r["dataset_id"], r["engine"]): r for r in tables["trial_summary"]}
    diffs = []
    for (ds, eng), rs in g.items():
        row = t.get((ds, eng))
        if not row:
            diffs.append({"dataset": ds, "engine": eng, "field": "row_missing"})
            continue
        el = med7([r["timing"]["elapsed_ms"] for r in rs])
        wl = med7([r["wall_ms"] for r in rs])
        if not close(el, float(row["trial_internal_median_ms"]), 2e-3):
            diffs.append({"dataset": ds, "engine": eng, "field": "trial_internal_median_ms", "mine": el, "table": float(row["trial_internal_median_ms"])})
        if not close(wl, float(row["trial_wall_median_ms"]), 2e-3):
            diffs.append({"dataset": ds, "engine": eng, "field": "trial_wall_median_ms", "mine": wl, "table": float(row["trial_wall_median_ms"])})
    return {"formal_probes": len(formal), "all_ok": all(r["ok"] for r in formal), "diffs": diffs}


def check_verification(tables):
    v = json.load(open(os.path.join(P4, "formal", "verification.json"), encoding="utf-8"))
    total_checks = 0
    bad = []
    for ds, d in v["datasets"].items():
        if not d.get("pass") or not d.get("cross_path_equal") or d.get("errors"):
            bad.append({"dataset": ds, "pass": d.get("pass"), "errors": d.get("errors")})
        for path, p in d["paths"].items():
            total_checks += p.get("checks", 0)
            if p.get("valid") != 5 or p.get("checks") != 170 or not p.get("planned_repeats") == 5:
                bad.append({"dataset": ds, "path": path, "valid": p.get("valid"), "checks": p.get("checks")})
    rows = tables["verification_summary"]
    rows_ok = all(r["valid"] == "5" and r["independent_checks"] == "170" and r["path_errors"] == "0" and r["dataset_errors"] == "0" and r["cross_path_equal"] == "True" for r in rows)
    return {"datasets": len(v["datasets"]), "paths_per_dataset": 3, "rows_in_table": len(rows), "total_checks": total_checks,
            "all_datasets_pass": v.get("all_datasets_pass"), "budget_checks_pass": v.get("budget_checks_pass"),
            "all_pass": v.get("all_pass"), "bad": bad, "table_all_ok": rows_ok,
            "budget_checks": v.get("budget_checks")}


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tables = load_tables()
    out = {"p4_root": P4}
    out["hashes"] = check_hashes()
    print("hashes:", {k: out["hashes"][k] for k in ("entries", "ok", "bad", "missing", "uncovered_count")})
    out["stats"] = check_stats()
    print("stats diffs:", len(out["stats"]["diffs"]))
    for d in out["stats"]["diffs"][:10]:
        print("  ", d)
    out["timing"] = check_timing(tables)
    print("timing diffs:", len(out["timing"]["diffs"]), "runs:", {k: out["timing"]["runs"][k] for k in ("formal", "warmup", "ok_all", "analyze_rc0", "export_ok", "engine_ok", "reco_advice_ok", "path_sum_max_abs_diff")})
    for d in out["timing"]["diffs"][:10]:
        print("  ", d)
    out["budget"] = check_budget(tables)
    print("budget diffs:", len(out["budget"]["diffs"]), "unknown:", out["budget"]["unknown_budget1"])
    for d in out["budget"]["diffs"][:10]:
        print("  ", d)
    out["memory"] = check_memory(tables)
    print("memory probes:", out["memory"]["formal_probes"], "all_ok", out["memory"]["all_ok"], "diffs", len(out["memory"]["diffs"]))
    out["trial"] = check_trial(tables)
    print("trial probes:", out["trial"]["formal_probes"], "all_ok", out["trial"]["all_ok"], "diffs", len(out["trial"]["diffs"]))
    out["verification"] = check_verification(tables)
    print("verification:", {k: out["verification"][k] for k in ("datasets", "rows_in_table", "total_checks", "all_pass", "budget_checks_pass", "table_all_ok", "bad")})
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("written", OUT)


if __name__ == "__main__":
    main()
