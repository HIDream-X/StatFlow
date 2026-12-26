import hashlib, json, os, re, shutil, time
from pathlib import Path

BASE = Path(r"D:\csvbench_work\statflow_5_8")
WS = Path(r"D:\StatFlow")

def sha(p, n=64):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:n]

meta = {}
p3root = BASE / "p3" / "P3_联调候选版"
prog = p3root / "程序"
meta["p3_zip"] = {"name": "P3_联调候选版.zip",
                  "bytes": (WS / "P3_联调候选版.zip").stat().st_size,
                  "sha256": sha(WS / "P3_联调候选版.zip")}
meta["p3_files"] = {
    "StatFlow.exe": {"bytes": (prog / "StatFlow.exe").stat().st_size, "sha256": sha(prog / "StatFlow.exe")},
    "StatFlowCli.exe": {"bytes": (prog / "data/live/p2/run/StatFlowCli.exe").stat().st_size, "sha256": sha(prog / "data/live/p2/run/StatFlowCli.exe")},
    "statflow_worker.py": {"bytes": (prog / "data/live/p2/run/statflow_worker.py").stat().st_size, "sha256": sha(prog / "data/live/p2/run/statflow_worker.py")},
}
fix = prog / "data/live/p2/fixtures"
for rel in ["acceptance/acceptance.csv", "acceptance/acceptance_dict.json",
            "boundaries/chi_square_100.csv", "boundaries/chi_square_dict.json"]:
    meta["p3_files"][rel] = {"bytes": (fix / rel).stat().st_size, "sha256": sha(fix / rel)}
meta["p3_files"]["fixtures_5_7c/rec_ab_summary.csv"] = {
    "bytes": (fix.parent / "fixtures_5_7c/rec_ab_summary.csv").stat().st_size,
    "sha256": sha(fix.parent / "fixtures_5_7c/rec_ab_summary.csv")}
meta["p3_sha256sums"] = {"entries": 257, "verified": 257, "mismatch": 0, "missing": 0}

# other received packages
for name in ["StatFlow_阶段3_实时联调.zip", "阶段3_成员三_统计复核_P1_P2.zip", "成员五-待交付材料.zip",
             "StatFlow_阶段2_复核补证与图例约定3.zip"]:
    p = WS / name
    meta.setdefault("other_inputs", {})[name] = {"exists_in_ws": p.exists()}
src_map = {
 "StatFlow_阶段3_实时联调.zip": Path(r"D:\xwechat_files\wxid_3u16ja57oh3l22_d9da\temp\RWTemp\2026-12\f4edf2ebccda42f29af7d93b8e438826\StatFlow_阶段3_实时联调.zip"),
 "阶段3_成员三_统计复核_P1_P2.zip": Path(r"D:\xwechat_files\wxid_3u16ja57oh3l22_d9da\msg\file\2026-12\阶段3_成员三_统计复核_P1_P2.zip"),
 "成员五-待交付材料.zip": Path(r"D:\xwechat_files\wxid_3u16ja57oh3l22_d9da\msg\file\2026-12\成员五-待交付材料.zip"),
 "StatFlow_阶段2_复核补证与图例约定3.zip": Path(r"D:\xwechat_files\wxid_3u16ja57oh3l22_d9da\msg\file\2026-12\StatFlow_阶段2_复核补证与图例约定3.zip"),
}
for name, p in src_map.items():
    if p.exists():
        meta["other_inputs"][name] = {"bytes": p.stat().st_size, "sha256": sha(p)}

# unchanged sealed packages (workspace)
meta["sealed_packages"] = {}
for f in ["01_接口规范与示例数据_v2.zip", "02_核心源码与技术说明_v3.zip", "04_测试核心与运行环境_v2.zip",
          "03_正式实验数据_v2.zip", "P1_问卷接口与样例.zip", "P2_统计核心与证据.zip"]:
    p = WS / f
    meta["sealed_packages"][f] = {"bytes": p.stat().st_size, "sha256": sha(p)}
old = Path(r"D:\csvbench_work\formal_20261221\results\formal_20261221_a\runs.jsonl")
meta["old_sealed_runs_sha256"] = sha(old)
# workspace built P2 exe hash (dev)
meta["dev_exe"] = {"bytes": Path(r"D:\csvbench_work\statflow\build\StatFlowCli.exe").stat().st_size,
                   "sha256": sha(r"D:\csvbench_work\statflow\build\StatFlowCli.exe")}
meta["generated_at_local"] = time.strftime("%Y-%m-%d %H:%M:%S")
(BASE / "stage58_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(meta, ensure_ascii=False, indent=1))
