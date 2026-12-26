import shutil
import subprocess
import sys
from pathlib import Path

WS = Path(r"D:\StatFlow")
ROOT = Path(r"D:\csvbench_work\statflow")
SRC_PARSER = Path(r"D:\csvbench_work\stage1_check\csv-parser-src")

ROOT.mkdir(parents=True, exist_ok=True)
shutil.copy2(WS / "statflow" / "CMakeLists.txt", ROOT / "CMakeLists.txt")
for sub in ("src", "python"):
    dst = ROOT / sub
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(WS / "statflow" / sub, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

tp = ROOT / "third_party" / "csv-parser"
if not (tp / "CMakeLists.txt").exists():
    tp.parent.mkdir(parents=True, exist_ok=True)
    ignore = shutil.ignore_patterns(".git", "benchmarks", "python", "docs", "__pycache__")
    shutil.copytree(SRC_PARSER, tp, ignore=ignore)

print("synced statflow source to", ROOT)
if "--build" in sys.argv:
    cmake = r"D:\mingw\mingw64\bin\cmake.exe"
    gpp = r"D:\mingw\mingw64\bin\g++.exe"
    build = ROOT / "build"
    if not (build / "CMakeCache.txt").exists():
        cfg = [cmake, "-S", str(ROOT), "-B", str(build), "-G", "MinGW Makefiles",
               "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_CXX_COMPILER={gpp}", "-DCMAKE_CXX_STANDARD=17"]
        print("configure:", " ".join(cfg))
        r = subprocess.run(cfg, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           encoding="utf-8", errors="replace")
        print(r.stdout[-3000:])
        if r.returncode != 0:
            sys.exit(r.returncode)
    b = [cmake, "--build", str(build), "--target", "StatFlowCli", "-j", "4"]
    r = subprocess.run(b, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace")
    print(r.stdout[-9000:])
    if r.returncode != 0:
        sys.exit(r.returncode)
    # standalone chi-square survival probe (validation against scipy; not part of the product exe)
    probe_src = WS / "statflow" / "tests" / "chi2_probe.cpp"
    probe_exe = build / "chi2_probe.exe"
    pr = subprocess.run([gpp, "-O2", "-std=c++17", f"-I{ROOT / 'src'}", str(probe_src),
                         str(ROOT / "src" / "stats_math.cpp"), "-o", str(probe_exe)],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                        encoding="utf-8", errors="replace")
    print("chi2 probe build exit", pr.returncode, pr.stdout[-500:] if pr.returncode != 0 else "")
    sys.exit(pr.returncode)
