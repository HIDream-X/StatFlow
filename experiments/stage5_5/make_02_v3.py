#!/usr/bin/env python3
"""Build 02_核心源码与技术说明_v3.zip and reopen-build-test in fresh ASCII path."""
import hashlib, json, shutil, subprocess, sys, zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
ACP = Path(r"D:\csvbench_work\csvbench\third_party\csv-parser")
STAGE = Path(r"D:\csvbench_work\stage5_5_pkg02\stage")
ZIP = WS / "02_核心源码与技术说明_v3.zip"
REOPEN = Path(r"D:\csvbench_work\stage5_5_reopen02")
LOG = WS / "work" / "stage5_5" / "zip_verify_02_v3.txt"


def main():
    if STAGE.exists():
        shutil.rmtree(STAGE)
    if REOPEN.exists():
        shutil.rmtree(REOPEN)
    STAGE.mkdir(parents=True)
    files = []

    def add(src, arc):
        files.append((Path(src), arc))

    add(WS / "work" / "stage5_5" / "交接说明_02_v3.md", "交接说明.md")
    add(WS / "docs" / "protocol.md", "docs/protocol.md")
    add(WS / "docs" / "core_guide.md", "docs/core_guide.md")
    add(WS / "接口与数据使用说明_v1.1.md", "接口与数据使用说明_v1.1.md")
    add(WS / "CMakeLists.txt", "CMakeLists.txt")
    for p in sorted((WS / "src").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            add(p, p.relative_to(WS).as_posix())
    for name in ("generate_data.py", "run_x1.py", "test_measurement.py", "test_audit.py"):
        add(WS / "tools" / name, f"tools/{name}")
    for sub, target in (("x1_regression", "tests/x1"), ("framework_tests", "tests/measurement")):
        base = WS / "supplementary_pilots" / sub
        for p in sorted(base.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                add(p, f"{target}/{p.relative_to(base).as_posix()}")
    add(WS / "supplementary_pilots" / "audit_tests.json", "tests/audit/audit_tests.json")
    # supplementary CSV + sanitized README
    supp = STAGE / "supplementary"
    supp.mkdir(parents=True)
    for name in ("method_full_checks_all.csv", "method_full_checks_old_batch.csv"):
        src = WS / "supplementary_pilots" / name
        if src.exists():
            add(src, f"supplementary/{name}")
    for name in ("thread_pilot_analysis.csv", "stability_pilot_analysis.csv", "large_pilot_analysis.csv"):
        key = name.split("_")[0]
        sub = {"thread": "thread_pilot", "stability": "stability_pilot", "large": "large_pilot"}[key]
        src = WS / "supplementary_pilots" / sub / name
        if src.exists():
            add(src, f"supplementary/{name}")
    readme = """# 补充材料索引（第 5.5 步预跑/验证，非正式结论）

- `method_full_checks_all.csv`：6 既有数据集 + 200/500 MB × 6 规范方案的独立逐方案完整校验结果（46 ok + 2 unsupported）。
- `method_full_checks_old_batch.csv`：旧封存批次 48 个 case/config 的修订补证（46 ok + 2 unsupported；不改旧 checks.csv）。
- `thread_pilot_analysis.csv`、`stability_pilot_analysis.csv`、`large_pilot_analysis.csv`：三批 phase=pilot 预跑的独立汇总（不进入正式统计/推荐）。
- 正式补充批次与 `03_正式实验数据_v2.zip` 待组长口令后执行；本目录数据仅用于审查与联调。
"""
    supp_readme = WS / "work" / "stage5_5" / "02_supp_readme.md"
    supp_readme.write_text(readme, encoding="utf-8", newline="\n")
    add(supp_readme, "supplementary/README.md")
    add(WS / "third_party" / "README.md", "third_party/README.md")
    add(WS / "third_party" / "LICENSES" / "csv-parser-MIT.txt", "third_party/LICENSES/csv-parser-MIT.txt")
    for p in sorted(ACP.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            add(p, f"third_party/csv-parser/{p.relative_to(ACP).as_posix()}")

    for src, arc in files:
        dst = STAGE / arc
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(src, dst)
        except PermissionError as e:
            print("COPY_LOCKED", src, "->", arc, e, flush=True)
            import time
            time.sleep(0.5)
            shutil.copyfile(src, dst)
    if ZIP.exists():
        ZIP.unlink()
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for src, arc in files:
            z.write(STAGE / arc, arcname=arc)
    zsha = hashlib.sha256(ZIP.read_bytes()).hexdigest()
    log = [f"zip: {ZIP.name}", f"zip_size_bytes: {ZIP.stat().st_size}", f"zip_sha256: {zsha}"]
    with zipfile.ZipFile(ZIP) as z:
        assert z.testzip() is None
        names = z.namelist()
        assert len(names) == len(files) and len(set(names)) == len(names)
        log.append(f"entries: {len(names)}")
        for src, arc in files:
            assert hashlib.sha256(src.read_bytes()).hexdigest() == hashlib.sha256(z.read(arc)).hexdigest(), arc
        log.append("entry sha256 match: PASS")
        # personal path scan on non-thirdparty owned text
        for src, arc in files:
            if arc.startswith("third_party/csv-parser/"):
                continue
            if src.suffix.lower() in (".csv", ".json", ".jsonl"):
                # still scan CSV/JSON for absolute laptop paths
                pass
            try:
                t = src.read_text(encoding="utf-8")
            except Exception:
                continue
            for pat in ("D:\\", "D:/", "C:\\Users", "admin", "Dream/大学", "Dream\\大学"):
                assert pat not in t, f"path leak {pat} in {arc}"
        log.append("path leak scan: PASS")
        required = ["交接说明.md", "CMakeLists.txt", "docs/core_guide.md", "docs/protocol.md",
                    "接口与数据使用说明_v1.1.md", "src/core/Batch.cpp", "src/core/Targets.cpp",
                    "src/core/Validator.cpp", "src/core/ProcessRunner.cpp", "src/python_worker.py",
                    "tools/test_audit.py", "tools/test_measurement.py", "tools/run_x1.py",
                    "tests/x1/x1_report.md", "tests/measurement/measurement_report.md",
                    "tests/audit/audit_tests.json", "third_party/csv-parser/LICENSE"]
        for r in required:
            assert r in names, r
        log.append("required entries: PASS")
        z.extractall(REOPEN / "pkg")
    pkg = REOPEN / "pkg"
    build = REOPEN / "build"
    cmake = r"D:\mingw\mingw64\bin\cmake.exe"; gpp = r"D:\mingw\mingw64\bin\g++.exe"
    cfg = [cmake, "-S", str(pkg), "-B", str(build), "-G", "MinGW Makefiles",
           "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_CXX_COMPILER={gpp}", "-DCMAKE_CXX_STANDARD=17"]
    r = subprocess.run(cfg, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    log.append(f"reopened_configure_exit: {r.returncode}")
    if r.returncode != 0:
        print(r.stdout[-3000:]); return 4
    r = subprocess.run([cmake, "--build", str(build), "--target", "CsvBenchCli", "-j", "4"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    log.append(f"reopened_build_exit: {r.returncode}")
    if r.returncode != 0:
        print(r.stdout[-4000:]); return 4
    exe = build / "CsvBenchCli.exe"
    log.append(f"reopened_exe_bytes: {exe.stat().st_size} sha256={hashlib.sha256(exe.read_bytes()).hexdigest()} worker={(exe.parent/'python_worker.py').exists()}")
    # fixtures: 01_v2 reopen if present otherwise workspace
    fx = Path(r"D:\csvbench_work\stage5_5_reopen01\fixtures\demo")
    if not (fx / "data" / "manifest.json").exists():
        fx = WS / "fixtures" / "demo"
    # X1
    x1 = subprocess.run([sys.executable, str(pkg / "tools" / "run_x1.py"), "--exe", str(exe),
                         "--workdir", str(REOPEN / "x1_work"), "--outdir", str(REOPEN / "x1_out")],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=420)
    log.append(f"reopened_x1_exit: {x1.returncode}")
    if x1.returncode != 0:
        print(x1.stdout[-1000:], x1.stderr[-1000:]); return 4
    try:
        sm = json.loads(x1.stdout)
        log.append(f"reopened_x1: x1={sm['x1']} full_verify={sm['full_verify']} tamper={sm['tamper']} generator={sm['generator']}")
    except Exception:
        log.append("reopened_x1_raw_tail: " + x1.stdout.strip()[-200:])
    # measurement
    mt = subprocess.run([sys.executable, str(pkg / "tools" / "test_measurement.py"), "--exe", str(exe),
                         "--fixtures", str(fx), "--workdir", str(REOPEN / "mt_work"), "--outdir", str(REOPEN / "mt_out")],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=420)
    log.append(f"reopened_measurement_tests_exit: {mt.returncode}")
    if mt.returncode != 0:
        print(mt.stdout[-1000:], mt.stderr[-1000:]); return 4
    try:
        mres = json.loads(mt.stdout)
        log.append(f"reopened_measurement_tests: all_passed={mres['all_passed']} tests={sum(1 for v in mres['tests'].values() if v)}/{len(mres['tests'])}")
    except Exception:
        pass
    # audit tests
    at = subprocess.run([sys.executable, str(pkg / "tools" / "test_audit.py"), "--exe", str(exe),
                         "--fixtures", str(fx), "--workdir", str(REOPEN / "at_work"), "--outdir", str(REOPEN / "at_out")],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", timeout=420)
    log.append(f"reopened_audit_tests_exit: {at.returncode}")
    if at.returncode != 0:
        print(at.stdout[-1000:], at.stderr[-1000:]); return 4
    try:
        ares = json.loads(at.stdout)
        log.append(f"reopened_audit_tests: all_passed={ares['all_passed']} tests={ares['tests']}")
    except Exception:
        pass
    log.append("reopened_package_build_x1_measurement_audit: PASS")
    LOG.write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(log))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
