import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
BUILD = Path(r"D:\csvbench_work\statflow\build")
STAGE = Path(r"D:\csvbench_work\p2_stage")
REOPEN = Path(r"D:\csvbench_work\p2_reopen\检验 目录\P2_统计核心与证据")
WORK = Path(r"D:\csvbench_work\p2_verify")
ASCII_BUILD = Path(r"D:\csvbench_work\p2_build_src")
ZIP_PATH = WS / "P2_统计核心与证据.zip"
LOG = WS / "work" / "stage5_7c" / "zip_verify_p2.txt"
GPP = r"D:\mingw\mingw64\bin\g++.exe"
CMAKE = r"D:\mingw\mingw64\bin\cmake.exe"

log_lines = []


def log(s=""):
    print(s)
    log_lines.append(str(s))


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(p):
    return sha256_bytes(Path(p).read_bytes())


def safe_rm(d):
    if not d.exists():
        return
    for root, dirs, files in os.walk(str(d), topdown=False):
        for f in files:
            os.unlink(os.path.join(root, f))
        for dd in dirs:
            os.rmdir(os.path.join(root, dd))
    os.rmdir(str(d))


def copy_tree(src, dst, ignore=None):
    if dst.exists():
        safe_rm(dst)
    shutil.copytree(src, dst, ignore=ignore or (lambda d, names: [n for n in names if n == "__pycache__" or n.endswith(".pyc")]))


def run(args, cwd=None, timeout=300, env=None):
    e = os.environ.copy()
    if env:
        e.update(env)
    r = subprocess.run(args, cwd=str(cwd) if cwd else None, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=timeout, env=e)
    return r.returncode, r.stdout.decode("utf-8", errors="replace"), r.stderr.decode("utf-8", errors="replace")


def main():
    if STAGE.exists():
        safe_rm(STAGE)
    STAGE.mkdir(parents=True)
    log("== P2 stage build ==")

    # ---- 交接说明 / run ----
    shutil.copy2(WS / "work/stage5_7c/交接说明_P2.md", STAGE / "交接说明.md")
    (STAGE / "run").mkdir()
    shutil.copy2(BUILD / "StatFlowCli.exe", STAGE / "run/StatFlowCli.exe")
    shutil.copy2(BUILD / "statflow_worker.py", STAGE / "run/statflow_worker.py")

    # ---- source ----
    src = STAGE / "source"
    src.mkdir()
    shutil.copy2(WS / "statflow/CMakeLists.txt", src / "CMakeLists.txt")
    copy_tree(WS / "statflow/src", src / "src")
    copy_tree(WS / "statflow/python", src / "python")
    tp = Path(r"D:\csvbench_work\statflow\third_party\csv-parser")
    copy_tree(tp, src / "third_party/csv-parser",
              ignore=lambda d, names: [n for n in names if n in (".git", ".github", "__pycache__", "benchmarks", "docs")
                                       or n.endswith(".pyc")])

    # ---- docs ----
    docs = STAGE / "docs"
    docs.mkdir()
    for f in ["问卷接口规范_v1.md", "可手算验收用例_v1.md"]:
        shutil.copy2(WS / "statflow/p1/docs" / f, docs / f)
    for f in ["读取接口与引擎实现说明.md", "分析结果schema_v1.md", "推荐与HTML导出接口说明.md"]:
        shutil.copy2(WS / "statflow/docs" / f, docs / f)

    # ---- statflow/ (p1 + tests + evidence, mirrors workspace layout expected by test scripts) ----
    sf = STAGE / "statflow"
    sf.mkdir()
    copy_tree(WS / "statflow/p1", sf / "p1")
    copy_tree(WS / "statflow/tests", sf / "tests",
              ignore=lambda d, names: [n for n in names if n == "__pycache__" or n.endswith(".pyc")])
    for sub in ("evidence_5_7a", "evidence_5_7b", "evidence_5_7c"):
        copy_tree(WS / "statflow" / sub, sf / sub)

    # ---- preview ----
    prev = STAGE / "preview"
    prev.mkdir()
    sel = [("acceptance_E.html", "acceptance_report.html"),
           ("acceptance_plain_A.html", "acceptance_plain_A_report.html"),
           ("acceptance_zh_report.html", "acceptance_zh_report.html"),
           ("sim500_D.html", "sim500_report.html"),
           ("html_label_E.html", "html_label_report.html"),
           ("chi_100_E.html", "chi100_report.html"),
           ("chi_sparse_E.html", "chi_sparse_report.html"),
           ("chi_zero_margin_E.html", "chi_zero_margin_report.html"),
           ("alpha_constant_E.html", "alpha_constant_report.html"),
           ("alpha_nonperfect_E.html", "alpha_nonperfect_report.html"),
           ("empty_data_E.html", "empty_data_report.html")]
    for s, d in sel:
        sp = WS / "statflow/evidence_5_7c/html" / s
        if not sp.exists():
            raise SystemExit(f"missing preview source {sp}")
        shutil.copy2(sp, prev / d)

    # ---- licenses ----
    lic = STAGE / "licenses"
    lic.mkdir()
    shutil.copy2(WS / "third_party/LICENSES/csv-parser-MIT.txt", lic / "csv-parser-MIT.txt")
    shutil.copy2(WS / "work/stage5_7c/第三方依赖与许可.md", lic / "第三方依赖与许可.md")

    # ---- zip ----
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    files = sorted([p for p in STAGE.rglob("*") if p.is_file()], key=lambda p: p.relative_to(STAGE).as_posix())
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            arc = p.relative_to(STAGE).as_posix()
            z.write(p, arc)
    zip_bytes = ZIP_PATH.read_bytes()
    zh = sha256_bytes(zip_bytes)
    log(f"zip: {ZIP_PATH.name} bytes={len(zip_bytes)} entries={len(files)} sha256={zh}")
    with zipfile.ZipFile(ZIP_PATH) as z:
        bad = z.testzip()
        log(f"testzip: {bad if bad else 'OK'}")
        names = z.namelist()
        top = {}
        for n in names:
            k = n.split("/")[0]
            top[k] = top.get(k, 0) + 1
        log("entries by top-level: " + json.dumps(top, ensure_ascii=False))
        # source vs zip vs original sha check for key files
        pairs = [("run/StatFlowCli.exe", BUILD / "StatFlowCli.exe"),
                 ("run/statflow_worker.py", BUILD / "statflow_worker.py"),
                 ("source/src/op_export.cpp", WS / "statflow/src/op_export.cpp"),
                 ("source/src/op_recommend.cpp", WS / "statflow/src/op_recommend.cpp"),
                 ("source/src/op_analyze.cpp", WS / "statflow/src/op_analyze.cpp"),
                 ("source/python/statflow_worker.py", WS / "statflow/python/statflow_worker.py"),
                 ("statflow/tests/run_export_recommend_audit.py", WS / "statflow/tests/run_export_recommend_audit.py"),
                 ("docs/推荐与HTML导出接口说明.md", WS / "statflow/docs/推荐与HTML导出接口说明.md"),
                 ("交接说明.md", WS / "work/stage5_7c/交接说明_P2.md"),
                 ("licenses/csv-parser-MIT.txt", WS / "third_party/LICENSES/csv-parser-MIT.txt")]
        for arc, orig in pairs:
            h = sha256_bytes(z.read(arc))
            o = sha256_file(orig)
            ok = (h == o)
            log(f"hash {arc}: {'OK' if ok else 'MISMATCH'} {h[:16]}")
            if not ok:
                raise SystemExit("hash mismatch " + arc)

    # ---- path hygiene scan on zip text entries ----
    pat_personal = re.compile(r"C:\\\\?Users|\badmin\b|Dream|大学", re.I)
    pat_drive = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\|[A-Za-z]:/(?!/)")
    personal_hits, drive_hits = [], []
    ext_text = (".md", ".txt", ".json", ".jsonl", ".csv", ".py", ".cpp", ".h", ".hpp", ".html", ".cmake", ".yml")
    with zipfile.ZipFile(ZIP_PATH) as z:
        for n in z.namelist():
            if not n.lower().endswith(ext_text):
                continue
            try:
                t = z.read(n).decode("utf-8")
            except UnicodeDecodeError:
                continue
            for i, line in enumerate(t.splitlines(), 1):
                if pat_personal.search(line):
                    personal_hits.append((n, i, line.strip()[:120]))
                if pat_drive.search(line):
                    drive_hits.append((n, i, line.strip()[:120]))
    log(f"scan personal-pattern hits: {len(personal_hits)}")
    for h in personal_hits[:10]:
        log("  " + str(h))
    log(f"scan drive-letter hits: {len(drive_hits)}")
    for h in drive_hits[:15]:
        log("  " + str(h))

    # ---- reopen in fresh unicode+space dir ----
    if REOPEN.parent.parent.exists():
        safe_rm(REOPEN.parent.parent)
    REOPEN.mkdir(parents=True)
    with zipfile.ZipFile(ZIP_PATH) as z:
        z.extractall(REOPEN)
    log(f"extracted to: {REOPEN}")
    if WORK.exists():
        safe_rm(WORK)
    WORK.mkdir(parents=True)

    rc, out, err = run([str(REOPEN / "run/StatFlowCli.exe"), "--version"])
    log(f"version: rc={rc} out={out.strip()!r}")
    assert rc == 0 and "0.3.0-5.7c" in out

    # helper: run test scripts in extracted dir (cwd = REOPEN, exe relative)
    def run_py(script, extra, label):
        args = [sys.executable, "-X", "utf8", str(REOPEN / "statflow/tests" / script)] + extra
        rc, out, err = run(args, cwd=REOPEN, timeout=420)
        tail = (out.strip().splitlines()[-3:] if out.strip() else [])
        log(f"{label}: rc={rc} | " + " || ".join(tail)[:400])
        if rc != 0:
            log("STDOUT tail: " + out[-1500:])
            log("STDERR tail: " + err[-1000:])
        return rc, out, err

    rc, out, err = run([sys.executable, "-X", "utf8", str(REOPEN / "statflow/tests/compare_preview.py"),
                        "--exe", "run/StatFlowCli.exe", "--p1", "statflow/p1",
                        "--workdir", str(WORK / "prev_work"), "--out", str(WORK / "preview_check.json")],
                       cwd=REOPEN, timeout=180)
    log(f"reopen compare_preview: rc={rc} | {out.strip().splitlines()[-1] if out.strip() else ''}")
    if rc != 0:
        log(err[-800:])

    r1, _, _ = run_py("run_engine_audit.py", ["--exe", "run/StatFlowCli.exe", "--ws", ".", "--p1", "statflow/p1",
                                              "--workdir", str(WORK / "engine_work"),
                                              "--evidence-dir", "statflow/evidence_5_7a"], "reopen engine audit")
    r2, _, _ = run_py("run_export_recommend_audit.py", ["--exe", "run/StatFlowCli.exe", "--ws", ".", "--p1",
                                                        "statflow/p1",
                                                        "--evidence-dir", "statflow/evidence_5_7c"], "reopen 5.7c audit")

    # compile chi2_probe from packaged source in ASCII temp (probe includes ../src/stats_math.h)
    probe_src_dir = WORK / "probe_src"
    (probe_src_dir / "src").mkdir(parents=True)
    (probe_src_dir / "tests").mkdir(parents=True)
    shutil.copy2(REOPEN / "source/src/stats_math.h", probe_src_dir / "src/stats_math.h")
    shutil.copy2(REOPEN / "source/src/stats_math.cpp", probe_src_dir / "src/stats_math.cpp")
    shutil.copy2(REOPEN / "statflow/tests/chi2_probe.cpp", probe_src_dir / "tests/chi2_probe.cpp")
    probe_exe = WORK / "chi2_probe.exe"
    rc, out, err = run([GPP, "-O2", "-std=c++17", "-I", str(probe_src_dir / "src"),
                        str(probe_src_dir / "tests/chi2_probe.cpp"), str(probe_src_dir / "src/stats_math.cpp"),
                        "-o", str(probe_exe)], timeout=180)
    log(f"probe build from packaged source: rc={rc} {out[-200:]} {err[-200:]}")
    r3 = -1
    if rc == 0:
        r3, _, _ = run_py("run_analysis_audit.py", ["--exe", "run/StatFlowCli.exe", "--ws", ".", "--p1", "statflow/p1",
                                                    "--probe", str(probe_exe),
                                                    "--evidence-dir", "statflow/evidence_5_7b"],
                          "reopen analysis audit")

    # rebuild from packaged source in ASCII dir
    if ASCII_BUILD.exists():
        safe_rm(ASCII_BUILD)
    copy_tree(REOPEN / "source", ASCII_BUILD)
    rc, out, err = run([CMAKE, "-S", str(ASCII_BUILD), "-B", str(ASCII_BUILD / "build"), "-G", "MinGW Makefiles",
                        "-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_CXX_COMPILER={GPP}", "-DCMAKE_CXX_STANDARD=17"],
                       timeout=300)
    log(f"rebuild configure: rc={rc} {('' if rc == 0 else (out[-800:] + err[-500:]))}")
    rc2 = -1
    if rc == 0:
        rc2, out2, err2 = run([CMAKE, "--build", str(ASCII_BUILD / "build"), "--target", "StatFlowCli", "-j", "4"],
                              timeout=420)
        log(f"rebuild build: rc={rc2} {('' if rc2 == 0 else (out2[-800:] + err2[-500:]))}")
    rebuilt_ver = ""
    if rc2 == 0:
        rc3, out3, err3 = run([str(ASCII_BUILD / "build/StatFlowCli.exe"), "--version"])
        rebuilt_ver = out3.strip()
        log(f"rebuilt version: rc={rc3} out={rebuilt_ver!r} worker_copied={(ASCII_BUILD / 'build/statflow_worker.py').exists()}")
        # smoke preview on packaged p1 fixture using rebuilt exe
        rc4, out4, err4 = run([str(ASCII_BUILD / "build/StatFlowCli.exe"), "preview",
                               "--input", str(REOPEN / "statflow/p1/fixtures/acceptance/acceptance.csv"),
                               "--out", str(WORK / "rebuilt_preview.json"), "--request-id", "reopen_rebuilt_preview"])
        log(f"rebuilt preview smoke: rc={rc4} err={err4[:120]}")
    else:
        rc3 = rc4 = -1

    ok = (r1 == 0 and r2 == 0 and r3 == 0 and rc2 == 0 and rc4 == 0 and len(personal_hits) == 0)
    # recompute refreshed evidence results counts from extracted copy
    try:
        ea = json.loads((REOPEN / "statflow/evidence_5_7c/export_recommend_audit.json").read_text(encoding="utf-8"))
        log(f"reopen evidence 5_7c: checks={ea['checks']} errors={len(ea['errors'])} passed={ea['passed']}")
    except Exception as e:
        log(f"cannot read reopened 5_7c evidence: {e}")
        ok = False
    log(f"VERIFY RESULT: {'PASS' if ok else 'FAIL'}")
    LOG.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print("ZIP", ZIP_PATH.stat().st_size, zh)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
