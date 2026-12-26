import json, shutil, sys, time
from pathlib import Path
sys.path.insert(0, r"D:\csvbench_work\statflow_5_8")
from gui_driver import GuiSession, snapshot_live_runs

BASE = Path(r"D:\csvbench_work\statflow_5_8")
SRC_PROG = BASE / "p3" / "P3_联调候选版" / "程序"
RUN_ROOT = BASE / "gui_run"
PROG = RUN_ROOT / "程序"

if RUN_ROOT.exists():
    shutil.rmtree(RUN_ROOT)
RUN_ROOT.mkdir(parents=True)
shutil.copytree(SRC_PROG, PROG)
lr = PROG / "live_runs"
if lr.exists():
    shutil.rmtree(lr)

s = GuiSession(PROG, BASE / "gui_shots", BASE / "gui_logs")
s.launch()
try:
    s.shot("00_launch.png")
    print("initial live_runs exists:", (PROG / "live_runs").exists(), flush=True)

    # 1) click sidebar 统计分析
    before, new = s.click_at(90, 432, wait_new_patterns=["p2_report_", "p2_analysis_"], wait_timeout=25,
                             shot_after="01_stats_enter.png", label="sidebar 统计分析")
    time.sleep(1.0)
    s.shot("01_stats_enter.png")
    s.note(event="after_enter_stats", live_runs=snapshot_live_runs(s.runs))

    # 2) 运行推荐
    before, new = s.click_at(256, 355, wait_new_patterns=["p2_recommend_"], shot_after="02_click_recommend.png",
                             label="运行推荐")

    # 3) 运行分析 (auto re-exports HTML when stats_html_path exists)
    before, new = s.click_at(376, 355, wait_new_patterns=["p2_analysis_"], shot_after="03_click_analyze.png",
                             label="运行分析")
    time.sleep(0.8)
    s.shot("03b_after_analyze.png")
    s.note(event="after_analyze", live_runs=snapshot_live_runs(s.runs))

    # 4) 导出 HTML
    before, new = s.click_at(494, 355, wait_new_patterns=["p2_export_", "p2_report_"],
                             shot_after="04_click_export.png", label="导出 HTML")

    # 5) 排除 005
    before, new = s.click_at(602, 355, wait_new_patterns=["p2_review_log", "p2_analysis_"],
                             shot_after="05_click_exclude.png", label="排除 005")
    time.sleep(0.8)
    s.shot("05b_after_exclude.png")

    # 6) 撤销 005
    before, new = s.click_at(702, 355, wait_new_patterns=["p2_analysis_"], shot_after="06_click_undo.png",
                             label="撤销 005")
    time.sleep(0.8)
    s.shot("06b_after_undo.png")

    # 7) open engine dropdown, screenshot popup for coordinates
    s.click_at(1069, 230, shot_after="07_engine_popup.png", label="open engine combo")
    time.sleep(0.6)
    s.shot("07_engine_popup.png")
finally:
    print("live_runs:", flush=True)
    if s.runs.exists():
        for p in sorted(s.runs.iterdir()):
            print(" ", p.name, p.stat().st_size if p.is_file() else "<dir>", flush=True)
    else:
        print("  (none)", flush=True)
    rc = s.close()
    print("closed rc", rc, flush=True)
