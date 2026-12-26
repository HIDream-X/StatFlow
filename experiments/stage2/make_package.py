import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(r"D:\StatFlow")
STAGE = ROOT / "work" / "stage2" / "stage01"
ZIP_PATH = ROOT / "01_接口规范与示例数据.zip"
EXTRACT = ROOT / "work" / "stage2" / "reopened_01"
VERIFY_LOG = ROOT / "work" / "stage2" / "zip_verify.txt"

if STAGE.exists():
    shutil.rmtree(STAGE)
if EXTRACT.exists():
    shutil.rmtree(EXTRACT)
STAGE.mkdir(parents=True)

# collect files
files = []
files.append((ROOT / "work" / "stage2" / "交接说明.md", "交接说明.md"))
files.append((ROOT / "docs" / "protocol.md", "docs/protocol.md"))
demo = ROOT / "fixtures" / "demo"
for p in sorted(demo.rglob("*")):
    if p.is_file() and "__pycache__" not in p.parts:
        rel = p.relative_to(ROOT).as_posix()
        files.append((p, rel))

# copy to staging
for src, arc in files:
    dst = STAGE / arc
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

# create zip (UTF-8 names)
if ZIP_PATH.exists():
    ZIP_PATH.unlink()
with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for src, arc in files:
        z.write(STAGE / arc, arcname=arc)

log = []
log.append(f"zip: {ZIP_PATH.name}")
log.append(f"zip_size_bytes: {ZIP_PATH.stat().st_size}")
log.append(f"zip_sha256: {hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()}")

# reopen and verify
with zipfile.ZipFile(ZIP_PATH, "r") as z:
    bad = z.testzip()
    assert bad is None, f"corrupt member: {bad}"
    names = z.namelist()
    log.append(f"entries: {len(names)}")
    assert len(names) == len(files)
    expected_arcs = [arc for _, arc in files]
    assert names == expected_arcs, (names, expected_arcs)
    # extract
    EXTRACT.mkdir(parents=True, exist_ok=True)
    z.extractall(EXTRACT)
    # verify each sha
    for src, arc in files:
        orig = hashlib.sha256(src.read_bytes()).hexdigest()
        re_open = hashlib.sha256(z.read(arc)).hexdigest()
        ext = hashlib.sha256((EXTRACT / arc).read_bytes()).hexdigest()
        assert orig == re_open == ext, f"hash mismatch {arc}"
        log.append(f"OK {arc} sha256={orig} bytes={(STAGE/arc).stat().st_size}")

# check no personal paths in text files
for _, arc in files:
    data = (EXTRACT / arc).read_bytes()
    try:
        t = data.decode("utf-8")
    except UnicodeDecodeError:
        continue
    for needle in ("D:\\", "C:\\Users", "admin"):
        assert needle not in t, f"personal path token {needle} found in {arc}"
log.append("path_leak_check: PASS (no D:\\ / C:\\Users / admin in package text)")

# required files present
required = [
    "交接说明.md", "docs/protocol.md", "fixtures/demo/README.md",
    "fixtures/demo/batch_plan.json", "fixtures/demo/check_fixtures.py",
    "fixtures/demo/data/manifest.json", "fixtures/demo/data/sample_plain_simple.csv",
    "fixtures/demo/data/sample_plain_special.csv", "fixtures/demo/data/sample_header_only.csv",
    "fixtures/demo/invalid/sample_corrupt_bad_integer.csv",
    "fixtures/demo/invalid/sample_corrupt_unclosed_quote.csv",
    "fixtures/demo/invalid/sample_corrupt_wrong_columns.csv",
    "fixtures/demo/invalid/sample_unknown_version_plan.json",
    "fixtures/demo/invalid/sample_unknown_version_runs.jsonl",
    "fixtures/demo/results/sample_demo_batch_001/environment.json",
    "fixtures/demo/results/sample_demo_batch_001/runs.jsonl",
    "fixtures/demo/results/sample_demo_batch_001/checks.csv",
    "fixtures/demo/results/sample_demo_batch_001/summary.csv",
    "fixtures/demo/results/sample_demo_batch_001/events.jsonl",
    "fixtures/demo/results/sample_empty_batch/summary.csv",
    "fixtures/demo/expected/命令与退出码样例.md",
    "fixtures/demo/expected/格式自检结果.txt",
]
for r in required:
    assert r in names, f"missing required {r}"
log.append(f"required_files: PASS ({len(required)} listed)")

# run self-check from extracted copy (simulating recipient)
res = subprocess.run([sys.executable, str(EXTRACT / "fixtures/demo/check_fixtures.py")],
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                     errors="replace")
log.append(f"reopened_selfcheck_exit: {res.returncode}")
for line in res.stdout.strip().splitlines():
    log.append("  " + line)
if res.stderr.strip():
    log.append("stderr: " + res.stderr.strip())
assert res.returncode == 0, "reopened self-check failed"

# list zip contents summary
log.append("")
log.append("zip_listing:")
for info in zipfile.ZipFile(ZIP_PATH).infolist():
    log.append(f"  {info.file_size:>8}  {info.filename}")

VERIFY_LOG.write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
print("\n".join(log))
