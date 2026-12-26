#!/usr/bin/env python3
"""StatFlow v3.0 stage 5.5 inventory: verify actual files, sealed batches, packages and versions."""
import csv, hashlib, json, shutil, subprocess, sys, time, zipfile
from collections import Counter
from pathlib import Path

WS = Path(r"D:\StatFlow")
OUT = WS / "work" / "stage5_5_status"
OUT.mkdir(parents=True, exist_ok=True)
REOPEN = OUT / "reopen"
if REOPEN.exists():
    shutil.rmtree(REOPEN)
REOPEN.mkdir(parents=True)
PY = sys.executable
OLD = Path(r"D:\csvbench_work\formal_20261221")
SUPP = Path(r"D:\csvbench_work\supp_20261221")
NEWB = ["supp_thread_20261221_b", "supp_stability_20261221_b", "supp_large_20261221_b", "supp_pandas_v2_20261221_b"]
EXPECT_OLD = {
    "runs.jsonl": "0274f2475b22d205961c4862dd99e3622fdb6498bb795d9a056f6bc69f6f59d0",
    "checks.csv": "a98f2972d032b98c20d55d24150f34c1803dd7b4473188742092a7bc80bc192a",
    "summary.csv": "89ad8a2a1b345aa2473508cccbd5d9f02327c7d95e7912c2d6634b9498bdff7e",
    "environment.json": "dc17fd2974542d6856429e764fa4709ad02aa058603d3c4242fbdbdb6bc14978",
    "batch_plan.json": "b0ce3f684b699c68c9574361a6962ee91a63bd52183b8c0acc40db8440a5d897",
}
res = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "errors": []}


def err(m):
    res["errors"].append(m)


def sha(p):
    h = hashlib.sha256(); n = 0
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b); n += len(b)
    return h.hexdigest(), n


def read_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def pkg_info(name):
    p = WS / name
    if not p.exists():
        err(f"package missing: {name}"); return None
    h, n = sha(p)
    with zipfile.ZipFile(p) as z:
        bad = z.testzip()
        names = z.namelist()
    if bad:
        err(f"{name} testzip bad entry {bad}")
    return {"name": name, "bytes": n, "sha256": h, "entries": len(names), "duplicate_entries": len(names) != len(set(names)), "testzip": "OK" if bad is None else str(bad)}


# ---------- packages ----------
res["packages"] = {n: pkg_info(n) for n in [
    "01_接口规范与示例数据_v2.zip", "02_核心源码与技术说明_v3.zip", "04_测试核心与运行环境_v2.zip",
    "03_正式实验数据_v2.zip", "01_接口规范与示例数据.zip", "02_核心源码与技术说明.zip",
    "03_正式实验数据.zip", "04_测试核心与运行环境.zip"]}
for n, info in res["packages"].items():
    if info and info["duplicate_entries"]:
        err(f"{n} duplicate entries")

# ---------- old sealed batch ----------
old_dir = OLD / "results" / "formal_20261221_a"
old_hashes = {}
for f, exp in EXPECT_OLD.items():
    p = old_dir / f
    h, n = sha(p)
    old_hashes[f] = {"sha256": h, "bytes": n, "expected": exp, "match": h == exp}
    if h != exp:
        err(f"old sealed {f} hash changed")
bak = OLD / "raw_backup" / "formal_20261221_a"
old_bak_ok = all(sha(bak / f)[0] == EXPECT_OLD[f] for f in EXPECT_OLD if (bak / f).exists())
res["old_sealed"] = {"dir": str(old_dir), "files": old_hashes, "raw_backup_match": old_bak_ok}
if not old_bak_ok:
    err("old raw_backup mismatch")
old_runs = read_jsonl(old_dir / "runs.jsonl")
old_checks = list(csv.DictReader((old_dir / "checks.csv").open(encoding="utf-8", newline="")))
old_sum = list(csv.DictReader((old_dir / "summary.csv").open(encoding="utf-8", newline="")))
res["old_sealed"]["counts"] = {
    "runs": len(old_runs),
    "phases": dict(Counter(r["phase"] for r in old_runs)),
    "statuses": dict(Counter(r["status"] for r in old_runs)),
    "checks_rows": len(old_checks), "checks_binding_rows": sum(1 for c in old_checks if c["check_scope"] == "binding"),
    "summary_groups": len(old_sum),
    "complete_formal_groups": sum(1 for s in old_sum if s["phase"] == "formal" and s["complete"] == "true"),
    "incomplete_formal_groups": sum(1 for s in old_sum if s["phase"] == "formal" and s["complete"] != "true"),
}
# 补证 files
for fn in ["method_full_checks_old_batch.csv", "method_full_checks_all.csv"]:
    p = WS / "supplementary_pilots" / fn
    rows = list(csv.DictReader(p.open(encoding="utf-8", newline="")))
    res.setdefault("old_correction", {})[fn] = {"rows": len(rows), "status": dict(Counter(r["status"] for r in rows))}

# ---------- pilots ----------
pilots = {}
for name, d in [("pilot_thread_20261221_a", SUPP / "pilot_thread" / "results"),
                ("pilot_stability_20261221_a", SUPP / "pilot_stability" / "results"),
                ("pilot_large_20261221_a", SUPP / "pilot_large" / "results")]:
    rp = d / "runs.jsonl"
    if not rp.exists():
        pilots[name] = {"missing": True}; continue
    runs = read_jsonl(rp)
    pilots[name] = {"records": len(runs), "phases": dict(Counter(r["phase"] for r in runs)),
                    "status": dict(Counter(r["status"] for r in runs)),
                    "valid_true": sum(1 for r in runs if r["valid"] is True)}
res["pilots"] = pilots

# ---------- 4 supplementary formal batches ----------
newinfo = {}
for bid in NEWB:
    bd = SUPP / "formal" / bid
    rd = bd / "results" / bid
    plan = json.loads((bd / "plan.json").read_text(encoding="utf-8"))
    bplan = json.loads((rd / "batch_plan.json").read_text(encoding="utf-8"))
    env = json.loads((rd / "environment.json").read_text(encoding="utf-8"))
    runs = read_jsonl(rd / "runs.jsonl")
    checks = list(csv.DictReader((rd / "checks.csv").open(encoding="utf-8", newline="")))
    summ = list(csv.DictReader((rd / "summary.csv").open(encoding="utf-8", newline="")))
    events = read_jsonl(bd / "events.jsonl")
    cases = sum(len(c["config_ids"]) for c in plan["cases"])
    R = plan["runs_per_config"]; W = plan["warmup_per_config"]
    exp_rec = cases * (R + W)
    exp_bind = cases
    actual_formal = sum(1 for r in runs if r["phase"] == "formal")
    actual_warm = sum(1 for r in runs if r["phase"] == "warmup")
    comp_formal = sum(1 for r in summ if r["phase"] == "formal" and r["complete"] == "true")
    mon = json.loads((bd / "monitor_summary.json").read_text(encoding="utf-8")) if (bd / "monitor_summary.json").exists() else None
    info = {
        "batch_id": bid, "plan_phase": plan["phase"], "cases": cases, "configs": len(plan["configs"]),
        "R": R, "W": W, "expected_records": exp_rec, "actual_records": len(runs),
        "actual_formal": actual_formal, "actual_warmup": actual_warm,
        "status_counts": dict(Counter(r["status"] for r in runs)),
        "valid_true": sum(1 for r in runs if r["valid"] is True),
        "plans_match": plan == bplan,
        "checks_rows": len(checks), "expected_checks": len(runs) + exp_bind,
        "checks_light": sum(1 for c in checks if c["check_scope"] == "run" and c["check_type"] == "light"),
        "checks_binding_full": sum(1 for c in checks if c["check_scope"] == "binding" and c["check_type"] == "full"),
        "checks_binding_ok": sum(1 for c in checks if c["check_scope"] == "binding" and c["result"] == "ok" and c["valid"] == "true"),
        "summary_groups": len(summ), "expected_groups": 2 * cases,
        "complete_formal_groups": comp_formal,
        "expected_complete_formal": cases,
        "environment_id": env["environment_id"], "core_version": env["build"]["core_version"],
        "on_ac": env["power"]["on_ac"],
        "events": dict(Counter(e["event"] for e in events)),
        "thread_evidence_rows": (len(read_jsonl(rd / "thread_evidence.jsonl")) if (rd / "thread_evidence.jsonl").exists() else 0),
        "dataset_checks_rows": sum(1 for _ in csv.DictReader((rd / "dataset_checks.csv").open(encoding="utf-8", newline=""))),
        "monitor": {k: mon[k] for k in ("wall_s", "cpu_pct_median", "cpu_pct_max", "mem_available_start_gb", "mem_available_min_gb", "on_ac_all", "finished_local")} if mon else None,
        "peak_record_MB": round(max(r["peak_ws_bytes"] for r in runs) / 1e6, 3),
    }
    ok = (info["actual_records"] == exp_rec and info["actual_formal"] == cases * R and actual_warm == cases * W
          and info["status_counts"] == {"ok": exp_rec} and info["valid_true"] == exp_rec
          and info["checks_rows"] == exp_rec + exp_bind and info["checks_light"] == exp_rec
          and info["checks_binding_full"] == exp_bind and info["checks_binding_ok"] == exp_bind
          and info["summary_groups"] == 2 * cases and comp_formal == cases and info["plans_match"])
    info["all_checks_match"] = ok
    if not ok:
        err(f"{bid} plan/actual mismatch")
    if bid == "supp_thread_20261221_b" and info["thread_evidence_rows"] != exp_rec:
        err("thread evidence count mismatch")
    if bid == "supp_large_20261221_b":
        pb = bd / "partial_backup_1856" / "results_supp_large_20261221_b" / "runs.jsonl"
        info["interruption"] = {
            "partial_backup_exists": pb.exists(),
            "partial_backup_records": len(read_jsonl(pb)) if pb.exists() else 0,
            "partial_backup_sha256": sha(pb)[0] if pb.exists() else None,
            "events_note": "started 97 / finished 96 (one interrupted start)",
        }
    newinfo[bid] = info
res["supplementary_formal"] = newinfo

# ---------- datasets (supp data dir, 8 files) ----------
man = json.loads((SUPP / "data" / "manifest.json").read_text(encoding="utf-8"))
dsinfo = []
for d in man["datasets"]:
    p = SUPP / "data" / f"{d['dataset_id']}.csv"
    if not p.exists():
        err(f"dataset missing {p.name}"); dsinfo.append({"dataset_id": d["dataset_id"], "exists": False}); continue
    h, n = sha(p)
    ok = (h == d["file_sha256"] and n == d["file_size_bytes"])
    if not ok:
        err(f"dataset hash/size mismatch {d['dataset_id']}")
    dsinfo.append({"dataset_id": d["dataset_id"], "bytes": n, "sha256_match": ok, "rows": d["row_count"]})
res["datasets_supp"] = dsinfo

# ---------- 03_v2 reopen verification ----------
r03 = REOPEN / "03_v2"
r03.mkdir()
with zipfile.ZipFile(WS / "03_正式实验数据_v2.zip") as z:
    z.extractall(r03)
# compare zip contents against sources
cmp_errors = []
with zipfile.ZipFile(WS / "03_正式实验数据_v2.zip") as z:
    for f in EXPECT_OLD:
        rel = f"results/formal_20261221_a/{f}"
        if hashlib.sha256(z.read(rel)).hexdigest() != EXPECT_OLD[f]:
            cmp_errors.append(rel)
    for bid in NEWB:
        rd = SUPP / "formal" / bid / "results" / bid
        for p in rd.iterdir():
            rel = f"results/{bid}/{p.name}"
            if rel not in z.namelist():
                cmp_errors.append("missing " + rel); continue
            if hashlib.sha256(z.read(rel)).hexdigest() != sha(p)[0]:
                cmp_errors.append("diff " + rel)
if cmp_errors:
    err("03_v2 zip differs from sources: " + ",".join(cmp_errors[:5]))
res["zip_vs_sources_errors"] = cmp_errors
vout = OUT / "logs"; vout.mkdir(exist_ok=True)
cmd = [PY, str(r03 / "tools" / "verify_supp_batches.py"), "--batch-root", str(r03 / "results"),
       "--manifest", str(r03 / "manifest" / "manifest.json"),
       "--old-runs", str(r03 / "results" / "formal_20261221_a" / "runs.jsonl"), "--out", str(vout / "reopen03_supp")]
r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
try:
    sj = json.loads(r.stdout.strip().splitlines()[-1])
except Exception:
    sj = {"raw": r.stdout[-400:], "stderr": r.stderr[-400:]}
res["reopen_03_supp_verifier"] = {"exit": r.returncode, "stdout": r.stdout.strip()[-500:], "stderr": r.stderr.strip()[-200:]}
if r.returncode != 0:
    err("reopen 03_v2 verify_supp_batches failed")
cmd2 = [PY, str(r03 / "tools" / "verify_records.py"),
        "--manifest", str(r03 / "manifest" / "manifest.json"),
        "--plan", str(r03 / "results" / "formal_20261221_a" / "batch_plan.json"),
        "--environment", str(r03 / "results" / "formal_20261221_a" / "environment.json"),
        "--runs", str(r03 / "results" / "formal_20261221_a" / "runs.jsonl"),
        "--checks", str(r03 / "results" / "formal_20261221_a" / "checks.csv"),
        "--summary", str(r03 / "results" / "formal_20261221_a" / "summary.csv")]
r2 = subprocess.run(cmd2, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
res["reopen_03_old_verifier"] = {"exit": r2.returncode, "stdout": r2.stdout.strip()[-400:], "stderr": r2.stderr.strip()[-200:]}
if r2.returncode != 0:
    err("reopen 03_v2 verify_records failed")

# ---------- 01_v2 reopen + self check ----------
r01 = REOPEN / "01_v2"; r01.mkdir()
with zipfile.ZipFile(WS / "01_接口规范与示例数据_v2.zip") as z:
    z.extractall(r01)
sc = subprocess.run([PY, "fixtures/demo/check_fixtures.py", "--out", str(vout / "01v2_selfcheck.txt")],
                    cwd=str(r01), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
tail = (vout / "01v2_selfcheck.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-2:] if (vout / "01v2_selfcheck.txt").exists() else []
res["reopen_01_v2"] = {"exit": sc.returncode, "selfcheck_tail": tail, "protocol_matches_ws": sha(r01 / "docs" / "protocol.md")[0] == sha(WS / "docs" / "protocol.md")[0]}
if sc.returncode != 0:
    err("01_v2 selfcheck failed")

# ---------- 02_v3 reopen + source compare ----------
r02 = REOPEN / "02_v3"; r02.mkdir()
with zipfile.ZipFile(WS / "02_核心源码与技术说明_v3.zip") as z:
    z.extractall(r02)
same = {}; diff = []
for rel in ["CMakeLists.txt", "src/cli/main.cpp", "src/core/Model.h", "src/core/Model.cpp", "src/core/Batch.cpp",
            "src/core/Targets.cpp", "src/core/Validator.cpp", "src/core/ProcessRunner.cpp", "src/python_worker.py",
            "docs/protocol.md", "docs/core_guide.md", "tools/test_audit.py", "tools/test_measurement.py",
            "tools/generate_data.py"]:
    a = r02 / rel; b = WS / rel
    if not a.exists() or not b.exists():
        diff.append(rel + " (missing)"); continue
    same[rel] = sha(a)[0] == sha(b)[0]
    if not same[rel]:
        diff.append(rel)
res["reopen_02_v3"] = {"files_compared": len(same), "identical": sum(1 for v in same.values() if v), "diff": diff}
if diff:
    err("02_v3 source differs from workspace: " + ",".join(diff))

# ---------- 04_v2 reopen + run smoke ----------
r04 = REOPEN / "04_v2"; r04.mkdir()
with zipfile.ZipFile(WS / "04_测试核心与运行环境_v2.zip") as z:
    z.extractall(r04)
exe = r04 / "run" / "CsvBenchCli.exe"
ver = subprocess.run([str(exe), "--version"], cwd=str(r04), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
vf = subprocess.run([str(exe), "verify-full", "--input", "sample/data/sample_plain_simple.csv",
                     "--manifest", "sample/data/manifest.json", "--dataset-id", "sample_plain_simple"],
                    cwd=str(r04), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
res["reopen_04_v2"] = {
    "exe_sha256": sha(exe)[0], "exe_matches_ws_build": sha(exe)[0] == sha(Path(r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe"))[0],
    "version_exit": ver.returncode, "version": ver.stdout.strip(),
    "verify_full_exit": vf.returncode, "verify_full_tail": vf.stdout.strip().splitlines()[-1][:300] if vf.stdout.strip() else "",
}
if ver.returncode != 0 or vf.returncode != 0:
    err("04_v2 exe smoke failed")

# ---------- versions ----------
res["versions"] = {
    "schema_version_docs": "csvbench-v1 (v1 说明版本 v1.1 / 2026-12-21 质量审查修订)",
    "core_version_workspace": "0.3.0-audit",
    "py": subprocess.run([PY, "--version"], stdout=subprocess.PIPE, text=True).stdout.strip(),
    "pandas": subprocess.run([PY, "-c", "import pandas;print(pandas.__version__)"], stdout=subprocess.PIPE, text=True).stdout.strip(),
    "numpy": subprocess.run([PY, "-c", "import numpy;print(numpy.__version__)"], stdout=subprocess.PIPE, text=True).stdout.strip(),
    "gxx": subprocess.run([r"D:\mingw\mingw64\bin\g++.exe", "--version"], stdout=subprocess.PIPE, text=True).stdout.splitlines()[0].strip(),
}
res["ok"] = len(res["errors"]) == 0
(OUT / "stage55_inventory.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"ok": res["ok"], "n_errors": len(res["errors"]), "errors": res["errors"][:10],
                  "packages": {k: (v["bytes"], v["sha256"][:16], v["entries"]) if v else None for k, v in res["packages"].items()}},
                 ensure_ascii=False))
