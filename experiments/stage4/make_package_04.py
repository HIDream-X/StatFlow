import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
EXE = Path(r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe")
STAGE = WS / "work" / "stage4" / "stage04"
ZIP_PATH = WS / "04_测试核心与运行环境.zip"
REOPEN_ROOT = Path(r"D:\csvbench_work\reopen04")
VERIFY_LOG = WS / "work" / "stage4" / "zip_verify_04.txt"

if STAGE.exists():
    shutil.rmtree(STAGE)
if REOPEN_ROOT.exists():
    shutil.rmtree(REOPEN_ROOT)
STAGE.mkdir(parents=True)

files = []


def add(src: Path, arc: str):
    files.append((src, arc))


add(WS / "work" / "stage4" / "交接说明.md", "交接说明.md")
add(WS / "work" / "stage4" / "运行说明.md", "run/运行说明.md")
add(EXE, "run/CsvBenchCli.exe")
add(WS / "src" / "python_worker.py", "run/python_worker.py")
add(WS / "docs" / "protocol.md", "docs/protocol.md")
# sample data from fixtures/demo
fx = WS / "fixtures" / "demo"
for fn in ("sample_plain_simple.csv", "sample_plain_special.csv", "sample_header_only.csv", "manifest.json"):
    add(fx / "data" / fn, f"sample/data/{fn}")
add(fx / "results" / "sample_demo_batch_001" / "environment.json", "sample/environment.json")
add(WS / "work" / "stage4" / "预期结果.md", "sample/预期结果.md")
# sample batch plan constructed in staging dir
sample_plan = {
    "schema_version": "csvbench-v1",
    "batch_id": "sample_04_batch",
    "phase": "sample",
    "sample_only": True,
    "environment_id": "auto",
    "manifest_file": "data/manifest.json",
    "runs_per_config": 1,
    "warmup_per_config": 0,
    "random_seed": 20261220,
    "timeout_ms": 60000,
    "datasets": [{"dataset_id": "sample_plain_simple"}],
    "configs": json.loads((fx / "batch_plan.json").read_text(encoding="utf-8"))["configs"],
    "cases": [{"dataset_id": "sample_plain_simple",
               "config_ids": [c["config_id"] for c in json.loads((fx / "batch_plan.json").read_text(encoding="utf-8"))["configs"]]}],
}
tmp_plan = WS / "work" / "stage4" / "sample_batch_plan.json"
tmp_plan.write_text(json.dumps(sample_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
add(tmp_plan, "sample/sample_batch_plan.json")
# pilot evidence
pilot = WS / "pilot"
for fn in ("pilot_report.md", "pilot_analysis.csv", "pilot_result_summary.json", "formal_matrix_estimate.csv",
           "pilot_plan.json", "environment.json", "runs.jsonl", "checks.csv", "summary.csv", "events.jsonl"):
    add(pilot / fn, f"pilot/{fn}")
add(pilot / "pilot_manifest.json", "pilot/pilot_manifest.json")

for src, arc in files:
    dst = STAGE / arc
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

if ZIP_PATH.exists():
    ZIP_PATH.unlink()
with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for src, arc in files:
        z.write(STAGE / arc, arcname=arc)

log = []
log.append(f"zip: {ZIP_PATH.name}")
log.append(f"zip_size_bytes: {ZIP_PATH.stat().st_size}")
log.append(f"zip_sha256: {hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()}")
log.append(f"exe_size_bytes: {EXE.stat().st_size}")
with zipfile.ZipFile(ZIP_PATH) as z:
    assert z.testzip() is None
    names = z.namelist()
    log.append(f"entries: {len(names)}")
    assert names == [arc for _, arc in files]
    for src, arc in files:
        assert hashlib.sha256(src.read_bytes()).hexdigest() == hashlib.sha256(z.read(arc)).hexdigest(), arc
    log.append("entry sha256 match: PASS")
for _, arc in files:
    if arc.endswith("CsvBenchCli.exe"):
        continue
    text = (STAGE / arc).read_text(encoding="utf-8")
    for needle in ("D:\\", "C:\\Users", "admin"):
        assert needle not in text, f"path leak {needle} in {arc}"
log.append("path leak scan: PASS")
for req in ("交接说明.md", "run/运行说明.md", "run/CsvBenchCli.exe", "run/python_worker.py",
            "sample/data/manifest.json", "sample/sample_batch_plan.json", "sample/预期结果.md",
            "pilot/pilot_report.md", "docs/protocol.md"):
    assert req in names, req
log.append("required entries: PASS")

# extract to path with Chinese and space and test from fresh directory
extract = REOPEN_ROOT / "测试 目录" / "04_测试核心与运行环境"
with zipfile.ZipFile(ZIP_PATH) as z:
    z.extractall(extract)
log.append(f"extracted_to_unicode_space_path: PASS ({extract})")

def run(args, timeout=180):
    if args and args[0] == r".\run\CsvBenchCli.exe":
        args = [str(extract / "run" / "CsvBenchCli.exe")] + args[1:]
    r = subprocess.run(args, cwd=str(extract), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return r

exe_rel = r".\run\CsvBenchCli.exe"
r = run([exe_rel, "--version"])
assert r.returncode == 0 and "0.2.0-measurement" in r.stdout, (r.returncode, r.stdout, r.stderr)
log.append("reopen --version: PASS " + r.stdout.strip())

r = run([exe_rel, "list-methods"])
meths = [json.loads(l)["method"] for l in r.stdout.splitlines() if l.strip()]
assert r.returncode == 0 and meths == list("ABCDEF"), (r.returncode, meths)
log.append("reopen list-methods: PASS " + ",".join(meths))

r = run([exe_rel, "verify-full", "--input", r"sample\data\sample_plain_simple.csv",
         "--manifest", r"sample\data\manifest.json", "--dataset-id", "sample_plain_simple"])
vf = json.loads(r.stdout.strip().splitlines()[-1])
assert r.returncode == 0 and vf["status"] == "ok" and vf["matches_standard"] is True \
    and vf["actual"]["content_sha256"] == "32592ff14daf026f8b84fab7a9b98ef1a272a33f5dace6c8170ecb5a92153229", (r.returncode, r.stdout, r.stderr)
log.append("reopen verify-full: PASS content_sha256 matches")

# run-demo B success
r = run([exe_rel, "run-demo", "--method", "B", "--config-id", "B_sync_csvparser_v5.10.1",
         "--input", r"sample\data\sample_plain_special.csv", "--dataset-id", "sample_plain_special",
         "--manifest", r"sample\data\manifest.json", "--environment", r"sample\environment.json",
         "--out", r"sample\out_B_reopen", "--run-id", "sample_04_B_reopen", "--phase", "sample"])
recB = json.loads((extract / "sample" / "out_B_reopen" / "run.json").read_text(encoding="utf-8"))
assert r.returncode == 0 and recB["status"] == "ok" and recB["valid"] is True and recB["sum"] == 15 \
    and recB["mean"] == 5 and recB["min"] == -2 and recB["max"] == 12 and (extract / "sample/out_B_reopen/check.csv").exists()
log.append("reopen run-demo B special: PASS status=ok sum=15 mean=5")

# run-demo A unsupported
r = run([exe_rel, "run-demo", "--method", "A", "--config-id", "A_native_v1",
         "--input", r"sample\data\sample_plain_special.csv", "--dataset-id", "sample_plain_special",
         "--manifest", r"sample\data\manifest.json", "--environment", r"sample\environment.json",
         "--out", r"sample\out_A_reopen", "--run-id", "sample_04_A_reopen", "--phase", "sample"])
recA = json.loads((extract / "sample" / "out_A_reopen" / "run.json").read_text(encoding="utf-8"))
assert r.returncode == 1 and recA["status"] == "unsupported" and recA["valid"] is False \
    and recA["error"]["code"] == "E_UNSUPPORTED_FORMAT" \
    and all(recA[k] is None for k in ("elapsed_ms", "total_ms", "baseline_ws_bytes", "peak_ws_bytes", "row_count", "column_count", "sum", "min", "max", "mean"))
log.append("reopen run-demo A special: PASS unsupported / null metrics / exit 1")

# run-demo D success (tests python worker from unicode-space dir)
r = run([exe_rel, "run-demo", "--method", "D", "--config-id", "D_py3.13.5_csv",
         "--input", r"sample\data\sample_plain_special.csv", "--dataset-id", "sample_plain_special",
         "--manifest", r"sample\data\manifest.json", "--environment", r"sample\environment.json",
         "--out", r"sample\out_D_reopen", "--run-id", "sample_04_D_reopen", "--phase", "sample"])
recD = json.loads((extract / "sample" / "out_D_reopen" / "run.json").read_text(encoding="utf-8"))
assert r.returncode == 0 and recD["status"] == "ok" and recD["valid"] is True and recD["sum"] == 15, (r.returncode, recD, r.stderr)
log.append("reopen run-demo D special (Python child, unicode/space path): PASS status=ok sum=15")

# run-batch sample plan
r = run([exe_rel, "run-batch", "--plan", r"sample\sample_batch_plan.json", "--out", r"sample\out_batch_reopen"])
ob = extract / "sample" / "out_batch_reopen"
recs = [json.loads(l) for l in (ob / "runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
import csv as _csv
with open(ob / "checks.csv", encoding="utf-8", newline="") as f:
    chks = list(_csv.DictReader(f))
with open(ob / "summary.csv", encoding="utf-8", newline="") as f:
    sums = list(_csv.DictReader(f))
ev = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
assert r.returncode == 0 and len(recs) == 6 and all(x["status"] == "ok" and x["valid"] and x["sum"] == 15 for x in recs), (r.returncode, r.stderr, recs)
assert len(chks) == 12 and sum(1 for c in chks if c["check_scope"] == "binding" and c["check_type"] == "full" and c["result"] == "ok") == 6
assert len(sums) == 6 and all(s["n_valid"] == "1" and s["complete"] == "false" for s in sums)
assert len(ev) == 12
log.append("reopen run-batch sample plan: PASS 6 ok records, 12 checks, 6 summary groups, 12 events, exit 0")
log.append(f"reopen out_batch environment_id sample: {json.loads((ob/'environment.json').read_text(encoding='utf-8'))['environment_id']}")

# list artifacts in reopened sample
log.append("reopen sample outputs:")
for p in sorted(ob.glob("*")):
    log.append(f"  {p.name} {p.stat().st_size}")

VERIFY_LOG.write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
print("\n".join(log))
