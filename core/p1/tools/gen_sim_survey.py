#!/usr/bin/env python3
"""Generate the P1 simulated questionnaire (500 records, fixed seed) and its manifest.

Reference fixture generator only (not the product). Usage:
  python tools/gen_sim_survey.py --out fixtures/simulated/ai_survey_500.csv \
      --dict fixtures/simulated/ai_survey_dict.json --manifest fixtures/simulated/sim_manifest.json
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


def clip5(x):
    return max(1, min(5, x))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--dict", required=True)
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()
    rng = random.Random(20261221)
    header = ["编号", "年级", "常用工具", "使用频率", "依赖程度", "付费意愿", "月付费金额", "建议", "作答时长秒"]
    rows = []
    durations_forced = [12, 25, 30, 45, 60, 90, 120, 600]
    neg_rows = {88, 188, 288}
    for i in range(1, 501):
        rid = f"{i:04d}"  # leading zeros preserved
        grade = rng.choices(GRADES, weights=GRADE_W, k=1)[0]
        z = rng.gauss(0, 1)
        freq = clip5(round(3 + 0.9 * z + rng.gauss(0, 0.5)))
        dep_att = clip5(round(3 + 0.7 * z + rng.gauss(0, 0.8)))
        dep_raw = 6 - dep_att
        pay = clip5(round(3 + 0.8 * z + rng.gauss(0, 0.9)))
        if i in neg_rows:
            pay = 2
        # multi-select
        r = rng.random()
        if r < 0.02:
            tools = ""
        elif r < 0.07:
            tools = "无"
        else:
            k = rng.randint(1, 3)
            picked = rng.sample(TOOLS, k)
            tools = "|".join(t for t in TOOLS if t in picked)
        # skip rule: pay == 1 -> amount blank
        if pay == 1:
            amount = ""
        elif i in neg_rows:
            amount = "-5"
        else:
            amount = str(rng.choices([0, 5, 10, 20, 30, 50, 100], weights=[0.06, 0.1, 0.16, 0.2, 0.18, 0.18, 0.12], k=1)[0])
        # suggestion
        if i in SPECIAL_SUGGESTIONS:
            sug = SPECIAL_SUGGESTIONS[i]
        else:
            sug = rng.choice(SUGGESTIONS)
        # duration
        if i <= 8:
            dur = str(durations_forced[i - 1])
        elif i in (401, 402):
            dur = ""  # missing duration -> rule not applicable
        else:
            dur = str(rng.randint(35, 900))
        rows.append([rid, grade, tools, freq, dep_raw, pay, amount, sug, dur])

    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    s = io.StringIO()
    w = csv.writer(s, lineterminator="\n")
    w.writerow(header); w.writerows(rows)
    data = s.getvalue().encode("utf-8")
    out.write_bytes(data)

    # expected counts (derived from generated rows)
    by_id = {r[0]: r for r in rows}
    skip_met = sum(1 for r in rows if str(r[5]) == "1" and r[6] == "")
    skip_viol = sum(1 for r in rows if str(r[5]) == "1" and r[6] != "")
    time_hits = [r[0] for r in rows if r[8] != "" and int(r[8]) < 30]
    neg_hits = [r[0] for r in rows if r[6] != "" and int(r[6]) < 0]
    pending = sorted(set(time_hits + neg_hits))
    zero_amt = sum(1 for r in rows if r[6] == "0")
    state_amount = {"answered": sum(1 for r in rows if r[6] != ""), "skipped": skip_met,
                    "missing": sum(1 for r in rows if r[6] == "" and str(r[5]) != "1"), "zero_within_answered": zero_amt}
    manifest = {
        "schema_version": "statflow-v1", "dataset_id": "ai_survey_500",
        "file": "ai_survey_500.csv", "file_size_bytes": len(data),
        "file_sha256": hashlib.sha256(data).hexdigest(), "rows": len(rows), "columns": len(header),
        "column_names": header, "generator": "tools/gen_sim_survey.py", "seed": 20261221,
        "dictionary": "ai_survey_dict.json",
        "dictionary_sha256": hashlib.sha256(Path(args.dict).read_bytes()).hexdigest(),
        "expected": {
            "rows": len(rows), "columns": len(header),
            "leading_zero_ids_preserved": all(len(r[0]) == 4 and r[0].startswith("0") for r in rows if int(r[0]) < 100),
            "screening_rule_hits": {"R_TIME_SHORT": len(time_hits), "R_AMOUNT_NEG": len(neg_hits),
                                    "distinct_pending": len(pending)},
            "screening_hit_ids_sample": pending,
            "skip_rule": {"rule_id": "SK_PAY_AMOUNT", "met_rows": skip_met, "violations": skip_viol,
                          "expected_state_col07_when_met": "skipped"},
            "amount_value_states": state_amount,
            "special_suggestion_rows": {"rec_000007": "html_tag_text", "rec_000013": "quoted_text",
                                        "rec_000021": "embedded_newline", "rec_000033": "blank_text"},
            "note": "模拟数据仅用于功能/性能验证，不得推断真实市场；空白时长(2条)不触发阈值规则",
        },
        "regenerate_command": "python tools/gen_sim_survey.py --out fixtures/simulated/ai_survey_500.csv --dict fixtures/simulated/ai_survey_dict.json --manifest fixtures/simulated/sim_manifest.json",
    }
    Path(args.manifest).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"rows": len(rows), "bytes": len(data), "sha256": manifest["file_sha256"],
                      "skip_met": skip_met, "time_hits": len(time_hits), "neg_hits": len(neg_hits)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
