#!/usr/bin/env python3
"""Independent self-check for StatFlow P1 (stage 5.6).

Validates fixtures, dictionary schema, hand-computed expected answers, golden
preview results/events, contracts and simulated survey. Read-only (uses a temp
dir for re-running the reference preview). Does NOT call the product CLI.

Usage: python tools/check_p1.py [--report <txt>]
Exit: 0 PASS, 1 FAIL.
"""
import argparse, csv, hashlib, io, json, math, subprocess, sys, tempfile
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # .../p1
FIX = ROOT / "fixtures"
RES = ROOT / "expected_results"
EV = ROOT / "expected_events"
checks = 0
errors = []


def ck(cond, msg):
    global checks
    checks += 1
    if not cond:
        errors.append(msg)
    return bool(cond)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def loadj(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def parse_csv_text(text):
    rows = list(csv.reader(io.StringIO(text, newline="")))
    return rows[0], rows[1:]


def svar(x):
    m = Fraction(sum(x), len(x))
    return sum((Fraction(y) - m) ** 2 for y in x) / (len(x) - 1)


def alpha_f(items):
    k = len(items); n = len(items[0])
    tot = [sum(it[i] for it in items) for i in range(n)]
    sv = sum(svar(it) for it in items); st = svar(tot)
    if st == 0:
        return None, sv, st
    return Fraction(k, k - 1) * (1 - sv / st), sv, st


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(b))


def chi_calc(table):
    rows = [sum(r) for r in table]; cols = [sum(c) for c in zip(*table)]; n = sum(rows)
    exp = [[Fraction(rows[i] * cols[j], n) for j in range(len(cols))] for i in range(len(rows))]
    chi = sum((table[i][j] - exp[i][j]) ** 2 / exp[i][j] for i in range(len(rows)) for j in range(len(cols)))
    df = (len(rows) - 1) * (len(cols) - 1)
    p = math.erfc(math.sqrt(float(chi) / 2.0)) if df == 1 else None
    return rows, cols, exp, chi, df, p


def clean_time(obj):
    if isinstance(obj, dict):
        return {k: clean_time(v) for k, v in obj.items() if k not in ("generated_at_utc", "timestamp_utc", "result_file")}
    if isinstance(obj, list):
        return [clean_time(x) for x in obj]
    return obj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=None)
    args = ap.parse_args()

    # ---------- 1 required files ----------
    req_files = [
        "docs/问卷接口规范_v1.md", "docs/可手算验收用例_v1.md",
        "fixtures/acceptance/acceptance.csv", "fixtures/acceptance/acceptance_plain.csv",
        "fixtures/acceptance/acceptance_bom.csv", "fixtures/acceptance/acceptance_dict.json",
        "fixtures/acceptance/expected_analysis.json", "fixtures/simulated/ai_survey_500.csv",
        "fixtures/simulated/ai_survey_dict.json", "fixtures/simulated/sim_manifest.json",
        "fixtures/boundaries/alpha_nonperfect.csv", "fixtures/boundaries/alpha_constant.csv",
        "fixtures/boundaries/alpha_one_item.csv", "fixtures/boundaries/alpha_insufficient.csv",
        "fixtures/boundaries/alpha_missing_item.csv", "fixtures/boundaries/chi_square_100.csv",
        "fixtures/boundaries/chi_square_sparse.csv", "fixtures/boundaries/chi_square_zero_margin.csv",
        "fixtures/boundaries/chi_square_dict.json", "fixtures/boundaries/html_label_case.csv",
        "fixtures/boundaries/html_label_dict.json", "fixtures/boundaries/duplicate_columns.csv",
        "fixtures/invalid/unclosed_quote.csv", "fixtures/invalid/ragged_row.csv",
        "fixtures/invalid/empty_file.csv", "fixtures/empty/header_only.csv",
        "fixtures/manifest.json",
        "tools/statflow_ref.py", "tools/gen_sim_survey.py", "tools/check_p1.py",
        "expected_results/preview_success.json", "expected_results/preview_empty.json",
        "expected_results/preview_failure_unclosed_quote.json",
        "expected_results/readable/成功_预览.md", "expected_results/readable/失败_未闭合引号.md",
        "expected_results/readable/空数据_仅表头.md", "expected_results/readable/不支持_试跑A.md",
        "expected_results/contracts/list_engines_acceptance.json",
        "expected_results/contracts/trial_unsupported_A_acceptance.json",
        "expected_events/preview_success.jsonl", "expected_events/preview_empty.jsonl",
        "expected_events/preview_failure_unclosed_quote.jsonl",
        "expected_events/contract_trial_unsupported_A.jsonl",
    ]
    for f in req_files:
        ck((ROOT / f).is_file(), f"missing required file: {f}")

    # ---------- 2 acceptance CSV / plain / BOM ----------
    acc_bytes = (FIX / "acceptance/acceptance.csv").read_bytes()
    acc_text = acc_bytes.decode("utf-8")
    ck(not acc_bytes.startswith(b"\xef\xbb\xbf"), "acceptance.csv must have no BOM")
    hdr, rows = parse_csv_text(acc_text)
    ck(hdr == ["编号", "时长秒", "金额", "常用工具", "T1", "T2", "T3", "备注"], f"acceptance header wrong: {hdr}")
    ck(len(rows) == 5 and all(len(r) == 8 for r in rows), "acceptance must have 5 rows x 8 cols")
    ck(rows[2][7] == "跨行\n回答", f"multiline field wrong: {rows[2][7]!r}")
    ck(rows[3][7] == '他说"好"', f"escaped quote raw wrong: {rows[3][7]!r}")
    ck(rows[3][3] == "", "rec4 col04 must be empty")
    ck(rows[0][0] == "001" and rows[4][0] == "005", "leading zeros in ids not preserved")
    ck(rows[4][1] == "12" and rows[4][2] == "-1", "rec5 values wrong")
    ck(rows[1][7] == "含,逗号", "rec2 comma field wrong")
    # plain
    pl_bytes = (FIX / "acceptance/acceptance_plain.csv").read_bytes()
    pl_text = pl_bytes.decode("utf-8")
    ck('"' not in pl_text, "plain version must not contain quote characters")
    ck(pl_text.count("\n") == 6, "plain version must be exactly 6 single-line records (header + 5 rows)")
    phdr, prows = parse_csv_text(pl_text)
    ck(phdr == hdr and len(prows) == 5, "plain header/rows mismatch")
    for i in range(5):
        ck(prows[i][:7] == rows[i][:7], f"plain row {i+1} analysis cols differ from acceptance")
    ck(prows[3][3] == "" and prows[3][7] == "他说好", "plain row4 wrong")
    # BOM
    bom_bytes = (FIX / "acceptance/acceptance_bom.csv").read_bytes()
    ck(bom_bytes == b"\xef\xbb\xbf" + acc_bytes, "bom file must be BOM + acceptance bytes")
    bhdr, brows = parse_csv_text(bom_bytes.decode("utf-8-sig"))
    ck(bhdr == hdr and brows == rows and not bhdr[0].startswith("\ufeff"), "BOM decode must yield identical header/records")

    # ---------- 3 acceptance dict & expected ----------
    d = loadj(FIX / "acceptance/acceptance_dict.json")
    exp = loadj(FIX / "acceptance/expected_analysis.json")
    for key in ["schema_version", "dictionary_version", "source", "record_id_column", "columns", "missing",
                "skip_rules", "screening_rules", "reliability", "analysis_defaults"]:
        ck(key in d, f"dict missing {key}")
    ck(d["record_id_column"] == "col01", "record_id_column wrong")
    ck([c["column_id"] for c in d["columns"]] == [f"col{i:02d}" for i in range(1, 9)], "dict column ids wrong")
    ck([c["name"] for c in d["columns"]] == hdr, "dict column names must match CSV header")
    c4 = d["columns"][3]; c6 = d["columns"][5]
    ck(c4["type"] == "multi_select" and c4["separator"] == "|" and c4["options"] == ["A", "B", "C", "D"], "multi dict wrong")
    ck(c6["type"] == "ordinal" and c6["reverse_scored"] is True and c6["reverse_formula"] == "6 - raw", "reverse dict wrong")
    ck([r["rule_id"] for r in d["screening_rules"]] == ["R_TIME_SHORT", "R_AMOUNT_NEG"], "screening rules wrong")
    ck(isinstance(d["skip_rules"], list), "skip_rules must be a list (present)")
    ck(d["missing"]["blank_is_missing"] is True, "blank_is_missing must be true")
    ck(d["reliability"]["item_column_ids"] == ["col05", "col06", "col07"], "reliability items wrong")
    ck(d["dictionary_version"] == exp["dictionary_version"], "dictionary_version mismatch between dict and expected")
    ck(exp["source"]["acceptance_csv_sha256"] == sha(acc_bytes) and exp["source"]["acceptance_csv_bytes"] == len(acc_bytes),
       "expected source sha/size mismatch")
    ck(exp["source"]["acceptance_plain_sha256"] == sha(pl_bytes), "plain sha mismatch")

    # screening recompute from CSV
    rule_hits = {"R_TIME_SHORT": [], "R_AMOUNT_NEG": []}
    for i, r in enumerate(rows, 1):
        qid = r[0]
        if r[1] != "" and int(r[1]) < 30:
            rule_hits["R_TIME_SHORT"].append(qid)
        if r[2] != "" and int(r[2]) < 0:
            rule_hits["R_AMOUNT_NEG"].append(qid)
    ck(rule_hits == exp["screening"]["rule_hits"], f"screening hits recomputed {rule_hits}")
    pend = sorted(set(rule_hits["R_TIME_SHORT"]) | set(rule_hits["R_AMOUNT_NEG"]))
    ck(pend == ["005"] and exp["screening"]["pending_review_count"] == 1, "pending review dedupe wrong")
    ck(exp["screening"]["states"]["after_manual_exclude_005"]["active"] == 4 and
       exp["screening"]["states"]["after_undo"]["active"] == 5, "review states wrong")
    valid_ids = [r[0] for r in rows if r[0] not in pend]
    ck(valid_ids == exp["valid_after_exclude_ids"] == ["001", "002", "003", "004"], "valid ids wrong")

    # amount stats
    amt = [int(r[2]) for r in rows if r[0] in valid_ids]
    mean = sum(amt) / len(amt); var = sum((x - mean) ** 2 for x in amt) / (len(amt) - 1)


    def q7(v, p):
        v = sorted(v); h = (len(v) - 1) * p; lo = int(h); hi = min(lo + 1, len(v) - 1)
        return v[lo] if lo == hi else v[lo] + (h - lo) * (v[hi] - v[lo])

    ea = exp["descriptive"]["金额"]
    ck(ea["n"] == 4 and ea["mean"] == 25.0 and close(ea["sample_variance"], var) and ea["sample_variance_exact"] == "500/3",
       "amount variance/mean expected wrong")
    ck(close(ea["sample_sd"], math.sqrt(var)) and ea["min"] == 10 and ea["max"] == 40, "sd/min/max wrong")
    ck(ea["median"] == q7(amt, 0.5) == 25.0 and ea["q1"] == q7(amt, 0.25) == 17.5 and ea["q3"] == q7(amt, 0.75) == 32.5,
       "type7 quantiles wrong")
    # multi
    ms = exp["multi_select"]["col04"]
    answered = [r[0] for r in rows if r[0] in valid_ids and r[3] != ""]
    blank_ids = [r[0] for r in rows if r[0] in valid_ids and r[3] == ""]
    ck(answered == ms["answered_ids"] == ["001", "002", "003"] and blank_ids == ms["missing_ids"] == ["004"], "multi answered/missing wrong")
    sel = {o: [r[0] for r in rows if r[0] in answered and o in r[3].split("|")] for o in ["A", "B", "C", "D"]}
    total_sel = sum(len(v) for v in sel.values())
    ck(total_sel == ms["total_selections"] == 4, "total selections wrong")
    for o, ids in sel.items():
        eo = ms["options"][o]
        ck(eo["selected_by"] == len(ids) and eo["ids"] == ids, f"multi option {o} ids wrong")
        ck(close(eo["case_percent"], 100.0 * len(ids) / 3) and close(eo["response_percent"], 100.0 * len(ids) / 4),
           f"multi option {o} percents wrong")
    # reverse
    rev = exp["reverse_scoring"]["col06"]["values"]
    for i, r in enumerate(rows[:4], 1):
        qid = r[0]
        ck(rev[qid]["raw"] == int(r[5]) and rev[qid]["reverse"] == 6 - int(r[5]), f"reverse scoring {qid} wrong")
    # alpha acceptance
    items_acc = [[int(r[k]) for r in rows if r[0] in valid_ids] for k in (4, 5, 6)]
    items_acc[1] = [6 - x for x in items_acc[1]]
    a_acc, sv_acc, st_acc = alpha_f(items_acc)
    ra = exp["reliability_alpha"]["acceptance"]
    ck(float(a_acc) == 1.0 and ra["alpha"] == 1.0 and ra["alpha_exact"] == "1", "acceptance alpha expected must be 1")
    ck(close(ra["total_variance"], float(st_acc)) and ra["total_scores"] == [3, 6, 9, 12], "alpha total variance/scores wrong")
    ck(all(close(ra["item_variances"][i], float(sv_acc_i)) for i, sv_acc_i in enumerate([svar(it) for it in items_acc])),
       "alpha item variances wrong")
    for k in range(3):
        rest = items_acc[:k] + items_acc[k + 1:]
        ck(close(ra["deleted_item_alpha"][f"drop_col0{5+k}"], float(alpha_f(rest)[0])), f"deleted alpha {k} wrong")

    # nonperfect fixture
    h2, r2 = parse_csv_text((FIX / "boundaries/alpha_nonperfect.csv").read_text(encoding="utf-8"))
    npi = [[int(r[k]) for r in r2] for k in (1, 2, 3)]
    a_np, sv_np, st_np = alpha_f(npi)
    rn = exp["reliability_alpha"]["nonperfect_case"]
    ck(rn["alpha_exact"] == "14/15" and close(rn["alpha"], float(a_np)) and close(rn["total_variance"], float(st_np)),
       "nonperfect alpha wrong")
    ck(all(close(rn["item_variances"][i], float(svar(npi[i]))) for i in range(3)), "nonperfect item variances wrong")
    for k in range(3):
        rest = npi[:k] + npi[k + 1:]
        ck(close(rn["deleted_item_alpha"][f"drop_col0{5+k}"], float(alpha_f(rest)[0])), f"nonperfect deleted alpha {k} wrong")

    # alpha boundary fixtures
    hc, rc = parse_csv_text((FIX / "boundaries/alpha_constant.csv").read_text(encoding="utf-8"))
    ci = [[int(r[k]) for r in rc] for k in (1, 2, 3)]
    _, _, stc = alpha_f(ci)
    ck(stc == 0 and exp["reliability_alpha"]["boundaries"]["constant_scale"]["reason_code"] == "TOTAL_VARIANCE_ZERO",
       "constant scale boundary wrong")
    ho, ro = parse_csv_text((FIX / "boundaries/alpha_one_item.csv").read_text(encoding="utf-8"))
    ck(len(ho) - 1 == 1 and exp["reliability_alpha"]["boundaries"]["one_item"]["reason_code"] == "TOO_FEW_ITEMS",
       "one item boundary wrong")
    hi, ri = parse_csv_text((FIX / "boundaries/alpha_insufficient.csv").read_text(encoding="utf-8"))
    ck(len(ri) == 1 and exp["reliability_alpha"]["boundaries"]["insufficient_samples"]["reason_code"] == "INSUFFICIENT_SAMPLES",
       "insufficient samples boundary wrong")
    hm, rm = parse_csv_text((FIX / "boundaries/alpha_missing_item.csv").read_text(encoding="utf-8"))
    complete = [r for r in rm if all(r[k] != "" for k in (1, 2, 3))]
    mi = [[int(r[k]) for r in complete] for k in (1, 2, 3)]
    mi[1] = [6 - x for x in mi[1]]
    a_mi, sv_mi, st_mi = alpha_f(mi)
    bm = exp["reliability_alpha"]["boundaries"]["missing_item"]
    ck(len(complete) == 3 and bm["n_used"] == 3 and bm["n_excluded_missing"] == 1 and close(bm["alpha"], float(a_mi)) == True
       and [r[0] for r in complete] == ["001", "002", "003"], "missing-item alpha boundary wrong")

    # ---------- chi-square fixtures ----------
    def read_chi(fn):
        h, rr = parse_csv_text((FIX / "boundaries" / fn).read_text(encoding="utf-8"))
        return [[r[1], r[2]] for r in rr]
    chi100 = read_chi("chi_square_100.csv")
    t100 = [[sum(1 for x in chi100 if x == ["X", "愿意"]), sum(1 for x in chi100 if x == ["X", "不愿意"])],
            [sum(1 for x in chi100 if x == ["Y", "愿意"]), sum(1 for x in chi100 if x == ["Y", "不愿意"])]]
    rr_, cc_, ee_, chi2_, df_, p_ = chi_calc(t100)
    e100 = exp["chi_square"]["case_100"]
    ck(t100 == [[30, 20], [20, 30]] and e100["observed"] == t100, "chi100 table wrong")
    ck(e100["expected"] == [[25.0, 25.0], [25.0, 25.0]] and close(e100["chi2"], float(chi2_)) and e100["df"] == 1,
       "chi100 expected/chi2 wrong")
    ck(close(e100["p_value"], p_) and close(p_, 0.045500263896358396, 1e-12) and e100["reject_h0_at_0.05"] is True,
       "chi100 p wrong")
    ck(e100["row_percent"] == [[60.0, 40.0], [40.0, 60.0]] and e100["col_percent"] == [[60.0, 40.0], [40.0, 60.0]],
       "chi100 percentages wrong")
    ck(e100["warnings"] == [] and e100["small_expected"] is False, "chi100 must have no warnings")
    chisp = read_chi("chi_square_sparse.csv")
    tsp = [[sum(1 for x in chisp if x == ["X", "愿意"]), sum(1 for x in chisp if x == ["X", "不愿意"])],
           [sum(1 for x in chisp if x == ["Y", "愿意"]), sum(1 for x in chisp if x == ["Y", "不愿意"])]]
    rr2, cc2, ee2, chi2s, dfs, ps = chi_calc(tsp)
    esp = exp["chi_square"]["case_sparse"]
    ck(tsp == [[1, 2], [3, 14]] and esp["observed"] == tsp, "sparse table wrong")
    ck(esp["expected"] == [[0.6, 2.4], [3.4, 13.6]] and close(esp["chi2"], float(chi2s)) and close(esp["p_value"], ps),
       "sparse expected/chi2/p wrong")
    ck(esp["warnings"] == ["W_SMALL_EXPECTED", "W_EXPECTED_LT_1"] and esp["expected_lt_5_cells"] == 4 and esp["expected_lt_1_cells"] == 1,
       "sparse warnings/counts wrong")
    chizm = read_chi("chi_square_zero_margin.csv")
    ck(all(x[0] == "X" for x in chizm) and len(chizm) == 50 and exp["chi_square"]["case_zero_margin"]["reason_code"] == "ZERO_MARGINAL",
       "zero-margin condition wrong")
    ck(exp["chi_square"]["method"] == "pearson_chi_square_no_continuity_correction", "chi-square method label wrong")
    # chi-square dict
    cd = loadj(FIX / "boundaries/chi_square_dict.json")
    ck(cd["columns"][1]["options"] == ["X", "Y"] and cd["columns"][2]["options"] == ["愿意", "不愿意"], "chi-square dict options wrong")
    # html contract fixture/dict
    hh, hr = parse_csv_text((FIX / "boundaries/html_label_case.csv").read_text(encoding="utf-8"))
    ck(len(hr) == 4 and "<img src=x onerror=" in hr[0][3], "html fixture content wrong")
    hd = loadj(FIX / "boundaries/html_label_dict.json")
    ck("<script>alert('x')</script>" in hd["columns"][2]["label"], "html dict label tag missing")
    hx = exp["html_escape_contract"]["expected"]
    ck(any("&lt;script&gt;" in s for s in hx["labels_must_be_escaped"]) and "&amp;" in " ".join(hx["labels_must_be_escaped"]),
       "html escape expected strings missing escaped forms")
    ck("<script>alert" in hx["raw_substrings_forbidden_in_html_report"] and hx["open_text_default_hidden"] is True,
       "html escape forbidden list wrong")

    # ---------- duplicate columns / invalid fixtures basics ----------
    hd2, rd2 = parse_csv_text((FIX / "boundaries/duplicate_columns.csv").read_text(encoding="utf-8"))
    ck(hd2 == ["编号", "得分", "得分", "备注"] and len(rd2) == 2, "duplicate fixture wrong")
    # ---------- 4 preview goldens ----------
    g = loadj(RES / "preview_success.json")
    ck(g["status"] == "ok" and g["ok"] is True and g["result_kind"] == "preview", "preview_success status wrong")
    ck(g["input"]["file_sha256"] == sha(acc_bytes) and g["input"]["size_bytes"] == len(acc_bytes)
       and g["input"]["bom_present"] is False and g["input"]["line_ending_detected"] == "lf", "preview_success input info wrong")
    ck(g["scan_complete"] is True and g["data_record_count_total"] == 5 and g["records_shown"] == 5, "preview_success counts wrong")
    ck([c["column_id"] for c in g["header"]["columns"]] == [f"col{i:02d}" for i in range(1, 9)] and g["header"]["column_count"] == 8,
       "preview_success header wrong")
    ck(all(r["fields"][i]["raw"] == rows[j][i] for j, r in enumerate(g["records"]) for i in range(8)),
       "preview_success record raw values mismatch acceptance CSV")
    ck([r["record_id"] for r in g["records"]] == [f"rec_{i:06d}" for i in range(1, 6)], "record ids wrong")
    th = {k: v["suggested"] for k, v in g["type_hints"].items()}
    ck(th["col01"] == "code_text_preserve_leading_zeros" and th["col02"] == "numeric_integer_text"
       and th["col03"] == "numeric_integer_text" and th["col04"] == "multi_select_text_hint"
       and th["col05"] == th["col06"] == th["col07"] == "ordinal_1_5_hint" and th["col08"] == "text_hint",
       f"type hints wrong: {th}")
    ck(g["warnings"] == [] and g["error"] is None, "preview_success should have no warnings/error")

    gp = loadj(RES / "preview_plain_success.json")
    ck(gp["status"] == "ok" and gp["records_shown"] == 5 and gp["input"]["file_sha256"] == sha(pl_bytes), "preview_plain header wrong")
    ck([f["raw"] for f in gp["records"][3]["fields"]][3] == "" and gp["records"][3]["fields"][7]["raw"] == "他说好",
       "preview_plain rec4 wrong")
    gb = loadj(RES / "preview_bom_success.json")
    ck(gb["status"] == "ok" and gb["input"]["bom_present"] is True and gb["header"]["columns"][0]["name"] == "编号"
       and gb["header"]["columns"][7]["name"] == "备注", "preview_bom header/BOM flag wrong")
    ck([f["raw"] for f in gb["records"][0]["fields"]] == rows[0], "preview_bom records differ")
    gl = loadj(RES / "preview_scope_limit.json")
    ck(gl["records_shown"] == 2 and gl["scan_complete"] is False and gl["data_record_count_total"] is None, "scope-limit golden wrong")
    gw = loadj(RES / "preview_duplicate_warning.json")
    ck(gw["status"] == "ok" and gw["header"]["column_count"] == 4 and gw["header"]["duplicate_names"] == ["得分"]
       and len(gw["records"]) == 2 and any(w["code"] == "W_DUPLICATE_COLUMN" and w["column_ids"] == ["col02", "col03"] for w in gw["warnings"]),
       "duplicate warning golden wrong")
    ge = loadj(RES / "preview_empty.json")
    ck(ge["status"] == "ok" and ge["records_shown"] == 0 and ge["scan_complete"] is True and ge["data_record_count_total"] == 0
       and ge["records"] == [] and any(w["code"] == "W_NO_DATA_ROWS" for w in ge["warnings"]), "empty golden wrong")
    gf = loadj(RES / "preview_failure_unclosed_quote.json")
    ck(gf["status"] == "failed" and gf["ok"] is False and gf["error"]["code"] == "E_UNCLOSED_QUOTE"
       and gf["error"]["details"]["record_id"] == "rec_000002" and gf["error"]["details"]["column_id"] == "col02", "unclosed quote golden wrong")
    gr = loadj(RES / "preview_failure_ragged_row.json")
    ck(gr["status"] == "failed" and gr["error"]["code"] == "E_COLUMN_COUNT"
       and gr["error"]["details"]["record_id"] == "rec_000002" and gr["error"]["details"]["expected_columns"] == 3
       and gr["error"]["details"]["actual_columns"] == 2, "ragged row golden wrong")
    ge2 = loadj(RES / "preview_failure_empty_file.json")
    ck(ge2["status"] == "failed" and ge2["error"]["code"] == "E_EMPTY_INPUT" and ge2["error"]["details"]["size_bytes"] == 0,
       "empty file golden wrong")

    # ---------- events goldens ----------
    EV_KEYS = {"schema_version", "operation", "request_id", "sequence", "timestamp_utc", "event", "stage", "message",
               "engine_id", "config_id", "records_processed", "records_total", "status", "exit_code", "error_code",
               "valid", "result_file", "warning_code"}
    expect_terminal = {
        "preview_success": ("completed", 0), "preview_plain_success": ("completed", 0),
        "preview_bom_success": ("completed", 0), "preview_scope_limit": ("completed", 0),
        "preview_duplicate_warning": ("completed", 0), "preview_empty": ("completed", 0),
        "preview_failure_unclosed_quote": ("failed", 4), "preview_failure_ragged_row": ("failed", 4),
        "preview_failure_empty_file": ("failed", 4),
    }
    for name, (tev, tcode) in expect_terminal.items():
        p = EV / f"{name}.jsonl"
        lines = [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        evs = [json.loads(l) for l in lines]
        ck(all(set(e.keys()) == EV_KEYS for e in evs), f"{name}: event keys mismatch")
        ck([e["sequence"] for e in evs] == list(range(1, len(evs) + 1)), f"{name}: sequence wrong")
        ck(evs[0]["event"] == "started" and evs[-1]["event"] == tev and evs[-1]["exit_code"] == tcode,
           f"{name}: terminal event/exit wrong")
        ck(all(e["operation"] == "preview" for e in evs), f"{name}: operation wrong")
        ck(evs[-1]["result_file"] == f"expected_results/{name}.json", f"{name}: result_file mismatch")
        if tcode == 0:
            ck(evs[-1]["status"] == "ok" and evs[-1]["valid"] is True, f"{name}: completed status wrong")
        else:
            ck(evs[-1]["status"] == "failed" and evs[-1]["valid"] is False and evs[-1]["error_code"], f"{name}: failed event wrong")
        wcount = sum(1 for e in evs if e["event"] == "warning")
        res_obj = loadj(RES / f"{name}.json")
        ck(wcount == len(res_obj.get("warnings", [])), f"{name}: warning event count mismatch")

    # ---------- contracts ----------
    le = loadj(RES / "contracts/list_engines_acceptance.json")
    ck(le.get("contract_only") is True and le.get("implementation_status") == "pending_5.7a", "list_engines must be marked contract/pending")
    ck([e["engine_id"] for e in le["engines"]] == list("ABCDEF"), "list_engines engine ids wrong")
    ck(le["availability"]["A"]["available"] is False and le["availability"]["A"]["reason_code"] == "E_ENGINE_UNSUPPORTED",
       "A availability on acceptance must be unsupported")
    ck(all(le["availability"][x]["available"] is True for x in "BCDEF"), "B-F should be available")
    tu = loadj(RES / "contracts/trial_unsupported_A_acceptance.json")
    ck(tu.get("contract_only") is True and tu["operation"] == "trial" and tu["status"] == "unsupported" and tu["ok"] is False
       and tu["supported"] is False and tu["error"]["code"] == "E_ENGINE_UNSUPPORTED" and tu["records_read"] == 0
       and tu["timing"] is None, "trial unsupported contract wrong")
    ce = [json.loads(l) for l in (EV / "contract_trial_unsupported_A.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    ck(len(ce) == 2 and ce[0]["event"] == "started" and ce[1]["event"] == "completed" and ce[1]["status"] == "unsupported"
       and ce[1]["exit_code"] == 5 and ce[1]["error_code"] == "E_ENGINE_UNSUPPORTED" and all(set(e.keys()) == EV_KEYS for e in ce),
       "trial unsupported events contract wrong")

    # ---------- simulated survey ----------
    sb = (FIX / "simulated/ai_survey_500.csv").read_bytes()
    shdr, srows = parse_csv_text(sb.decode("utf-8"))
    sm = loadj(FIX / "simulated/sim_manifest.json")
    sd = loadj(FIX / "simulated/ai_survey_dict.json")
    ck(len(srows) == 500 and len(shdr) == 9 and all(len(r) == 9 for r in srows), "sim survey shape wrong")
    ck([c["name"] for c in sd["columns"]] == shdr, "sim dict names vs CSV header mismatch")
    ck(srows[0][0] == "0001" and srows[499][0] == "0500", "sim ids leading zeros wrong")
    ck(sm["file_sha256"] == sha(sb) and sm["file_size_bytes"] == len(sb) and sm["rows"] == 500, "sim manifest sha/size/rows wrong")
    ck(sd["columns"][2]["separator"] == "|" and sd["columns"][4]["reverse_scored"] is True, "sim dict multi/reverse wrong")
    ck(any(r.get("rule_id") == "SK_PAY_AMOUNT" for r in sd["skip_rules"]), "sim dict skip rule missing")
    skip_met = sum(1 for r in srows if r[5] == "1" and r[6] == "")
    skip_viol = sum(1 for r in srows if r[5] == "1" and r[6] != "")
    time_hits = [r[0] for r in srows if r[8] != "" and int(r[8]) < 30]
    neg_hits = [r[0] for r in srows if r[6] != "" and int(r[6]) < 0]
    es = sm["expected"]
    ck(skip_met == es["skip_rule"]["met_rows"] == 57 and skip_viol == es["skip_rule"]["violations"] == 0, "sim skip-rule counts wrong")
    ck(len(time_hits) == es["screening_rule_hits"]["R_TIME_SHORT"] == 2 and time_hits == ["0001", "0002"], "sim time-hit counts wrong")
    ck(len(neg_hits) == es["screening_rule_hits"]["R_AMOUNT_NEG"] == 3, "sim neg-hit counts wrong")
    ck(sorted(set(time_hits + neg_hits)) == es["screening_hit_ids_sample"] == ["0001", "0002", "0088", "0188", "0288"],
       "sim pending ids wrong")
    zero_amt = sum(1 for r in srows if r[6] == "0")
    ck(zero_amt == es["amount_value_states"]["zero_within_answered"] == 34
       and es["amount_value_states"]["answered"] == 443 and es["amount_value_states"]["skipped"] == 57
       and es["amount_value_states"]["missing"] == 0, "sim amount states wrong")
    ck(srows[6][7].startswith("<script>alert('x')</script>") and srows[12][7] == '他说"不错", 但价格高'
       and srows[20][7] == "第一行\n第二行" and srows[32][7] == "", "sim special rows wrong")
    ck(sm["regenerate_command"].startswith("python tools/gen_sim_survey.py"), "sim regenerate command missing")

    # ---------- fixtures manifest completeness ----------
    fm = loadj(FIX / "manifest.json")
    actual = {p.relative_to(FIX).as_posix(): p for p in FIX.rglob("*") if p.is_file() and p.name != "manifest.json"}
    ck(set(fm["files"].keys()) == set(actual.keys()), "fixtures/manifest.json file set mismatch")
    for rel, p in actual.items():
        ent = fm["files"].get(rel, {})
        ck(ent.get("sha256") == sha(p.read_bytes()) and ent.get("bytes") == p.stat().st_size,
           f"fixtures/manifest.json entry wrong: {rel}")

    # ---------- reference reproducibility ----------
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for name, inp in [("preview_success", "fixtures/acceptance/acceptance.csv"),
                          ("preview_empty", "fixtures/empty/header_only.csv"),
                          ("preview_failure_unclosed_quote", "fixtures/invalid/unclosed_quote.csv")]:
            outp = td / f"{name}.json"
            r = subprocess.run([sys.executable, str(ROOT / "tools/statflow_ref.py"), "preview", "--input", inp,
                                "--out", str(outp), "--request-id", f"p1_{name}", "--fixed-time", "2026-12-21T00:00:00Z"],
                               cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            golden = loadj(RES / f"{name}.json")
            got = loadj(outp)
            ck(clean_time(got) == clean_time(golden), f"ref rerun differs from golden: {name}")
            gevs = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
            gold_evs = [json.loads(l) for l in (EV / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
            ck(clean_time(gevs) == clean_time(gold_evs), f"ref rerun events differ from golden: {name}")
        # ref --version
        rv = subprocess.run([sys.executable, str(ROOT / "tools/statflow_ref.py"), "--version"], cwd=str(ROOT),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        ck(rv.returncode == 0 and "reference" in rv.stdout and "not the product" in rv.stdout, "ref --version text wrong")

    # ---------- readable files mention key facts ----------
    for rel, needles in [
        ("expected_results/readable/成功_预览.md", ["001", "002", "003", "004", "005", "跨行"]),
        ("expected_results/readable/失败_未闭合引号.md", ["E_UNCLOSED_QUOTE", "rec_000002", "col02", "退出码 4"]),
        ("expected_results/readable/空数据_仅表头.md", ["W_NO_DATA_ROWS", "0", "退出码 0"]),
        ("expected_results/readable/不支持_试跑A.md", ["E_ENGINE_UNSUPPORTED", "待接入", "退出码 5"]),
    ]:
        p = ROOT / rel
        if p.exists():
            t = p.read_text(encoding="utf-8")
            ck(all(x in t for x in needles), f"readable file missing expected content: {rel}")

    # ---------- report ----------
    lines = [f"StatFlow P1 self-check: {'PASS' if not errors else 'FAIL'} ({checks} checks, {len(errors)} errors)"]
    for e in errors:
        lines.append("  ERROR: " + e)
    out = "\n".join(lines) + "\n"
    if args.report:
        Path(args.report).write_text(out, encoding="utf-8", newline="\n")
    print(out, end="")
    return 0 if not errors else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
