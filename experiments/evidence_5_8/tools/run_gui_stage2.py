import json, shutil, sys, time
from pathlib import Path
sys.path.insert(0, r"D:\csvbench_work\statflow_5_8")
from gui_driver import GuiSession, snapshot_live_runs, click

BASE = Path(r"D:\csvbench_work\statflow_5_8")
SRC_PROG = BASE / "p3" / "P3_联调候选版" / "程序"
SESS = BASE / "gui_sessions" / "session2_engine_and_input_switch"
SHOTS = BASE / "gui_shots" / "session2"
LOGS = BASE / "gui_logs" / "session2"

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

    # --- switch engine C -> E via real dropdown click ---
    s.click_at(1069, 230, shot_after="01_engine_popup_C.png", label="open engine combo (C selected)")
    time.sleep(0.4)
    s.click_at(1100, 353, shot_after="02_engine_E_selected.png", label="select engine E in popup")
    time.sleep(0.5)
    s.shot("02_engine_E_selected.png")

    before, new = s.click_at(376, 355, wait_new_patterns=["p2_analysis_"], wait_timeout=40,
                             shot_after="03_after_E_analyze_click.png", label="运行分析 (engine E)")
    time.sleep(1.0)
    s.shot("03b_after_E_analyze.png")
    s.note(event="post_E", new=new, live_runs=snapshot_live_runs(s.runs))

    # --- inspect popup geometry when E selected, then ESC close ---
    s.click_at(1069, 230, shot_after="04_engine_popup_from_E.png", label="open engine combo (E selected)")
    time.sleep(0.5)
    s.shot("04_engine_popup_from_E.png")
    import ctypes
    u = ctypes.windll.user32
    u.keybd_event(0x1B, 0, 0, 0); time.sleep(0.05); u.keybd_event(0x1B, 0, 2, 0)
    time.sleep(0.4)

    # --- switch input acceptance -> chi_square_100 via dropdown ---
    s.click_at(488, 230, shot_after="05_input_popup.png", label="open input combo")
    time.sleep(0.5)
    s.shot("05_input_popup.png")
    s.click_at(400, 286, shot_after="06_input_chi_selected.png", label="select chi_square_100")
    time.sleep(0.4)
    s.shot("06_input_chi_selected.png")

    before, new = s.click_at(376, 355, wait_new_patterns=["p2_analysis_"], wait_timeout=40,
                             shot_after="07_after_chi_analyze_click.png", label="运行分析 (chi_square_100, engine E)")
    time.sleep(1.0)
    s.shot("07b_after_chi_analyze.png")
    s.note(event="post_chi", new=new, live_runs=snapshot_live_runs(s.runs))
finally:
    if s.runs.exists():
        print("live_runs:", flush=True)
        for p in sorted(s.runs.iterdir()):
            print(" ", p.name, p.stat().st_size, flush=True)
    rc = s.close()
    print("closed rc", rc, flush=True)
