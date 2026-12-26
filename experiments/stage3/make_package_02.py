import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
ASCII_CP = Path(r"D:\csvbench_work\csvbench\third_party\csv-parser")
STAGE = WS / "work" / "stage3" / "stage02"
ZIP_PATH = WS / "02_核心源码与技术说明.zip"
REOPEN = Path(r"D:\csvbench_work\stage3_reopen")
VERIFY_LOG = WS / "work" / "stage3" / "zip_verify_02.txt"

if STAGE.exists():
    shutil.rmtree(STAGE)
if REOPEN.exists():
    shutil.rmtree(REOPEN)
STAGE.mkdir(parents=True)

files = []


def add(src: Path, arc: str):
    files.append((src, arc))


add(WS / "work" / "stage3" / "交接说明.md", "交接说明.md")
add(WS / "docs" / "protocol.md", "docs/protocol.md")
add(WS / "docs" / "core_guide.md", "docs/core_guide.md")
add(WS / "CMakeLists.txt", "CMakeLists.txt")
for p in sorted((WS / "src").rglob("*")):
    if p.is_file() and "__pycache__" not in p.parts:
        add(p, p.relative_to(WS).as_posix())
for name in ("generate_data.py", "run_x1.py"):
    add(WS / "tools" / name, f"tools/{name}")
for p in sorted((WS / "tests" / "x1").rglob("*")):
    if p.is_file() and "__pycache__" not in p.parts:
        add(p, p.relative_to(WS).as_posix())
add(WS / "third_party" / "README.md", "third_party/README.md")
add(WS / "third_party" / "LICENSES" / "csv-parser-MIT.txt", "third_party/LICENSES/csv-parser-MIT.txt")
for p in sorted(ASCII_CP.rglob("*")):
    if p.is_file() and "__pycache__" not in p.parts:
        rel = p.relative_to(ASCII_CP).as_posix()
        add(p, f"third_party/csv-parser/{rel}")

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
    bad = z.testzip()
    assert bad is None, bad
    names = z.namelist()
    log.append(f"entries: {len(names)}")
    assert names == [arc for _, arc in files]
    for src, arc in files:
        orig = hashlib.sha256(src.read_bytes()).hexdigest()
        assert hashlib.sha256(z.read(arc)).hexdigest() == orig, arc
    log.append("all entry sha256 match staging: PASS")

# leak scan only our text files (not upstream third_party source)
our_files = [arc for _, arc in files if not arc.startswith("third_party/csv-parser/")]
for arc in our_files:
    data = (STAGE / arc).read_bytes()
    try:
        t = data.decode("utf-8")
    except UnicodeDecodeError:
        continue
    for needle in ("D:\\", "C:\\Users", "admin"):
        assert needle not in t, f"path token {needle} in {arc}"
log.append(f"path_leak_check: PASS ({len(our_files)} own files scanned)")

required = [
    "交接说明.md", "CMakeLists.txt", "docs/protocol.md", "docs/core_guide.md",
    "src/cli/main.cpp", "src/core/Targets.cpp", "src/python_worker.py",
    "tools/generate_data.py", "tools/run_x1.py",
    "tests/x1/x1_report.md", "tests/x1/x1_matrix.csv", "tests/x1/full_verify.json",
    "tests/x1/tamper_check.json", "tests/x1/generator_check.json",
    "third_party/csv-parser/CMakeLists.txt", "third_party/csv-parser/LICENSE",
    "third_party/LICENSES/csv-parser-MIT.txt", "third_party/README.md",
]
for r in required:
    assert r in names, f"missing {r}"
log.append(f"required_files: PASS ({len(required)})")

# extract to ASCII path, build from scratch, run X1 full from package
pkg = REOPEN / "pkg"
with zipfile.ZipFile(ZIP_PATH) as z:
    z.extractall(pkg)
build = REOPEN / "build"
cmake = r"D:\mingw\mingw64\bin\cmake.exe"
gpp = r"D:\mingw\mingw64\bin\g++.exe"
cfg = [cmake, "-S", str(pkg), "-B", str(build), "-G", "MinGW Makefiles",
       "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_CXX_COMPILER={gpp}", "-DCMAKE_CXX_STANDARD=17"]
r = subprocess.run(cfg, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
log.append(f"reopened_cmake_configure_exit: {r.returncode}")
if r.returncode != 0:
    log.append(r.stdout[-3000:])
    VERIFY_LOG.write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(log))
    sys.exit(1)
b = [cmake, "--build", str(build), "--target", "CsvBenchCli", "-j", "4"]
r = subprocess.run(b, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
log.append(f"reopened_cmake_build_exit: {r.returncode}")
if r.returncode != 0:
    log.append(r.stdout[-4000:])
    VERIFY_LOG.write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(log))
    sys.exit(1)
exe = build / "CsvBenchCli.exe"
log.append(f"reopened_exe: {exe.name} bytes={exe.stat().st_size} worker_next_to_exe={(exe.parent / 'python_worker.py').exists()}")

# quick CLI check from extracted package
r = subprocess.run([str(exe), "--version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
log.append("reopened_version: " + r.stdout.strip())
r = subprocess.run([str(exe), "list-methods"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
lines = [l for l in r.stdout.splitlines() if l.strip()]
obj = [json.loads(l) for l in lines]
log.append(f"reopened_list_methods: exit={r.returncode} count={len(obj)} methods={''.join(o['method'] for o in obj)}")

# run full X1 using extracted package tools/data against extracted exe
x1_work = REOPEN / "x1_work"
x1_out = REOPEN / "x1_out"
x1 = subprocess.run([sys.executable, str(pkg / "tools" / "run_x1.py"), "--exe", str(exe),
                     "--workdir", str(x1_work), "--outdir", str(x1_out)],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=300)
log.append(f"reopened_x1_exit: {x1.returncode}")
for line in x1.stdout.strip().splitlines():
    log.append("  " + line)
if x1.stderr.strip():
    log.append("x1_stderr: " + x1.stderr.strip()[:500])
assert x1.returncode == 0, "reopened X1 failed"
log.append("reopened_package_build_and_x1: PASS")

VERIFY_LOG.write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
print("\n".join(log))
