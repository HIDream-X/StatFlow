import json, shutil, sys, time
from pathlib import Path
sys.path.insert(0, r"D:\csvbench_work\statflow_5_8")
from gui_driver import GuiSession, snapshot_live_runs

BASE = Path(r"D:\csvbench_work\statflow_5_8")
SRC_PROG = BASE / "p3" / "P3_联调候选版" / "程序"
SESS = BASE / "gui_sessions" / "session3_exclude_report_page"
SHOTS = BASE / "gui_shots" / "session3"
LOGS = BASE / "gui_logs" / "session3"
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
    s.click_at(602, 355, wait_new_patterns=["p2_review_log", "p2_analysis_"],
               shot_after="01_after_exclude_click.png", label="排除 005")
    time.sleep(0.8)
    s.click_at(90, 476, wait_new_patterns=["p2_report_"], wait_timeout=20,
               shot_after="02_report_page_after_exclude.png", label="sidebar 报告预览")
    time.sleep(1.2)
    s.shot("02b_report_page_after_exclude.png")
    s.note(event="report_page", live_runs=snapshot_live_runs(s.runs))
    # click "导出 / 更新 HTML" on report page? locate by scanning? skip; export click already verified on stats page
finally:
    if s.runs.exists():
        print("live_runs:")
        for p in sorted(s.runs.iterdir()):
            print(" ", p.name, p.stat().st_size)
    rc = s.close()
    print("closed rc", rc)
