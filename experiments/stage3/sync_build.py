import shutil
import subprocess
import sys
from pathlib import Path

WS = Path(r"D:\StatFlow")
ROOT = Path(r"D:\csvbench_work\csvbench")
SRC_PARSER = Path(r"D:\csvbench_work\stage1_check\csv-parser-src")

ROOT.mkdir(parents=True, exist_ok=True)
# sync CMakeLists and src
shutil.copy2(WS / "CMakeLists.txt", ROOT / "CMakeLists.txt")
if (ROOT / "src").exists():
    shutil.rmtree(ROOT / "src")
shutil.copytree(WS / "src", ROOT / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

# copy third_party/csv-parser once (excluding .git and heavy dirs not needed for build)
tp = ROOT / "third_party" / "csv-parser"
if not (tp / "CMakeLists.txt").exists():
    tp.parent.mkdir(parents=True, exist_ok=True)
    ignore = shutil.ignore_patterns(".git", "benchmarks", "python", "docs", "__pycache__")
    shutil.copytree(SRC_PARSER, tp, ignore=ignore)

print("synced source to", ROOT)
if "--build" in sys.argv:
    cmake = r"D:\mingw\mingw64\bin\cmake.exe"
    gpp = r"D:\mingw\mingw64\bin\g++.exe"
    build = ROOT / "build"
    if not (build / "CMakeCache.txt").exists():
        cfg = [cmake, "-S", str(ROOT), "-B", str(build), "-G", "MinGW Makefiles",
               "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_CXX_COMPILER={gpp}", "-DCMAKE_CXX_STANDARD=17"]
        print("configure:", " ".join(cfg))
        r = subprocess.run(cfg, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        print(r.stdout[-3000:])
        if r.returncode != 0:
            sys.exit(r.returncode)
    b = [cmake, "--build", str(build), "--target", "CsvBenchCli", "-j", "4"]
    r = subprocess.run(b, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    print(r.stdout[-6000:])
    sys.exit(r.returncode)
