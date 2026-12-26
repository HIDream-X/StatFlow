#!/usr/bin/env python3
"""Stage 5.7b questionnaire processing & statistics audit for StatFlowCli.exe `analyze`.

Compares real product output against:
  - frozen P1 hand-calculable answers (expected_analysis.json + docs/可手算验收用例_v1.md)
  - independent Python recomputation (Fraction / statistics / scipy) for alpha and chi-square
  - boundary fixtures (alpha non-perfect / constant / one item / insufficient / missing item;
    chi-square 100 / sparse / zero-margin / row-missing / df=0; quantile edge)
  - dictionary validation error paths (E_DICTIONARY, details.path) and review-log semantics
  - engine parity (B-F same results, A refuses complex input, A works on plain)
  - cache fingerprint invalidation, cancel and worker-crash paths
  - chi-square survival function validation against scipy.stats.chi2.sf (grid test)

All recorded paths are workspace-relative. Evidence -> --evidence-dir.
"""
import argparse
import copy
import json
import math
import os
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

TOL = 1e-9


def load_ref_tools(p1: Path):
    sys.path.insert(0, str(p1 / "tools"))
    import statflow_ref  # noqa: E402
    return statflow_ref


def ref_records(ref, path: Path):
    raw = path.read_bytes()
    bom = raw[:3] == b"\xef\xbb\xbf"
    text = (raw[3:] if bom else raw).decode("utf-8")
    pos = 0
    rows = []
    while pos < len(text):
        fields, pos, _ = ref.parse_next_record(text, pos)
        if fields is None:
            break
        rows.append(list(fields))
    return rows[0], rows[1:]


class Audit:
    def __init__(self, exe: Path, ws: Path, p1: Path, tests_dir: Path, evdir: Path, probe: Path = None):
        self.exe = exe
        self.ws = ws
        self.p1 = p1
        self.tests = tests_dir
        self.evdir = evdir
        self.probe = probe
        self.evrel = evdir.relative_to(ws).as_posix()
        self.p1rel = p1.relative_to(ws).as_posix()
        self.trel = tests_dir.relative_to(ws).as_posix()
        self.ref = load_ref_tools(p1)
        self.golden = json.loads((p1 / "fixtures/acceptance/expected_analysis.json").read_text(encoding="utf-8"))
        self.errors = []
        self.checks = 0
        for sub in ("analysis", "events", "review_logs", "dict_invalid", "work"):
            (evdir / sub).mkdir(parents=True, exist_ok=True)

    def rel(self, p: Path) -> str:
        return p.relative_to(self.ws).as_posix()

    def check(self, cond, msg):
        self.checks += 1
        if not cond:
            self.errors.append(msg)
            print("CHECK FAILED:", msg)
        return bool(cond)

    def check_close(self, actual, expected, msg, tol=TOL):
        if expected is None or actual is None:
            return self.check(actual is None and expected is None, f"{msg}: {actual!r} != {expected!r}")
        return self.check(abs(actual - expected) <= tol * max(1.0, abs(expected)),
                          f"{msg}: {actual!r} != {expected!r}")

    def run(self, args, cwd=None, env=None, timeout=240):
        e = os.environ.copy()
        for k in ("STATFLOW_TEST_CANCEL_AFTER_RECORDS", "STATFLOW_PYTHON_WORKER", "STATFLOW_PYTHON"):
            e.pop(k, None)
        if env:
            e.update(env)
        # Absolute exe path: Python on Windows resolves a relative executable against the
        # parent process cwd, not the child cwd.
        r = subprocess.run([str(self.exe)] + args, cwd=str(cwd or self.ws), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=e, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", errors="replace"), r.stderr.decode("utf-8", errors="replace")

    @staticmethod
    def parse_events(stdout):
        return [json.loads(l) for l in stdout.splitlines() if l.strip()]

    def write_review_log(self, tag, actions):
        rel = f"{self.evrel}/review_logs/{tag}.jsonl"
        p = self.ws / rel
        if actions is None:
            return None
        p.write_text("\n".join(json.dumps(a, ensure_ascii=False) for a in actions) + ("\n" if actions else ""),
                     encoding="utf-8", newline="\n")
        return rel

    def analyze(self, tag, input_rel, dict_rel, engine, actions=None, review_id=None, config=None,
                env=None, extra=None):
        review_rel = self.write_review_log(tag, actions)
        out_rel = f"{self.evrel}/analysis/{tag}.json"
        cmd = ["analyze", "--input", input_rel, "--dict", dict_rel, "--engine", engine, "--out", out_rel,
               "--request-id", review_id or f"audit_{tag}"]
        if review_rel:
            cmd += ["--review-log", review_rel]
        if config:
            cmd += ["--config-id", config]
        if extra:
            cmd += extra
        rc, out, err = self.run(cmd, env=env)
        (self.evdir / "events" / f"{tag}.events.jsonl").write_text(out, encoding="utf-8")
        p = self.ws / out_rel
        res = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        return {"rc": rc, "res": res, "events": self.parse_events(out), "err": err, "out_rel": out_rel,
                "review_rel": review_rel, "tag": tag}

    # ---------- checks on result envelopes/events ----------
    def check_ok(self, r, engine="E"):
        res = r["res"]
        if not self.check(r["rc"] == 0 and res is not None and res.get("status") == "ok"
                          and res.get("ok") is True and res.get("result_kind") == "analysis",
                          f"{r['tag']}: ok envelope rc={r['rc']} status={res.get('status') if res else None} err={r['err'][:160]}"):
            return False
        evs = r["events"]
        keys = ["schema_version", "operation", "request_id", "sequence", "timestamp_utc", "event", "stage",
                "message", "engine_id", "config_id", "records_processed", "records_total", "status",
                "exit_code", "error_code", "valid", "result_file", "warning_code"]
        self.check(len(evs) >= 3, f"{r['tag']}: expected >=3 events, got {len(evs)}")
        for i, e in enumerate(evs):
            self.check(list(e.keys()) == keys, f"{r['tag']}: event[{i}] keys/order mismatch")
            self.check(e["sequence"] == i + 1 and e["operation"] == "analyze", f"{r['tag']}: event[{i}] seq/op")
        self.check(evs[0]["event"] == "started", f"{r['tag']}: first event not started")
        self.check(evs[-1]["event"] == "completed" and evs[-1]["status"] == "ok" and evs[-1]["exit_code"] == 0
                   and evs[-1]["valid"] is True and evs[-1]["engine_id"] == engine,
                   f"{r['tag']}: terminal event mismatch")
        self.check(res["engine"]["engine_id"] == engine and res["producer"]["name"] == "StatFlowCli"
                   and res["producer"]["role"] == "product", f"{r['tag']}: engine/producer block")
        self.check(res["results"]["analysis_meta"]["engine_id"] == engine, f"{r['tag']}: meta engine")
        text = json.dumps(res, ensure_ascii=False)
        self.check("D:\\\\" not in text and "D:/" not in text, f"{r['tag']}: absolute path leaked in result")
        return True

    def check_failed(self, r, code, exit_code, expected_path=None):
        res = r["res"]
        if not self.check(r["rc"] == exit_code and res is not None and res.get("status") == "failed"
                          and res.get("ok") is False and res.get("error", {}).get("code") == code,
                          f"{r['tag']}: expected {code}/{exit_code}, got rc={r['rc']} res_code={res.get('error', {}).get('code') if res else None} err={r['err'][:120]}"):
            return False
        if expected_path is not None:
            got_path = res["error"]["details"].get("path")
            self.check(got_path == expected_path, f"{r['tag']}: error path {got_path!r} != {expected_path!r}")
        evs = r["events"]
        self.check(evs and evs[-1]["event"] == "failed" and evs[-1]["exit_code"] == exit_code
                   and evs[-1]["error_code"] == code, f"{r['tag']}: failed terminal event")
        return True

    # ---------- helpers on results ----------
    @staticmethod
    def desc(res, cid):
        for d in res["results"]["descriptive"]:
            if d["column_id"] == cid:
                return d
        return None

    @staticmethod
    def chi(res, rcid, ccid):
        for c in res["results"]["chi_square"]:
            if c["row_column_id"] == rcid and c["col_column_id"] == ccid:
                return c
        return None

    @staticmethod
    def ct(res, rcid, ccid):
        for c in res["results"]["crosstabs"]:
            if c["row_column_id"] == rcid and c["col_column_id"] == ccid:
                return c
        return None

    def strip_meta(self, res):
        r = copy.deepcopy(res["results"])
        r.pop("analysis_meta", None)
        return r

    # ---------- golden acceptance assertions ----------
    def check_acceptance_golden(self, res, state):
        g = self.golden
        R = res["results"]
        chk = self.check
        chk(R["preview_summary"]["record_count"] == 5 and R["preview_summary"]["column_count"] == 8, f"{state}: preview_summary counts")
        chk(R["preview_summary"]["column_ids"] == g["preview"]["column_ids"], f"{state}: column ids")
        chk(R["preview_summary"]["record_ids"] == g["preview"]["record_ids"], f"{state}: record ids")
        flow = R["sample_flow"]
        scr = R["screening"]
        if state == "before_review":
            exp = g["screening"]["states"]["before_review"]
            chk(flow["total"] == exp["total"] and flow["active"] == exp["active"] and flow["excluded"] == exp["excluded"]
                and flow["pending_review"] == exp["pending_review"], f"{state}: flow {flow} != {exp}")
            chk(scr["pending_review_count"] == 1, f"{state}: pending_review_count")
        elif state == "after_exclude":
            exp = g["screening"]["states"]["after_manual_exclude_005"]
            chk(flow["total"] == exp["total"] and flow["active"] == exp["active"] and flow["excluded"] == exp["excluded"]
                and flow["pending_review"] == exp["pending_review"] and flow["excluded_ids"] == exp["excluded_ids"],
                f"{state}: flow {flow} != {exp}")
            chk(flow["active_ids"] == g["valid_after_exclude_ids"], f"{state}: active_ids {flow['active_ids']}")
            chk(scr["pending_review_count"] == 0, f"{state}: pending_review_count")
        elif state == "after_undo":
            exp = g["screening"]["states"]["after_undo"]
            chk(flow["total"] == exp["total"] and flow["active"] == exp["active"] and flow["excluded"] == exp["excluded"]
                and flow["pending_review"] == exp["pending_review"] and flow["excluded_ids"] == exp["excluded_ids"],
                f"{state}: flow {flow} != {exp}")
            chk(scr["pending_review_count"] == 1, f"{state}: pending_review_count")
        chk(scr["rule_hits"] == g["screening"]["rule_hits"], f"{state}: rule_hits {scr['rule_hits']} != golden")
        chk(scr["hit_records_distinct"] == g["screening"]["hit_records_distinct"], f"{state}: hit_records_distinct")
        chk([r["rule_id"] for r in scr["rules"]] == g["screening"]["rules"], f"{state}: rule order")
        if state != "after_exclude":
            return
        # ---- golden numeric values are defined for the 005-excluded sample ----
        d = self.desc(res, "col03")
        gd = g["descriptive"]["金额"]
        chk(d is not None and d["name"] == "金额" and d["column_id"] == "col03", f"{state}: descriptive col03 name/id")
        if d:
            chk(d["n"] == gd["n"] and d["missing"] == gd["missing"], f"{state}: amount n/missing")
            self.check_close(d["mean"], gd["mean"], f"{state}: amount mean")
            self.check_close(d["sample_variance"], gd["sample_variance"], f"{state}: amount variance")
            self.check_close(d["sample_sd"], gd["sample_sd"], f"{state}: amount sd")
            chk(d["min"] == gd["min"] and d["max"] == gd["max"], f"{state}: amount min/max")
            self.check_close(d["median"], gd["median"], f"{state}: amount median")
            self.check_close(d["q1"], gd["q1"], f"{state}: amount q1")
            self.check_close(d["q3"], gd["q3"], f"{state}: amount q3")
            chk(d["quantile_method"] == "type7_linear" and d["variance"] == "sample_n_minus_1", f"{state}: amount method")
            chk(d["sum"] == 100, f"{state}: amount sum")
        # reverse
        rv = R["coding"]["reverse_scores"]["col06"]
        grv = g["reverse_scoring"]["col06"]
        chk(rv["formula"] == grv["formula"] and rv["reverse_item_ids"] == grv["reverse_item_ids"], f"{state}: reverse meta")
        chk(rv["values"] == grv["values"], f"{state}: reverse values {rv['values']}")
        # multi-select
        m = R["coding"]["multi_select"]["col04"]
        gm = g["multi_select"]["col04"]
        for k in ("separator", "valid_respondents_answered", "missing_respondents", "answered_ids", "missing_ids",
                  "total_selections"):
            chk(m[k] == gm[k], f"{state}: multi {k} {m[k]!r} != {gm[k]!r}")
        for opt, go in gm["options"].items():
            mo = m["options"][opt]
            chk(mo["selected_by"] == go["selected_by"] and mo["ids"] == go["ids"], f"{state}: multi option {opt}")
            self.check_close(mo["case_percent"], go["case_percent"], f"{state}: multi case_percent {opt}")
            self.check_close(mo["response_percent"], go["response_percent"], f"{state}: multi response_percent {opt}")
        chk(m["denominator_rules"] == gm["denominator_rules"], f"{state}: multi denominator rules")
        # alpha
        a = R["reliability_alpha"]
        ga = g["reliability_alpha"]["acceptance"]
        chk(a["k"] == ga["k"] and a["n_used"] == ga["n"] and a["sample_rule"] == ga["sample_rule"], f"{state}: alpha k/n/rule")
        chk(a["item_column_ids"] == ga["item_column_ids"], f"{state}: alpha items")
        chk(a["reverse_item_column_ids"] == ga["reverse_item_ids"], f"{state}: alpha reverse items")
        chk(a["item_scores_after_reverse"] == ga["item_scores_after_reverse"], f"{state}: alpha item scores")
        for i, v in enumerate(ga["item_variances"]):
            self.check_close(a["item_variances"][i], v, f"{state}: alpha item variance[{i}]")
        chk(a["total_scores"] == ga["total_scores"], f"{state}: alpha total scores")
        self.check_close(a["total_variance"], ga["total_variance"], f"{state}: alpha total variance")
        self.check_close(a["alpha"], ga["alpha"], f"{state}: alpha value")
        chk(a["alpha_exact"] == ga["alpha_exact"], f"{state}: alpha exact {a['alpha_exact']!r}")
        for k, v in ga["deleted_item_alpha"].items():
            self.check_close(a["deleted_item_alpha"][k], v, f"{state}: deleted alpha {k}")
        chk(a["status"] == "computable" and a["reason_code"] is None, f"{state}: alpha status")
        chk(a["used_record_ids"] == ["rec_000001", "rec_000002", "rec_000003", "rec_000004"], f"{state}: alpha used ids")
        chk(a["n_in_file"] == 4 and a["n_excluded_missing"] == 0, f"{state}: alpha n_in_file/excluded")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--ws", required=True)
    ap.add_argument("--p1", required=True)
    ap.add_argument("--probe", default="", help="chi2_probe.exe path for chi-square validation vs scipy")
    ap.add_argument("--evidence-dir", required=True)
    args = ap.parse_args()
    ws = Path(args.ws).resolve()
    exe = Path(args.exe).resolve()
    p1 = Path(args.p1).resolve()
    tests_dir = p1.parent / "tests"
    evdir = Path(args.evidence_dir).resolve()
    probe = Path(args.probe).resolve() if args.probe else None
    A = Audit(exe, ws, p1, tests_dir, evdir, probe)
    R = A.rel
    G = A.golden
    FX = p1 / "fixtures"
    TF = tests_dir / "fixtures_5_7b"

    acc = FX / "acceptance/acceptance.csv"
    plain = FX / "acceptance/acceptance_plain.csv"
    acc_dict = FX / "acceptance/acceptance_dict.json"
    sim = FX / "simulated/ai_survey_500.csv"
    sim_dict = FX / "simulated/ai_survey_dict.json"
    sim_manifest = json.loads((FX / "simulated/sim_manifest.json").read_text(encoding="utf-8"))

    # ================= 1. acceptance: engines parity + golden =================
    base_results = {}
    for engine in ("B", "C", "D", "E", "F"):
        r = A.analyze(f"acc_{engine}_review", R(acc), R(acc_dict), engine,
                      actions=[{"action": "exclude", "record_id": "005"}])
        if A.check_ok(r, engine):
            A.check_acceptance_golden(r["res"], "after_exclude")
            base_results[engine] = A.strip_meta(r["res"])
    for engine in ("C", "D", "E", "F", "B"):
        if "E" in base_results and engine in base_results:
            A.check(base_results[engine] == base_results["E"],
                    f"engine {engine} acceptance results differ from engine E (excluding analysis_meta)")
    # review states
    r_none = A.analyze("acc_E_none", R(acc), R(acc_dict), "E")
    if A.check_ok(r_none, "E"):
        A.check_acceptance_golden(r_none["res"], "before_review")
    r_undo = A.analyze("acc_E_exclude_undo", R(acc), R(acc_dict), "E",
                       actions=[{"action": "exclude", "record_id": "005"}, {"action": "undo", "record_id": "005"}])
    if A.check_ok(r_undo, "E"):
        A.check_acceptance_golden(r_undo["res"], "after_undo")
        A.check(r_undo["res"]["results"]["screening"]["review_state"]["applied_actions"] ==
                [{"sequence": 1, "action": "exclude", "record_id": "005"},
                 {"sequence": 2, "action": "undo", "record_id": "005"}], "applied review actions log")
    # extra: exclude a non-hit record keeps 005 pending
    r_nh = A.analyze("acc_E_exclude_nohit", R(acc), R(acc_dict), "E", actions=[{"action": "exclude", "record_id": "001"}])
    if A.check_ok(r_nh, "E"):
        f = r_nh["res"]["results"]["sample_flow"]
        A.check(f["active"] == 4 and f["excluded_ids"] == ["001"] and f["pending_review"] == 1
                and f["waiting_review_ids"] == ["005"] and f["active_ids"] == ["002", "003", "004", "005"],
                f"exclude non-hit record flow {f}")
    # engine A: refuses complex; accepts plain with identical statistics
    r_a = A.analyze("acc_A_complex", R(acc), R(acc_dict), "A")
    res_a = r_a["res"]
    A.check(r_a["rc"] == 5 and res_a is not None and res_a["status"] == "unsupported"
            and res_a["ok"] is False and res_a["error"]["code"] == "E_ENGINE_UNSUPPORTED"
            and res_a["error"]["details"]["first_offending_record_id"] == "rec_000002"
            and res_a["error"]["details"]["first_offending_column_id"] == "col08",
            f"analyze engine A complex: rc={r_a['rc']} status={res_a.get('status') if res_a else None}")
    A.check(r_a["events"] and r_a["events"][-1]["event"] == "completed"
            and r_a["events"][-1]["status"] == "unsupported" and r_a["events"][-1]["exit_code"] == 5,
            "analyze engine A unsupported terminal event")
    r_plain = A.analyze("acc_plain_A_review", R(plain), R(acc_dict), "A", actions=[{"action": "exclude", "record_id": "005"}])
    if A.check_ok(r_plain, "A"):
        A.check(A.strip_meta(r_plain["res"]) == base_results.get("E"), "plain csv via engine A results differ from complex via E")
    r_plain_E = A.analyze("acc_plain_E_review", R(plain), R(acc_dict), "E", actions=[{"action": "exclude", "record_id": "005"}])
    if A.check_ok(r_plain_E, "E"):
        A.check(A.strip_meta(r_plain_E["res"]) == base_results.get("E"), "plain csv via E differs from complex via E")

    # ================= 2. alpha boundaries =================
    def alpha_case(tag, csv_name, dict_name, expected_k, expected_n_used=None):
        r = A.analyze(tag, R(FX / "boundaries" / csv_name) if (FX / "boundaries" / csv_name).exists() else R(TF / csv_name),
                      R(TF / dict_name) if (TF / dict_name).exists() else R(FX / "boundaries" / dict_name), "E")
        return r

    nonp = alpha_case("alpha_nonperfect", "alpha_nonperfect.csv", "alpha_plain_dict.json", 3)
    if A.check_ok(nonp, "E"):
        a = nonp["res"]["results"]["reliability_alpha"]
        gp = G["reliability_alpha"]["nonperfect_case"]
        A.check(a["k"] == gp["k"] and a["n_used"] == gp["n"], "nonperfect k/n")
        prod_scores = list(a["item_scores_after_reverse"].values())
        gold_scores = list(gp["item_scores"].values())
        A.check(prod_scores == gold_scores, f"nonperfect item scores {prod_scores} != {gold_scores}")
        for i, v in enumerate(gp["item_variances"]):
            A.check_close(a["item_variances"][i], v, f"nonperfect item variance[{i}]")
        A.check_close(a["total_variance"], gp["total_variance"], "nonperfect total variance")
        A.check_close(a["alpha"], gp["alpha"], "nonperfect alpha")
        A.check(a["alpha_exact"] == gp["alpha_exact"], f"nonperfect alpha_exact {a['alpha_exact']!r}")
        gold_del = list(gp["deleted_item_alpha"].values())
        prod_del = [a["deleted_item_alpha"].get(f"drop_{cid}") for cid in a["item_column_ids"]]
        A.check(len(prod_del) == len(gold_del), "nonperfect deleted alpha length")
        for i, v in enumerate(gold_del):
            A.check_close(prod_del[i], v, f"nonperfect deleted[{i}]")
        A.check(a["status"] == "computable", "nonperfect status")

    const = alpha_case("alpha_constant", "alpha_constant.csv", "alpha_plain_dict.json", 3)
    if A.check_ok(const, "E"):
        a = const["res"]["results"]["reliability_alpha"]
        gc = G["reliability_alpha"]["boundaries"]["constant_scale"]
        A.check(a["k"] == gc["k"] and a["n_used"] == gc["n"] and a["alpha"] is None
                and a["status"] == gc["status"] and a["reason_code"] == gc["reason_code"],
                f"constant alpha boundary {a['status']}/{a['reason_code']}")
        A.check_close(a["total_variance"], 0.0, "constant total variance")

    one = alpha_case("alpha_one_item", "alpha_one_item.csv", "alpha_one_item_dict.json", 1)
    if A.check_ok(one, "E"):
        a = one["res"]["results"]["reliability_alpha"]
        go = G["reliability_alpha"]["boundaries"]["one_item"]
        A.check(a["k"] == go["k"] and a["status"] == go["status"] and a["reason_code"] == go["reason_code"]
                and a["alpha"] is None, f"one item alpha boundary {a['status']}/{a['reason_code']} k={a['k']}")
        A.check(a["deleted_item_alpha"] is None, "one item deleted_item_alpha null")

    ins = alpha_case("alpha_insufficient", "alpha_insufficient.csv", "alpha_plain_dict.json", 3)
    if A.check_ok(ins, "E"):
        a = ins["res"]["results"]["reliability_alpha"]
        gi = G["reliability_alpha"]["boundaries"]["insufficient_samples"]
        A.check(a["n_used"] == gi["n"] and a["status"] == gi["status"] and a["reason_code"] == gi["reason_code"]
                and a["alpha"] is None and a["item_variances"] is None, f"insufficient alpha boundary {a['status']}/{a['reason_code']}")
    # insufficient fixture is in fixtures/boundaries
    # (alpha_case resolved it from boundaries folder; dict from tests fixtures)
    # missing-item fixture uses reverse dict
    miss = A.analyze("alpha_missing_item", R(FX / "boundaries/alpha_missing_item.csv"), R(TF / "alpha_reverse_dict.json"), "E")
    if A.check_ok(miss, "E"):
        a = miss["res"]["results"]["reliability_alpha"]
        gm = G["reliability_alpha"]["boundaries"]["missing_item"]
        A.check(a["k"] == gm["k"] and a["n_used"] == gm["n_used"] and a["n_in_file"] == gm["n_in_file"]
                and a["n_excluded_missing"] == gm["n_excluded_missing"], f"missing item n: {a['n_used']}/{a['n_in_file']}")
        A.check(a["used_record_ids"] == gm["used_record_ids"], f"missing used ids {a['used_record_ids']}")
        for i, v in enumerate(gm["item_variances"]):
            A.check_close(a["item_variances"][i], v, f"missing item variance[{i}]")
        A.check_close(a["total_variance"], gm["total_variance"], "missing total variance")
        A.check_close(a["alpha"], gm["alpha"], "missing alpha")
        gold_del = list(gm["deleted_item_alpha"].values())
        prod_del = [a["deleted_item_alpha"].get(f"drop_{cid}") for cid in a["item_column_ids"]]
        A.check(len(prod_del) == len(gold_del), "missing deleted alpha length")
        for i, v in enumerate(gold_del):
            A.check_close(prod_del[i], v, f"missing deleted[{i}]")

    # ================= 3. chi-square cases =================
    golden_discrepancies = []
    chi_dict = R(FX / "boundaries/chi_square_dict.json")
    c100 = A.analyze("chi_100", R(FX / "boundaries/chi_square_100.csv"), chi_dict, "E")
    if A.check_ok(c100, "E"):
        c = A.chi(c100["res"], "col02", "col03")
        g = G["chi_square"]["case_100"]
        A.check(c is not None, "chi_100 entry present")
        if c:
            A.check(c["observed"] == g["observed"], f"chi_100 observed {c['observed']}")
            A.check(c["row_totals"] == g["row_totals"] and c["col_totals"] == g["col_totals"] and c["n"] == g["n"], "chi_100 margins")
            for rr in range(2):
                for cc in range(2):
                    A.check_close(c["expected"][rr][cc], g["expected"][rr][cc], f"chi_100 expected[{rr}][{cc}]")
                    A.check_close(c["row_percent"][rr][cc], g["row_percent"][rr][cc], f"chi_100 row_percent[{rr}][{cc}]")
                    A.check_close(c["col_percent"][rr][cc], g["col_percent"][rr][cc], f"chi_100 col_percent[{rr}][{cc}]")
            A.check_close(c["chi2"], g["chi2"], "chi_100 chi2")
            A.check(c["df"] == g["df"], "chi_100 df")
            A.check_close(c["p_value"], g["p_value"], "chi_100 p_value")
            A.check_close(c["alpha"], g["alpha"], "chi_100 alpha")
            A.check(c["reject_h0_at_0.05"] == g["reject_h0_at_0.05"], "chi_100 reject")
            A.check(c["warnings"] == g["warnings"] and c["small_expected"] is False, f"chi_100 warnings {c['warnings']}")
            A.check(c["status"] == "ok" and c["method"] == G["chi_square"]["method"], "chi_100 status/method")
        ct = A.ct(c100["res"], "col02", "col03")
        A.check(ct is not None and ct["rows"] == ["X", "Y"] and ct["cols"] == ["愿意", "不愿意"]
                and ct["observed"] == g["observed"] and ct["n"] == 100, "chi_100 crosstab base")
    sparse = A.analyze("chi_sparse", R(FX / "boundaries/chi_square_sparse.csv"), chi_dict, "E")
    if A.check_ok(sparse, "E"):
        c = A.chi(sparse["res"], "col02", "col03")
        g = G["chi_square"]["case_sparse"]
        if c:
            A.check(c["observed"] == g["observed"] and c["row_totals"] == g["row_totals"] and c["col_totals"] == g["col_totals"], "sparse margins")
            for rr in range(2):
                for cc in range(2):
                    A.check_close(c["expected"][rr][cc], g["expected"][rr][cc], f"sparse expected[{rr}][{cc}]")
            A.check_close(c["chi2"], g["chi2"], "sparse chi2")
            A.check_close(c["p_value"], g["p_value"], "sparse p_value")
            # Golden lists expected_lt_5_cells=4, but its own expected matrix [[0.6,2.4],[3.4,13.6]]
            # has only 3 cells < 5. Recompute from the golden matrix and record the discrepancy;
            # the product reports the mathematically consistent count (3).
            gold_lt5 = sum(1 for row in g["expected"] for e in row if 0 < e < 5)
            gold_lt1 = sum(1 for row in g["expected"] for e in row if 0 < e < 1)
            A.check(gold_lt5 == 3, "golden sparse expected matrix should have 3 cells <5")
            A.check(c["expected_lt_5_cells"] == gold_lt5, f"sparse lt5 cells {c['expected_lt_5_cells']} != recomputed {gold_lt5}")
            A.check(c["expected_lt_1_cells"] == gold_lt1 == g["expected_lt_1_cells"], f"sparse lt1 cells {c['expected_lt_1_cells']}")
            A.check(c["warnings"] == g["warnings"], f"sparse warnings {c['warnings']}")
            A.check(c["reject_h0_at_0.05"] is False and c["small_expected"] is True, "sparse reject/small")
            golden_discrepancies.append({
                "fixture": "fixtures/boundaries/chi_square_sparse.csv",
                "field": "chi_square.case_sparse.expected_lt_5_cells",
                "expected_analysis_value": g["expected_lt_5_cells"],
                "recomputed_from_golden_expected_matrix": gold_lt5,
                "product_value": c["expected_lt_5_cells"],
                "note": "golden/check_p1 says 4, but expected matrix [[0.6,2.4],[3.4,13.6]] has 3 cells with 0<E<5; "
                        "warnings and expected_lt_1_cells agree. Product reports the mathematically consistent 3; "
                        "P1 frozen files are not modified; deferred to P2/P1 revision note.",
            })
    zero = A.analyze("chi_zero_margin", R(FX / "boundaries/chi_square_zero_margin.csv"), chi_dict, "E")
    if A.check_ok(zero, "E"):
        c = A.chi(zero["res"], "col02", "col03")
        g = G["chi_square"]["case_zero_margin"]
        if c:
            A.check(c["observed"] == g["observed"] and c["row_totals"] == g["row_totals"] and c["col_totals"] == g["col_totals"], "zero margins")
            A.check(c["status"] == g["status"] and c["reason_code"] == g["reason_code"], f"zero status {c['status']}/{c['reason_code']}")
            A.check(c["expected"] is None and c["chi2"] is None and c["p_value"] is None and c["df"] is None, "zero null tests")
        ct = A.ct(zero["res"], "col02", "col03")
        if ct:
            A.check(ct["row_percent"][0] == [60.0, 40.0] and ct["row_percent"][1] == [None, None], f"zero row_percent {ct['row_percent']}")

    # crosstab missing counts (same chi dict, custom csv)
    cm = A.analyze("crosstab_missing", R(TF / "crosstab_missing.csv"), chi_dict, "E")
    if A.check_ok(cm, "E"):
        ct = A.ct(cm["res"], "col02", "col03")
        c = A.chi(cm["res"], "col02", "col03")
        A.check(ct is not None and ct["observed"] == [[2, 1], [1, 2]] and ct["n"] == 6, f"crosstab missing observed {ct['observed'] if ct else None}")
        A.check(ct["missing"]["row_missing"] == 1 and ct["missing"]["col_missing"] == 1
                and ct["missing"]["pair_missing"] == 2, f"crosstab missing counts {ct['missing']}")
        A.check_close(ct["row_percent"][0][0], 2 / 3 * 100, "crosstab missing row_percent")
        import scipy.stats as st
        exp_chi2 = 2.0 / 3.0
        A.check_close(c["chi2"], exp_chi2, "crosstab missing chi2")
        A.check_close(c["p_value"], float(st.chi2.sf(exp_chi2, 1)), "crosstab missing p (scipy)", tol=1e-10)

    # df=0 (single row category)
    df0 = A.analyze("chi_df_zero", R(TF / "single_row_group.csv"), R(TF / "single_row_group_dict.json"), "E")
    if A.check_ok(df0, "E"):
        c = A.chi(df0["res"], "col02", "col03")
        A.check(c is not None and c["status"] == "not_applicable" and c["reason_code"] == "DF_ZERO"
                and c["df"] == 0 and c["expected"] is None and c["p_value"] is None
                and c["warnings"] == ["W_CHI2_NOT_APPLICABLE"], f"df0 chi entry {c['status'] if c else None}/{c.get('reason_code') if c else None}")
        A.check(df0["res"]["results"]["crosstabs"][0]["observed"] == [[4, 4]], "df0 observed")

    # quantile edge (type 7 on 1..6)
    qe = A.analyze("quantile_edge", R(TF / "quantile_edge.csv"), R(TF / "quantile_edge_dict.json"), "E")
    if A.check_ok(qe, "E"):
        d = A.desc(qe["res"], "col02")
        A.check(d["n"] == 6 and d["mean"] == 3.5 and d["median"] == 3.5, f"quantile edge mean/median {d}")
        A.check_close(d["q1"], 2.25, "quantile edge q1")
        A.check_close(d["q3"], 4.75, "quantile edge q3")
        A.check_close(d["sample_variance"], 3.5, "quantile edge variance")
        A.check(d["min"] == 1 and d["max"] == 6, "quantile edge min/max")

    # ================= 4. simulated 500 (skip rule, value states, alpha) =================
    simr = A.analyze("sim500_D", R(sim), R(sim_dict), "D")
    if A.check_ok(simr, "D"):
        Rr = simr["res"]["results"]
        ex = sim_manifest["expected"]
        chk = A.check
        chk(Rr["sample_flow"]["total"] == 500 and Rr["sample_flow"]["active"] == 500
            and Rr["sample_flow"]["pending_review"] == 5, f"sim flow {Rr['sample_flow']}")
        chk(Rr["sample_flow"]["active_ids"][0] == "0001", "sim leading zero id preserved")
        hits = Rr["screening"]["rule_hits"]
        chk(sorted(hits["R_TIME_SHORT"]) == ["0001", "0002"], f"sim R_TIME_SHORT {hits['R_TIME_SHORT']}")
        chk(sorted(hits["R_AMOUNT_NEG"]) == ["0088", "0188", "0288"], f"sim R_AMOUNT_NEG {hits['R_AMOUNT_NEG']}")
        chk(sorted(Rr["screening"]["hit_records_distinct"]) == sorted(ex["screening_hit_ids_sample"]), "sim distinct hits")
        chk(Rr["screening"]["pending_review_count"] == ex["screening_rule_hits"]["distinct_pending"], "sim pending count")
        sr = Rr["screening"]["skip_rules"][0]
        chk(sr["rule_id"] == "SK_PAY_AMOUNT" and sr["met_rows"] == ex["skip_rule"]["met_rows"]
            and sr["skipped_counts"]["col07"] == ex["skip_rule"]["met_rows"]
            and len(sr["violations"]) == ex["skip_rule"]["violations"], f"sim skip rule {sr}")
        vs = Rr["value_state_counts"]["col07"]
        av = ex["amount_value_states"]
        chk(vs["answered"] == av["answered"] and vs["skipped"] == av["skipped"] and vs["missing"] == av["missing"]
            and vs["zero_within_answered"] == av["zero_within_answered"], f"sim col07 value states {vs}")
        # independent alpha recompute from raw csv via Fraction
        header, rows = ref_records(A.ref, sim)
        item_idx = [3, 4, 5]  # col04, col05(reverse), col06
        Ks = [None, 6, None]
        items = [[], [], []]
        for r in rows:
            ok = True
            vals = []
            for t, idx in enumerate(item_idx):
                raw = r[idx]
                if raw == "":
                    ok = False
                    break
                v = int(raw)
                if Ks[t] is not None:
                    v = Ks[t] - v
                vals.append(v)
            if not ok:
                continue
            for t in range(3):
                items[t].append(Fraction(vals[t]))
        n = len(items[0])
        def fvar(xs):
            m = sum(xs) / len(xs)
            return sum((x - m) ** 2 for x in xs) / (len(xs) - 1)
        ivars = [fvar(x) for x in items]
        totals = [sum(items[t][i] for t in range(3)) for i in range(n)]
        tvar = fvar(totals)
        alpha = Fraction(3, 2) * (1 - sum(ivars) / tvar)
        a = Rr["reliability_alpha"]
        chk(a["n_used"] == n, f"sim alpha n_used {a['n_used']} != {n}")
        A.check_close(a["alpha"], float(alpha), "sim alpha vs independent Fraction", tol=1e-12)
        chk(a["alpha_exact"] == str(alpha.numerator) if alpha.denominator == 1 else a["alpha_exact"] == f"{alpha.numerator}/{alpha.denominator}",
            f"sim alpha_exact {a['alpha_exact']} vs {alpha}")
        A.check_close(a["total_variance"], float(tvar), "sim total variance vs independent", tol=1e-12)
        for t in range(3):
            A.check_close(a["item_variances"][t], float(ivars[t]), f"sim item variance[{t}]", tol=1e-12)
        # open text must not be echoed into analysis JSON
        txt = json.dumps(simr["res"], ensure_ascii=False)
        for forbidden in ("<script>alert", "多选题看个答案", "问卷对导入"):
            chk(forbidden not in txt, f"sim open-text leaked into analysis JSON: {forbidden!r}")

    # ================= 5. html label case (labels raw in JSON; crosstab correct) =================
    hl = A.analyze("html_label", R(FX / "boundaries/html_label_case.csv"), R(FX / "boundaries/html_label_dict.json"), "E")
    if A.check_ok(hl, "E"):
        Rr = hl["res"]["results"]
        ct = A.ct(hl["res"], "col02", "col03")
        A.check(ct is not None and ct["observed"] == [[1, 1], [1, 1]] and ct["n"] == 4, "html label crosstab observed")
        fr = Rr["frequencies"]["col03"]
        A.check(fr["label"] == "付费意愿 <script>alert('x')</script>", "html label literal preserved in JSON for later escaping")
        A.check(fr["categories"][0]["label"] == "A & <b>推荐</b>", "option label literal preserved in JSON")
        txt = json.dumps(Rr, ensure_ascii=False)
        A.check("<img src=x onerror=" not in txt, "html label case open text not echoed")

    # ================= 6. dictionary validation errors =================
    base_dict = json.loads(acc_dict.read_text(encoding="utf-8"))
    def add_skip(d, bad_affect=True, bad_state=False):
        r = {"rule_id": "SK_BAD", "name": "测试跳答", "when": {"column_id": "col05", "op": "eq", "value": "1"},
             "affects": ["col99" if bad_affect else "col08"], "expect": "missing",
             "state_if_missing": "missing" if bad_state else "skipped"}
        d["skip_rules"] = [r]
    muts = [
        ("del_missing", lambda d: d.pop("missing"), "missing"),
        ("col0_name", lambda d: d["columns"][0].__setitem__("name", "编号X"), "columns[0].name"),
        ("scr_unknown_col", lambda d: d["screening_rules"][0].__setitem__("column_id", "col99"), "screening_rules[0].column_id"),
        ("scr_non_numeric", lambda d: d["screening_rules"][0].__setitem__("column_id", "col08"), "screening_rules[0].column_id"),
        ("sep_empty", lambda d: d["columns"][3].__setitem__("separator", ""), "columns[3].separator"),
        ("sep_two", lambda d: d["columns"][3].__setitem__("separator", "||"), "columns[3].separator"),
        ("reverse_formula_bad", lambda d: d["columns"][5].__setitem__("reverse_formula", "5 - raw"), "columns[5].reverse_formula"),
        ("reverse_formula_missing", lambda d: d["columns"][5].pop("reverse_formula"), "columns[5].reverse_formula"),
        ("scale_empty", lambda d: d["columns"][4].__setitem__("scale", []), "columns[4].scale"),
        ("dup_col_id", lambda d: d["columns"][1].__setitem__("column_id", "col01"), "columns[1].column_id"),
        ("col_count", lambda d: d.__setitem__("columns", d["columns"][:-1]), "columns"),
        ("rel_unknown_item", lambda d: d["reliability"]["item_column_ids"].__setitem__(0, "col99"), "reliability.item_column_ids[0]"),
        ("rel_non_ordinal", lambda d: d["reliability"]["item_column_ids"].__setitem__(0, "col02"), "reliability.item_column_ids[0]"),
        ("dict_version_empty", lambda d: d.__setitem__("dictionary_version", ""), "dictionary_version"),
        ("schema_bad", lambda d: d.__setitem__("schema_version", "statflow-v9"), "schema_version"),
        ("source_encoding", lambda d: d["source"].__setitem__("encoding", "gbk"), "source.encoding"),
        ("record_id_unknown", lambda d: d.__setitem__("record_id_column", "col99"), "record_id_column"),
        ("skip_bad_affect", lambda d: add_skip(d, True, False), "skip_rules[0].affects[0]"),
        ("skip_bad_state", lambda d: add_skip(d, False, True), "skip_rules[0].state_if_missing"),
    ]
    dict_err_report = []
    for name, mut, exp_path in muts:
        d = copy.deepcopy(base_dict)
        mut(d)
        rel = f"{A.evrel}/dict_invalid/{name}.json"
        (ws / rel).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        r = A.analyze(f"dict_invalid_{name}", R(acc), rel, "E")
        ok = A.check_failed(r, "E_DICTIONARY", 2, expected_path=exp_path)
        dict_err_report.append({"case": name, "expected_path": exp_path, "pass": ok,
                                "actual_path": r["res"]["error"]["details"].get("path") if r["res"] else None})
    # malformed JSON dictionary
    bad_json_rel = f"{A.evrel}/dict_invalid/not_json.json"
    (ws / bad_json_rel).write_text("{not json", encoding="utf-8", newline="\n")
    r = A.analyze("dict_invalid_not_json", R(acc), bad_json_rel, "E")
    ok = A.check_failed(r, "E_DICTIONARY", 2, expected_path="$")
    dict_err_report.append({"case": "not_json", "expected_path": "$", "pass": ok,
                            "actual_path": r["res"]["error"]["details"].get("path") if r["res"] else None})
    (evdir / "dict_validation.json").write_text(json.dumps(dict_err_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ================= 7. review-log errors =================
    def run_raw_review(tag, text):
        rel = f"{A.evrel}/review_logs/{tag}.jsonl"
        (ws / rel).write_text(text, encoding="utf-8", newline="\n")
        out_rel = f"{A.evrel}/analysis/{tag}.json"
        rc, out, err = A.run(["analyze", "--input", R(acc), "--dict", R(acc_dict), "--engine", "E",
                              "--review-log", rel, "--out", out_rel, "--request-id", f"audit_{tag}"])
        (evdir / "events" / f"{tag}.events.jsonl").write_text(out, encoding="utf-8")
        res = json.loads((ws / out_rel).read_text(encoding="utf-8")) if (ws / out_rel).exists() else None
        return {"rc": rc, "res": res, "events": A.parse_events(out), "err": err, "tag": tag, "out_rel": out_rel}

    r = run_raw_review("review_unknown_id", '{"action":"exclude","record_id":"999"}\n')
    A.check_failed(r, "E_ARG", 2)
    A.check(r["res"] and r["res"]["error"]["details"].get("record_id") == "999", "review unknown id detail")
    r = run_raw_review("review_bad_action", '{"action":"delete","record_id":"005"}\n')
    A.check_failed(r, "E_ARG", 2)
    A.check(r["res"] and r["res"]["error"]["details"].get("action") == "delete", "review bad action detail")
    r = run_raw_review("review_bad_json", '{"action":"exclude", "record_id":\n')
    A.check_failed(r, "E_ARG", 2)
    A.check(r["res"] and r["res"]["error"]["details"].get("line") == 1, "review bad json line detail")

    # ================= 8. cache fingerprint / dictionary change invalidation =================
    cache = {}
    for tag, eng, acts, dict_rel in (
        ("cache_base_1", "E", [{"action": "exclude", "record_id": "005"}], R(acc_dict)),
        ("cache_base_2", "E", [{"action": "exclude", "record_id": "005"}], R(acc_dict)),
        ("cache_engine_D", "D", [{"action": "exclude", "record_id": "005"}], R(acc_dict)),
        ("cache_review_undo", "E", [{"action": "exclude", "record_id": "005"}, {"action": "undo", "record_id": "005"}], R(acc_dict)),
    ):
        r = A.analyze(tag, R(acc), dict_rel, eng, actions=acts)
        if A.check_ok(r, eng):
            cache[tag] = r["res"]["results"]["analysis_meta"]["cache_key"]
    d2 = copy.deepcopy(base_dict)
    d2["dictionary_version"] = "acceptance-dict-v2"
    d2rel = f"{A.evrel}/work/acceptance_dict_v2.json"
    (ws / d2rel).write_text(json.dumps(d2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    r2 = A.analyze("cache_dict_v2", R(acc), d2rel, "E", actions=[{"action": "exclude", "record_id": "005"}])
    if A.check_ok(r2, "E"):
        cache["cache_dict_v2"] = r2["res"]["results"]["analysis_meta"]["cache_key"]
        A.check(A.strip_meta(r2["res"]) == base_results.get("E"), "dictionary_version change must not alter statistics")
        A.check(r2["res"]["dictionary"]["sha256"] != json.loads((ws / (A.evrel + "/analysis/cache_base_1.json")).read_text(encoding="utf-8"))["dictionary"]["sha256"], "dictionary sha changes with content")
    A.check("cache_base_1" in cache and cache.get("cache_base_1") == cache.get("cache_base_2"), "same inputs -> same cache_key")
    A.check(cache.get("cache_dict_v2") not in (None, cache.get("cache_base_1")), "dictionary change invalidates cache_key")
    A.check(cache.get("cache_engine_D") not in (None, cache.get("cache_base_1")), "engine change invalidates cache_key")
    A.check(cache.get("cache_review_undo") not in (None, cache.get("cache_base_1")), "review log change invalidates cache_key")
    (evdir / "cache_keys.json").write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ================= 9. cancel / worker crash / arg errors =================
    rc, out, err = A.run(["analyze", "--input", R(sim), "--dict", R(sim_dict), "--engine", "D",
                          "--batch-rows", "100", "--out", f"{A.evrel}/analysis/cancel_D.json",
                          "--request-id", "audit_cancel_D"], env={"STATFLOW_TEST_CANCEL_AFTER_RECORDS": "100"})
    (evdir / "events/cancel_D.events.jsonl").write_text(out, encoding="utf-8")
    j = json.loads((evdir / "analysis/cancel_D.json").read_text(encoding="utf-8"))
    evs = A.parse_events(out)
    A.check(rc == 7 and j["status"] == "cancelled" and j["ok"] is False and j.get("complete") is False
            and j["error"]["code"] == "E_CANCELLED", f"analyze cancel: rc={rc} status={j['status']}")
    A.check(evs and evs[-1]["event"] == "cancelled" and evs[-1]["exit_code"] == 7, "analyze cancel event")

    fake_worker = tests_dir / "fake_worker_crash.py"
    rc, out, err = A.run(["analyze", "--input", R(acc), "--dict", R(acc_dict), "--engine", "D",
                          "--out", f"{A.evrel}/analysis/crash_D.json", "--request-id", "audit_crash_D"],
                         env={"STATFLOW_PYTHON_WORKER": R(fake_worker)})
    j = json.loads((evdir / "analysis/crash_D.json").read_text(encoding="utf-8"))
    A.check(rc == 8 and j["status"] == "failed" and j["error"]["code"] == "E_INTERNAL"
            and j["error"]["details"].get("exit_code") == 3, f"analyze worker crash rc={rc} {j.get('error')}")

    arg_cases = [
        ("missing_args", ["analyze", "--input", R(acc), "--engine", "E", "--out", f"{A.evrel}/analysis/x.json"], 2),
        ("unknown_engine", ["analyze", "--input", R(acc), "--dict", R(acc_dict), "--engine", "Z", "--out", f"{A.evrel}/analysis/x.json"], 2),
        ("legacy_E", ["analyze", "--input", R(acc), "--dict", R(acc_dict), "--engine", "E", "--config-id", "E_pandas3.0.1_full", "--out", f"{A.evrel}/analysis/x.json"], 2),
        ("export_missing_analysis", ["export", "--analysis", "x", "--format", "html", "--out", f"{A.evrel}/work/x.html"], 3),
    ]
    arg_report = []
    for name, cmd, exp in arg_cases:
        rc, out, err = A.run(cmd)
        ok = rc == exp
        A.check(ok, f"arg case {name}: exit {rc} != {exp}")
        arg_report.append({"case": name, "exit": rc, "expected": exp, "pass": ok, "stderr": err.strip()[:160]})

    # ================= 10. chi-square sf validation vs scipy =================
    chi_val = {"probe": bool(probe and probe.exists()), "checks": 0, "max_abs_error": None, "max_rel_error": None,
               "df1_vs_erfc_max_abs": None, "passed": False}
    if probe and probe.exists():
        import scipy.stats as st
        xs = [0.01, 0.1, 0.25, 0.5, 1.0, 2.0, 3.841458820694124, 4.0, 5.0, 6.635, 7.5, 10.0, 12.5, 15.0, 20.0, 25.0,
              30.0, 40.0, 50.0, 70.0, 100.0]
        dfs = [1, 2, 3, 4, 5, 6, 8, 10, 15, 20]
        grid = [(x, df) for df in dfs for x in xs]
        inp = "\n".join(f"{x} {df}" for x, df in grid) + "\n"
        pr = subprocess.run([str(probe)], input=inp.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=60)
        vals = [float(v) for v in pr.stdout.decode("utf-8").split()]
        A.check(len(vals) == len(grid), f"chi2 probe returned {len(vals)} values, expected {len(grid)}")
        max_abs = 0.0
        max_rel = 0.0
        df1_abs = 0.0
        errs = []
        for (x, df), got in zip(grid, vals):
            ref = float(st.chi2.sf(x, df))
            ae = abs(got - ref)
            re = ae / max(1e-300, abs(ref)) if ref > 1e-250 else ae
            max_abs = max(max_abs, ae)
            max_rel = max(max_rel, re if ref > 1e-250 else 0.0)
            if df == 1:
                df1_abs = max(df1_abs, abs(got - math.erfc(math.sqrt(x / 2.0))))
            if re > 1e-11 and ref > 1e-200:
                errs.append({"x": x, "df": df, "got": got, "ref": ref, "rel": re})
        chi_val.update({"checks": len(grid), "max_abs_error": max_abs, "max_rel_error": max_rel,
                        "df1_vs_erfc_max_abs": df1_abs, "errors_over_1e-11": errs[:10]})
        chi_val["passed"] = (max_rel < 1e-11 and df1_abs < 1e-13 and not errs)
        A.check(chi_val["passed"], f"chi2 sf validation vs scipy failed: max_abs={max_abs} max_rel={max_rel} df1={df1_abs}")
    else:
        A.check(False, "chi2 probe exe not provided/found; chi2 validation vs scipy not executed")
    (evdir / "chi2_validation.json").write_text(json.dumps(chi_val, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ================= write report =================
    summary = {"exe": exe.name, "p1": A.p1rel, "checks": A.checks, "errors": A.errors,
               "passed": not A.errors, "dict_validation": dict_err_report, "arg_cases": arg_report,
               "cache_keys": cache, "chi2_validation": chi_val,
               "golden_discrepancies": golden_discrepancies}
    (evdir / "analysis_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"analysis audit: {A.checks} checks, {len(A.errors)} errors -> {'PASS' if not A.errors else 'FAIL'}")
    for e in A.errors[:25]:
        print(" -", e)
    return 0 if not A.errors else 1


if __name__ == "__main__":
    sys.exit(main())
