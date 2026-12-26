#!/usr/bin/env python3
"""Golden comparison for StatFlowCli.exe `preview` against P1 expected_results / expected_events.

Runs the product in a fresh copy of the P1 fixture tree (so --out paths and relative input paths match
the frozen goldens exactly). Ignores generated_at_utc / timestamp_utc (per interface spec) and checks
producer = {name: StatFlowCli, role: product}; every other field must match exactly.
"""
import argparse
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

CASES = [
    "preview_success",
    "preview_plain_success",
    "preview_bom_success",
    "preview_scope_limit",
    "preview_duplicate_warning",
    "preview_empty",
    "preview_failure_unclosed_quote",
    "preview_failure_ragged_row",
    "preview_failure_empty_file",
]
IGNORED_TOP = {"generated_at_utc", "producer"}
IGNORED_EVENT = {"timestamp_utc"}


def diff_json(expected, actual, path=""):
    """Strict structural diff; ints and floats treated as distinct types."""
    errs = []
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [f"{path}: expected object, got {type(actual).__name__}"]
        ek, ak = list(expected.keys()), list(actual.keys())
        if ek != ak:
            missing = [k for k in ek if k not in ak]
            extra = [k for k in ak if k not in ek]
            errs.append(f"{path}: key mismatch missing={missing} extra={extra} order_equal={ek == ak}")
        for k in ek:
            if k in ak:
                errs += diff_json(expected[k], actual[k], f"{path}.{k}")
        return errs
    if isinstance(expected, list):
        if not isinstance(actual, list):
            return [f"{path}: expected array, got {type(actual).__name__}"]
        if len(expected) != len(actual):
            errs.append(f"{path}: array length {len(actual)} != {len(expected)}")
        for i, (e, a) in enumerate(zip(expected, actual)):
            errs += diff_json(e, a, f"{path}[{i}]")
        return errs
    if isinstance(expected, bool) or isinstance(actual, bool):
        if expected is not actual:
            errs.append(f"{path}: {actual!r} != {expected!r}")
        return errs
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if isinstance(expected, int) != isinstance(actual, int) or expected != actual:
            errs.append(f"{path}: {actual!r} != {expected!r}")
        return errs
    if expected != actual:
        errs.append(f"{path}: {actual!r} != {expected!r}")
    return errs


def strip_time(obj):
    o = copy.deepcopy(obj)
    if isinstance(o, dict):
        for k in IGNORED_TOP:
            o.pop(k, None)
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--p1", required=True, help="P1 package root (fixtures, expected_results, expected_events)")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--out", required=True, help="report JSON path")
    args = ap.parse_args()

    p1 = Path(args.p1).resolve()
    work = Path(args.workdir).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for sub in ("fixtures", "expected_results", "expected_events"):
        shutil.copytree(p1 / sub, work / sub)

    report = {"exe": Path(args.exe).name, "p1": "statflow/p1", "ignored_fields":
              ["generated_at_utc", "timestamp_utc"], "producer_checked": "name=StatFlowCli, role=product",
              "cases": [], "errors": [], "passed": False}
    for name in CASES:
        golden_path = p1 / "expected_results" / f"{name}.json"
        golden = json.loads(golden_path.read_text(encoding="utf-8"))
        request_id = golden["request_id"]
        max_records = golden["request"]["max_records"]
        input_rel = golden["request"]["input"]
        out_rel = f"expected_results/{name}.json"
        cmd = [str(Path(args.exe).resolve()), "preview", "--input", input_rel, "--out", out_rel,
               "--max-records", str(max_records), "--request-id", request_id]
        proc = subprocess.run(cmd, cwd=str(work), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stdout_text = proc.stdout.decode("utf-8", errors="replace")
        stderr_text = proc.stderr.decode("utf-8", errors="replace")
        case_errs = []
        produced_path = work / out_rel
        produced = None
        if not produced_path.exists():
            case_errs.append("result file not written")
        else:
            produced = json.loads(produced_path.read_text(encoding="utf-8"))
        exp_status = golden["status"]
        exp_exit = {"ok": 0, "failed": 4, "unsupported": 5}.get(exp_status, 4)
        # expected exit codes for specific failure codes
        if exp_status == "failed":
            exp_exit = {"E_EMPTY_INPUT": 4, "E_COLUMN_COUNT": 4, "E_UNCLOSED_QUOTE": 4, "E_IO_READ": 3}.get(
                golden["error"]["code"], 4)
        if proc.returncode != exp_exit:
            case_errs.append(f"exit code {proc.returncode} != {exp_exit}; stderr={stderr_text[:200]}")
        if produced is not None:
            prod_meta = produced.get("producer", {})
            if prod_meta.get("name") != "StatFlowCli" or prod_meta.get("role") != "product":
                case_errs.append(f"producer not product: {prod_meta}")
            case_errs += diff_json(strip_time(golden), strip_time(produced))
        # events
        events = [json.loads(l) for l in stdout_text.splitlines() if l.strip()]
        ev_expected_path = p1 / "expected_events" / f"{name}.jsonl"
        exp_events = [json.loads(l) for l in ev_expected_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        if len(events) != len(exp_events):
            case_errs.append(f"events count {len(events)} != {len(exp_events)}")
        for i, (e, a) in enumerate(zip(exp_events, events)):
            if list(e.keys()) != list(a.keys()):
                case_errs.append(f"event[{i}] key set/order mismatch: {list(a.keys())}")
            for k in e:
                if k == "timestamp_utc":
                    continue
                if e.get(k) != a.get(k):
                    case_errs.append(f"event[{i}].{k}: {a.get(k)!r} != {e.get(k)!r}")
        report["cases"].append({"case": name, "exit_code": proc.returncode, "expected_exit": exp_exit,
                                "errors": case_errs, "pass": not case_errs})
        if case_errs:
            report["errors"].append(name)
    report["passed"] = not report["errors"]
    report["summary"] = f"{sum(1 for c in report['cases'] if c['pass'])}/{len(report['cases'])} cases PASS, " \
                        f"{len(report['errors'])} failed"
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report["summary"])
    for c in report["cases"]:
        if not c["pass"]:
            print("FAIL", c["case"], c["errors"][:6])
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
