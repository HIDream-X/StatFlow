import json
from pathlib import Path
BASE = Path(r"D:\csvbench_work\statflow_5_8")
S1 = BASE / "gui_sessions/session1_C_click_chain/程序/live_runs"
S2 = BASE / "gui_sessions/session2_engine_and_input_switch/程序/live_runs"
SA = BASE / "gui_sessions/session_engine_A/程序/live_runs"

def sig(p):
    j = json.load(open(p, encoding="utf-8"))
    r = j.get("results") or {}
    out = {"file": p.name, "rid": j.get("request_id"), "status": j.get("status"), "engine": (j.get("engine") or {}).get("engine_id"),
           "config": (j.get("engine") or {}).get("config_id")}
    if r.get("sample_flow"):
        f = r["sample_flow"]
        out["flow"] = [f.get("total"), f.get("active"), f.get("excluded"), f.get("pending_review")]
        out["excluded_ids"] = f.get("excluded_ids"); out["active_ids"] = f.get("active_ids")
    for d in r.get("descriptive") or []:
        if d.get("column_id") in ("col03", "col02"):
            out[d["column_id"]] = {k: d.get(k) for k in ("n", "mean", "sample_variance", "min", "q1", "median", "q3", "max")}
    ms = (r.get("coding") or {}).get("multi_select", {}).get("col04")
    if ms:
        out["multi"] = {"answered": ms.get("valid_respondents_answered"), "total": ms.get("total_selections"),
                        "A": (ms.get("options", {}).get("A") or {}).get("selected_by"),
                        "B": (ms.get("options", {}).get("B") or {}).get("selected_by"),
                        "case_pct": (ms.get("options", {}).get("A") or {}).get("case_percent"),
                        "resp_pct": (ms.get("options", {}).get("A") or {}).get("response_percent"),
                        "denominator_score": (ms.get("options", {}).get("A") or {}).get("selected_by")}
    a = r.get("reliability_alpha")
    if a:
        out["alpha"] = {"status": a.get("status"), "alpha": a.get("alpha"), "k": a.get("k"), "n_used": a.get("n_used"),
                        "deleted": a.get("deleted_item_alpha")}
    if r.get("chi_square"):
        c = r["chi_square"][0]
        out["chi"] = {k: c.get(k) for k in ("chi2", "df", "p_value", "method", "reject_h0_at_0.05", "expected_lt_5_cells", "warnings")}
    if r.get("crosstabs"):
        ct = r["crosstabs"][0]
        out["crosstab"] = {k: ct.get(k) for k in ("row_var", "col_var", "observed", "row_totals", "col_totals", "n")}
    return out

for p in sorted(S1.glob("p2_analysis_*.json")):
    print(json.dumps(sig(p), ensure_ascii=False))
for p in sorted(S2.glob("p2_analysis_*.json")):
    print(json.dumps(sig(p), ensure_ascii=False))
print("A failure:", json.dumps(sig(SA / "p2_analysis_20261223_183948_673.json"), ensure_ascii=False))
print("A chi:", json.dumps(sig(SA / "p2_analysis_20261223_183953_039.json"), ensure_ascii=False))
