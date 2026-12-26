#!/usr/bin/env python3
"""Build StatFlow P1 (stage 5.6) fixtures: acceptance CSV variants, dictionary, expected answers, boundaries."""
import csv, hashlib, json, math, os, shutil
from fractions import Fraction
from pathlib import Path

WS = Path(r"D:\StatFlow")
P1 = WS / "statflow" / "p1"
FIX = P1 / "fixtures"
for sub in ["acceptance", "simulated", "boundaries", "invalid", "empty"]:
    (FIX / sub).mkdir(parents=True, exist_ok=True)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def wjson(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


# ---------- acceptance CSV (bytes exact) ----------
acceptance_text = (
    "编号,时长秒,金额,常用工具,T1,T2,T3,备注\n"
    "001,80,10,A|B,1,5,1,正常\n"
    "002,70,20,A,2,4,2,\"含,逗号\"\n"
    "003,95,30,B,3,3,3,\"跨行\n回答\"\n"
    "004,60,40,,4,2,4,\"他说\"\"好\"\"\"\n"
    "005,12,-1,A,5,1,5,待复核\n"
)
acc_bytes = acceptance_text.encode("utf-8")
(FIX / "acceptance" / "acceptance.csv").write_bytes(acc_bytes)
(FIX / "acceptance" / "acceptance_bom.csv").write_bytes(b"\xef\xbb\xbf" + acc_bytes)

plain_text = (
    "编号,时长秒,金额,常用工具,T1,T2,T3,备注\n"
    "001,80,10,A|B,1,5,1,正常\n"
    "002,70,20,A,2,4,2,含逗号\n"
    "003,95,30,B,3,3,3,跨行回答\n"
    "004,60,40,,4,2,4,他说好\n"
    "005,12,-1,A,5,1,5,待复核\n"
)
(FIX / "acceptance" / "acceptance_plain.csv").write_bytes(plain_text.encode("utf-8"))

# ---------- acceptance dictionary ----------
acc_dict = {
    "schema_version": "statflow-v1",
    "dictionary_version": "acceptance-dict-v1",
    "source": {"csv": "acceptance.csv", "encoding": "utf-8", "bom": "auto"},
    "record_id_column": "col01",
    "columns": [
        {"column_id": "col01", "ordinal": 1, "name": "编号", "label": "问卷编号", "type": "id_text",
         "role": "record_id", "preserve_leading_zeros": True, "missing_tokens": []},
        {"column_id": "col02", "ordinal": 2, "name": "时长秒", "label": "作答时长（秒）", "type": "numeric_integer",
         "missing_tokens": [""]},
        {"column_id": "col03", "ordinal": 3, "name": "金额", "label": "付费金额（元）", "type": "numeric_integer",
         "missing_tokens": [""]},
        {"column_id": "col04", "ordinal": 4, "name": "常用工具", "label": "常用 AI 工具", "type": "multi_select",
         "separator": "|", "options": ["A", "B", "C", "D"], "blank_is_missing": True, "missing_tokens": [""]},
        {"column_id": "col05", "ordinal": 5, "name": "T1", "label": "AI 使用频率", "type": "ordinal",
         "scale": [1, 2, 3, 4, 5], "reverse_scored": False, "missing_tokens": [""]},
        {"column_id": "col06", "ordinal": 6, "name": "T2", "label": "AI 依赖程度", "type": "ordinal",
         "scale": [1, 2, 3, 4, 5], "reverse_scored": True, "reverse_formula": "6 - raw", "missing_tokens": [""]},
        {"column_id": "col07", "ordinal": 7, "name": "T3", "label": "付费意愿", "type": "ordinal",
         "scale": [1, 2, 3, 4, 5], "reverse_scored": False, "missing_tokens": [""]},
        {"column_id": "col08", "ordinal": 8, "name": "备注", "label": "备注", "type": "text",
         "missing_tokens": [""]},
    ],
    "missing": {"blank_is_missing": True, "tokens": [""],
                "note": "空白按漏答处理；跳答空白记为 skipped，不参与反向计分/统计"},
    "value_states": ["answered", "missing", "skipped", "not_selected"],
    "skip_rules": [],
    "skip_rules_note": "本验收样例无跳答条件；跳答结构示例见 simulated/ai_survey_dict.json 的 SK_PAY_AMOUNT",
    "screening_rules": [
        {"rule_id": "R_TIME_SHORT", "name": "作答时间过短", "type": "threshold", "column_id": "col02",
         "op": "lt", "value": 30, "when_missing": "not_applicable", "message": "作答时长少于 30 秒"},
        {"rule_id": "R_AMOUNT_NEG", "name": "金额为负", "type": "threshold", "column_id": "col03",
         "op": "lt", "value": 0, "when_missing": "not_applicable", "message": "付费金额小于 0"},
    ],
    "reliability": {"scale_id": "scale_p1", "label": "AI 态度三题量表",
                    "item_column_ids": ["col05", "col06", "col07"],
                    "reverse_item_column_ids": ["col06"], "sample_rule": "complete_case",
                    "complete_case_required": True},
    "analysis_defaults": {"excluded_record_policy": "manual_review_required", "significance_alpha": 0.05,
                          "quantile_method": "type7_linear", "variance": "sample_n_minus_1"},
}
wjson(FIX / "acceptance" / "acceptance_dict.json", acc_dict)

# ---------- expected answers for acceptance (hand-computable) ----------
v_amt = [10, 20, 30, 40]


def svar(x):
    m = Fraction(sum(x), len(x))
    return sum((Fraction(y) - m) ** 2 for y in x) / (len(x) - 1)


def alpha_items(items):
    k = len(items); n = len(items[0])
    tot = [sum(it[i] for it in items) for i in range(n)]
    sv = sum(svar(it) for it in items); st = svar(tot)
    return Fraction(k, k - 1) * (1 - sv / st), [float(svar(it)) for it in items], float(st)


def alpha_deleted(items):
    out = {}
    for d in range(len(items)):
        rest = items[:d] + items[d + 1:]
        out[f"drop_col0{5 + d}"] = float(alpha_items(rest)[0])
    return out


def q7(vals, p):
    v = sorted(vals); n = len(v); h = (n - 1) * p; lo = int(math.floor(h)); hi = min(lo + 1, n - 1)
    return v[lo] if lo == hi else v[lo] + (h - lo) * (v[hi] - v[lo])


# acceptance alpha sample: T1 [1,2,3,4], T2 reversed [1,2,3,4], T3 [1,2,3,4]
acc_items = [[1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4]]
acc_alpha, acc_iv, acc_tv = alpha_items(acc_items)

# non-perfect scale
np_items = [[1, 2, 3, 4], [2, 2, 3, 5], [1, 3, 4, 4]]
np_alpha, np_iv, np_tv = alpha_items(np_items)
np_del = alpha_deleted(np_items)

# missing item: rows 001-003 complete (1,1,1),(2,2,2),(3,3,3) with raw T2 5,4,3; 004 T2 missing
mi_items = [[1, 2, 3], [1, 2, 3], [1, 2, 3]]
mi_alpha, mi_iv, mi_tv = alpha_items(mi_items)

# chi-square helper
def chi2_calc(table):
    rows = [sum(r) for r in table]; cols = [sum(c) for c in zip(*table)]; n = sum(rows)
    exp = [[Fraction(rows[i] * cols[j], n) for j in range(len(cols))] for i in range(len(rows))]
    chi = sum((table[i][j] - exp[i][j]) ** 2 / exp[i][j] for i in range(len(rows)) for j in range(len(cols)))
    df = (len(rows) - 1) * (len(cols) - 1)
    p = math.erfc(math.sqrt(float(chi) / 2)) if df == 1 else None
    return rows, cols, n, exp, chi, df, p


t100 = [[30, 20], [20, 30]]
r100, c100, n100, e100, chi100, df100, p100 = chi2_calc(t100)
tsp = [[1, 2], [3, 14]]
rsp, csp, nsp, esp, chisp, dfsp, psp = chi2_calc(tsp)

expected = {
    "schema_version": "statflow-v1",
    "case_id": "acceptance_p1_v1",
    "dictionary_version": "acceptance-dict-v1",
    "source": {
        "acceptance_csv_sha256": sha(acc_bytes), "acceptance_csv_bytes": len(acc_bytes),
        "acceptance_plain_sha256": sha(plain_text.encode("utf-8")),
        "acceptance_bom_sha256": sha(b"\xef\xbb\xbf" + acc_bytes),
    },
    "preview": {
        "logical_records": 5, "columns": 8,
        "column_ids": [f"col{i:02d}" for i in range(1, 9)],
        "record_ids": [f"rec_{i:06d}" for i in range(1, 6)],
        "questionnaire_ids_text": ["001", "002", "003", "004", "005"],
        "raw_field_checks": {
            "rec_000002_col08": "含,逗号",
            "rec_000003_col08": "跨行\n回答",
            "rec_000004_col04_is_empty": True,
            "rec_000004_col08": "他说\"好\"",
            "rec_000001_col04": "A|B",
            "leading_zero_preserved": True,
        },
        "plain_version": {"logical_records": 5,
                          "note": "普通版无任何引号/字段内逗号/跨行，A～F 均可读；001～007 列分析值与 acceptance.csv 完全相同，仅 col08 备注文本改为单行无逗号文本"},
    },
    "screening": {
        "rules": ["R_TIME_SHORT", "R_AMOUNT_NEG"],
        "rule_hits": {"R_TIME_SHORT": ["005"], "R_AMOUNT_NEG": ["005"]},
        "hit_records_distinct": ["005"],
        "pending_review_count": 1,
        "states": {
            "before_review": {"total": 5, "active": 5, "excluded": 0, "pending_review": 1},
            "after_manual_exclude_005": {"total": 5, "active": 4, "excluded": 1, "pending_review": 0,
                                         "excluded_ids": ["005"]},
            "after_undo": {"total": 5, "active": 5, "excluded": 0, "pending_review": 1, "excluded_ids": []},
        },
        "note": "同一问卷命中两项规则按记录 ID 去重，待复核人数只计 1；原始答卷不改写，排除/撤销为复核状态",
    },
    "valid_after_exclude_ids": ["001", "002", "003", "004"],
    "descriptive": {
        "金额": {
            "column_id": "col03", "n": 4, "missing": 0, "mean": 25.0,
            "sample_variance": float(svar(v_amt)), "sample_variance_exact": "500/3",
            "sample_sd": float(math.sqrt(float(svar(v_amt)))), "min": 10, "max": 40,
            "median": q7(v_amt, 0.5), "q1": q7(v_amt, 0.25), "q3": q7(v_amt, 0.75),
            "quantile_method": "type7_linear", "variance": "sample_n_minus_1",
        }
    },
    "reverse_scoring": {
        "col06": {"formula": "6 - raw", "reverse_item_ids": ["col06"],
                  "values": {"001": {"raw": 5, "reverse": 1}, "002": {"raw": 4, "reverse": 2},
                             "003": {"raw": 3, "reverse": 3}, "004": {"raw": 2, "reverse": 4}},
                  "note": "缺失值不参与反向计算"}
    },
    "multi_select": {
        "col04": {
            "separator": "|", "valid_respondents_answered": 3, "missing_respondents": 1,
            "answered_ids": ["001", "002", "003"], "missing_ids": ["004"],
            "total_selections": 4,
            "options": {
                "A": {"selected_by": 2, "ids": ["001", "002"], "case_percent": 66.66666666666667, "response_percent": 50.0},
                "B": {"selected_by": 2, "ids": ["001", "003"], "case_percent": 66.66666666666667, "response_percent": 50.0},
                "C": {"selected_by": 0, "ids": [], "case_percent": 0.0, "response_percent": 0.0},
                "D": {"selected_by": 0, "ids": [], "case_percent": 0.0, "response_percent": 0.0},
            },
            "denominator_rules": {"case_percent": "选中人数 / 有效填答人数=3",
                                  "response_percent": "选中次数 / 总选择次数=4"},
            "note": "空白按漏答处理，不计入分母；个案百分比之和可超过 100%",
        }
    },
    "reliability_alpha": {
        "formula": "alpha = k/(k-1) * (1 - sum(item_variance_i)/total_variance); sample variance n-1",
        "acceptance": {
            "k": 3, "n": 4, "sample_rule": "complete_case_fixed",
            "item_column_ids": ["col05", "col06", "col07"], "reverse_item_ids": ["col06"],
            "item_scores_after_reverse": {"col05": [1, 2, 3, 4], "col06": [1, 2, 3, 4], "col07": [1, 2, 3, 4]},
            "item_variances": acc_iv, "total_scores": [3, 6, 9, 12], "total_variance": acc_tv,
            "alpha": float(acc_alpha), "alpha_exact": "1",
            "deleted_item_alpha": alpha_deleted(acc_items),
            "note": "完美相关仅用于验算；α 不证明效度",
        },
        "nonperfect_case": {
            "fixture": "fixtures/boundaries/alpha_nonperfect.csv",
            "item_scores": {"col05": [1, 2, 3, 4], "col06": [2, 2, 3, 5], "col07": [1, 3, 4, 4]},
            "k": 3, "n": 4, "item_variances": np_iv, "total_variance": np_tv,
            "alpha": float(np_alpha), "alpha_exact": "14/15",
            "deleted_item_alpha": np_del,
        },
        "boundaries": {
            "constant_scale": {"fixture": "fixtures/boundaries/alpha_constant.csv",
                               "k": 3, "n": 4, "total_variance": 0.0, "alpha": None,
                               "status": "not_computable", "reason_code": "TOTAL_VARIANCE_ZERO",
                               "note": "总分方差为零，alpha 分母为零"},
            "one_item": {"fixture": "fixtures/boundaries/alpha_one_item.csv",
                         "k": 1, "status": "not_computable", "reason_code": "TOO_FEW_ITEMS",
                         "note": "题项数少于 2"},
            "insufficient_samples": {"fixture": "fixtures/boundaries/alpha_insufficient.csv",
                                      "n": 1, "status": "not_computable", "reason_code": "INSUFFICIENT_SAMPLES",
                                      "note": "有效样本少于 2"},
            "missing_item": {"fixture": "fixtures/boundaries/alpha_missing_item.csv",
                             "k": 3, "n_in_file": 4, "n_used": 3, "n_excluded_missing": 1,
                             "used_record_ids": ["rec_000001", "rec_000002", "rec_000003"],
                             "item_variances": mi_iv, "total_variance": mi_tv, "alpha": float(mi_alpha),
                             "deleted_item_alpha": alpha_deleted(mi_items),
                             "note": "默认完整样本固定：缺任一题者不进入 α 样本；删题不改变样本"},
        },
    },
    "chi_square": {
        "method": "pearson_chi_square_no_continuity_correction",
        "formula": "chi2 = sum((O-E)^2/E); df=(R-1)(C-1); right-tail p via validated library; alpha=0.05",
        "case_100": {
            "fixture": "fixtures/boundaries/chi_square_100.csv", "dictionary": "fixtures/boundaries/chi_square_dict.json",
            "rows": ["X", "Y"], "cols": ["愿意", "不愿意"], "table_rows": "分组", "table_cols": "付费意愿",
            "observed": t100, "row_totals": r100, "col_totals": c100, "n": 100,
            "expected": [[float(x) for x in r] for r in e100],
            "chi2": float(chi100), "df": df100, "p_value": p100, "alpha": 0.05,
            "reject_h0_at_0.05": p100 < 0.05,
            "row_percent": [[60.0, 40.0], [40.0, 60.0]], "col_percent": [[60.0, 40.0], [40.0, 60.0]],
            "warnings": [], "small_expected": False,
            "note": "独立构造数据，仅用于检验算法，不得用于声称真实关联",
        },
        "case_sparse": {
            "fixture": "fixtures/boundaries/chi_square_sparse.csv", "dictionary": "fixtures/boundaries/chi_square_dict.json",
            "observed": tsp, "row_totals": rsp, "col_totals": csp, "n": nsp,
            "expected": [[float(x) for x in r] for r in esp],
            "chi2": float(chisp), "df": dfsp, "p_value": psp, "alpha": 0.05,
            "reject_h0_at_0.05": psp < 0.05,
            "expected_lt_5_cells": 4, "expected_lt_1_cells": 1,
            "warnings": ["W_SMALL_EXPECTED", "W_EXPECTED_LT_1"],
            "note": "条件不足仍保留表格并提示；p 值仅作近似参考",
        },
        "case_zero_margin": {
            "fixture": "fixtures/boundaries/chi_square_zero_margin.csv", "dictionary": "fixtures/boundaries/chi_square_dict.json",
            "rows": ["X", "Y"], "cols": ["愿意", "不愿意"],
            "observed": [[30, 20], [0, 0]], "row_totals": [50, 0], "col_totals": [30, 20],
            "status": "not_computable", "reason_code": "ZERO_MARGINAL",
            "note": "字典声明了 Y 但无观测，列联表保留全零行；不计算期望频数/卡方/p",
        },
    },
    "value_state_contract": {
        "states": ["answered", "missing", "skipped", "not_selected"],
        "zero_value_rule": "数字 0 是有效值（state=answered, is_zero=true），不是缺失",
        "skipped_rule": "跳答规则命中且字段为空 → state=skipped；不按漏答扣分/分母；空白在原记录保留",
        "not_selected_rule": "多选未勾选的选项 state=not_selected，计入响应分母但不计入选中人数",
        "missing_rule": "非跳答空字段/缺失标记 → state=missing，按字典 blank_is_missing 处理",
    },
    "html_escape_contract": {
        "fixture": "fixtures/boundaries/html_label_case.csv", "dictionary": "fixtures/boundaries/html_label_dict.json",
        "expected": {
            "labels_must_be_escaped": ["&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;", "A &amp; &lt;b&gt;推荐&lt;/b&gt;"],
            "raw_substrings_forbidden_in_html_report": ["<script>alert", "<b>推荐</b>", "<img src=x onerror="],
            "open_text_default_hidden": True,
            "note": "题目/选项标签与表格文本一律普通文本安全呈现；开放回答默认不进入报告",
        },
    },
}
wjson(FIX / "acceptance" / "expected_analysis.json", expected)

# ---------- boundary fixtures ----------
def write_rows(path, header, rows, bom=False):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    import io
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(header); w.writerows(rows)
    p.write_bytes((b"\xef\xbb\xbf" if bom else b"") + s.getvalue().encode("utf-8"))


# alpha nonperfect
write_rows(FIX / "boundaries" / "alpha_nonperfect.csv", ["编号", "T1", "T2", "T3"],
           [["001", 1, 2, 1], ["002", 2, 2, 3], ["003", 3, 3, 4], ["004", 4, 5, 4]])
# alpha constant
write_rows(FIX / "boundaries" / "alpha_constant.csv", ["编号", "T1", "T2", "T3"],
           [["001", 3, 3, 3], ["002", 3, 3, 3], ["003", 3, 3, 3], ["004", 3, 3, 3]])
# one item
write_rows(FIX / "boundaries" / "alpha_one_item.csv", ["编号", "T1"],
           [["001", 1], ["002", 2], ["003", 3], ["004", 4]])
# insufficient
write_rows(FIX / "boundaries" / "alpha_insufficient.csv", ["编号", "T1", "T2", "T3"], [["001", 1, 2, 3]])
# missing item: raw T2 are 5,4,3,blank -> reversed 1,2,3 for first 3; 004 T2 blank
write_rows(FIX / "boundaries" / "alpha_missing_item.csv", ["编号", "T1", "T2", "T3"],
           [["001", 1, 5, 1], ["002", 2, 4, 2], ["003", 3, 3, 3], ["004", 4, "", 4]])

# chi-square dict & fixtures
chi_dict = {
    "schema_version": "statflow-v1", "dictionary_version": "chi-square-dict-v1",
    "source": {"csv": "chi_square_100.csv", "encoding": "utf-8", "bom": "auto"},
    "record_id_column": "col01",
    "columns": [
        {"column_id": "col01", "ordinal": 1, "name": "编号", "label": "编号", "type": "id_text", "role": "record_id", "preserve_leading_zeros": True, "missing_tokens": []},
        {"column_id": "col02", "ordinal": 2, "name": "分组", "label": "分组", "type": "single_choice", "options": ["X", "Y"], "missing_tokens": [""]},
        {"column_id": "col03", "ordinal": 3, "name": "付费意愿", "label": "付费意愿", "type": "single_choice", "options": ["愿意", "不愿意"], "missing_tokens": [""]},
    ],
    "missing": {"blank_is_missing": True, "tokens": [""]},
    "skip_rules": [],
    "screening_rules": [],
    "analysis_defaults": {"significance_alpha": 0.05},
}
wjson(FIX / "boundaries" / "chi_square_dict.json", chi_dict)


def build_chi(rows_xy):
    out = []; k = 1
    for (x, y, cnt) in rows_xy:
        for _ in range(cnt):
            out.append([f"{k:03d}", x, y]); k += 1
    return out


write_rows(FIX / "boundaries" / "chi_square_100.csv", ["编号", "分组", "付费意愿"],
           build_chi([("X", "愿意", 30), ("X", "不愿意", 20), ("Y", "愿意", 20), ("Y", "不愿意", 30)]))
write_rows(FIX / "boundaries" / "chi_square_sparse.csv", ["编号", "分组", "付费意愿"],
           build_chi([("X", "愿意", 1), ("X", "不愿意", 2), ("Y", "愿意", 3), ("Y", "不愿意", 14)]))
write_rows(FIX / "boundaries" / "chi_square_zero_margin.csv", ["编号", "分组", "付费意愿"],
           build_chi([("X", "愿意", 30), ("X", "不愿意", 20)]))

# html label fixture & dict (2x2 small table; labels/options contain tags & entities)
write_rows(FIX / "boundaries" / "html_label_case.csv", ["编号", "分组", "付费意愿", "建议"],
           [["001", "X", "愿意", "<img src=x onerror=alert(1)> 很好"], ["002", "X", "不愿意", "价格 & 功能"],
            ["003", "Y", "愿意", "A<B>C 建议"], ["004", "Y", "不愿意", ""]])
html_dict = {
    "schema_version": "statflow-v1", "dictionary_version": "html-label-dict-v1",
    "source": {"csv": "html_label_case.csv", "encoding": "utf-8", "bom": "auto"},
    "record_id_column": "col01",
    "columns": [
        {"column_id": "col01", "ordinal": 1, "name": "编号", "label": "编号", "type": "id_text", "role": "record_id", "preserve_leading_zeros": True, "missing_tokens": []},
        {"column_id": "col02", "ordinal": 2, "name": "分组", "label": "分组", "type": "single_choice", "options": ["X", "Y"], "missing_tokens": [""]},
        {"column_id": "col03", "ordinal": 3, "name": "付费意愿", "label": "付费意愿 <script>alert('x')</script>", "type": "single_choice",
         "options": ["愿意", "不愿意"], "option_labels": {"愿意": "A & <b>推荐</b>", "不愿意": "不愿意"}, "missing_tokens": [""]},
        {"column_id": "col04", "ordinal": 4, "name": "建议", "label": "建议", "type": "text", "missing_tokens": [""]},
    ],
    "missing": {"blank_is_missing": True, "tokens": [""]}, "skip_rules": [], "screening_rules": [],
    "analysis_defaults": {"significance_alpha": 0.05},
}
wjson(FIX / "boundaries" / "html_label_dict.json", html_dict)

# ---------- invalid / empty ----------
(FIX / "invalid" / "unclosed_quote.csv").write_text(
    "编号,名称,金额\n001,正常,10\n002,\"未闭合,20\n", encoding="utf-8", newline="\n")
(FIX / "invalid" / "ragged_row.csv").write_text(
    "编号,名称,金额\n001,正常,10\n002,少一列\n003,正常,30\n", encoding="utf-8", newline="\n")
(FIX / "invalid" / "empty_file.csv").write_bytes(b"")
# duplicate columns (valid CSV, warning expected)
(FIX / "empty" / "header_only.csv").write_text("编号,名称,金额\n", encoding="utf-8", newline="\n")
write_rows(FIX / "boundaries" / "duplicate_columns.csv", ["编号", "得分", "得分", "备注"],
           [["001", 4, 5, "正常"], ["002", "", 3, "空值"]])

# ---------- simulated survey dict ----------
sim_dict = {
    "schema_version": "statflow-v1", "dictionary_version": "ai-survey-500-dict-v1",
    "source": {"csv": "ai_survey_500.csv", "encoding": "utf-8", "bom": "auto"},
    "record_id_column": "col01",
    "columns": [
        {"column_id": "col01", "ordinal": 1, "name": "编号", "label": "样本编号", "type": "id_text", "role": "record_id", "preserve_leading_zeros": True, "missing_tokens": []},
        {"column_id": "col02", "ordinal": 2, "name": "年级", "label": "年级", "type": "single_choice",
         "options": ["大一", "大二", "大三", "大四", "研究生"], "missing_tokens": [""]},
        {"column_id": "col03", "ordinal": 3, "name": "常用工具", "label": "常用 AI 工具", "type": "multi_select",
         "separator": "|", "options": ["ChatGPT", "文心一言", "豆包", "Kimi", "其他", "无"], "blank_is_missing": True, "missing_tokens": [""]},
        {"column_id": "col04", "ordinal": 4, "name": "使用频率", "label": "AI 使用频率", "type": "ordinal",
         "scale": [1, 2, 3, 4, 5], "reverse_scored": False, "missing_tokens": [""]},
        {"column_id": "col05", "ordinal": 5, "name": "依赖程度", "label": "AI 依赖程度", "type": "ordinal",
         "scale": [1, 2, 3, 4, 5], "reverse_scored": True, "reverse_formula": "6 - raw", "missing_tokens": [""]},
        {"column_id": "col06", "ordinal": 6, "name": "付费意愿", "label": "付费意愿", "type": "ordinal",
         "scale": [1, 2, 3, 4, 5], "reverse_scored": False, "missing_tokens": [""]},
        {"column_id": "col07", "ordinal": 7, "name": "月付费金额", "label": "月付费金额（元）", "type": "numeric_integer",
         "missing_tokens": [""]},
        {"column_id": "col08", "ordinal": 8, "name": "建议", "label": "开放建议", "type": "text", "missing_tokens": [""]},
        {"column_id": "col09", "ordinal": 9, "name": "作答时长秒", "label": "作答时长（秒）", "type": "numeric_integer", "missing_tokens": [""]},
    ],
    "missing": {"blank_is_missing": True, "tokens": [""],
                "note": "空白按漏答处理；跳答规则命中的空白记为 skipped"},
    "skip_rules": [
        {"rule_id": "SK_PAY_AMOUNT", "name": "不付费者跳过月付费金额", "when": {"column_id": "col06", "op": "eq", "value": "1"},
         "affects": ["col07"], "expect": "missing", "state_if_missing": "skipped",
         "message": "付费意愿=1 时月付费金额应留空"}
    ],
    "screening_rules": [
        {"rule_id": "R_TIME_SHORT", "name": "作答时间过短", "type": "threshold", "column_id": "col09", "op": "lt", "value": 30,
         "when_missing": "not_applicable", "message": "作答时长少于 30 秒"},
        {"rule_id": "R_AMOUNT_NEG", "name": "金额为负", "type": "threshold", "column_id": "col07", "op": "lt", "value": 0,
         "when_missing": "not_applicable", "message": "月付费金额小于 0"},
    ],
    "reliability": {"scale_id": "scale_ai_attitude", "label": "AI 态度三题量表",
                    "item_column_ids": ["col04", "col05", "col06"], "reverse_item_column_ids": ["col05"],
                    "sample_rule": "complete_case", "complete_case_required": True},
    "analysis_defaults": {"excluded_record_policy": "manual_review_required", "significance_alpha": 0.05,
                          "quantile_method": "type7_linear", "variance": "sample_n_minus_1"},
}
wjson(FIX / "simulated" / "ai_survey_dict.json", sim_dict)

# fixture manifest (hashes populated after sim generation by finalize step; placeholders here)
manifest = {
    "schema_version": "statflow-v1", "fixture_set": "p1-v1", "generated_local": "2026-12-21",
    "files": {},
    "note": "fixtures 仅用于接口验证与算法手算测试，不是真实调研数据；complete manifest 见本文件"
}
wjson(FIX / "manifest.json", manifest)
print("fixtures written to", FIX, "acceptance sha", sha(acc_bytes), "expected keys", list(expected.keys()))
