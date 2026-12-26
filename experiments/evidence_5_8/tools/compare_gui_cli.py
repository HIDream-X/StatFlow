import json, re, sys, hashlib, difflib
from pathlib import Path

BASE = Path(r"D:\csvbench_work\statflow_5_8")
CLI = BASE / "cli_baseline" / "out"
S1 = BASE / "gui_sessions" / "session1_C_click_chain" / "程序" / "live_runs"
S2 = BASE / "gui_sessions" / "session2_engine_and_input_switch" / "程序" / "live_runs"
SA = BASE / "gui_sessions" / "session_engine_A" / "程序" / "live_runs"
SB = BASE / "gui_sessions" / "session_engine_B" / "程序" / "live_runs"
SD = BASE / "gui_sessions" / "session_engine_D" / "程序" / "live_runs"
SF = BASE / "gui_sessions" / "session_engine_F" / "程序" / "live_runs"

JSON_PAIRS = [
    ("rec_ab_click", S1 / "p2_recommend_20261223_183632_044.json", CLI / "cli_rec_ab.json"),
    ("acc_C_click", S1 / "p2_analysis_20261223_183632_978.json", CLI / "cli_an_acc_C.json"),
    ("acc_C_excl_click", S1 / "p2_analysis_20261223_183635_648.json", CLI / "cli_an_acc_C_excl.json"),
    ("acc_C_undo_click", S1 / "p2_analysis_20261223_183637_482.json", CLI / "cli_an_acc_C_undo.json"),
    ("acc_E_gui", S2 / "p2_analysis_20261223_183744_425.json", CLI / "cli_an_acc_E.json"),
    ("chi_E_gui", S2 / "p2_analysis_20261223_183752_091.json", CLI / "cli_an_chi_E.json"),
    ("acc_A_gui_unsupported", SA / "p2_analysis_20261223_183948_673.json", CLI / "cli_an_acc_A.json"),
    ("chi_A_gui", SA / "p2_analysis_20261223_183953_039.json", CLI / "cli_an_chi_A.json"),
    ("acc_B_gui", SB / "p2_analysis_20261223_184006_972.json", CLI / "cli_an_acc_B.json"),
    ("acc_D_gui", SD / "p2_analysis_20261223_184020_756.json", CLI / "cli_an_acc_D.json"),
    ("acc_F_gui", SF / "p2_analysis_20261223_184034_839.json", CLI / "cli_an_acc_F.json"),
]
EXPORT_PAIRS = [
    ("acc_C_auto", S1 / "p2_report_20261223_183633_064.html", S1 / "p2_export_20261223_183633_064.json", CLI / "cli_report_acc_C.html", CLI / "cli_exp_acc_C.json"),
    ("acc_C_export_click", S1 / "p2_report_20261223_183634_761.html", S1 / "p2_export_20261223_183634_761.json", CLI / "cli_report_acc_C.html", CLI / "cli_exp_acc_C.json"),
    ("acc_C_excl_report", S1 / "p2_report_20261223_183635_741.html", S1 / "p2_export_20261223_183635_741.json", CLI / "cli_report_acc_C_excl.html", CLI / "cli_exp_acc_C_excl.json"),
    ("acc_C_undo_report", S1 / "p2_report_20261223_183637_559.html", S1 / "p2_export_20261223_183637_559.json", CLI / "cli_report_acc_C_undo.html", CLI / "cli_exp_acc_C_undo.json"),
    ("acc_E_report", S2 / "p2_report_20261223_183746_096.html", S2 / "p2_export_20261223_183746_096.json", CLI / "cli_report_acc_E.html", CLI / "cli_exp_acc_E.json"),
    ("chi_E_report", S2 / "p2_report_20261223_183753_734.html", S2 / "p2_export_20261223_183753_734.json", CLI / "cli_report_chi_E.html", CLI / "cli_exp_chi_E.json"),
    ("chi_A_report", SA / "p2_report_20261223_183953_115.html", SA / "p2_export_20261223_183953_115.json", CLI / "cli_report_chi_A.html", CLI / "cli_exp_chi_A.json"),
]

# ---- JSON normalization ----
IGNORE_SUBTREES = {"request"}
IGNORE_KEYS = {"request_id", "generated_at_utc", "pid", "child_pid", "worker_pid", "parent_pid",
               "analysis_elapsed_ms", "export_elapsed_ms", "analysis_sha256", "analysis_size_bytes",
               "report_sha256", "report_size_bytes"}

def normalize(o):
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            if k in IGNORE_SUBTREES or k in IGNORE_KEYS:
                continue
            if k == "call_evidence" and isinstance(v, dict):
                v = {kk: vv for kk, vv in v.items() if kk not in ("pid", "child_pid", "worker_pid", "parent_pid") and not kk.endswith("_ms")}
            if k == "source" and isinstance(v, dict):
                v = {kk: vv for kk, vv in v.items() if kk != "summary"}
            if k == "report" and isinstance(v, dict):
                v = {kk: vv for kk, vv in v.items() if kk not in ("path", "sha256", "size_bytes")}
            if k == "summary" and isinstance(v, dict):
                v = {kk: vv for kk, vv in v.items() if kk not in ("analysis_generated_at_utc", "analysis_request_id")}
            if isinstance(v, dict) and k in ("analysis_generated_at_utc", "report_generated_at_utc"):
                continue
            out[k] = normalize(v)
        return out
    if isinstance(o, list):
        return [normalize(x) for x in o]
    return o


def diff(a, b, path="", out=None):
    if out is None: out = []
    if type(a) != type(b):
        if not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
            out.append((path, repr(a)[:80], repr(b)[:80])); return out
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append((path + "/" + k, "missing" if k not in a else "present", "present" if k not in b else "missing"))
            else:
                diff(a[k], b[k], path + "/" + k, out)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append((path + "/len", len(a), len(b)))
        for i in range(min(len(a), len(b))):
            diff(a[i], b[i], f"{path}[{i}]", out)
    else:
        if isinstance(a, float) or isinstance(b, float):
            if abs(a - b) > 1e-12 * max(1.0, abs(a), abs(b)):
                out.append((path, a, b))
        elif a != b:
            out.append((path, repr(a)[:80], repr(b)[:80]))
    return out

print("=" * 20, "JSON comparisons (raw diff, then normalized)")
summary = {"json": {}, "html": {}}
for name, gpath, cpath in JSON_PAIRS:
    g = json.loads(gpath.read_text(encoding="utf-8"))
    c = json.loads(cpath.read_text(encoding="utf-8"))
    raw = diff(g, c)
    gn, cn = normalize(g), normalize(c)
    nd = diff(gn, cn)
    summary["json"][name] = {"raw_diff_count": len(raw), "normalized_diff_count": len(nd),
                             "raw_diff_paths": [p for p, _, _ in raw][:12],
                             "normalized_diffs": [(p, str(x)[:60], str(y)[:60]) for p, x, y in nd][:10],
                             "gui_request_id": g.get("request_id"), "claude": None}
    print(f"{name}: raw {len(raw)} normalized {len(nd)} | status gui={g.get('status')} cli={c.get('status')}")
    if nd:
        for d in nd[:6]: print("   NDIFF", d)
    if raw:
        print("   raw paths:", [p for p, _, _ in raw][:12])

# ---- HTML normalization ----
TS = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
REQ = re.compile(r"(?:gui|cli)_(?:stats|export|reco|rec)_\d{8}_\d{6}(?:_\d{3})?")
MS = re.compile(r"\d+(?:\.\d+)?\s*ms")
PID = re.compile(r"&quot;(?:parent_pid|child_pid|worker_pid|pid)&quot;:\s*\d+")
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")

def norm_html(t):
    t = TS.sub("<TS>", t)
    t = REQ.sub("<REQ>", t)
    t = MS.sub("<MS> ms", t)
    t = PID.sub("&quot;pid&quot;:<PID>", t)
    t = t.replace("p2_review_log.jsonl", "<REVIEW_LOG>").replace("review_exclude_undo.jsonl", "<REVIEW_LOG>").replace("review_exclude.jsonl", "<REVIEW_LOG>")
    return t

for name, gh, ge, ch, ce in EXPORT_PAIRS:
    gt = gh.read_text(encoding="utf-8")
    ct = ch.read_text(encoding="utf-8")
    gej = json.loads(ge.read_text(encoding="utf-8"))
    cej = json.loads(ce.read_text(encoding="utf-8"))
    gids = {gej.get("request_id"), (gej.get("summary") or {}).get("analysis_request_id")}
    cids = {cej.get("request_id"), (cej.get("summary") or {}).get("analysis_request_id")}
    gn = norm_html(gt); cn = norm_html(ct)
    for rid in sorted((x for x in gids if x), key=len, reverse=True):
        gn = gn.replace(rid, "<REQ>")
    for rid in sorted((x for x in cids if x), key=len, reverse=True):
        cn = cn.replace(rid, "<REQ>")
    if gn == cn:
        nd_count = 0
        sample = []
    else:
        sm = difflib.SequenceMatcher(None, gn, cn, autojunk=False)
        ops = [(tag, gn[i1:i2], cn[j1:j2]) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]
        nd_count = len(ops)
        sample = [(t, a[:110], b[:110]) for t, a, b in ops[:4]]
    # envelope compare (already loaded above)
    gej_n, cej_n = gej, cej
    end = diff(normalize(gej), normalize(cej))
    summary["html"][name] = {"gui_bytes": len(gt.encode("utf-8")), "cli_bytes": len(ct.encode("utf-8")),
                             "normalized_diff_ops": nd_count, "envelope_normalized_diff": len(end),
                             "sample": sample}
    print(f"HTML {name}: gui={len(gt.encode('utf-8'))}B cli={len(ct.encode('utf-8'))}B norm_ops={nd_count} env_norm_diff={len(end)}")
    for s in sample[:3]: print("   OP", s)
    if end:
        for d in end[:5]: print("   ENV", d)

(BASE / "gui_vs_cli_compare.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print("written", BASE / "gui_vs_cli_compare.json")
