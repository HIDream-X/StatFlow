import json, glob, os, hashlib
from pathlib import Path
BASE = Path(r"D:\csvbench_work\statflow_5_8")
print("P3 bundled StatFlowCli sha:", hashlib.sha256((BASE/"p3/P3_联调候选版/程序/data/live/p2/run/StatFlowCli.exe").read_bytes()).hexdigest()[:20])
print("our P2 exe sha         :", hashlib.sha256(Path(r"D:\csvbench_work\statflow\build\StatFlowCli.exe").read_bytes()).hexdigest()[:20])
print("P3 bundled worker sha  :", hashlib.sha256((BASE/"p3/P3_联调候选版/程序/data/live/p2/run/statflow_worker.py").read_bytes()).hexdigest()[:16])
print("our worker sha         :", hashlib.sha256(Path(r"statflow/python/statflow_worker.py").read_bytes()).hexdigest()[:16])

def brief(p):
    j=json.load(open(p,encoding="utf-8"))
    r=j.get("results") or {}
    req=j.get("request") or {}
    e=j.get("engine") or {}
    out={"file":os.path.basename(p),"op":j.get("operation"),"status":j.get("status"),"ok":j.get("ok"),
         "engine":req.get("engine") or e.get("engine_id"),"config":e.get("config_id"),
         "input":os.path.basename(req.get("input") or req.get("analysis") or ""),
         "flow":{k:r.get("sample_flow",{}).get(k) for k in ("total","active","excluded","pending_review")} if r.get("sample_flow") else None,
         "err":(j.get("error") or {}).get("code"),"msg":((j.get("error") or {}).get("message") or "")[:60],
         "in_sha":(j.get("input") or {}).get("file_sha256","")[:12],
         "dict_sha":(j.get("dictionary") or {}).get("sha256","")[:12],
         "rid":j.get("request_id")}
    chi = r.get("chi_square") or []
    if chi: out["chi"]=[chi[0].get("chi2"), chi[0].get("p_value")]
    desc = r.get("descriptive") or []
    if desc: out["desc"]=[(d.get("column_id"),d.get("label"),d.get("n"),d.get("mean"),d.get("sample_variance")) for d in desc]
    if r.get("reliability_alpha"): out["alpha"]=r["reliability_alpha"].get("alpha")
    return out

for sname in ["session1_C_click_chain","session2_engine_and_input_switch","session_engine_A","session_engine_B","session_engine_D","session_engine_F"]:
    d=BASE/"gui_sessions"/sname/"程序"/"live_runs"
    print("="*10,sname)
    for p in sorted(d.glob("p2_analysis_*.json")):
        print(" ", json.dumps(brief(p),ensure_ascii=False))
    for p in sorted(d.glob("p2_recommend_*.json")):
        j=json.load(open(p,encoding="utf-8"))
        print("  REC", os.path.basename(p), "status",j.get("status"),"elig",j.get("eligible_count"),"rec",(j.get("recommended") or {}).get("config_id"), (j.get("recommended") or {}).get("score"), "req", j.get("request"))
    for p in sorted(d.glob("p2_export_*.json")):
        j=json.load(open(p,encoding="utf-8"))
        print("  EXP", os.path.basename(p), "status",j.get("status"), "out", os.path.basename((j.get("request") or {}).get("out","")), "analysis", os.path.basename((j.get("request") or {}).get("analysis","")), "input_sha", (j.get("input") or {}).get("analysis_sha256","")[:12])
    rl=d/"p2_review_log.jsonl"
    if rl.exists(): print("  REVIEWLOG:", repr(rl.read_text(encoding="utf-8")))
