import json, os, shutil, subprocess, sys, time
from pathlib import Path

BASE = Path(r"D:\csvbench_work\statflow_5_8")
P3PROG = BASE / "p3" / "P3_联调候选版" / "程序"
EXE = P3PROG / "data" / "live" / "p2" / "run" / "StatFlowCli.exe"
CWD = EXE.parent
FIX = P3PROG / "data" / "live" / "p2" / "fixtures"
ACC = FIX / "acceptance" / "acceptance.csv"
ACCDICT = FIX / "acceptance" / "acceptance_dict.json"
CHI = FIX / "boundaries" / "chi_square_100.csv"
CHIDICT = FIX / "boundaries" / "chi_square_dict.json"
REC = FIX.parent / "fixtures_5_7c" / "rec_ab_summary.csv"

OUT = BASE / "cli_baseline"
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir(parents=True)
(OUT / "out").mkdir()
(OUT / "logs").mkdir()

def run(tag, args, timeout=90):
    cmd = [str(EXE)] + [str(a) for a in args]
    r = subprocess.run(cmd, cwd=str(CWD), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    (OUT / "logs" / f"{tag}.cmd.txt").write_text(subprocess.list2cmdline(cmd), encoding="utf-8")
    (OUT / "logs" / f"{tag}.stdout.jsonl").write_bytes(r.stdout)
    (OUT / "logs" / f"{tag}.stderr.txt").write_bytes(r.stderr)
    print(f"{tag}: rc={r.returncode} stdout={len(r.stdout)}B stderr={len(r.stderr)}B")
    return r.returncode

o = OUT / "out"
# 1 recommend (matches GUI: balanced, weights 50/30/20, budget 200.0000, rec_ab fixture)
run("rec_ab", ["recommend", "--summary", REC, "--out", o / "cli_rec_ab.json",
               "--priority", "balanced", "--weights", "50.00,30.00,20.00",
               "--budget-mb", "200.0000", "--request-id", "cli_rec_ab"])
# 2 analyze acceptance C
run("an_acc_C", ["analyze", "--input", ACC, "--dict", ACCDICT, "--engine", "C",
                 "--out", o / "cli_an_acc_C.json", "--request-id", "cli_an_acc_C"])
# 3 export from that
run("exp_acc_C", ["export", "--analysis", o / "cli_an_acc_C.json", "--format", "html",
                  "--out", o / "cli_report_acc_C.html", "--result-json", o / "cli_exp_acc_C.json",
                  "--request-id", "cli_exp_acc_C"])
# 4 review log exclude 005 (same bytes as GUI writes: UTF-8, LF, trailing newline)
(o / "review_exclude.jsonl").write_bytes(b'{"action":"exclude","record_id":"005"}\n')
run("an_acc_C_excl", ["analyze", "--input", ACC, "--dict", ACCDICT, "--engine", "C",
                      "--review-log", o / "review_exclude.jsonl",
                      "--out", o / "cli_an_acc_C_excl.json", "--request-id", "cli_an_acc_C_excl"])
run("exp_acc_C_excl", ["export", "--analysis", o / "cli_an_acc_C_excl.json", "--format", "html",
                       "--out", o / "cli_report_acc_C_excl.html", "--result-json", o / "cli_exp_acc_C_excl.json",
                       "--request-id", "cli_exp_acc_C_excl"])
# 5 review log exclude+undo
(o / "review_exclude_undo.jsonl").write_bytes(b'{"action":"exclude","record_id":"005"}\n{"action":"undo","record_id":"005"}\n')
run("an_acc_C_undo", ["analyze", "--input", ACC, "--dict", ACCDICT, "--engine", "C",
                      "--review-log", o / "review_exclude_undo.jsonl",
                      "--out", o / "cli_an_acc_C_undo.json", "--request-id", "cli_an_acc_C_undo"])
run("exp_acc_C_undo", ["export", "--analysis", o / "cli_an_acc_C_undo.json", "--format", "html",
                       "--out", o / "cli_report_acc_C_undo.html", "--result-json", o / "cli_exp_acc_C_undo.json",
                       "--request-id", "cli_exp_acc_C_undo"])
# 6 analyze acceptance E
run("an_acc_E", ["analyze", "--input", ACC, "--dict", ACCDICT, "--engine", "E",
                 "--out", o / "cli_an_acc_E.json", "--request-id", "cli_an_acc_E"])
run("exp_acc_E", ["export", "--analysis", o / "cli_an_acc_E.json", "--format", "html",
                  "--out", o / "cli_report_acc_E.html", "--result-json", o / "cli_exp_acc_E.json",
                  "--request-id", "cli_exp_acc_E"])
# 7 analyze chi_square_100 E
run("an_chi_E", ["analyze", "--input", CHI, "--dict", CHIDICT, "--engine", "E",
                 "--out", o / "cli_an_chi_E.json", "--request-id", "cli_an_chi_E"])
run("exp_chi_E", ["export", "--analysis", o / "cli_an_chi_E.json", "--format", "html",
                  "--out", o / "cli_report_chi_E.html", "--result-json", o / "cli_exp_chi_E.json",
                  "--request-id", "cli_exp_chi_E"])
# 8 analyze acceptance A (expected unsupported)
run("an_acc_A", ["analyze", "--input", ACC, "--dict", ACCDICT, "--engine", "A",
                 "--out", o / "cli_an_acc_A.json", "--request-id", "cli_an_acc_A"])
# 9 analyze chi_square_100 A
run("an_chi_A", ["analyze", "--input", CHI, "--dict", CHIDICT, "--engine", "A",
                 "--out", o / "cli_an_chi_A.json", "--request-id", "cli_an_chi_A"])
run("exp_chi_A", ["export", "--analysis", o / "cli_an_chi_A.json", "--format", "html",
                  "--out", o / "cli_report_chi_A.html", "--result-json", o / "cli_exp_chi_A.json",
                  "--request-id", "cli_exp_chi_A"])
# 10 analyze acceptance B, D, F
for eng in ("B", "D", "F"):
    run(f"an_acc_{eng}", ["analyze", "--input", ACC, "--dict", ACCDICT, "--engine", eng,
                          "--out", o / f"cli_an_acc_{eng}.json", "--request-id", f"cli_an_acc_{eng}"])
print("done")
