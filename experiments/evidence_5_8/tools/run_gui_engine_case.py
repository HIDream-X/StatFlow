import json, shutil, sys, time
from pathlib import Path
sys.path.insert(0, r"D:\csvbench_work\statflow_5_8")
from gui_driver import GuiSession, snapshot_live_runs

ENG = sys.argv[1]
ROW_Y = {"A": 264, "B": 286, "C": 308, "D": 331, "E": 353, "F": 375}[ENG]
BASE = Path(r"D:\csvbench_work\statflow_5_8")
SRC_PROG = BASE / "p3" / "P3_联调候选版" / "程序"
name = f"session_engine_{ENG}"
SESS = BASE / "gui_sessions" / name
SHOTS = BASE / "gui_shots" / name
LOGS = BASE / "gui_logs" / name
if SESS.exists():
    shutil.rmtree(SESS)
SESS.mkdir(parents=True)
shutil.copytree(SRC_PROG, SESS / "程序")
if (SESS / "程序" / "live_runs").exists():
    shutil.rmtree(SESS / "程序" / "live_runs")
SHOTS.mkdir(parents=True, exist_ok=True)
LOGS.mkdir(parents=True, exist_ok=True)

s = GuiSession(SESS / "程序", SHOTS, LOGS)
s.launch()
try:
    s.click_at(90, 432, wait_new_patterns=["p2_report_", "p2_analysis_"], wait_timeout=25,
               shot_after="00_stats_enter.png", label="sidebar 统计分析")
    time.sleep(0.8)
    s.click_at(1069, 230, shot_after="01_engine_popup.png", label="open engine combo")
    time.sleep(0.4)
    s.click_at(1100, ROW_Y, shot_after="02_engine_selected.png", label=f"select engine {ENG}")
    time.sleep(0.5)
    s.shot("02_engine_selected.png")
    before, new = s.click_at(376, 355, wait_new_patterns=["p2_analysis_"], wait_timeout=30,
                             shot_after="03_after_analyze_click.png", label=f"运行分析 (engine {ENG})")
    time.sleep(1.2)
    s.shot("03b_after_analyze.png")
    s.note(event="post_analyze", engine=ENG, new=new, live_runs=snapshot_live_runs(s.runs))

    if ENG == "A":
        # A cannot parse acceptance.csv (quotes/multiline); switch input to chi_square_100.csv and retry
        s.click_at(488, 230, shot_after="04_input_popup.png", label="open input combo")
        time.sleep(0.4)
        s.click_at(400, 286, shot_after="05_input_chi_selected.png", label="select chi_square_100")
        time.sleep(0.4)
        s.shot("05_input_chi_selected.png")
        before, new = s.click_at(376, 355, wait_new_patterns=["p2_analysis_"], wait_timeout=30,
                                 shot_after="06_after_chi_analyze_click.png", label="运行分析 (chi_square_100, engine A)")
        time.sleep(1.2)
        s.shot("06b_after_chi_analyze.png")
        s.note(event="post_chi_A", engine=ENG, new=new, live_runs=snapshot_live_runs(s.runs))
finally:
    if s.runs.exists():
        print("live_runs:", flush=True)
        for p in sorted(s.runs.iterdir()):
            print(" ", p.name, p.stat().st_size, flush=True)
    rc = s.close()
    print("closed rc", rc, flush=True)
