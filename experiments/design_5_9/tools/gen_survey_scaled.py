#!/usr/bin/env python3
"""Generate 5.9 scaled simulated questionnaires (design-time generator; not the product).

Main distribution reproduces the P1 ai_survey_500 fixture for rows 1..500 (seed
20261221) and extends the same stream to 1000/5000/10000 rows. Beyond row 500,
periodic screening events are added after all RNG draws so the first 500 rows stay
byte-identical to P1 while the event rate stays comparable at larger sizes.

Validation distribution uses a different seed and different weights/rates; it is
kept for validating recommendation conclusions, not for tuning.

Usage:
  python gen_survey_scaled.py --out-dir <dir> --dict-src <ai_survey_dict.json>
"""
import argparse, csv, hashlib, io, json, random
from pathlib import Path

GRADES = ["大一", "大二", "大三", "大四", "研究生"]
GRADE_W = [0.18, 0.24, 0.24, 0.22, 0.12]
TOOLS = ["ChatGPT", "文心一言", "豆包", "Kimi", "其他"]
SUGGESTIONS = [
    "界面清晰，希望增加导出格式",
    "多选题统计口径很方便，谢谢",
    "价格可以再低一些",
    "希望支持离线使用",
    "课程作业很好用",
    "建议增加图表样式",
    "偶尔会卡顿，整体不错",
    "希望能记住上次的分析设置",
    "多选题看个案百分比更直观",
    "问卷导入快一点就更好了",
]
SPECIAL_SUGGESTIONS = {
    7: "<script>alert('x')</script> 希望更好用 & 稳定",
    13: "他说\"不错\", 但价格高",
    21: "第一行\n第二行",
    33: "",
}
HEADER = ["编号", "年级", "常用工具", "使用频率", "依赖程度", "付费意愿", "月付费金额", "建议", "作答时长秒"]


def clip5(x):
    return max(1, min(5, x))


def gen_main(n, seed=20261221):
    rng = random.Random(seed)
    rows = []
    durations_forced = [12, 25, 30, 45, 60, 90, 120, 600]
    neg_rows = {88, 188, 288}
    for i in range(1, n + 1):
        rid = f"{i:04d}"
        grade = rng.choices(GRADES, weights=GRADE_W, k=1)[0]
        z = rng.gauss(0, 1)
        freq = clip5(round(3 + 0.9 * z + rng.gauss(0, 0.5)))
        dep_att = clip5(round(3 + 0.7 * z + rng.gauss(0, 0.8)))
        dep_raw = 6 - dep_att
        pay = clip5(round(3 + 0.8 * z + rng.gauss(0, 0.9)))
        if i in neg_rows:
            pay = 2
        r = rng.random()
        if r < 0.02:
            tools = ""
        elif r < 0.07:
            tools = "无"
        else:
            k = rng.randint(1, 3)
            picked = rng.sample(TOOLS, k)
            tools = "|".join(t for t in TOOLS if t in picked)
        if pay == 1:
            amount = ""
        elif i in neg_rows:
            amount = "-5"
        else:
            amount = str(rng.choices([0, 5, 10, 20, 30, 50, 100], weights=[0.06, 0.1, 0.16, 0.2, 0.18, 0.18, 0.12], k=1)[0])
        if i in SPECIAL_SUGGESTIONS:
            sug = SPECIAL_SUGGESTIONS[i]
        else:
            sug = rng.choice(SUGGESTIONS)
        if i <= 8:
            dur = str(durations_forced[i - 1])
        elif i in (401, 402):
            dur = ""
        else:
            dur = str(rng.randint(35, 900))
        # Extension beyond P1's 500 rows: periodic events, applied after draws.
        if i > 500 and i % 100 == 88 and pay != 1:
            pay = 2
            amount = "-5"
        if i > 500 and i % 200 == 1:
            dur = "12"
        rows.append([rid, grade, tools, freq, dep_raw, pay, amount, sug, dur])
    return rows


def gen_validation(n, seed=20261222):
    rng = random.Random(seed)
    rows = []
    vgrade_w = [0.05, 0.10, 0.20, 0.30, 0.35]
    dur_forced = [20, 28, 35, 50, 75, 110, 150, 480]
    for i in range(1, n + 1):
        rid = f"{i:04d}"
        grade = rng.choices(GRADES, weights=vgrade_w, k=1)[0]
        z = rng.gauss(-0.2, 1.0)
        freq = clip5(round(2.6 + 0.8 * z + rng.gauss(0, 0.6)))
        dep_att = clip5(round(2.8 + 0.6 * z + rng.gauss(0, 0.9)))
        dep_raw = 6 - dep_att
        pay = clip5(round(2.3 + 0.9 * z + rng.gauss(0, 1.0)))
        r = rng.random()
        if r < 0.04:
            tools = ""
        elif r < 0.12:
            tools = "无"
        else:
            k = rng.randint(1, 4)
            picked = rng.sample(TOOLS, k)
            tools = "|".join(t for t in TOOLS if t in picked)
        if pay == 1:
            amount = ""
        else:
            amount = str(rng.choices([0, 5, 10, 20, 30, 50, 100], weights=[0.18, 0.20, 0.20, 0.16, 0.12, 0.09, 0.05], k=1)[0])
        if i in SPECIAL_SUGGESTIONS:
            sug = SPECIAL_SUGGESTIONS[i]
        else:
            sug = rng.choice(SUGGESTIONS)
        if i <= 8:
            dur = str(dur_forced[i - 1])
        elif i in (501, 502):
            dur = ""
        else:
            dur = str(rng.randint(25, 1200))
        # Validation-only events: negative amounts every 150 rows, short durations every 250.
        if i % 150 == 37 and pay != 1:
            pay = 2
            amount = "-5"
        if i % 250 == 19:
            dur = "15"
        # Validation-only item missingness (ordinal items), no extra RNG draws.
        if i % 251 == 17:
            freq = ""
        if i % 307 == 23:
            dep_raw = ""
        rows.append([rid, grade, tools, freq, dep_raw, pay, amount, sug, dur])
    return rows


def write_csv(path, rows):
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(HEADER)
    w.writerows(rows)
    data = s.getvalue().encode("utf-8")
    Path(path).write_bytes(data)
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--dict-src", required=True)
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dict_bytes = Path(args.dict_src).read_bytes()
    dict_dst = out / "ai_survey_dict.json"
    dict_dst.write_bytes(dict_bytes)
    dict_sha = hashlib.sha256(dict_bytes).hexdigest()
    manifest = {
        "design": "StatFlow 5.9 product validation datasets (v1)",
        "dictionary": {"file": "ai_survey_dict.json", "sha256": dict_sha, "size_bytes": len(dict_bytes),
                       "source": "statflow/p1/fixtures/simulated/ai_survey_dict.json",
                       "dictionary_version": "ai-survey-500-dict-v1"},
        "dictionary_note": "Same dictionary bytes used for every size/distribution; no dictionary changes.",
        "review_log": {"file": "review_log_exclude_0088.jsonl", "content": "{\"action\":\"exclude\",\"record_id\":\"0088\"}\\n",
                       "note": "Fixed review log for every dataset/path; record 0088 exists in all datasets."},
        "datasets": [],
    }
    plan = [("main", 500, 20261221), ("main", 1000, 20261221), ("main", 5000, 20261221), ("main", 10000, 20261221),
            ("validation", 500, 20261222), ("validation", 1000, 20261222), ("validation", 5000, 20261222),
            ("validation", 10000, 20261222)]
    for dist, n, seed in plan:
        rows = gen_main(n, seed) if dist == "main" else gen_validation(n, seed)
        name = f"survey_{dist}_{n}.csv"
        data = write_csv(out / name, rows)
        entry = {
            "dataset_id": f"survey_{dist}_{n}", "distribution": dist, "rows": len(rows),
            "columns": len(HEADER), "header": HEADER, "seed": seed, "file": name,
            "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "first_record_id": rows[0][0], "last_record_id": rows[-1][0],
            "has_record_0088": any(r[0] == "0088" for r in rows),
            "pending_hits_expected": {
                "short_time_rows": sum(1 for r in rows if r[8] != "" and int(r[8]) < 30),
                "negative_amount_rows": sum(1 for r in rows if r[6] != "" and int(r[6]) < 0),
            },
            "regenerate": f"python gen_survey_scaled.py --out-dir <dir> --dict-src <ai_survey_dict.json>",
        }
        manifest["datasets"].append(entry)
        print(json.dumps({k: entry[k] for k in ("dataset_id", "seed", "size_bytes", "sha256")}, ensure_ascii=False))
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out / "review_log_exclude_0088.jsonl").write_bytes(b'{"action":"exclude","record_id":"0088"}\n')


if __name__ == "__main__":
    main()
