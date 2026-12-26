import csv, json, hashlib, pathlib, datetime
root = pathlib.Path(r"D:\StatFlow")
d = root / "work" / "stage6"
files = ["00_材料核对与缺口.md", "01_六章报告_工作稿.md", "02_基准任务表_草稿.md", "02_基准任务表_草稿_full.csv",
         "03_产品任务表_草稿.md", "03_产品任务表_草稿.csv", "04_结论证据索引_草稿.csv"]
out = {
    "stage": 6, "status": "in_progress_materials_missing",
    "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "files": {f: {"bytes": (d / f).stat().st_size, "sha256": hashlib.sha256((d / f).read_bytes()).hexdigest()} for f in files},
    "missing": ["复核单.md (成员三 CsvBench)", "产品复核单.md (成员三 P4)", "06_可视化平台_v2.zip (成员四)", "缺陷清单.md P3 regression (成员五)"],
    "present": {
        "03_v2_sha256": hashlib.sha256((root / "03_正式实验数据_v2.zip").read_bytes()).hexdigest(),
        "p4_sha256": hashlib.sha256((root / "P4_问卷端到端验证.zip").read_bytes()).hexdigest(),
    },
}
(d / "stage6_status.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
rows = list(csv.DictReader(open(d / "04_结论证据索引_草稿.csv", encoding="utf-8-sig")))
print("index rows", len(rows), "cols", list(rows[0].keys()))
print(json.dumps({k: v for k, v in out.items() if k != "files"}, ensure_ascii=False))
