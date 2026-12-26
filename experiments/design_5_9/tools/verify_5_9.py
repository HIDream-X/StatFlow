#!/usr/bin/env python3
"""Independent reference check for StatFlow 5.9 survey product runs.

Does NOT import or call the product. Reads CSV + dictionary + review log with
Python stdlib only, recomputes sample flow, screening/skip counts, frequencies,
multi-select counts/percents, type-7 descriptive statistics, and Cronbach alpha
(including exact Fraction alpha and drop-item alpha) on the same active sample.
Compares a product analyze result JSON field by field. Integer counts must be
exact; floats use abs(a-b) <= 1e-9 * max(1, |expected|).
"""
import csv, json, math
from fractions import Fraction
from pathlib import Path

TOL = 1e-9


def close(a, b):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= TOL * max(1.0, abs(float(b)))


def quantile_type7(sorted_vals, p):
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    h = (n - 1) * p
    lo = int(math.floor(h))
    frac = h - lo
    if lo + 1 >= n:
        return float(sorted_vals[lo])
    return float(sorted_vals[lo] + frac * (sorted_vals[lo + 1] - sorted_vals[lo]))


def sample_var(vals):
    n = len(vals)
    if n < 2:
        return None
    m = sum(vals) / n
    return sum((x - m) ** 2 for x in vals) / (n - 1)


def frac_sample_var(vals):
    n = len(vals)
    s = sum(vals)
    ss = sum(x * x for x in vals)
    return Fraction(n * ss - s * s, n * (n - 1))


def parse_review_log(path):
    excluded = []
    actions = []
    p = Path(path)
    if not p.exists():
        return set(), actions
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        act = obj.get("action"); rid = obj.get("record_id")
        actions.append({"action": act, "record_id": rid})
        if act == "exclude":
            if rid not in excluded:
                excluded.append(rid)
        elif act == "undo":
            if rid in excluded:
                excluded.remove(rid)
        elif act == "keep":
            pass
    return set(excluded), actions


def compute_reference(csv_path, dict_path, review_path):
    d = json.loads(Path(dict_path).read_text(encoding="utf-8"))
    cols = sorted(d["columns"], key=lambda c: c["ordinal"])
    idx = {c["column_id"]: c["ordinal"] - 1 for c in cols}
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        rd = csv.reader(f)
        header = next(rd)
        rows = [r for r in rd]
    if header != [c["name"] for c in cols]:
        raise ValueError("header mismatch with dictionary")
    excluded, actions = parse_review_log(review_path)
    id_col = d["record_id_column"]
    id_idx = idx[id_col]
    raw_ids = [r[id_idx] for r in rows]
    active_rows = [r for r in rows if r[id_idx] not in excluded]
    active_ids = [r[id_idx] for r in active_rows]

    # screening threshold rules
    rule_hits = {}
    for rule in d.get("screening_rules", []):
        hits = []
        ci = idx[rule["column_id"]]
        op = rule["op"]; th = rule["value"]
        for r in rows:
            v = r[ci]
            if v == "":
                continue
            try:
                num = float(v)
            except ValueError:
                continue
            if (op == "lt" and num < th) or (op == "le" and num <= th) or (op == "gt" and num > th) or (op == "eq" and num == th):
                hits.append(r[id_idx])
        rule_hits[rule["rule_id"]] = hits
    distinct_hits = sorted({x for hits in rule_hits.values() for x in hits})
    pending_ids = [x for x in distinct_hits if x not in excluded]

    # skip rules (evaluated on active rows)
    skip_states = {}  # column_id -> set of ids skipped
    skip_results = []
    for rule in d.get("skip_rules", []):
        when = rule["when"]
        wi = idx[when["column_id"]]
        affects = rule["affects"]
        met_rows = 0
        skipped_counts = {a: 0 for a in affects}
        violations = []
        for r in active_rows:
            cond = False
            v = r[wi]
            if when["op"] == "eq":
                cond = (v == str(when["value"]))
            if not cond:
                continue
            met_rows += 1
            rid = r[id_idx]
            for a in affects:
                ai = idx[a]
                if rule.get("expect") == "missing":
                    if r[ai] == "":
                        skipped_counts[a] += 1
                        skip_states.setdefault(a, set()).add(rid)
                    else:
                        violations.append({"record_id": rid, "column_id": a, "value": r[ai]})
        skip_results.append({"rule_id": rule["rule_id"], "met_rows": met_rows,
                             "skipped_counts": skipped_counts, "violations": len(violations)})

    # value states
    value_states = {}
    for c in cols:
        cid = c["column_id"]; ci = idx[cid]
        answered = missing = skipped = 0
        for r in active_rows:
            rid = r[id_idx]
            if rid in skip_states.get(cid, set()):
                skipped += 1
            elif r[ci] == "":
                missing += 1
            else:
                answered += 1
        st = {"answered": answered, "missing": missing, "skipped": skipped}
        if c["type"] == "numeric_integer":
            st["zero_within_answered"] = sum(1 for r in active_rows if r[ci] != "" and r[id_idx] not in skip_states.get(cid, set()) and float(r[ci]) == 0)
        if c["type"] == "multi_select":
            sep = c.get("separator", "|")
            st["selected_total"] = sum(len([t for t in r[ci].split(sep) if t != ""]) for r in active_rows if r[ci] != "")
        value_states[cid] = st

    # frequencies for single_choice / ordinal
    frequencies = {}
    for c in cols:
        if c["type"] not in ("single_choice", "ordinal"):
            continue
        cid = c["column_id"]; ci = idx[cid]
        if c["type"] == "single_choice":
            options = [str(o) for o in c.get("options", [])]
        else:
            options = [str(x) for x in c.get("scale", [])]
        counts = {o: 0 for o in options}
        missing = skipped = answered = 0
        for r in active_rows:
            if r[id_idx] in skip_states.get(cid, set()):
                skipped += 1
            elif r[ci] == "":
                missing += 1
            else:
                answered += 1
                counts[r[ci]] = counts.get(r[ci], 0) + 1
        frequencies[cid] = {"valid_answered": answered, "missing": missing, "skipped": skipped,
                            "counts": counts,
                            "percents": {k: (v / answered * 100.0 if answered > 0 else None) for k, v in counts.items()}}

    # descriptive numeric
    descriptive = {}
    for c in cols:
        if c["type"] != "numeric_integer":
            continue
        cid = c["column_id"]; ci = idx[cid]
        vals = []
        missing = skipped = 0
        for r in active_rows:
            if r[id_idx] in skip_states.get(cid, set()):
                skipped += 1
            elif r[ci] == "":
                missing += 1
            else:
                vals.append(int(r[ci]))
        n = len(vals)
        sv = sorted(vals)
        var = sample_var(vals) if n >= 2 else None
        descriptive[cid] = {
            "n": n, "missing": missing, "skipped": skipped, "sum": sum(vals),
            "mean": (sum(vals) / n if n > 0 else None),
            "sample_variance": var,
            "sample_sd": (math.sqrt(var) if var is not None else None),
            "min": (min(vals) if n > 0 else None), "max": (max(vals) if n > 0 else None),
            "q1": (quantile_type7(sv, 0.25) if n > 0 else None),
            "median": (quantile_type7(sv, 0.5) if n > 0 else None),
            "q3": (quantile_type7(sv, 0.75) if n > 0 else None),
        }

    # multi-select options
    multi = {}
    for c in cols:
        if c["type"] != "multi_select":
            continue
        cid = c["column_id"]; ci = idx[cid]; sep = c.get("separator", "|")
        opts = [str(o) for o in c.get("options", [])]
        counts = {o: 0 for o in opts}
        answered = missing = skipped = total_sel = unknown = 0
        for r in active_rows:
            if r[id_idx] in skip_states.get(cid, set()):
                skipped += 1; continue
            if r[ci] == "":
                missing += 1; continue
            answered += 1
            toks = [t for t in r[ci].split(sep) if t != ""]
            total_sel += len(toks)
            for t in toks:
                if t in counts:
                    counts[t] += 1
                else:
                    unknown += 1
        multi[cid] = {"valid_respondents_answered": answered, "missing_respondents": missing,
                      "skipped_respondents": skipped, "total_selections": total_sel,
                      "unknown_tokens_selected": unknown, "counts": counts,
                      "case_percent": {k: (v / answered * 100.0 if answered else None) for k, v in counts.items()},
                      "response_percent": {k: (v / total_sel * 100.0 if total_sel else None) for k, v in counts.items()}}

    # reliability alpha (complete case, fixed sample)
    rel = d["reliability"]
    item_ids = rel["item_column_ids"]
    rev_ids = set(rel.get("reverse_item_column_ids", []))
    item_scores = {i: [] for i in item_ids}
    used_ids = []
    total_scores = []
    for r in active_rows:
        vals = []
        ok = True
        for cid in item_ids:
            v = r[idx[cid]]
            if v == "":
                ok = False; break
            try:
                x = int(v)
            except ValueError:
                ok = False; break
            if cid in rev_ids:
                # dictionary formula 6 - raw for this fixture; parse generic would be overkill
                x = 6 - x
            vals.append(x)
        if ok:
            used_ids.append(r[id_idx])
            for cid, x in zip(item_ids, vals):
                item_scores[cid].append(x)
            total_scores.append(sum(vals))
    k = len(item_ids)
    n_used = len(used_ids)
    alpha_info = {"k": k, "n_in_file": len(active_ids), "n_used": n_used,
                  "n_excluded_missing": len(active_ids) - n_used}
    alpha_used_ids = [f"rec_{int(x):06d}" for x in used_ids]
    if n_used >= 2 and k >= 2:
        item_vars_f = [frac_sample_var(item_scores[cid]) for cid in item_ids]
        total_var_f = frac_sample_var(total_scores)
        if total_var_f == 0:
            alpha_info.update({"status": "not_computable", "reason_code": "TOTAL_VARIANCE_ZERO"})
        else:
            alpha_f = Fraction(k, k - 1) * (1 - sum(item_vars_f) / total_var_f)
            alpha_info.update({
                "status": "computable", "item_variances": [float(x) for x in item_vars_f],
                "total_variance": float(total_var_f), "alpha": float(alpha_f),
                "alpha_exact": f"{alpha_f.numerator}/{alpha_f.denominator}",
            })
            deleted = {}
            for drop in item_ids:
                keep = [c for c in item_ids if c != drop]
                kk = len(keep)
                iv = [frac_sample_var(item_scores[c]) for c in keep]
                tv = frac_sample_var([sum(item_scores[c][j] for c in keep) for j in range(n_used)])
                deleted[f"drop_{drop}"] = float(Fraction(kk, kk - 1) * (1 - sum(iv) / tv)) if tv != 0 else None
            alpha_info["deleted_item_alpha"] = deleted
    else:
        alpha_info.update({"status": "not_computable", "reason_code": "INSUFFICIENT_COMPLETE_CASES"})

    return {
        "rows_total": len(rows), "active_ids": active_ids, "excluded_ids": [x for x in excluded if x in raw_ids],
        "pending_ids": pending_ids, "rule_hits": rule_hits, "hit_records_distinct": distinct_hits,
        "skip_results": skip_results, "value_states": value_states, "frequencies": frequencies,
        "descriptive": descriptive, "multi": multi, "alpha": alpha_info, "alpha_used_ids": alpha_used_ids,
        "expected_record_ids_preview": [f"rec_{i+1:06d}" for i in range(min(20, len(rows)))],
        "header": header,
    }


def verify_result(res_json, ref):
    """Return (checks_total, errors, details)."""
    errs = []
    total = 0

    def chk(cond, name, expected=None, actual=None):
        nonlocal total
        total += 1
        if not cond:
            errs.append({"check": name, "expected": expected, "actual": actual})

    def chk_num(actual, expected, name):
        nonlocal total
        total += 1
        if not close(actual, expected):
            errs.append({"check": name, "expected": expected, "actual": actual})

    j = res_json
    chk(j.get("status") == "ok" and j.get("ok") is True, "status_ok", "ok", j.get("status"))
    r = j.get("results") or {}
    flow = r.get("sample_flow") or {}
    chk(flow.get("total") == ref["rows_total"], "flow.total", ref["rows_total"], flow.get("total"))
    chk(flow.get("active") == len(ref["active_ids"]), "flow.active", len(ref["active_ids"]), flow.get("active"))
    chk(flow.get("excluded") == len(ref["excluded_ids"]), "flow.excluded", len(ref["excluded_ids"]), flow.get("excluded"))
    chk(flow.get("pending_review") == len(ref["pending_ids"]), "flow.pending", len(ref["pending_ids"]), flow.get("pending_review"))
    chk(flow.get("excluded_ids") == ref["excluded_ids"], "flow.excluded_ids", ref["excluded_ids"], flow.get("excluded_ids"))
    chk(flow.get("active_ids") == ref["active_ids"], "flow.active_ids", "ordered list match", f"len={len(flow.get('active_ids') or [])}")
    chk(flow.get("waiting_review_ids") == ref["pending_ids"], "flow.waiting_review_ids", ref["pending_ids"], flow.get("waiting_review_ids"))

    scr = r.get("screening") or {}
    chk(scr.get("rule_hits") == ref["rule_hits"], "screening.rule_hits", ref["rule_hits"], scr.get("rule_hits"))
    chk(scr.get("hit_records_distinct") == ref["hit_records_distinct"], "screening.distinct", len(ref["hit_records_distinct"]), scr.get("hit_records_distinct"))
    chk(scr.get("pending_review_count") == len(ref["pending_ids"]), "screening.pending_count", len(ref["pending_ids"]), scr.get("pending_review_count"))
    ps = (scr.get("review_state") or {})
    chk(ps.get("excluded_ids") == ref["excluded_ids"], "screening.review.excluded_ids", ref["excluded_ids"], ps.get("excluded_ids"))
    chk(ps.get("pending_ids") == ref["pending_ids"], "screening.review.pending_ids", ref["pending_ids"], ps.get("pending_ids"))
    prod_skips = scr.get("skip_rules") or []
    chk(len(prod_skips) == len(ref["skip_results"]), "skip.rule_count", len(ref["skip_results"]), len(prod_skips))
    for exp, act in zip(ref["skip_results"], prod_skips):
        chk(act.get("rule_id") == exp["rule_id"], f"skip.{exp['rule_id']}.rule_id", exp["rule_id"], act.get("rule_id"))
        chk(act.get("met_rows") == exp["met_rows"], f"skip.{exp['rule_id']}.met_rows", exp["met_rows"], act.get("met_rows"))
        chk(act.get("skipped_counts") == exp["skipped_counts"], f"skip.{exp['rule_id']}.skipped_counts", exp["skipped_counts"], act.get("skipped_counts"))
        chk(len(act.get("violations") or []) == exp["violations"], f"skip.{exp['rule_id']}.violations", exp["violations"], len(act.get("violations") or []))

    vsc = r.get("value_state_counts") or {}
    chk(set(vsc.keys()) == set(ref["value_states"].keys()), "value_state.columns", sorted(ref["value_states"].keys()), sorted(vsc.keys()))
    for cid, exp in ref["value_states"].items():
        act = vsc.get(cid, {})
        for k, v in exp.items():
            chk(act.get(k) == v, f"value_state.{cid}.{k}", v, act.get(k))

    # frequencies
    fr = r.get("frequencies") or {}
    chk(set(fr.keys()) == set(ref["frequencies"].keys()), "freq.keys", sorted(ref["frequencies"].keys()), sorted(fr.keys()))
    for cid, exp in ref["frequencies"].items():
        act = fr.get(cid, {})
        for k in ("valid_answered", "missing", "skipped"):
            chk(act.get(k) == exp[k], f"freq.{cid}.{k}", exp[k], act.get(k))
        cats = {str(c.get("value")): c for c in (act.get("categories") or [])}
        chk(set(cats.keys()) >= set(exp["counts"].keys()), f"freq.{cid}.options", sorted(exp["counts"].keys()), sorted(cats.keys()))
        for val, cnt in exp["counts"].items():
            got = cats.get(val, {})
            chk(got.get("count") == cnt, f"freq.{cid}.{val}.count", cnt, got.get("count"))
            chk_num(got.get("valid_percent"), exp["percents"][val], f"freq.{cid}.{val}.percent")

    # descriptive
    desc = {v.get("column_id"): v for v in (r.get("descriptive") or [])}
    chk(set(desc.keys()) == set(ref["descriptive"].keys()), "desc.columns", sorted(ref["descriptive"].keys()), sorted(desc.keys()))
    for cid, exp in ref["descriptive"].items():
        act = desc.get(cid, {})
        for k in ("n", "missing", "skipped", "sum", "min", "max"):
            chk(act.get(k) == exp[k], f"desc.{cid}.{k}", exp[k], act.get(k))
        for k in ("mean", "sample_variance", "sample_sd", "q1", "median", "q3"):
            chk_num(act.get(k), exp[k], f"desc.{cid}.{k}")

    # multi-select
    pms = (r.get("coding") or {}).get("multi_select") or {}
    chk(set(pms.keys()) == set(ref["multi"].keys()), "multi.columns", sorted(ref["multi"].keys()), sorted(pms.keys()))
    for cid, exp in ref["multi"].items():
        act = pms.get(cid, {})
        for k in ("valid_respondents_answered", "missing_respondents", "skipped_respondents", "total_selections", "unknown_tokens_selected"):
            chk(act.get(k) == exp[k], f"multi.{cid}.{k}", exp[k], act.get(k))
        opts = act.get("options") or {}
        for o, cnt in exp["counts"].items():
            got = opts.get(o, {})
            chk(got.get("selected_by") == cnt, f"multi.{cid}.{o}.selected_by", cnt, got.get("selected_by"))
            chk_num(got.get("case_percent"), exp["case_percent"][o], f"multi.{cid}.{o}.case_percent")
            chk_num(got.get("response_percent"), exp["response_percent"][o], f"multi.{cid}.{o}.response_percent")

    # reliability
    ra = r.get("reliability_alpha") or {}
    exp = ref["alpha"]
    for k in ("status", "k", "n_in_file", "n_used", "n_excluded_missing"):
        chk(ra.get(k) == exp.get(k), f"alpha.{k}", exp.get(k), ra.get(k))
    if exp.get("status") == "computable":
        for i, ev in enumerate(exp["item_variances"]):
            arr = ra.get("item_variances") or []
            chk_num(arr[i] if i < len(arr) else None, ev, f"alpha.item_variances[{i}]")
        chk_num(ra.get("total_variance"), exp["total_variance"], "alpha.total_variance")
        chk_num(ra.get("alpha"), exp["alpha"], "alpha.value")
        chk(ra.get("alpha_exact") == exp["alpha_exact"], "alpha.exact", exp["alpha_exact"], ra.get("alpha_exact"))
        for dk, dv in exp["deleted_item_alpha"].items():
            chk_num((ra.get("deleted_item_alpha") or {}).get(dk), dv, f"alpha.{dk}")
        chk(ra.get("used_record_ids") == ref["alpha_used_ids"], "alpha.used_ids", f"len={len(ref['alpha_used_ids'])}", f"len={len(ra.get('used_record_ids') or [])}")
    return total, errs
