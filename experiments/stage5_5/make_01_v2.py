#!/usr/bin/env python3
"""Build 01_接口规范与示例数据_v2.zip (updated protocol + audit reference sample batch)."""
import hashlib, json, shutil, subprocess, sys, zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
EXE = r"D:\csvbench_work\csvbench\build\CsvBenchCli.exe"
ZIP = WS / "01_接口规范与示例数据_v2.zip"
STAGE = Path(r"D:\csvbench_work\stage5_5_pkg01\stage")
REOPEN = Path(r"D:\csvbench_work\stage5_5_reopen01")


def cfg(cid, method, mode, lib, ver, thr, chunk, fp):
    t = "na" if thr is None else str(thr); c = "na" if chunk is None else str(chunk)
    return {"config_id": cid, "method": method, "mode": mode, "library": lib, "library_version": ver,
            "threads_requested": thr, "chunk_rows": chunk, "fixed_params": fp,
            "config_key": f"{method}|{mode}|{lib}@{ver}|t={t}|c={c}|p=" + json.dumps(fp, sort_keys=True, separators=(",", ":"))}


def main():
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    # copy updated protocol + fixtures demo unchanged
    (STAGE / "docs").mkdir()
    shutil.copy2(WS / "docs" / "protocol.md", STAGE / "docs" / "protocol.md")
    shutil.copytree(WS / "fixtures" / "demo", STAGE / "fixtures" / "demo",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # build reference batch from sample special with relative manifest
    ref = STAGE / "reference"
    (ref / "results").mkdir(parents=True)
    cA = cfg("A_native_v1", "A", "native_stream", "csvbench-native", "core-0.1.0", 1, None, {"parser": "native_streaming"})
    cB = cfg("B_sync_csvparser_v5.10.1", "B", "sync", "vincentlaucsb/csv-parser", "5.10.1", 1, None, {"threading": False})
    dtype = {"amount": "int64", "id": "int64", "name": "string", "note": "string", "region": "string"}
    cE = cfg("E_pandas3.0.1_full_v2", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, None,
             {"dtype": dtype, "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False})
    cF = cfg("F_pandas3.0.1_c2_v2", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5", None, 2,
             {"chunksize": 2, "dtype": dtype, "engine": "c", "implementation": "v2_single_pass_header", "keep_default_na": False})
    configs = [cA, cB, cE, cF]
    plan = {"schema_version": "csvbench-v1", "batch_id": "sample_audit_reference", "phase": "sample",
            "sample_only": True, "environment_id": "auto", "manifest_file": "../fixtures/demo/data/manifest.json",
            "runs_per_config": 1, "warmup_per_config": 1, "random_seed": 20261220, "timeout_ms": 60000,
            "datasets": [{"dataset_id": "sample_plain_special"}],
            "configs": configs,
            "cases": [{"dataset_id": "sample_plain_special", "config_ids": [c["config_id"] for c in configs]}]}
    (ref / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    r = subprocess.run([EXE, "run-batch", "--plan", str(ref / "plan.json"), "--out", str(ref / "results" / "sample_audit_reference")],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    print("reference batch exit", r.returncode, r.stderr.strip()[-200:])
    if r.returncode != 1:
        print(r.stdout[-1000:]); return 4
    readme = """# 第 5.5 步修订参考样例（sample_only，非实测）

本目录由核心 `0.3.0-audit` 在 `fixtures/demo/data/sample_plain_special.csv`（3 行含引号内逗号/跨行/转义引号）上运行产生：
- 计划 `plan.json`：`phase=sample`, `sample_only=true`, `batch_id=sample_audit_reference`；配置 A_native_v1、B_sync_csvparser_v5.10.1、E_pandas3.0.1_full_v2、F_pandas3.0.1_c2_v2；每配置 1 预热+1 样例运行。
- `results/sample_audit_reference/`：8 条记录（A 的 2 条为 `unsupported`/`E_UNSUPPORTED_FORMAT`，其余 6 条 `ok+valid`）；`checks.csv` 共 12 行（8 run light + 4 binding full），其中 A 的 binding+full 为 `result=unsupported, valid=false, actual_*` 为空；`dataset_checks.csv` 1 行 `ok`；`method_full_checks.json` 保存逐项方案完整校验原始结果；`summary.csv` 8 组，因 sample 阶段全部 `complete=false`、统计列留空。
- 本目录全部为 `phase=sample` 格式参考，**不是性能实测**，不得进入正式批次、汇总排名、报告结论或推荐。`fixtures/demo/` 为第 2 步冻结的 v1 历史样例，保留原样；其 `checks.csv` 中的 binding 行按旧实现生成，仅作向后兼容读表演示，完整校验语义请以本目录与 `docs/protocol.md` 修订版为准。
"""
    (ref / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    handoff = """# 01 接口规范与示例数据 v2 · 交接说明

- 发送人：组长；收件人：**成员二、成员三、成员四、成员五**
- 版本：`v2`（替代第 2 步 `01_接口规范与示例数据.zip`；协议 `csvbench-v1` 第 5.5 步修订，核心 `0.3.0-audit` 配套）
- 依据：第 5.5 步质量审查（逐方案完整校验、线程/缓冲、可变重复次数、E/F 公平性修复、大规模接口）。
- 包含文件：
  - `docs/protocol.md`：修订后的接口与数据协议（§2/§4/§5/§6/§7/§9/§10/§11 更新；原 v1 字段保持向后兼容）。
  - `fixtures/demo/`：第 2 步冻结样例原样保留（历史格式示例；其 `checks.csv` binding 行按旧实现生成，仅用于兼容读表演示）。
  - `reference/plan.json`、`reference/results/sample_audit_reference/`、`reference/README.md`：用新核心生成的 sample_only 参考输出，演示逐方案 `binding+full`（A 对 special 为 unsupported）、`dataset_checks.csv`、`method_full_checks.json`、summary 非完整组留空。
- 验证：参考批次在独立目录实际运行退出码 1（仅因 A 的 2 条协议内 unsupported，8 条中 6 条 ok+valid）；复开验证见组长 `work/stage5_5/zip_verify_01_v2.txt`。无个人绝对路径。
- 下一步：成员二按修订协议更新技术页；成员三/四/五按 `接口与数据使用说明_v1.1.md` 与协议新增规则核对样例与后续 03_v2；发现字段/语义歧义附文件名与期望/实际发组长。正式补充批次等待组长“开始补充正式测量”口令后执行。
"""
    (STAGE / "交接说明.md").write_text(handoff, encoding="utf-8", newline="\n")
    # scan no personal paths
    bad = []
    for p in STAGE.rglob("*"):
        if p.is_file():
            try:
                t = p.read_text(encoding="utf-8")
            except Exception:
                continue
            for pat in ("D:\\", "D:/", "C:\\Users", "admin", "Dream/大学", "Dream\\大学"):
                if pat in t:
                    bad.append((str(p.relative_to(STAGE)), pat))
    if bad:
        print("PERSONAL PATH FOUND", bad[:10]); return 4
    files = sorted(p for p in STAGE.rglob("*") if p.is_file())
    if ZIP.exists():
        ZIP.unlink()
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, p.relative_to(STAGE).as_posix())
    zsha = hashlib.sha256(ZIP.read_bytes()).hexdigest()
    print("zip", ZIP.name, ZIP.stat().st_size, "entries", len(files), "sha256", zsha)
    # reopen verify
    if REOPEN.exists():
        shutil.rmtree(REOPEN)
    REOPEN.mkdir(parents=True)
    with zipfile.ZipFile(ZIP) as z:
        assert z.testzip() is None
        names = z.namelist()
        assert len(names) == len(files) and len(set(names)) == len(names)
        z.extractall(REOPEN)
        for p in files:
            rel = p.relative_to(STAGE).as_posix()
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            assert hashlib.sha256(z.read(rel)).hexdigest() == h
            assert hashlib.sha256((REOPEN / rel).read_bytes()).hexdigest() == h
    # run fixtures self check from reopened (still valid old fixtures)
    r = subprocess.run([sys.executable, str(REOPEN / "fixtures" / "demo" / "check_fixtures.py")],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    print("reopen fixtures self-check exit", r.returncode, r.stdout.strip().splitlines()[-2:])
    if r.returncode != 0:
        print(r.stderr[-500:]); return 4
    # re-run reference batch from reopened with local exe (fresh out inside reopened, not package)
    rr = subprocess.run([EXE, "run-batch", "--plan", str(REOPEN / "reference" / "plan.json"),
                         "--out", str(REOPEN / "reference" / "results" / "recheck")],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    print("reopen reference rerun exit", rr.returncode, rr.stderr.strip()[-150:])
    if rr.returncode != 1:
        return 4
    # verify checks binding A unsupported in reopened recheck
    import csv
    crows = list(csv.DictReader(open(REOPEN / "reference" / "results" / "recheck" / "checks.csv", encoding="utf-8")))
    a_bind = [x for x in crows if x["check_scope"] == "binding" and x["method"] == "A"]
    if not a_bind or a_bind[0]["result"] != "unsupported":
        print("A binding not unsupported", a_bind); return 4
    log = [f"01_接口规范与示例数据_v2.zip verification", f"bytes={ZIP.stat().st_size} entries={len(files)} sha256={zsha}",
           "testzip=OK; source/zip/reopened sha256 all equal; no personal paths",
           f"reopened fixtures self-check exit={r.returncode}",
           f"reopened reference rerun exit={rr.returncode}; A binding={a_bind[0]['result']}/{a_bind[0]['error_code']}"]
    (WS / "work" / "stage5_5" / "zip_verify_01_v2.txt").write_text("\n".join(log) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
