"""从原始运行记录复核正式组的有效重复次数和读取时间中位数。"""
import csv
import json
import math
from pathlib import Path
from statistics import median

root = Path(__file__).resolve().parent / "results"
totals = [0, 0, 0]
for path in sorted(root.glob("*/runs.jsonl")):
    with path.open(encoding="utf-8-sig") as source:
        rows = [json.loads(line) for line in source if line.strip()]
    lookup = {r["run_id"]: r for r in rows}
    assert len(rows) == len(lookup), path
    valid = {k for k, r in lookup.items() if r["phase"] == "formal" and r["valid"] and r["status"] == "ok"}
    seen = set()
    checked = 0
    with path.with_name("summary.csv").open(encoding="utf-8-sig", newline="") as source:
        for group in csv.DictReader(source):
            if group["phase"] != "formal":
                continue
            ids = [k for k in group["run_ids"].split("|") if k]
            assert all(k in lookup and lookup[k]["phase"] == "formal" and lookup[k]["dataset_id"] == group["dataset_id"] and lookup[k]["config_id"] == group["config_id"] for k in ids), group
            values = [lookup[k]["elapsed_ms"] for k in ids if k in valid]
            assert len(values) == int(group["n_valid"]), group
            assert not seen.intersection(ids) and len(ids)==len(set(ids)), group
            seen.update(ids)
            if values:
                assert math.isclose(median(values), float(group["elapsed_ms_median"]), abs_tol=0.0001), group
                checked += 1
    assert valid <= seen and checked, path
    totals = [v+w for v,w in zip(totals, (len(rows), len(valid), checked))]
    print(path.parent.name, len(rows), len(valid), checked)
assert totals[:2] == [868, 564], totals
print("记录总数、有效正式记录、中位数复核组数", *totals)
