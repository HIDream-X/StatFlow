#!/usr/bin/env python3
"""Reopen P4 zip in a Chinese/space directory, verify hashes, independently verify canonical results, recompute timing medians."""
import gzip, hashlib, json, math, shutil, sys, zipfile
from pathlib import Path

WS = Path(r"D:\StatFlow")
ZIP_PATH = WS / "P4_问卷端到端验证.zip"
REOPEN = Path(r"D:\csvbench_work\p4_reopen\复开 测试目录")
PKG = REOPEN / "P4_问卷端到端验证"


def q7(vals, p):
    s = sorted(vals); n = len(s)
    if n == 1: return float(s[0])
    h = (n - 1) * p; lo = int(math.floor(h)); fr = h - lo
    return float(s[lo] + (fr * (s[lo + 1] - s[lo]) if lo + 1 < n else 0.0))


if REOPEN.exists():
    shutil.rmtree(REOPEN)
REOPEN.mkdir(parents=True)
with zipfile.ZipFile(ZIP_PATH) as z:
    assert z.testzip() is None
    z.extractall(REOPEN)
assert PKG.exists(), PKG

# 1) hashes
sums = {}
for line in (PKG / "hashes" / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
    h, rel = line.split("  ", 1)
    sums[rel] = h
bad = []
for rel, h in sums.items():
    p = PKG / rel
    if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
        bad.append(rel)
assert not bad, bad[:5]

# 2) independent verify canonical results using extracted verifier
sys.path.insert(0, str(PKG / "tools"))
import verify_5_9 as V
inputs = PKG / "inputs"
manifest = json.loads((inputs / "manifest.json").read_text(encoding="utf-8"))
checks_total = 0; errors_total = 0; per_ds = {}
for item in manifest["datasets"]:
    did = item["dataset_id"]
    ref = V.compute_reference(inputs / item["file"], inputs / "ai_survey_dict.json", inputs / "review_log_exclude_0088.jsonl")
    with gzip.open(PKG / "formal" / "product_results" / f"{did}_canonical.json.gz", "rt", encoding="utf-8") as f:
        j = json.load(f)
    n, errs = V.verify_result(j, ref)
    checks_total += n; errors_total += len(errs)
    per_ds[did] = {"checks": n, "errors": len(errs), "flow": {k: j["results"]["sample_flow"][k] for k in ("total", "active", "excluded", "pending_review")},
                   "alpha": j["results"]["reliability_alpha"]["alpha"]}

# 3) recompute formal timing medians from raw_runs.jsonl and compare summary.json
raw = [json.loads(l) for l in (PKG / "formal" / "raw_runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
formal = [r for r in raw if r["run_kind"] == "formal"]
summary = json.loads((PKG / "formal" / "summary.json").read_text(encoding="utf-8"))
max_diff = 0.0; mism = []
for row in summary["rows"]:
    did, path = row["dataset_id"], row["path"]
    rows = [r for r in formal if r["dataset_id"] == did and r["path"] == path and r["ok"]]
    assert len(rows) == 5, (did, path, len(rows))
    for field, key in [("path_wall_ms", "path_first_usable_ms"), ("analyze_wall_ms", "analyze_wall_ms"), ("analyze_internal_ms", "analysis_internal_ms"), ("export_wall_ms", "export_ms")]:
        vals = [r[field] for r in rows if r.get(field) is not None]
        med = q7(vals, 0.5)
        exp = row[key]["median"]
        d = abs(med - exp); max_diff = max(max_diff, d)
        if d > 1e-6:
            mism.append((did, path, key, med, exp))
# also cross path equality
hashes = {}
for r in formal:
    hashes.setdefault(r["dataset_id"], set()).add(r["norm_results_sha256"])
assert all(len(v) == 1 for v in hashes.values())

# 4) budget checks + README/report presence
budget = json.loads((PKG / "formal" / "budget_probes.json").read_text(encoding="utf-8"))
assert len(budget) == 3
b1 = next(b for b in budget if b["tag"] == "budget_1MB_fail")
assert b1["eligible_count"] == 0 and b1["no_candidate"] and b1["rc"] == 0
assert (PKG / "docs" / "阶段5.9_产品正式验证.md").exists() and (PKG / "README_交接说明.md").exists()

result = {
    "reopen_dir": str(PKG), "zip_sha256": hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest(),
    "hash_files_checked": len(sums), "hash_mismatches": 0,
    "canonical_checks_total": checks_total, "canonical_errors_total": errors_total,
    "per_dataset": per_ds, "formal_rows": len(formal), "unique_norm_hash_per_dataset": {k: len(v) for k, v in hashes.items()},
    "median_recompute_max_abs_diff_ms": max_diff, "median_mismatches": mism,
    "budget_probes_checked": 3, "reopen_all_pass": (errors_total == 0 and not mism and max_diff <= 1e-6),
}
(WS / "statflow" / "evidence_5_9" / "p4_reopen_check.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(result, ensure_ascii=False, indent=2))
