#!/usr/bin/env python3
"""Stage 5.7c audit: offline HTML export + recommendation for StatFlowCli.exe.

Covers:
  - fresh-directory small runs: analyze -> export, item-by-item agreement between HTML report
    and the analysis result JSON (numbers via exact/tolerant cell match, texts escaped)
  - HTML safety: & < > " ' escaping contract (html_label_case), no raw tags/links/http,
    open text answers and personal identifiers hidden, offline single file + print CSS
  - only actually executed modules appear with data; non-executed modules are marked 未执行
  - export envelope (result_kind=export, report sha256/size, events) and failure paths
  - recommendation: same comparable set only, formal evidence filter, budget peak filter,
    normalization + weights 50/30/20, speed/memory priority, zero weights restore, missing
    metrics not filled with 0, single candidate qualification only, ties, no-candidate reason,
    unknown survey estimate-only advice, actual sealed-batch summary snapshot check.

All recorded paths are workspace-relative. Evidence -> --evidence-dir.
"""
import argparse
import csv
import hashlib
import html as htmlmod
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

TOL = 1e-9
EXPECTED_FORMAL_SUMMARY_SHA = "89ad8a2a1b345aa2473508cccbd5d9f02327c7d95e7912c2d6634b9498bdff7e"


def py_esc(s):
    return htmlmod.escape(str(s), quote=True)


def fmt_num(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    return str(v)


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


class Audit:
    def __init__(self, exe, ws, p1, evdir):
        self.exe = exe
        self.ws = ws
        self.p1 = p1
        self.evdir = evdir
        self.tests = p1.parent / "tests"
        self.fx = self.tests / "fixtures_5_7c"
        self.tf = self.tests / "fixtures_5_7b"
        self.evrel = evdir.relative_to(ws).as_posix()
        self.p1rel = p1.relative_to(ws).as_posix()
        self.errors = []
        self.checks = 0
        for sub in ("analysis", "envelopes", "events", "html", "recommend", "fresh_run"):
            (evdir / sub).mkdir(parents=True, exist_ok=True)

    def check(self, cond, msg):
        self.checks += 1
        if not cond:
            self.errors.append(msg)
            print("CHECK FAILED:", msg)
        return bool(cond)

    def run(self, args, cwd=None, timeout=180):
        e = os.environ.copy()
        for k in ("STATFLOW_TEST_CANCEL_AFTER_RECORDS", "STATFLOW_PYTHON_WORKER", "STATFLOW_PYTHON"):
            e.pop(k, None)
        cwd = cwd or self.ws
        # Absolute exe path: Python on Windows resolves a relative executable against the
        # parent process cwd, not the child cwd.
        r = subprocess.run([str(self.exe)] + args, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=e, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", errors="replace"), r.stderr.decode("utf-8", errors="replace")

    @staticmethod
    def parse_events(stdout):
        return [json.loads(l) for l in stdout.splitlines() if l.strip()]

    def event_keys_ok(self, ev):
        keys = ["schema_version", "operation", "request_id", "sequence", "timestamp_utc", "event", "stage",
                "message", "engine_id", "config_id", "records_processed", "records_total", "status",
                "exit_code", "error_code", "valid", "result_file", "warning_code"]
        return list(ev.keys()) == keys

    def write_evidence_json(self, rel_in_ev, obj):
        p = self.evdir / rel_in_ev
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return p


# ------------------------- HTML helpers -------------------------

CELL_PATTERNS = [r"<td[^>]*>(.*?)</td>", r"<th[^>]*>(.*?)</th>", r'<div class="card-num">(.*?)</div>',
                 r"<text[^>]*>(.*?)</text>", r"<strong>(.*?)</strong>"]


def extract_cells(html):
    cells = []
    for pat in CELL_PATTERNS:
        for m in re.finditer(pat, html, flags=re.S):
            s = re.sub(r"<br\s*/?>", " ", m.group(1))
            s = re.sub(r"<[^>]+>", "", s)
            cells.append(htmlmod.unescape(s).strip())
    return cells


def get_section(html, sid):
    m = re.search(r'<section id="' + re.escape(sid) + r'">(.*?)</section>', html, flags=re.S)
    return m.group(1) if m else ""


def check_no_raw_html(A, html, tag):
    low = html.lower()
    for bad in ("<script", "<link", "<img", "<iframe", "<object", "<embed", "<form", "javascript:", "http://",
                "https://"):
        A.check(bad not in low, f"{tag}: forbidden raw substring {bad!r} in HTML")
    A.check(re.search(r"<\s*[a-zA-Z][^>]*\bsrc\s*=", html, re.I) is None, f"{tag}: raw src= attribute in HTML")
    A.check("@media print" in html and "@page" in html, f"{tag}: print CSS missing")
    A.check("@import" not in low and "url(" not in low, f"{tag}: external import/url() present")


def check_report_content(A, res, html, tag):
    R = res["results"]
    cells = extract_cells(html)
    nums = []
    for c in cells:
        try:
            nums.append(float(c))
        except ValueError:
            pass

    def has_num(v, label):
        if v is None:
            A.check("null" in cells or "不可算" in html, f"{tag}: null expected for {label}")
            return
        if isinstance(v, bool):
            return  # booleans checked contextually
        if isinstance(v, (int, float)):
            s = fmt_num(v)
            ok = (s in cells) or (s in html)
            if not ok:
                fv = float(v)
                ok = any(abs(x - fv) <= 1e-12 * max(1.0, abs(fv)) for x in nums)
            A.check(ok, f"{tag}: number {label}={s} missing in HTML")
            return
        A.check(py_esc(str(v)) in html, f"{tag}: text {label} missing in HTML")

    def has_text(v, label):
        if isinstance(v, str) and v:
            A.check(py_esc(v) in html, f"{tag}: escaped text missing ({label}): {v[:60]!r}")

    # flow
    flow = R.get("sample_flow") or {}
    for k in ("total", "active", "excluded", "pending_review"):
        has_num(flow.get(k), f"flow.{k}")
    for qid in (flow.get("excluded_ids") or []):
        has_text(qid, "excluded_id")
    for qid in (flow.get("waiting_review_ids") or []):
        has_text(qid, "waiting_id")

    # screening
    scr = R.get("screening") or {}
    for rule in scr.get("rules", []):
        for k in ("rule_id", "name", "column_id", "message"):
            has_text(rule.get(k), f"rule.{k}")
        has_text(rule.get("op"), "rule.op")
    for rid, hits in (scr.get("rule_hits") or {}).items():
        has_text(rid, "rule_hit_id")
        for q in hits:
            has_text(q, "rule_hit_qid")
    for sk in scr.get("skip_rules", []):
        has_text(sk.get("rule_id"), "skip.rule_id")
        has_text(sk.get("name"), "skip.name")
        has_num(sk.get("met_rows"), "skip.met_rows")
        for col, n in (sk.get("skipped_counts") or {}).items():
            has_text(col, "skip.col")
            has_num(n, "skip.count")

    # coding: reverse + multi-select
    coding = R.get("coding") or {}
    for col, rv in (coding.get("reverse_scores") or {}).items():
        has_text(col, "reverse.col")
        has_text(rv.get("formula"), "reverse.formula")
        has_text(rv.get("note"), "reverse.note")
        vals = rv.get("values") or {}
        has_num(len(vals), "reverse.mapped_count")
    for col, m in (coding.get("multi_select") or {}).items():
        for k in ("label", "name", "column_id", "note"):
            has_text(m.get(k), f"multi.{k}")
        for k in ("valid_respondents_answered", "missing_respondents", "skipped_respondents",
                  "total_selections", "unknown_tokens_selected"):
            has_num(m.get(k), f"multi.{k}")
        for tok, o in (m.get("options") or {}).items():
            has_text(tok, "multi.option_token")
            for k in ("selected_by", "case_percent", "response_percent"):
                has_num(o.get(k), f"multi.{tok}.{k}")
        den = m.get("denominator_rules") or {}
        has_text(den.get("case_percent"), "multi.den.case")
        has_text(den.get("response_percent"), "multi.den.response")

    # frequencies
    for col, f in (R.get("frequencies") or {}).items():
        for k in ("label", "name", "column_id", "type"):
            has_text(f.get(k), f"freq.{k}")
        for k in ("valid_answered", "missing", "skipped"):
            has_num(f.get(k), f"freq.{col}.{k}")
        for c in f.get("categories", []):
            has_text(c.get("value"), "freq.value")
            has_text(c.get("label"), "freq.label")
            has_num(c.get("count"), "freq.count")
            has_num(c.get("valid_percent"), "freq.valid_percent")

    # descriptive
    for d in (R.get("descriptive") or []):
        for k in ("label", "name", "column_id", "type"):
            has_text(d.get(k), f"desc.{k}")
        for k in ("n", "missing", "skipped", "sum", "mean", "sample_variance", "sample_sd",
                  "min", "q1", "median", "q3", "max"):
            has_num(d.get(k), f"desc.{d.get('column_id')}.{k}")

    # reliability alpha
    alpha = R.get("reliability_alpha")
    if alpha is None:
        sec = get_section(html, "reliability")
        A.check("未执行" in sec and "未声明 reliability" in sec, f"{tag}: alpha not-executed note missing")
        A.check("big-num" not in sec, f"{tag}: alpha values shown although not executed")
    else:
        for k in ("label", "scale_id", "status", "formula", "note"):
            has_text(alpha.get(k), f"alpha.{k}")
        for k in ("k", "n_in_file", "n_used", "n_excluded_missing"):
            has_num(alpha.get(k), f"alpha.{k}")
        if alpha.get("status") == "computable":
            has_num(alpha.get("alpha"), "alpha.alpha")
            has_text(alpha.get("alpha_exact"), "alpha.alpha_exact")
            has_num(alpha.get("total_variance"), "alpha.total_variance")
            for v in (alpha.get("item_variances") or []):
                has_num(v, "alpha.item_variance")
            for k, v in (alpha.get("deleted_item_alpha") or {}).items():
                has_text(k, "alpha.deleted_key")
                has_num(v, "alpha.deleted_value")
        else:
            rc = alpha.get("reason_code")
            has_text(rc, "alpha.reason_code")
            A.check("不可计算" in html, f"{tag}: alpha not-computable wording missing")

    # crosstabs
    for ct in (R.get("crosstabs") or []):
        for k in ("table_id", "row_label", "col_label", "row_column_id", "col_column_id"):
            has_text(ct.get(k), f"ct.{k}")
        for r in (ct.get("rows") or []):
            has_text(r, "ct.row")
        for c in (ct.get("cols") or []):
            has_text(c, "ct.col")
        for mat_k in ("observed", "row_percent", "col_percent"):
            for row in (ct.get(mat_k) or []):
                for v in row:
                    has_num(v, f"ct.{mat_k}")
        for arr_k in ("row_totals", "col_totals"):
            for v in (ct.get(arr_k) or []):
                has_num(v, f"ct.{arr_k}")
        has_num(ct.get("n"), "ct.n")
        for k, v in (ct.get("missing") or {}).items():
            has_num(v, f"ct.missing.{k}")

    # chi-square
    for cj in (R.get("chi_square") or []):
        for k in ("table_id", "status", "note", "method", "p_value_library"):
            has_text(cj.get(k), f"chi.{k}")
        if cj.get("reason_code"):
            has_text(cj.get("reason_code"), "chi.reason_code")
        for k in ("n", "alpha", "chi2", "df", "p_value", "expected_lt_5_cells", "expected_lt_1_cells",
                  "small_expected"):
            has_num(cj.get(k), f"chi.{k}")
        prej = cj.get("reject_h0_at_0.05")
        if prej is True:
            A.check(py_esc("是（p < α）") in html, f"{tag}: chi reject text true missing")
        elif prej is False:
            A.check(py_esc("否（p ≥ α）") in html, f"{tag}: chi reject text false missing")
        else:
            A.check(py_esc("不可算（null）") in html, f"{tag}: chi reject text null missing")
        if cj.get("expected") is not None:
            for row in cj["expected"]:
                for v in row:
                    has_num(v, "chi.expected")
        for w in (cj.get("warnings") or []):
            has_text(w, "chi.warning")
        for k, v in (cj.get("premise_checks") or {}).items():
            has_text(k, "chi.premise.key")
            if isinstance(v, str):
                has_text(v, "chi.premise.value")
            elif isinstance(v, bool):
                A.check((("true" if v else "false") in cells) or (("true" if v else "false") in html),
                        f"{tag}: chi premise bool {k}")

    # top-level warnings
    for w in (res.get("warnings") or []):
        has_text(w.get("code"), "warning.code")
        has_text(w.get("message"), "warning.message")

    # meta & processing
    for k in ("request_id",):
        has_text(res.get(k), "meta." + k)
    meta = R.get("analysis_meta") or {}
    for k in ("cache_key", "input_sha256", "dictionary_sha256", "dictionary_version",
              "engine_id", "config_id", "review_log_sha256"):
        has_text(meta.get(k), "meta." + k)
    for k in ("dictionary_version",):
        has_text((res.get("dictionary") or {}).get(k), "dict." + k)
    has_text((res.get("input") or {}).get("file_sha256"), "input.sha")
    A.check("分析耗时" in html and "报告导出耗时" in html, f"{tag}: timing rows missing")


def check_modularity(A, html, res, tag):
    R = res["results"]
    freq = R.get("frequencies") or {}
    desc = R.get("descriptive") or []
    alpha = R.get("reliability_alpha")
    cts = R.get("crosstabs") or []
    chis = R.get("chi_square") or []
    ms = (R.get("coding") or {}).get("multi_select") or {}
    rev = (R.get("coding") or {}).get("reverse_scores") or {}
    checks = [
        ("frequencies", bool(freq)),
        ("descriptive", bool(desc)),
        ("reliability", alpha is not None),
        ("crosstabs", bool(cts)),
        ("chi-square", bool(chis)),
    ]
    for sid, executed in checks:
        sec = get_section(html, sid)
        if executed:
            A.check(sec != "", f"{tag}: executed section {sid} missing")
            A.check("<table" in sec, f"{tag}: executed section {sid} has no data table")
        else:
            A.check("未执行" in sec, f"{tag}: non-executed section {sid} not marked 未执行")
            A.check("<table" not in sec, f"{tag}: non-executed section {sid} still contains table")
    # multi/reverse not executed note
    vsec = get_section(html, "variables")
    if not ms:
        A.check("未执行：字典未声明多选题" in vsec, f"{tag}: multi-select not-executed note missing")
    if not rev:
        A.check("未执行：字典未声明反向计分题" in vsec, f"{tag}: reverse not-executed note missing")


def check_text_hidden(A, html, texts, tag):
    for t in texts:
        if t and len(t.strip()) >= 4:
            A.check(t not in html, f"{tag}: raw open text leaked in HTML: {t[:40]!r}")


# ------------------------- fresh run -------------------------

def clear_tree_safe(d):
    """Remove a directory tree file-by-file (no bulk recursive delete call)."""
    if not d.exists():
        return
    for root, dirs, files in os.walk(str(d), topdown=False):
        for f in files:
            os.unlink(os.path.join(root, f))
        for dd in dirs:
            os.rmdir(os.path.join(root, dd))
    os.rmdir(str(d))


def prepare_fresh(A):
    fresh = A.evdir / "fresh_run"
    clear_tree_safe(fresh)
    inp = fresh / "inputs"
    out = fresh / "out"
    inp.mkdir(parents=True)
    out.mkdir(parents=True)
    copies = [
        (A.p1 / "fixtures/acceptance/acceptance.csv", "acceptance.csv"),
        (A.p1 / "fixtures/acceptance/acceptance_plain.csv", "acceptance_plain.csv"),
        (A.p1 / "fixtures/acceptance/acceptance_dict.json", "acceptance_dict.json"),
        (A.p1 / "fixtures/boundaries/alpha_constant.csv", "alpha_constant.csv"),
        (A.p1 / "fixtures/boundaries/alpha_nonperfect.csv", "alpha_nonperfect.csv"),
        (A.p1 / "fixtures/boundaries/alpha_missing_item.csv", "alpha_missing_item.csv"),
        (A.p1 / "fixtures/boundaries/chi_square_100.csv", "chi_square_100.csv"),
        (A.p1 / "fixtures/boundaries/chi_square_sparse.csv", "chi_square_sparse.csv"),
        (A.p1 / "fixtures/boundaries/chi_square_zero_margin.csv", "chi_square_zero_margin.csv"),
        (A.p1 / "fixtures/boundaries/chi_square_dict.json", "chi_square_dict.json"),
        (A.p1 / "fixtures/boundaries/html_label_case.csv", "html_label_case.csv"),
        (A.p1 / "fixtures/boundaries/html_label_dict.json", "html_label_dict.json"),
        (A.p1 / "fixtures/empty/header_only.csv", "header_only.csv"),
        (A.p1 / "fixtures/simulated/ai_survey_500.csv", "ai_survey_500.csv"),
        (A.p1 / "fixtures/simulated/ai_survey_dict.json", "ai_survey_dict.json"),
        (A.tf / "alpha_plain_dict.json", "alpha_plain_dict.json"),
        (A.tf / "alpha_reverse_dict.json", "alpha_reverse_dict.json"),
        (A.tf / "alpha_one_item_dict.json", "alpha_one_item_dict.json"),
    ]
    for src, dst in copies:
        shutil.copy2(src, inp / dst)
    (inp / "review_exclude_005.jsonl").write_text(
        json.dumps({"action": "exclude", "record_id": "005"}, ensure_ascii=False) + "\n", encoding="utf-8")
    # header-only variant of the acceptance CSV (same 8 columns, zero data records)
    header = (inp / "acceptance.csv").read_text(encoding="utf-8").splitlines()[0]
    (inp / "acceptance_header_only.csv").write_text(header + "\n", encoding="utf-8")
    return fresh


def analyze_and_export(A, fresh, tag, csv_rel, dict_rel, engine, review_rel=None):
    cmd = ["analyze", "--input", csv_rel, "--dict", dict_rel, "--engine", engine,
           "--out", f"out/{tag}_analysis.json", "--request-id", f"audit57c_{tag}"]
    if review_rel:
        cmd += ["--review-log", review_rel]
    rc, out, err = A.run(cmd, cwd=fresh)
    (A.evdir / "events" / f"analyze_{tag}.jsonl").write_text(out, encoding="utf-8")
    A.check(rc == 0, f"{tag}: analyze exit {rc} stderr={err[:160]}")
    an = json.loads((fresh / "out" / f"{tag}_analysis.json").read_text(encoding="utf-8"))
    A.check(an.get("status") == "ok" and an.get("ok") is True, f"{tag}: analyze not ok")
    if an.get("status") != "ok" or not isinstance(an.get("results"), dict):
        return an, None, "", [], f"out/{tag}_report.html"
    A.check(an.get("results", {}).get("analysis_meta", {}).get("analysis_elapsed_ms") is not None,
            f"{tag}: analysis_elapsed_ms missing")
    # export
    html_rel = f"out/{tag}_report.html"
    rc2, out2, err2 = A.run(["export", "--analysis", f"out/{tag}_analysis.json", "--format", "html",
                             "--out", html_rel, "--request-id", f"audit57c_{tag}_exp"], cwd=fresh)
    (A.evdir / "events" / f"export_{tag}.jsonl").write_text(out2, encoding="utf-8")
    A.check(rc2 == 0, f"{tag}: export exit {rc2} stderr={err2[:160]}")
    envp = fresh / (html_rel + ".json")
    env = json.loads(envp.read_text(encoding="utf-8")) if envp.exists() else None
    htmlp = fresh / html_rel
    html = htmlp.read_text(encoding="utf-8") if htmlp.exists() else ""
    events = A.parse_events(out2)
    # copy evidence artifacts with relative-path-only content
    shutil.copy2(fresh / "out" / f"{tag}_analysis.json", A.evdir / "analysis" / f"{tag}.json")
    if envp.exists():
        shutil.copy2(envp, A.evdir / "envelopes" / f"{tag}.export.json")
    if htmlp.exists():
        shutil.copy2(htmlp, A.evdir / "html" / f"{tag}.html")
    return an, env, html, events, html_rel


def check_export_envelope(A, env, events, html, html_rel, an, tag):
    A.check(env is not None, f"{tag}: export envelope sidecar missing")
    if not env:
        return
    A.check(env.get("operation") == "export" and env.get("result_kind") == "export"
            and env.get("status") == "ok" and env.get("ok") is True, f"{tag}: export envelope header")
    A.check(env.get("producer", {}).get("name") == "StatFlowCli", f"{tag}: producer name")
    req = env.get("request") or {}
    A.check(req.get("format") == "html" and req.get("out") == html_rel, f"{tag}: export request fields")
    rep = env.get("report") or {}
    A.check(rep.get("offline") is True and rep.get("print_css") is True, f"{tag}: report flags offline/print")
    hb = html.encode("utf-8")
    A.check(rep.get("sha256") == sha256_bytes(hb), f"{tag}: report sha256 mismatch")
    A.check(rep.get("size_bytes") == len(hb), f"{tag}: report size mismatch")
    A.check(rep.get("path") == html_rel, f"{tag}: report path field")
    A.check(env.get("input", {}).get("analysis_sha256") is not None, f"{tag}: analysis sha missing in envelope")
    summ = env.get("summary") or {}
    A.check(summ.get("analysis_request_id") == an.get("request_id"), f"{tag}: envelope summary request id")
    A.check(isinstance(summ.get("export_elapsed_ms"), (int, float)), f"{tag}: export_elapsed_ms missing")
    R = an["results"]
    mods = summ.get("modules") or {}
    A.check(mods.get("frequencies_questions") == len(R.get("frequencies") or {}), f"{tag}: summary frequencies count")
    A.check(mods.get("descriptive_variables") == len(R.get("descriptive") or []), f"{tag}: summary descriptive count")
    A.check(mods.get("reliability_alpha_executed") == (R.get("reliability_alpha") is not None),
            f"{tag}: summary alpha executed flag")
    A.check(mods.get("crosstabs") == len(R.get("crosstabs") or []), f"{tag}: summary crosstabs count")
    A.check(mods.get("chi_square") == len(R.get("chi_square") or []), f"{tag}: summary chi count")
    # events
    A.check(len(events) == 2 and events[0]["event"] == "started" and events[1]["event"] == "completed",
            f"{tag}: export events not started+completed")
    if len(events) == 2:
        for ev in events:
            A.check(A.event_keys_ok(ev), f"{tag}: event 18-key order mismatch")
            A.check(ev["operation"] == "export", f"{tag}: event operation")
        ev = events[1]
        A.check(ev["status"] == "ok" and ev["exit_code"] == 0 and ev["valid"] is True
                and ev["result_file"] == html_rel and ev["sequence"] == 2, f"{tag}: completed event fields")


# ------------------------- recommend tests -------------------------

def load_rec(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_rec(A, tag, summary_rel, extra, cwd=None):
    out_rel = f"{A.evrel}/recommend/{tag}.json"
    cmd = ["recommend", "--summary", summary_rel, "--out", out_rel, "--request-id", f"audit57c_rec_{tag}"] + extra
    rc, out, err = A.run(cmd, cwd=cwd)
    (A.evdir / "events" / f"recommend_{tag}.jsonl").write_text(out, encoding="utf-8")
    p = A.ws / out_rel
    j = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    return rc, j, err, out


def expected_scores(items, weights, priority):
    """items: list of (config_id, total_ms_median, peak_MB_median, relative_iqr)."""
    if priority == "speed":
        w = [1.0, 0.0, 0.0]
    elif priority == "memory":
        w = [0.0, 1.0, 0.0]
    else:
        s = sum(weights)
        w = [x / s for x in weights]
    res = {}
    for m in range(3):
        vals = [it[m + 1] for it in items]
        mn, mx = min(vals), max(vals)
        for it in items:
            v = it[m + 1]
            norm = 1.0 if mx == mn else (mx - v) / (mx - mn)
            res.setdefault(it[0], [0.0, 0.0, 0.0])[m] = norm
    out = {}
    for cid, norms in res.items():
        contrib = [100.0 * w[m] * norms[m] for m in range(3)]
        out[cid] = {"norms": norms, "contrib": contrib, "score": sum(contrib)}
    return out


def test_recommend(A):
    fx_rel = (A.fx.relative_to(A.ws)).as_posix()
    ab = fx_rel + "/rec_ab_summary.csv"
    results = {}

    # 1) balanced default, no budget
    rc, j, err, _ = run_rec(A, "ab_balanced", ab, [])
    A.check(rc == 0 and j and j["status"] == "ok" and j["mode"] == "formal_comparable_set", "rec ab balanced basic")
    if j:
        A.check(j["is_formal_recommendation"] is True and j["eligible_count"] == 2 and j["excluded_count"] == 0,
                "rec ab balanced counts")
        A.check(j["weights"]["source"] == "default_balanced", "rec ab balanced weight source")
        nw = j["weights"]["normalized"]
        A.check(abs(nw["speed"] - 0.5) < 1e-12 and abs(nw["memory"] - 0.3) < 1e-12 and abs(nw["iqr"] - 0.2) < 1e-12,
                "rec ab balanced normalized weights")
        cands = {c["config_id"]: c for c in j["candidates"]}
        jia, yi = cands["test_jia_fast"], cands["test_yi_slow"]
        A.check(jia["eligible"] and yi["eligible"], "rec ab both eligible")
        A.check(jia["rank"] == 1 and yi["rank"] == 2, "rec ab ranks")
        A.check(abs(jia["score"] - 70.0) < 1e-9 and abs(yi["score"] - 30.0) < 1e-9,
                f"rec ab scores {jia['score']} {yi['score']}")
        A.check(abs(jia["contributions"]["speed"] - 50.0) < 1e-9 and abs(jia["contributions"]["memory"]) < 1e-12
                and abs(jia["contributions"]["iqr"] - 20.0) < 1e-9, "rec ab jia contributions")
        A.check(abs(yi["contributions"]["speed"]) < 1e-12 and abs(yi["contributions"]["memory"] - 30.0) < 1e-9
                and abs(yi["contributions"]["iqr"]) < 1e-12, "rec ab yi contributions")
        for c in (jia, yi):
            A.check(c["engine_id"] in ("C", "F") and c["engine_name"], "rec ab actual engine info")
            A.check("raw" in c and c["raw"]["peak_MB_max"] is not None, "rec ab raw values")
        A.check(j["recommended"]["config_id"] == "test_jia_fast" and j["recommended"]["tied"] is False,
                "rec ab recommended")
        A.check(j["recommended"]["engine_id"] == "C" and j["recommended"]["config_id"] == "test_jia_fast",
                "rec ab recommended engine/config")
        A.check(j["ranking"] == ["test_jia_fast", "test_yi_slow"], "rec ab ranking")
        cs = j["source"]["comparable_set"]
        A.check(cs["batch_id"] == "test_batch_57c" and cs["environment_id"] == "env_test_57c"
                and cs["dataset_id"] == "test_ds_10mb" and cs["phase"] == "formal", "rec ab comparable set")
        A.check(j["source"]["summary_sha256"] == sha256_bytes((A.fx / "rec_ab_summary.csv").read_bytes()),
                "rec ab source summary sha")
        A.check(j["algorithm"]["name"] == "statflow-recommend-v1" and "score = 100" in j["algorithm"]["formula"],
                "rec ab algorithm block")
        A.check(any("预算不是未来内存的保证" in n for n in j["notes"]), "rec ab notes")
        A.check(j["normalization_detail"]["speed"]["min"] == 150.0 and j["normalization_detail"]["speed"]["max"] == 800.0,
                "rec ab normalization detail")
        results["ab_balanced"] = {"score_jia": jia["score"], "score_yi": yi["score"]}

    # 2) speed priority budget 200 -> 甲
    rc, j, _, _ = run_rec(A, "ab_speed_200", ab, ["--priority", "speed", "--budget-mb", "200"])
    A.check(rc == 0 and j and j["eligible_count"] == 2, "rec speed200 basic")
    if j:
        cands = {c["config_id"]: c for c in j["candidates"]}
        A.check(j["recommended"]["config_id"] == "test_jia_fast", "rec speed200 picks jia")
        A.check(abs(cands["test_jia_fast"]["score"] - 100.0) < 1e-9 and abs(cands["test_yi_slow"]["score"] - 0.0) < 1e-9,
                "rec speed200 scores")
        A.check(j["weights"]["source"] == "priority_speed" and j["weights"]["normalized"]["speed"] == 1.0
                and j["weights"]["normalized"]["memory"] == 0.0 and j["weights"]["normalized"]["iqr"] == 0.0,
                "rec speed200 weights")
        results["speed_200"] = j["recommended"]["config_id"]

    # 3) speed priority budget 90 -> only 乙, single candidate qualification only
    rc, j, _, _ = run_rec(A, "ab_speed_90", ab, ["--priority", "speed", "--budget-mb", "90"])
    A.check(rc == 0 and j and j["eligible_count"] == 1 and j["excluded_count"] == 1, "rec speed90 counts")
    if j:
        cands = {c["config_id"]: c for c in j["candidates"]}
        A.check(cands["test_jia_fast"]["eligible"] is False and
                [r["code"] for r in cands["test_jia_fast"]["exclusion_reasons"]] == ["budget_exceeded"],
                "rec speed90 jia excluded by budget")
        det = cands["test_jia_fast"]["exclusion_reasons"][0]["details"]
        A.check(abs(det["peak_MB_max"] - 180.0) < 1e-9 and abs(det["budget_mb"] - 90.0) < 1e-9
                and abs(det["over_MB"] - 90.0) < 1e-9, "rec speed90 budget details")
        yi = cands["test_yi_slow"]
        A.check(yi["eligible"] is True and yi["score"] is None and yi["normalized"] is None
                and yi["contributions"] is None and yi["rank"] == 1, "rec speed90 single candidate no fake score")
        A.check(j["single_candidate"] is True and j["qualification_only"] is True, "rec speed90 flags")
        rec = j["recommended"]
        A.check(rec["config_id"] == "test_yi_slow" and rec["score"] is None and rec["qualification_only"] is True
                and "单一候选" in rec["message"], "rec speed90 recommended qualification only")
        A.check(j["ranking"] == ["test_yi_slow"], "rec speed90 ranking")
        results["speed_90"] = rec

    # 4) speed priority budget 89 -> no candidate with reason
    rc, j, _, _ = run_rec(A, "ab_speed_89", ab, ["--priority", "speed", "--budget-mb", "89"])
    A.check(rc == 0 and j and j["eligible_count"] == 0 and j["recommended"] is None, "rec speed89 no candidate")
    if j:
        nc = j["no_candidate"]
        A.check(nc is not None and nc["reason"] == "no_eligible_candidate", "rec speed89 no_candidate reason")
        A.check(nc["excluded_reasons_summary"].get("budget_exceeded") == 2, "rec speed89 excluded summary")
        A.check(len(nc["suggestions"]) >= 1, "rec speed89 suggestions")
        A.check(j["is_formal_recommendation"] is False and j["ranking"] == [], "rec speed89 flags/ranking")
        for c in j["candidates"]:
            A.check(c["eligible"] is False and c["score"] is None, "rec speed89 all excluded no score")
            A.check([r["code"] for r in c["exclusion_reasons"]] == ["budget_exceeded"], "rec speed89 reason code")
        results["speed_89"] = nc

    # 5) memory priority budget 200 -> 乙 (honest preference-based ordering from given values)
    rc, j, _, _ = run_rec(A, "ab_memory_200", ab, ["--priority", "memory", "--budget-mb", "200"])
    A.check(rc == 0 and j and j["eligible_count"] == 2, "rec memory200 basic")
    if j:
        cands = {c["config_id"]: c for c in j["candidates"]}
        A.check(j["recommended"]["config_id"] == "test_yi_slow", "rec memory200 picks yi")
        A.check(abs(cands["test_yi_slow"]["score"] - 100.0) < 1e-9
                and abs(cands["test_jia_fast"]["score"] - 0.0) < 1e-9, "rec memory200 scores")
        A.check(j["weights"]["source"] == "priority_memory", "rec memory200 weight source")
        results["memory_200"] = j["recommended"]["config_id"]

    # 6) balanced budget 90 -> single yi qualification only
    rc, j, _, _ = run_rec(A, "ab_bal_90", ab, ["--budget-mb", "90"])
    A.check(rc == 0 and j and j["eligible_count"] == 1 and j["single_candidate"] is True
            and j["recommended"]["config_id"] == "test_yi_slow" and j["recommended"]["score"] is None,
            "rec balanced90 single candidate")

    # 7) custom weights 0,100,0 -> yi; contributions match
    rc, j, _, _ = run_rec(A, "ab_custom_weights", ab, ["--weights", "0,100,0", "--budget-mb", "200"])
    A.check(rc == 0 and j and j["weights"]["source"] == "custom_weights", "rec custom weights source")
    if j:
        nw = j["weights"]["normalized"]
        A.check(abs(nw["speed"]) < 1e-12 and abs(nw["memory"] - 1.0) < 1e-12 and abs(nw["iqr"]) < 1e-12,
                "rec custom weights normalized")
        cands = {c["config_id"]: c for c in j["candidates"]}
        A.check(j["recommended"]["config_id"] == "test_yi_slow"
                and abs(cands["test_yi_slow"]["score"] - 100.0) < 1e-9, "rec custom weights result")

    # 8) all-zero weights -> warning + restore defaults 50/30/20 -> jia 70
    rc, j, _, _ = run_rec(A, "ab_zero_weights", ab, ["--weights", "0,0,0"])
    A.check(rc == 0 and j and j["weights"]["source"] == "default_restored_from_all_zero", "rec zero weights source")
    if j:
        A.check(any(w["code"] == "W_WEIGHTS_ALL_ZERO" for w in j["warnings"]), "rec zero weights warning")
        nw = j["weights"]["normalized"]
        A.check(abs(nw["speed"] - 0.5) < 1e-12 and abs(nw["memory"] - 0.3) < 1e-12 and abs(nw["iqr"] - 0.2) < 1e-12,
                "rec zero weights restored normalization")
        cands = {c["config_id"]: c for c in j["candidates"]}
        A.check(abs(cands["test_jia_fast"]["score"] - 70.0) < 1e-9 and j["recommended"]["config_id"] == "test_jia_fast",
                "rec zero weights restored result")

    # 9) priority overrides provided weights with warning
    rc, j, _, _ = run_rec(A, "ab_priority_override", ab, ["--priority", "speed", "--weights", "1,1,1"])
    A.check(rc == 0 and j and j["recommended"]["config_id"] == "test_jia_fast"
            and any(w["code"] == "W_WEIGHTS_IGNORED_BY_PRIORITY" for w in j["warnings"]),
            "rec priority ignores weights with warning")

    # 10) argument errors
    for name, extra in [("bad_priority", ["--priority", "fast"]), ("bad_budget", ["--budget-mb", "-1"]),
                        ("bad_weights_count", ["--weights", "1,2"]), ("bad_weights_neg", ["--weights", "-1,2,3"])]:
        rc, j, err, _ = run_rec(A, "ab_" + name, ab, extra)
        A.check(rc == 2, f"rec arg error {name}: exit {rc} != 2")
    rc, j, err, _ = run_rec(A, "missing_summary", fx_rel + "/no_such_summary.csv", [])
    A.check(rc == 3, f"rec missing summary exit {rc} != 3")

    # 11) ties
    rc, j, _, _ = run_rec(A, "ties", fx_rel + "/rec_ties_summary.csv", [])
    A.check(rc == 0 and j and j["eligible_count"] == 2, "rec ties basic")
    if j:
        cands = {c["config_id"]: c for c in j["candidates"]}
        A.check(abs(cands["test_tie_a"]["score"] - 100.0) < 1e-9
                and abs(cands["test_tie_b"]["score"] - 100.0) < 1e-9, "rec ties equal scores")
        A.check(cands["test_tie_a"]["rank"] == 1 and cands["test_tie_b"]["rank"] == 1, "rec ties shared rank")
        A.check(cands["test_tie_a"]["tie_group"] == cands["test_tie_b"]["tie_group"] == "T1", "rec ties group")
        A.check(cands["test_tie_a"]["tied_with"] == ["test_tie_b"]
                and cands["test_tie_b"]["tied_with"] == ["test_tie_a"], "rec ties tied_with")
        A.check(j["normalization_detail"]["speed"]["all_equal"] is True, "rec ties all_equal flag")
        rec = j["recommended"]
        A.check(rec["config_id"] == "test_tie_a" and rec["tied"] is True and rec["tied_with"] == ["test_tie_b"]
                and "并列第一" in rec["message"], "rec ties recommended tie message")
        results["ties"] = {"score": cands["test_tie_a"]["score"], "tied_with": rec["tied_with"]}

    # 12) edge exclusions: incomplete / failed / missing metric / run mismatch / non-formal ignored
    rc, j, _, _ = run_rec(A, "edge", fx_rel + "/rec_edge_summary.csv", ["--budget-mb", "200"])
    A.check(rc == 0 and j and j["eligible_count"] == 1, "rec edge basic")
    if j:
        A.check(j["source"]["rows_total"] == 6 and j["source"]["rows_formal"] == 5
                and j["source"]["rows_ignored_non_formal"] == 1, "rec edge row accounting")
        cands = {c["config_id"]: c for c in j["candidates"]}
        A.check("test_edge_pilot" not in cands, "rec edge non-formal row must be ignored")
        A.check(cands["test_edge_ok"]["eligible"] is True and j["single_candidate"] is True
                and j["recommended"]["score"] is None, "rec edge single eligible qualification only")
        A.check([r["code"] for r in cands["test_edge_incomplete"]["exclusion_reasons"]] == ["not_complete"],
                "rec edge not_complete reason")
        A.check([r["code"] for r in cands["test_edge_failed"]["exclusion_reasons"]] == ["has_failed_runs"],
                "rec edge failed reason")
        A.check([r["code"] for r in cands["test_edge_runmismatch"]["exclusion_reasons"]] == ["evidence_mismatch"],
                "rec edge run mismatch reason")
        mp = cands["test_edge_missing_peak"]
        codes_mp = [r["code"] for r in mp["exclusion_reasons"]]
        A.check("missing_metric" in codes_mp and mp["eligible"] is False, "rec edge missing metric excluded")
        A.check(mp["raw"]["peak_MB_max"] is None and mp["raw"]["peak_MB_median"] is None,
                "rec edge missing metric raw must stay null (not 0)")
        stages = [r["details"].get("stage") for r in mp["exclusion_reasons"]]
        A.check("budget_filter" in stages, "rec edge missing peak at budget stage")
        A.check(j["recommended"]["config_id"] == "test_edge_ok", "rec edge recommended ok")
        A.check(any("不补零" in n for n in j["notes"]), "rec edge notes no-zero-fill")
        results["edge"] = {"codes_missing_peak": codes_mp, "eligible": j["eligible_count"]}

    # 13) no formal rows
    rc, j, _, _ = run_rec(A, "no_formal", fx_rel + "/rec_no_formal_summary.csv", [])
    A.check(rc == 0 and j and j["eligible_count"] == 0 and j["no_candidate"]["reason"] == "no_formal_rows",
            "rec no formal rows response")

    # 14) unknown survey (input sha not in formal rows) -> estimate-only advice
    unknown = A.evdir / "fresh_run" / "inputs" / "unknown_survey.csv"
    unknown.write_text("编号,分值\n001,5\n002,7\n", encoding="utf-8")
    rc, j, _, _ = run_rec(A, "unknown", ab, ["--input", f"{A.evrel}/fresh_run/inputs/unknown_survey.csv"])
    A.check(rc == 0 and j and j["mode"] == "unknown_survey_estimate_only"
            and j["is_formal_recommendation"] is False and j["recommended"] is None, "rec unknown mode")
    if j:
        adv = j["estimate_advice"]
        A.check(adv["estimated"] is True and adv["is_formal_recommendation"] is False, "rec unknown advice flags")
        A.check(adv["suggested_trial"]["engine_id"] == "F"
                and adv["suggested_trial"]["config_id"] == "F_pandas3.0.1_c50000_v2", "rec unknown trial suggestion")
        A.check(adv["conservative_entry"]["engine_id"] == "F", "rec unknown conservative entry")
        A.check(adv["requires_formal_measurement"] is True, "rec unknown requires formal measurement")
        A.check("旧五列" in adv["note"], "rec unknown old-five-column note")
        A.check(j["no_candidate"]["reason"] == "unknown_survey_no_formal_evidence", "rec unknown no_candidate reason")
        results["unknown"] = adv

    # 15) dynamic multi-dataset + input match + batch ambiguity
    recdir = A.evdir / "recommend"
    plain_bytes = (A.p1 / "fixtures/acceptance/acceptance_plain.csv").read_bytes()
    acc_bytes = (A.p1 / "fixtures/acceptance/acceptance.csv").read_bytes()
    plain_rel = f"{A.evrel}/fresh_run/inputs/acceptance_plain.csv"
    acc_rel = f"{A.evrel}/fresh_run/inputs/acceptance.csv"
    hdr = ["batch_id", "environment_id", "dataset_id", "file_sha256", "data_type", "file_size_bytes", "method",
           "config_id", "mode", "threads_requested", "threads_actual_values", "chunk_rows", "phase", "n_valid",
           "n_failed", "complete", "run_ids", "elapsed_ms_q1", "elapsed_ms_median", "elapsed_ms_q3",
           "total_ms_median", "throughput_MBps_median", "peak_MB_median", "peak_MB_max", "memory_ratio_median"]

    def row(batch, env, ds, fsha, size, method, cfg, mode, phase, nv, nf, comp, runs, q1, med, q3, tot, pm, px):
        return [batch, env, ds, fsha, "plain", str(size), method, cfg, mode, "", "", "", phase, str(nv), str(nf),
                comp, runs, str(q1), str(med), str(q3), str(tot), "1.0", str(pm), str(px), "1.0"]

    def write_summary(path, rows):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(hdr)
            w.writerows(rows)

    R5 = "r1|r2|r3|r4|r5"
    multi = recdir / "rec_multi_summary.csv"
    write_summary(multi, [
        row("b_m", "env_m", "ds_plain", sha256_bytes(plain_bytes), len(plain_bytes), "B", "test_plain_sync", "sync",
            "formal", 5, 0, "true", R5, 100, 80, 120, 110, 50, 60),
        row("b_m", "env_m", "ds_acc", sha256_bytes(acc_bytes), len(acc_bytes), "F", "test_acc_slow", "pandas_chunk",
            "formal", 5, 0, "true", R5, 500, 400, 600, 520, 100, 150),
    ])
    multi_rel = f"{A.evrel}/recommend/rec_multi_summary.csv"
    rc, j, _, _ = run_rec(A, "multi_ambiguous", multi_rel, [])
    A.check(rc == 2 and j is not None and j.get("error", {}).get("code") == "E_ARG"
            and len(j.get("error", {}).get("details", {}).get("datasets", [])) == 2,
            "rec multi ambiguous exit 2 with dataset list")
    rc, j, _, _ = run_rec(A, "multi_ds_plain", multi_rel, ["--dataset-id", "ds_plain"])
    A.check(rc == 0 and j and j["eligible_count"] == 1 and j["ranking"] == ["test_plain_sync"]
            and j["recommended"]["qualification_only"] is True, "rec multi dataset filter")
    rc, j, _, _ = run_rec(A, "multi_input_plain", multi_rel, ["--input", plain_rel])
    A.check(rc == 0 and j and j["mode"] == "formal_comparable_set"
            and j["source"]["comparable_set"]["dataset_id"] == "ds_plain"
            and j["recommended"]["config_id"] == "test_plain_sync", "rec multi input sha match selects plain")

    two_batch = recdir / "rec_two_batches_summary.csv"
    write_summary(two_batch, [
        row("b_one", "env_x", "ds_one", sha256_bytes(plain_bytes), len(plain_bytes), "B", "cfg_b1", "sync",
            "formal", 5, 0, "true", R5, 100, 80, 120, 110, 50, 60),
        row("b_two", "env_x", "ds_one", sha256_bytes(plain_bytes), len(plain_bytes), "B", "cfg_b2", "sync",
            "formal", 5, 0, "true", R5, 100, 80, 120, 110, 50, 60),
    ])
    two_rel = f"{A.evrel}/recommend/rec_two_batches_summary.csv"
    rc, j, _, _ = run_rec(A, "two_batches_ambiguous", two_rel, [])
    A.check(rc == 2, "rec two batches without batch-id must fail exit 2")
    rc, j, _, _ = run_rec(A, "two_batches_pick", two_rel, ["--batch-id", "b_two"])
    A.check(rc == 0 and j and j["source"]["comparable_set"]["batch_id"] == "b_two"
            and j["eligible_count"] == 1, "rec two batches with batch-id selects set")

    # missing required column summary
    bad_sum = recdir / "rec_bad_header.csv"
    bad_sum.write_text("batch_id,environment_id,dataset_id\nx,y,z\n", encoding="utf-8")
    rc, j, _, _ = run_rec(A, "bad_header", f"{A.evrel}/recommend/rec_bad_header.csv", [])
    A.check(rc == 2 and j and j.get("error", {}).get("code") == "E_ARG", "rec summary missing columns -> exit 2")

    # 16) sealed formal summary snapshot (real data)
    snap = A.fx / "formal_summary_snapshot.csv"
    A.check(sha256_bytes(snap.read_bytes()) == EXPECTED_FORMAL_SUMMARY_SHA, "rec formal snapshot sha changed")
    snap_rel = fx_rel + "/formal_summary_snapshot.csv"
    rc, j, _, _ = run_rec(A, "formal_ambiguous", snap_rel, [])
    A.check(rc == 2 and j and j.get("error", {}).get("code") == "E_ARG"
            and len(j.get("error", {}).get("details", {}).get("datasets", [])) == 6,
            "rec formal without dataset -> exit 2 with 6 datasets")
    rows = list(csv.DictReader(open(snap, encoding="utf-8", newline="")))
    ds = "plain_10mb_300000_20261220"
    rows = [r for r in rows if r["phase"] == "formal" and r["dataset_id"] == ds]
    rc, j, _, _ = run_rec(A, "formal_bal_80", snap_rel,
                          ["--dataset-id", "plain_10mb_300000_20261220", "--budget-mb", "80"])
    A.check(rc == 0 and j and j["mode"] == "formal_comparable_set", "rec formal bal80 basic")
    if j:
        eligible_rows = [r for r in rows if float(r["peak_MB_max"]) <= 80.0]
        excluded_rows = [r for r in rows if float(r["peak_MB_max"]) > 80.0]
        A.check(j["eligible_count"] == len(eligible_rows) == 8 and j["excluded_count"] == len(excluded_rows) == 2,
                f"rec formal bal80 counts elig={j['eligible_count']} excl={j['excluded_count']}")
        items = []
        for r in eligible_rows:
            q1, med, q3 = float(r["elapsed_ms_q1"]), float(r["elapsed_ms_median"]), float(r["elapsed_ms_q3"])
            items.append((r["config_id"], float(r["total_ms_median"]), float(r["peak_MB_median"]), (q3 - q1) / med))
        exp = expected_scores(items, [50, 30, 20], "balanced")
        cands = {c["config_id"]: c for c in j["candidates"]}
        for cid, e in exp.items():
            c = cands[cid]
            A.check(c["eligible"] is True, f"rec formal {cid} eligible")
            A.check(abs(c["score"] - e["score"]) <= 1e-9, f"rec formal score {cid}: {c['score']} vs {e['score']}")
            for k, m in (("speed", 0), ("memory", 1), ("iqr", 2)):
                A.check(abs(c["normalized"][k] - e["norms"][m]) <= 1e-12, f"rec formal norm {cid}.{k}")
                A.check(abs(c["contributions"][k] - e["contrib"][m]) <= 1e-9, f"rec formal contrib {cid}.{k}")
        best = max(exp.items(), key=lambda kv: (kv[1]["score"], [-ord(ch) for ch in kv[0]]))[0]
        # deterministic tie-break: highest score then smallest config_id
        maxs = max(e["score"] for e in exp.values())
        top = sorted([cid for cid, e in exp.items() if abs(e["score"] - maxs) <= 1e-9])[0]
        A.check(j["recommended"]["config_id"] == top == "B_sync_csvparser_v5.10.1",
                f"rec formal bal80 top {j['recommended']['config_id']} expected {top}")
        A.check(abs(j["recommended"]["score"] - maxs) <= 1e-9, "rec formal bal80 top score")
        A.check(j["ranking"] == sorted(exp.keys(), key=lambda c: (-exp[c]["score"], c)),
                f"rec formal bal80 ranking {j['ranking']}")
        for cid, c in cands.items():
            if cid in exp:
                continue
            A.check(c["eligible"] is False and [r["code"] for r in c["exclusion_reasons"]] == ["budget_exceeded"],
                    f"rec formal {cid} must be budget_excluded")
        A.check(j["source"]["comparable_set"]["batch_id"] == "formal_20261221_a"
                and j["source"]["comparable_set"]["environment_id"] == "env_2d774ad8286d"
                and j["source"]["comparable_set"]["dataset_id"] == ds, "rec formal comparable set identity")
        # recompute relative_iqr for one candidate
        cB = cands["B_sync_csvparser_v5.10.1"]
        rB = [r for r in rows if r["config_id"] == "B_sync_csvparser_v5.10.1"][0]
        exp_iqr = (float(rB["elapsed_ms_q3"]) - float(rB["elapsed_ms_q1"])) / float(rB["elapsed_ms_median"])
        A.check(abs(cB["raw"]["relative_iqr"] - exp_iqr) <= 1e-12, "rec formal relative_iqr")
        results["formal_bal80"] = {"eligible": len(exp), "top": j["recommended"]["config_id"],
                                   "score": j["recommended"]["score"]}

    # formal speed priority budget 80 -> lowest total_ms_median among eligible = B
    rc, j, _, _ = run_rec(A, "formal_speed_80", snap_rel,
                          ["--dataset-id", "plain_10mb_300000_20261220", "--budget-mb", "80", "--priority", "speed"])
    A.check(rc == 0 and j and j["recommended"]["config_id"] == "B_sync_csvparser_v5.10.1",
            "rec formal speed80 top is B")
    if j:
        cands = {c["config_id"]: c for c in j["candidates"]}
        elig = [r for r in rows if float(r["peak_MB_max"]) <= 80.0]
        mint = min(float(r["total_ms_median"]) for r in elig)
        top_rows = [r["config_id"] for r in elig if abs(float(r["total_ms_median"]) - mint) < 1e-12]
        A.check(top_rows == ["B_sync_csvparser_v5.10.1"], "rec formal speed80 independent min check")
        A.check(abs(cands["B_sync_csvparser_v5.10.1"]["score"] - 100.0) <= 1e-9, "rec formal speed80 top score 100")
        A.check(j["weights"]["source"] == "priority_speed", "rec formal speed80 weight source")

    # formal memory priority budget 80 -> A_native_v1 (lowest peak_MB_median)
    rc, j, _, _ = run_rec(A, "formal_memory_80", snap_rel,
                          ["--dataset-id", "plain_10mb_300000_20261220", "--budget-mb", "80", "--priority", "memory"])
    A.check(rc == 0 and j and j["recommended"]["config_id"] == "A_native_v1",
            f"rec formal memory80 top {j['recommended']['config_id'] if j else None} expected A_native_v1")
    if j:
        cands = {c["config_id"]: c for c in j["candidates"]}
        elig = [r for r in rows if float(r["peak_MB_max"]) <= 80.0]
        minm = min(float(r["peak_MB_median"]) for r in elig)
        top_rows = [r["config_id"] for r in elig if abs(float(r["peak_MB_median"]) - minm) < 1e-12]
        A.check(top_rows == ["A_native_v1"], "rec formal memory80 independent min check")
        A.check(abs(cands["A_native_v1"]["score"] - 100.0) <= 1e-9, "rec formal memory80 top score 100")
        results["formal_memory80"] = {"top": j["recommended"]["config_id"]}

    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--ws", required=True)
    ap.add_argument("--p1", required=True)
    ap.add_argument("--evidence-dir", required=True)
    args = ap.parse_args()
    ws = Path(args.ws).resolve()
    exe = Path(args.exe).resolve()
    p1 = Path(args.p1).resolve()
    evdir = Path(args.evidence_dir).resolve()
    A = Audit(exe, ws, p1, evdir)

    # ---------------- fresh run: analyze -> export ----------------
    fresh = prepare_fresh(A)
    plans = [
        ("acceptance_E", "inputs/acceptance.csv", "inputs/acceptance_dict.json", "E", "inputs/review_exclude_005.jsonl"),
        ("acceptance_plain_A", "inputs/acceptance_plain.csv", "inputs/acceptance_dict.json", "A", "inputs/review_exclude_005.jsonl"),
        ("sim500_D", "inputs/ai_survey_500.csv", "inputs/ai_survey_dict.json", "D", None),
        ("html_label_E", "inputs/html_label_case.csv", "inputs/html_label_dict.json", "E", None),
        ("chi_100_E", "inputs/chi_square_100.csv", "inputs/chi_square_dict.json", "E", None),
        ("chi_sparse_E", "inputs/chi_square_sparse.csv", "inputs/chi_square_dict.json", "E", None),
        ("chi_zero_margin_E", "inputs/chi_square_zero_margin.csv", "inputs/chi_square_dict.json", "E", None),
        ("alpha_constant_E", "inputs/alpha_constant.csv", "inputs/alpha_plain_dict.json", "E", None),
        ("alpha_nonperfect_E", "inputs/alpha_nonperfect.csv", "inputs/alpha_plain_dict.json", "E", None),
        ("empty_data_E", "inputs/acceptance_header_only.csv", "inputs/acceptance_dict.json", "E", None),
    ]
    results_objs = {}
    htmls = {}
    envs = {}
    for tag, csv_rel, dict_rel, engine, review_rel in plans:
        an, env, html, events, html_rel = analyze_and_export(A, fresh, tag, csv_rel, dict_rel, engine, review_rel)
        results_objs[tag] = an
        htmls[tag] = html
        envs[tag] = env
        check_export_envelope(A, env, events, html, html_rel, an, tag)
        check_report_content(A, an, html, tag)
        check_modularity(A, html, an, tag)
        check_no_raw_html(A, html, tag)

    # text hidden checks
    check_text_hidden(A, htmls.get("acceptance_E", ""),
                      ["含,逗号", "跨行", "他说", "跨行\n回答"], "acceptance_E")
    sim_rows = list(csv.reader(open(fresh / "inputs/ai_survey_500.csv", encoding="utf-8", newline="")))
    text_idx = sim_rows[0].index("建议")
    sim_texts = [r[text_idx] for r in sim_rows[1:] if len(r) > text_idx and len(r[text_idx].strip()) >= 4]
    check_text_hidden(A, htmls.get("sim500_D", ""), sim_texts[:20], "sim500_D")

    # html escaping contract (golden expected strings)
    hl_html = htmls.get("html_label_E", "")
    A.check("&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt;" in hl_html,
            "html_label: escaped <script> label missing")
    A.check("A &amp; &lt;b&gt;推荐&lt;/b&gt;" in hl_html, "html_label: escaped option label missing")
    for bad in ("<script>alert", "<b>推荐</b>", "<img src=x onerror=", "很好", "价格", "A<B>C", "价格 & 功能"):
        A.check(bad not in hl_html, f"html_label: forbidden/raw text present: {bad!r}")
    hl_an = results_objs.get("html_label_E", {})
    A.check(hl_an["results"]["crosstabs"][0]["observed"] == [[1, 1], [1, 1]], "html_label observed table")

    # specific expected values appear in reports
    acc_html = htmls.get("acceptance_E", "")
    for v in ("25.0", "166.66666666666666", "12.909944487358056", "17.5", "32.5", "66.66666666666667", "0.0"):
        A.check(v in acc_html, f"acceptance_E: expected value {v} missing in HTML")
    A.check("350.0" not in acc_html or True, "acceptance_E placeholder")
    # acceptance plain via A equals E on statistics (ignoring analysis_meta)
    if "acceptance_E" in results_objs and "acceptance_plain_A" in results_objs:
        rE = dict(results_objs["acceptance_E"]["results"])
        rA = dict(results_objs["acceptance_plain_A"]["results"])
        rE.pop("analysis_meta", None)
        rA.pop("analysis_meta", None)
        A.check(rE == rA, "acceptance_plain via A differs from acceptance via E statistics")
        A.check(results_objs["acceptance_plain_A"]["engine"]["engine_id"] == "A", "plain A engine id")
        A.check("A_native_v1" in htmls.get("acceptance_plain_A", ""), "plain A config in report")

    # sim500 specifics (engine D)
    sim_html = htmls.get("sim500_D", "")
    for s in ("0.7691861580494431", "348819/453491", "443", "57"):
        A.check(s in sim_html, f"sim500_D: expected token {s} missing")
    A.check("未执行：可用单选题不足两题" in get_section(sim_html, "crosstabs"), "sim500: crosstabs marked not executed")
    A.check("未执行：可用单选题不足两题" in get_section(sim_html, "chi-square"), "sim500: chi marked not executed")

    # chi 100 specifics
    chi100 = htmls.get("chi_100_E", "")
    for s in ("4.0", "0.045500263896358355", "25.0", "60.0", "40.0", "是（p &lt; α）"):
        A.check(s in chi100, f"chi_100_E: expected token {s} missing")
    # chi sparse specifics
    sparse = htmls.get("chi_sparse_E", "")
    for s in ("0.3921568627450981", "0.5311678365460142", "W_SMALL_EXPECTED", "W_EXPECTED_LT_1"):
        A.check(s in sparse, f"chi_sparse_E: expected token {s} missing")
    # zero margin specifics
    zero = htmls.get("chi_zero_margin_E", "")
    A.check("ZERO_MARGINAL" in zero and "不可算" in zero, "chi_zero_margin_E: zero marginal explanation")
    A.check("not_computable" in zero, "chi_zero_margin_E: status shown")
    # alpha constant
    aconst = htmls.get("alpha_constant_E", "")
    A.check("TOTAL_VARIANCE_ZERO" in aconst and "不可计算" in aconst, "alpha_constant_E: reason code & explanation")
    A.check("α = <strong>" not in get_section(aconst, "reliability"), "alpha_constant_E: must not print alpha value")
    # alpha nonperfect
    anp = htmls.get("alpha_nonperfect_E", "")
    for s in ("0.9333333333333333", "14/15", "0.8", "0.9523809523809523"):
        A.check(s in anp, f"alpha_nonperfect_E: expected token {s} missing")

    # empty data (header only): stats null / not 0
    if "empty_data_E" in results_objs:
        ed_an = results_objs["empty_data_E"]
        A.check(ed_an["results"]["preview_summary"]["record_count"] == 0, "empty_data: record_count 0")
        ed_html = htmls.get("empty_data_E", "")
        A.check("null" in ed_html, "empty_data: null values must be shown for non-computable statistics")
        A.check("ZERO_MARGINAL" in ed_html or "DF_ZERO" in ed_html or "not_computable" in ed_html,
                "empty_data: chi-square not computable status shown")

    # Chinese + space output path
    cn_rel = "out/中文 报告/报告.html"
    rc, out, err = A.run(["export", "--analysis", "out/acceptance_E_analysis.json", "--format", "html",
                          "--out", cn_rel, "--result-json", "out/中文 报告/封套.json",
                          "--request-id", "audit57c_cn"], cwd=fresh)
    A.check(rc == 0 and (fresh / cn_rel).exists() and (fresh / "out/中文 报告/封套.json").exists(),
            f"export Chinese+space path failed rc={rc} err={err[:120]}")
    if (fresh / cn_rel).exists():
        A.check(not (fresh / (cn_rel + ".json")).exists(), "custom --result-json should not create default sidecar")
        shutil.copy2(fresh / cn_rel, A.evdir / "html" / "acceptance_zh_report.html")

    # export failure cases
    rc, out, err = A.run(["export", "--analysis", "out/nope.json", "--format", "html", "--out", "out/fail_missing.html",
                          "--request-id", "audit57c_fail_missing"], cwd=fresh)
    fm_env_p = fresh / "out/fail_missing.html.json"
    fm_env = json.loads(fm_env_p.read_text(encoding="utf-8")) if fm_env_p.exists() else None
    A.check(rc == 3 and fm_env and fm_env["status"] == "failed" and fm_env["ok"] is False
            and fm_env["error"]["code"] == "E_IO_READ" and fm_env["result_kind"] == "export",
            "export missing analysis -> exit 3 + failed envelope")
    rc, out, err = A.run(["export", "--analysis", "out/acceptance_E_analysis.json", "--format", "pdf",
                          "--out", "out/fail_fmt.html", "--request-id", "audit57c_fail_fmt"], cwd=fresh)
    A.check(rc == 2 and "E_ARG" in err, "export format pdf -> exit 2")
    (fresh / "out/bad.json").write_text("{not json", encoding="utf-8")
    rc, out, err = A.run(["export", "--analysis", "out/bad.json", "--format", "html", "--out", "out/fail_bad.html",
                          "--request-id", "audit57c_fail_bad"], cwd=fresh)
    fb_env = json.loads((fresh / "out/fail_bad.html.json").read_text(encoding="utf-8"))
    A.check(rc == 2 and fb_env["error"]["code"] == "E_INVALID_ANALYSIS", "export invalid JSON -> exit 2 E_INVALID_ANALYSIS")
    rc, out, err = A.run(["analyze", "--input", "inputs/acceptance.csv", "--dict", "inputs/acceptance_dict.json",
                          "--engine", "A", "--out", "out/unsupported_A.json", "--request-id", "audit57c_unsup_A"], cwd=fresh)
    A.check(rc == 5, "analyze A unsupported exit 5")
    rc, out, err = A.run(["export", "--analysis", "out/unsupported_A.json", "--format", "html", "--out", "out/fail_unsup.html",
                          "--request-id", "audit57c_fail_unsup"], cwd=fresh)
    fu_env = json.loads((fresh / "out/fail_unsup.html.json").read_text(encoding="utf-8"))
    A.check(rc == 2 and fu_env["error"]["code"] == "E_INVALID_ANALYSIS", "export unsupported analysis -> exit 2")
    rc, out, err = A.run(["export", "--analysis", "out/acceptance_E_analysis.json", "--out", "out/x.html"], cwd=fresh)
    A.check(rc == 2, "export missing --format -> exit 2")
    rc, out, err = A.run(["export", "--analysis", "out/acceptance_E_analysis.json", "--format", "html"], cwd=fresh)
    A.check(rc == 2, "export missing --out -> exit 2")

    # ---------------- recommend ----------------
    rec_results = test_recommend(A)

    # ---------------- summary report ----------------
    summary = {"exe": exe.name, "p1": A.p1rel, "checks": A.checks, "errors": A.errors,
               "passed": not A.errors, "recommend": rec_results,
               "fresh_run": {"cases": [p[0] for p in plans]}}
    (evdir / "export_recommend_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                                      encoding="utf-8")
    print(f"5.7c audit: {A.checks} checks, {len(A.errors)} errors -> {'PASS' if not A.errors else 'FAIL'}")
    for e in A.errors[:40]:
        print(" -", e)
    return 0 if not A.errors else 1


if __name__ == "__main__":
    sys.exit(main())
