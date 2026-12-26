import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
ASCII_CP = Path(r"D:\csvbench_work\csvbench\third_party\csv-parser")
STAGE = WS / "work" / "stage4" / "stage02_v2"
ZIP_PATH = WS / "02_核心源码与技术说明_v2.zip"
REOPEN = Path(r"D:\csvbench_work\stage4_reopen")
VERIFY_LOG = WS / "work" / "stage4" / "zip_verify_02_v2.txt"

if STAGE.exists():
    shutil.rmtree(STAGE)
if REOPEN.exists():
    shutil.rmtree(REOPEN)
STAGE.mkdir(parents=True)
files = []


def add(src: Path, arc: str):
    files.append((src, arc))


add(WS / "work" / "stage4" / "交接说明_02_v2.md", "交接说明.md")
add(WS / "docs" / "protocol.md", "docs/protocol.md")
add(WS / "docs" / "core_guide.md", "docs/core_guide.md")
add(WS / "CMakeLists.txt", "CMakeLists.txt")
for p in sorted((WS / "src").rglob("*")):
    if p.is_file() and "__pycache__" not in p.parts:
        add(p, p.relative_to(WS).as_posix())
for name in ("generate_data.py", "run_x1.py", "test_measurement.py"):
    add(WS / "tools" / name, f"tools/{name}")
for sub in ("tests/x1", "tests/measurement"):
    for p in sorted((WS / sub).rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            add(p, p.relative_to(WS).as_posix())
for fn in ("pilot_report.md", "pilot_analysis.csv", "formal_matrix_estimate.csv"):
    add(WS / "pilot" / fn, f"pilot/{fn}")
add(WS / "third_party" / "README.md", "third_party/README.md")
add(WS / "third_party" / "LICENSES" / "csv-parser-MIT.txt", "third_party/LICENSES/csv-parser-MIT.txt")
for p in sorted(ASCII_CP.rglob("*")):
    if p.is_file() and "__pycache__" not in p.parts:
        add(p, f"third_party/csv-parser/{p.relative_to(ASCII_CP).as_posix()}")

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
with zipfile.ZipFile(ZIP_PATH) as z:
    assert z.testzip() is None
    names = z.namelist()
    log.append(f"entries: {len(names)}")
    assert names == [arc for _, arc in files]
    for src, arc in files:
        assert hashlib.sha256(src.read_bytes()).hexdigest() == hashlib.sha256(z.read(arc)).hexdigest(), arc
    log.append("entry sha256 match: PASS")
own = [a for _, a in files if not a.startswith("third_party/csv-parser/")]
for arc in own:
    try:
        t = (STAGE / arc).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    for needle in ("D:\\", "C:\\Users", "admin"):
        assert needle not in t, f"{needle} in {arc}"
log.append(f"path leak scan: PASS ({len(own)} own files)")
required = ["交接说明.md", "CMakeLists.txt", "docs/core_guide.md", "docs/protocol.md",
            "src/core/Batch.cpp", "src/core/Environment.cpp", "src/python_worker.py",
            "tools/generate_data.py", "tools/run_x1.py", "tools/test_measurement.py",
            "tests/x1/x1_report.md", "tests/measurement/measurement_report.md",
            "pilot/pilot_report.md", "third_party/csv-parser/LICENSE"]
for r in required:
    assert r in names, r
log.append("required entries: PASS")

pkg = REOPEN / "pkg"
with zipfile.ZipFile(ZIP_PATH) as z:
    z.extractall(pkg)
build = REOPEN / "build"
cmake = r"D:\mingw\mingw64\bin\cmake.exe"
gpp = r"D:\mingw\mingw64\bin\g++.exe"
cfg = [cmake, "-S", str(pkg), "-B", str(build), "-G", "MinGW Makefiles",
       "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_CXX_COMPILER={gpp}", "-DCMAKE_CXX_STANDARD=17"]
r = subprocess.run(cfg, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
log.append(f"reopened_configure_exit: {r.returncode}")
assert r.returncode == 0, r.stdout[-3000:]
b = [cmake, "--build", str(build), "--target", "CsvBenchCli", "-j", "4"]
r = subprocess.run(b, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
log.append(f"reopened_build_exit: {r.returncode}")
assert r.returncode == 0, r.stdout[-4000:]
exe = build / "CsvBenchCli.exe"
log.append(f"reopened_exe_bytes: {exe.stat().st_size} worker={(exe.parent/'python_worker.py').exists()}")

# X1 from extracted package
x1 = subprocess.run([sys.executable, str(pkg / "tools" / "run_x1.py"), "--exe", str(exe),
                     "--workdir", str(REOPEN / "x1_work"), "--outdir", str(REOPEN / "x1_out")],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=300)
log.append(f"reopened_x1_exit: {x1.returncode}")
assert x1.returncode == 0, x1.stdout + x1.stderr
summary = json.loads(x1.stdout)
log.append(f"reopened_x1: x1={summary['x1']} full_verify={summary['full_verify']} tamper={summary['tamper']} generator={summary['generator']}")

# measurement tests from extracted package
mt = subprocess.run([sys.executable, str(pkg / "tools" / "test_measurement.py"), "--exe", str(exe),
                     "--fixtures", str(WS / "fixtures" / "demo"),
                     "--workdir", str(REOPEN / "mt_work"), "--outdir", str(REOPEN / "mt_out")],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=300)
log.append(f"reopened_measurement_tests_exit: {mt.returncode}")
assert mt.returncode == 0, mt.stdout + mt.stderr
mres = json.loads(mt.stdout)
log.append(f"reopened_measurement_tests: all_passed={mres['all_passed']} tests={sum(1 for v in mres['tests'].values() if v)}/{len(mres['tests'])}")
log.append("reopened_package_build_x1_measurement: PASS")
VERIFY_LOG.write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
print("\n".join(log))
