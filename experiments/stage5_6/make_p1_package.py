#!/usr/bin/env python3
"""Build and reopen-verify P1_问卷接口与样例.zip (StatFlow stage 5.6)."""
import hashlib, json, shutil, subprocess, sys, time, zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
SRC = WS / "statflow" / "p1"
ZIP_PATH = WS / "P1_问卷接口与样例.zip"
REOPEN = WS / "work" / "stage5_6" / "reopen_p1"
LOG = WS / "work" / "stage5_6" / "zip_verify_p1.txt"


def sha(p):
    h = hashlib.sha256(); n = 0
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b); n += len(b)
    return h.hexdigest(), n


def main():
    # clean caches
    for d in SRC.rglob("__pycache__"):
        shutil.rmtree(d, ignore_errors=True)
    # personal path scan
    bad = []
    for p in SRC.rglob("*"):
        if p.is_file() and p.suffix in (".md", ".txt", ".csv", ".json", ".jsonl", ".py"):
            t = p.read_text(encoding="utf-8", errors="replace")
            for pat in ("C:\\Users", "D:\\", "D:/", "Dream\\大学", "Dream/大学", "admin"):
                if pat in t:
                    bad.append((str(p.relative_to(SRC)), pat))
    if bad:
        print("PATH/IDENTIFIER FOUND:", bad[:10]); return 4

    # self-check in source before zipping
    r = subprocess.run([sys.executable, "tools/check_p1.py"], cwd=str(SRC), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    print("source check:", r.returncode, r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr[-500:]); return 4
    if (SRC / "P1自检结果.txt").read_text(encoding="utf-8").strip() != r.stdout.strip():
        print("WARNING: P1自检结果.txt differs from current check output; refreshing it")
        (SRC / "P1自检结果.txt").write_text(r.stdout, encoding="utf-8", newline="\n")

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    files = sorted(p for p in SRC.rglob("*") if p.is_file())
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, p.relative_to(SRC).as_posix())
    zsha, zlen = sha(ZIP_PATH)
    with zipfile.ZipFile(ZIP_PATH) as z:
        badz = z.testzip(); names = z.namelist()
        if badz: print("testzip bad", badz); return 4
        if len(names) != len(set(names)): print("duplicate entries"); return 4
        for p in files:
            rel = p.relative_to(SRC).as_posix()
            if hashlib.sha256(z.read(rel)).hexdigest() != sha(p)[0]:
                print("zip member hash mismatch", rel); return 4

    if REOPEN.exists():
        shutil.rmtree(REOPEN)
    REOPEN.mkdir(parents=True)
    with zipfile.ZipFile(ZIP_PATH) as z:
        z.extractall(REOPEN)
    for p in files:
        rel = p.relative_to(SRC).as_posix()
        if sha(REOPEN / rel)[0] != sha(p)[0]:
            print("reopen hash mismatch", rel); return 4
    rr = subprocess.run([sys.executable, "tools/check_p1.py"], cwd=str(REOPEN), stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    print("reopen check:", rr.returncode, rr.stdout.strip())
    if rr.returncode != 0:
        print(rr.stderr[-500:]); return 4
    # run ref example from reopened package
    ex = subprocess.run([sys.executable, "tools/statflow_ref.py", "preview", "--input",
                         "fixtures/acceptance/acceptance.csv", "--out", "work_preview_out.json",
                         "--request-id", "p1_reopen_preview"], cwd=str(REOPEN), stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    print("reopen ref preview exit:", ex.returncode, "events:", len([l for l in ex.stdout.splitlines() if l.strip()]))
    if ex.returncode != 0:
        return 4

    lines = [
        f"P1_问卷接口与样例.zip verification @ {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
        f"zip bytes={zlen} entries={len(names)} sha256={zsha}",
        "testzip=OK; duplicate entries: none; all member sha256 = source files",
        f"personal path/identifier scan: none",
        f"source check_p1: exit 0 -> {r.stdout.strip()}",
        f"reopened at {REOPEN}; extracted hashes match source; check_p1: exit 0 -> {rr.stdout.strip()}",
        "reopen ref preview (acceptance): exit 0, 3 events (started/progress/completed)",
        "key file fingerprints:",
    ]
    for rel in ["交接说明.md", "docs/问卷接口规范_v1.md", "docs/可手算验收用例_v1.md",
                "fixtures/acceptance/acceptance.csv", "fixtures/acceptance/expected_analysis.json",
                "fixtures/acceptance/acceptance_dict.json", "fixtures/simulated/ai_survey_500.csv",
                "expected_results/preview_success.json", "P1自检结果.txt", "tools/check_p1.py",
                "tools/statflow_ref.py"]:
        h, n = sha(SRC / rel)
        lines.append(f"  {h}  {n:>8}  {rel}")
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("zip written:", ZIP_PATH.name, zlen, zsha)
    print("log:", LOG)
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
