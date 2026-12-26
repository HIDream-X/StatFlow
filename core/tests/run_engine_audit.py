#!/usr/bin/env python3
"""Stage 5.7a engine reading audit for StatFlowCli.exe.

Runs the real product CLI against the frozen P1 fixtures (plus a same-length tampered copy and a
Chinese/space path copy), and checks for each of the six engines A..F:
  - first / last logical record, record count, raw field equality against the frozen reference parser
  - canonical content digest + per-column digest
  - engine-specific call evidence (real parse path; child process for D/E/F)
  - complex-format refusal for engine A (E_ENGINE_UNSUPPORTED, exit 5, first offending record/column)
  - trial (estimate) behaviour, list-engines availability, invalid inputs, crash and cancel paths

All paths recorded inside evidence JSON are workspace-relative (no machine absolute paths).
Evidence (JSON results, events, record streams, audit report) is written to --evidence-dir.
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path


def load_ref_tools(p1: Path):
    sys.path.insert(0, str(p1 / "tools"))
    import statflow_ref  # noqa: E402
    return statflow_ref


def ref_records(ref, path: Path):
    raw = path.read_bytes()
    bom = raw[:3] == b"\xef\xbb\xbf"
    text = (raw[3:] if bom else raw).decode("utf-8")
    pos = 0
    rows = []
    while pos < len(text):
        fields, pos, _ = ref.parse_next_record(text, pos)
        if fields is None:
            break
        rows.append(list(fields))
    if not rows:
        raise RuntimeError(f"no header in {path}")
    return rows[0], rows[1:]


def frame_row(h, fields):
    h.update(struct.pack("<Q", len(fields)))
    for f in fields:
        b = f.encode("utf-8")
        h.update(struct.pack("<Q", len(b)))
        h.update(b)


def content_digest(header, rows):
    h = hashlib.sha256()
    frame_row(h, header)
    for r in rows:
        frame_row(h, r)
    return h.hexdigest()


def column_digests(rows, ncols):
    out = []
    for j in range(ncols):
        h = hashlib.sha256()
        non = 0
        distinct = set()
        for r in rows:
            v = r[j]
            b = v.encode("utf-8")
            h.update(struct.pack("<Q", len(b)))
            h.update(b)
            if v != "":
                non += 1
                distinct.add(v)
        out.append((h.hexdigest(), non, len(distinct)))
    return out


class Audit:
    def __init__(self, exe: Path, ws: Path, p1: Path, evdir: Path, workdir: Path):
        self.exe = exe
        self.ws = ws
        self.p1 = p1
        self.evdir = evdir
        self.workdir = workdir
        self.p1rel = p1.relative_to(ws).as_posix()
        self.evrel = evdir.relative_to(ws).as_posix()
        self.errors = []
        self.checks = 0
        self.tables = {}
        self.ref = load_ref_tools(p1)
        for sub in ("read_records", "records", "trial", "events", "list_engines"):
            (evdir / sub).mkdir(parents=True, exist_ok=True)

    def rel(self, p: Path) -> str:
        return p.relative_to(self.ws).as_posix()

    def out_rel(self, sub: str, name: str) -> str:
        return f"{self.evrel}/{sub}/{name}"

    def check(self, cond, msg):
        self.checks += 1
        if not cond:
            self.errors.append(msg)
            print("CHECK FAILED:", msg)
        return bool(cond)

    def run(self, args, cwd=None, env=None, timeout=120):
        e = os.environ.copy()
        e.pop("STATFLOW_TEST_CANCEL_AFTER_RECORDS", None)
        e.pop("STATFLOW_PYTHON_WORKER", None)
        e.pop("STATFLOW_PYTHON", None)
        if env:
            e.update(env)
        # Absolute exe path: Python on Windows resolves a relative executable against the
        # parent process cwd, not the child cwd, so relative paths break for unicode/space dirs.
        r = subprocess.run([str(self.exe)] + args, cwd=str(cwd or self.ws), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=e, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", errors="replace"), r.stderr.decode("utf-8", errors="replace")

    @staticmethod
    def parse_events(stdout):
        return [json.loads(l) for l in stdout.splitlines() if l.strip()]

    def read_records(self, tag, input_rel, engine, config=None, max_records=None, records_out=None,
                     env=None, extra=None):
        out_rel = self.out_rel("read_records", f"{tag}.json")
        cmd = ["read-records", "--input", input_rel, "--engine", engine, "--out", out_rel,
               "--request-id", f"audit_{tag}"]
        if config:
            cmd += ["--config-id", config]
        if max_records:
            cmd += ["--max-records", str(max_records)]
        if records_out:
            cmd += ["--records-out", records_out]
        if extra:
            cmd += extra
        rc, out, err = self.run(cmd)
        (self.evdir / "events" / f"{tag}.events.jsonl").write_text(out, encoding="utf-8")
        p = self.ws / out_rel
        res = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        return rc, res, self.parse_events(out), err

    @staticmethod
    def rec_view(rec):
        if rec is None:
            return None
        return (rec["record_id"], rec["logical_index"], [f["raw"] for f in rec["fields"]],
                [f["column_id"] for f in rec["fields"]], [f["is_empty"] for f in rec["fields"]],
                [f["name"] for f in rec["fields"]])

    def audit_engine_records(self, tag, input_rel, engine, header, rows, config=None, f_chunks=None):
        records_rel = self.out_rel("records", f"{tag}.jsonl")
        rc, res, events, err = self.read_records(tag, input_rel, engine, config=config, records_out=records_rel)
        self.check(rc == 0, f"{tag}: exit {rc} != 0 (stderr={err[:160]})")
        if not res:
            return
        self.check(res.get("status") == "ok" and res.get("ok") is True, f"{tag}: status not ok")
        self.check(res.get("record_count") == len(rows), f"{tag}: record_count {res.get('record_count')} != {len(rows)}")
        self.check(res.get("scan_complete") is True, f"{tag}: scan_complete not true")
        hdr = res.get("header", {})
        self.check([c["name"] for c in hdr.get("columns", [])] == header, f"{tag}: header names mismatch")
        exp_ids = [f"col{i:02d}" for i in range(1, len(header) + 1)]
        self.check([c["column_id"] for c in hdr.get("columns", [])] == exp_ids, f"{tag}: column ids not col01..")
        stream_path = self.ws / records_rel
        if not stream_path.exists():
            self.check(False, f"{tag}: records stream file missing")
            return
        got_rows = [json.loads(l)["fields"] for l in stream_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.check(got_rows == rows, f"{tag}: record stream differs from reference")
        if rows:
            exp_first = ("rec_000001", 1, rows[0], exp_ids, [v == "" for v in rows[0]], header)
            exp_last = (f"rec_{len(rows):06d}", len(rows), rows[-1], exp_ids, [v == "" for v in rows[-1]], header)
            self.check(self.rec_view(res.get("first_record")) == exp_first, f"{tag}: first_record mismatch")
            self.check(self.rec_view(res.get("last_record")) == exp_last, f"{tag}: last_record mismatch")
        else:
            self.check(res.get("first_record") is None and res.get("last_record") is None, f"{tag}: empty input first/last not null")
        dg = res.get("digest", {})
        self.check(dg.get("content_sha256") == content_digest(header, rows), f"{tag}: content digest mismatch")
        exp_cols = column_digests(rows, len(header))
        got_cols = [dg.get("column_digests", {}).get(cid, {}) for cid in exp_ids]
        self.check([c.get("sha256") for c in got_cols] == [c[0] for c in exp_cols], f"{tag}: column digest sha mismatch")
        self.check([c.get("non_empty") for c in got_cols] == [c[1] for c in exp_cols], f"{tag}: column non_empty mismatch")
        self.check([c.get("distinct_non_empty") for c in got_cols] == [c[2] for c in exp_cols], f"{tag}: column distinct mismatch")
        self.check_events_basic(tag, events, "read-records", "completed", "ok", 0)
        ev = res.get("call_evidence", {})
        self.check_engine_evidence(tag, engine, ev, config, f_chunks)
        # all recorded paths must be workspace-relative (no drive letters / absolute paths)
        text = json.dumps(res, ensure_ascii=False)
        self.check("D:\\\\" not in text and "D:/" not in text and "C:\\\\" not in text, f"{tag}: evidence contains absolute path")
        self.tables[tag] = {
            "dataset": input_rel, "engine": engine, "config_id": res.get("engine", {}).get("config_id"),
            "mode": res.get("engine", {}).get("mode"), "record_count": res.get("record_count"),
            "first_record_raw": rows[0] if rows else None, "last_record_raw": rows[-1] if rows else None,
            "content_sha256": dg.get("content_sha256"),
            "column_digests": {cid: got_cols[i] for i, cid in enumerate(exp_ids)},
            "call_evidence": ev,
        }

    def check_events_basic(self, tag, events, operation, last_event, status=None, exit_code=None):
        keys = ["schema_version", "operation", "request_id", "sequence", "timestamp_utc", "event", "stage",
                "message", "engine_id", "config_id", "records_processed", "records_total", "status",
                "exit_code", "error_code", "valid", "result_file", "warning_code"]
        self.check(len(events) >= 2, f"{tag}: expected >=2 events, got {len(events)}")
        for i, e in enumerate(events):
            self.check(list(e.keys()) == keys, f"{tag}: event[{i}] keys/order mismatch")
            self.check(e.get("sequence") == i + 1, f"{tag}: event[{i}] sequence != {i+1}")
            self.check(e.get("operation") == operation, f"{tag}: event[{i}] operation mismatch")
            self.check(e.get("schema_version") == "statflow-v1", f"{tag}: event schema mismatch")
            self.check("D:\\\\" not in json.dumps(e, ensure_ascii=False), f"{tag}: event[{i}] contains absolute path")
        if events:
            self.check(events[0]["event"] == "started", f"{tag}: first event not started")
            self.check(events[-1]["event"] == last_event, f"{tag}: last event {events[-1]['event']} != {last_event}")
            if status is not None:
                self.check(events[-1]["status"] == status, f"{tag}: last event status {events[-1]['status']} != {status}")
            if exit_code is not None:
                self.check(events[-1]["exit_code"] == exit_code, f"{tag}: last event exit_code {events[-1]['exit_code']} != {exit_code}")

    def check_engine_evidence(self, tag, engine, ev, config, f_chunks=None):
        if engine == "A":
            self.check(ev.get("process_mode") == "in_process", f"{tag}: A process_mode")
            self.check("native" in ev.get("path", ""), f"{tag}: A path evidence")
            self.check(ev.get("supports_quoted_fields") is False, f"{tag}: A should not claim quoted support")
        elif engine in ("B", "C"):
            self.check(ev.get("process_mode") == "in_process", f"{tag}: {engine} process_mode")
            self.check(ev.get("library") == "vincentlaucsb/csv-parser" and ev.get("library_version") == "5.10.1",
                       f"{tag}: csv-parser library evidence")
            if engine == "B":
                self.check(ev.get("threading_requested") is False and ev.get("library_threading_enabled") is False,
                           f"{tag}: B must be sync (threading=false)")
                self.check(ev.get("library_parse_worker_count") == 1, f"{tag}: B parse_worker_count != 1")
            else:
                self.check(ev.get("threading_requested") is True and ev.get("library_threading_enabled") is True,
                           f"{tag}: C must enable threading")
                want_threads = 4 if (config and config.startswith("C_par4")) else 2
                want_chunk = 20000000
                if config:
                    mid = config.split("_")[1]  # parN
                    want_threads = int(mid[3:])
                    want_chunk = int(config.split("_buf")[1].split("m_")[0]) * 1000000
                self.check(ev.get("threads_requested") == want_threads, f"{tag}: C threads_requested {ev.get('threads_requested')} != {want_threads}")
                self.check(ev.get("chunk_size_config_bytes") == want_chunk, f"{tag}: C chunk config {ev.get('chunk_size_config_bytes')}")
                self.check(ev.get("library_chunk_size") == want_chunk, f"{tag}: C library chunk_size {ev.get('library_chunk_size')}")
                self.check(ev.get("library_parse_worker_count") == want_threads, f"{tag}: C library worker count {ev.get('library_parse_worker_count')}")
        else:
            self.check(ev.get("process_mode") == "child_process", f"{tag}: {engine} must be child_process")
            self.check(isinstance(ev.get("child_pid"), int) and ev.get("child_pid") > 0, f"{tag}: child_pid missing")
            self.check(ev.get("child_pid") != ev.get("parent_pid"), f"{tag}: child_pid == parent_pid")
            self.check(ev.get("batches_received", 0) >= 1, f"{tag}: no batches received from worker")
            self.check(ev.get("child_exit_code") == 0, f"{tag}: child exit code != 0")
            self.check(ev.get("worker_stderr_log_bytes", 0) > 0, f"{tag}: worker stderr log empty (logs must be separate)")
            impl = ev.get("worker_impl", {})
            self.check(str(impl.get("engine")) == engine, f"{tag}: worker impl engine mismatch")
            if engine == "D":
                self.check("csv" in str(impl.get("library", "")).lower(), f"{tag}: D impl library")
            else:
                self.check(impl.get("library") == "pandas" and impl.get("pandas") == "3.0.1", f"{tag}: pandas impl evidence")
                rc_kw = impl.get("read_csv", {})
                self.check(rc_kw.get("dtype") == "str" and rc_kw.get("keep_default_na") is False,
                           f"{tag}: pandas raw-text read kwargs evidence")
            if engine == "F":
                want = f_chunks if f_chunks else 50000
                self.check(ev.get("chunk_rows") == want, f"{tag}: F chunk_rows evidence {ev.get('chunk_rows')} != {want}")
                self.check(ev.get("chunks_seen", 0) >= 1, f"{tag}: F chunks_seen < 1")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--ws", required=True, help="workspace root")
    ap.add_argument("--p1", required=True)
    ap.add_argument("--workdir", required=True, help="scratch dir outside the deliverable tree")
    ap.add_argument("--evidence-dir", required=True)
    args = ap.parse_args()
    exe = Path(args.exe).resolve()
    ws = Path(args.ws).resolve()
    p1 = Path(args.p1).resolve()
    work = Path(args.workdir).resolve()
    evdir = Path(args.evidence_dir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    audit = Audit(exe, ws, p1, evdir, work)

    plain = p1 / "fixtures/acceptance/acceptance_plain.csv"
    acc = p1 / "fixtures/acceptance/acceptance.csv"
    bom = p1 / "fixtures/acceptance/acceptance_bom.csv"
    sim = p1 / "fixtures/simulated/ai_survey_500.csv"
    hdr_only = p1 / "fixtures/empty/header_only.csv"
    empty_file = p1 / "fixtures/invalid/empty_file.csv"
    unclosed = p1 / "fixtures/invalid/unclosed_quote.csv"
    ragged = p1 / "fixtures/invalid/ragged_row.csv"
    dup = p1 / "fixtures/boundaries/duplicate_columns.csv"
    R = audit.rel

    # ---------------- A. list-engines ----------------
    rc, out, err = audit.run(["list-engines", "--out", audit.out_rel("list_engines", "no_input.json"), "--request-id", "audit_list_none"])
    j = json.loads((evdir / "list_engines/no_input.json").read_text(encoding="utf-8"))
    (evdir / "events/list_engines_none.events.jsonl").write_text(out, encoding="utf-8")
    audit.check(rc == 0 and j["status"] == "ok", "list-engines no input failed")
    audit.check([e["engine_id"] for e in j["engines"]] == ["A", "B", "C", "D", "E", "F"], "engine ids order")
    audit.check(j.get("availability") is None and j.get("input") is None, "list-engines no input should have null availability/input")
    modes = {e["engine_id"]: (e["default_config_id"], e["mode"]) for e in j["engines"]}
    audit.check(modes["C"] == ("C_par2_buf20m_csvparser_v5.10.1", "parallel_fixed"), f"C default config/mode {modes['C']}")
    audit.check(modes["E"] == ("E_pandas3.0.1_full_v2", "pandas_full"), f"E default {modes['E']}")
    audit.check(modes["F"] == ("F_pandas3.0.1_c50000_v2", "pandas_chunk"), f"F default {modes['F']}")
    audit.check_events_basic("list-engines-no-input", audit.parse_events(out), "list-engines", "completed", "ok", 0)

    list_summary = {}
    for tag, path in (("acceptance", acc), ("plain", plain), ("bom", bom)):
        rc, out, err = audit.run(["list-engines", "--input", R(path), "--out", audit.out_rel("list_engines", f"{tag}.json"),
                                  "--request-id", f"audit_list_{tag}"])
        j = json.loads((evdir / f"list_engines/{tag}.json").read_text(encoding="utf-8"))
        (evdir / "events" / f"list_engines_{tag}.events.jsonl").write_text(out, encoding="utf-8")
        audit.check(rc == 0 and j["status"] == "ok", f"list-engines {tag} rc={rc}")
        av = j["availability"]
        audit.check(j["input"]["file_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest(), f"list-engines {tag} sha")
        list_summary[tag] = av
        if tag == "plain":
            audit.check(all(av[e]["available"] is True for e in "ABCDEF"), "plain: all engines should be available")
            audit.check(j["request"]["input_kind"] == "plain_no_quoted_fields", f"plain input_kind {j['request']['input_kind']}")
        elif tag == "acceptance":
            contract = json.loads((p1 / "expected_results/contracts/list_engines_acceptance.json").read_text(encoding="utf-8"))
            ca = contract["availability"]
            for e in "ABCDEF":
                for k in ("available", "status", "reason_code", "reason"):
                    audit.check(av[e].get(k) == ca[e].get(k), f"list-engines acceptance A[{e}].{k}: {av[e].get(k)!r} != {ca[e].get(k)!r}")
            audit.check(av["A"].get("first_offending_record_id") == "rec_000002", "acceptance A first_offending_record_id")
            audit.check(av["A"].get("first_offending_column_id") == "col08", "acceptance A first_offending_column_id")
            audit.check(all(av[e]["available"] is True for e in "BCDEF"), "acceptance B-F available")
        else:
            audit.check(av["A"]["available"] is False and av["A"]["status"] == "unsupported"
                        and av["A"]["reason_code"] == "E_ENGINE_UNSUPPORTED", "bom: A should be unsupported")
            audit.check(all(av[e]["available"] is True for e in "BCDEF"), "bom: B-F available")
            audit.check(j["request"]["input_kind"] == "utf8_bom", f"bom input_kind {j['request']['input_kind']}")
            audit.check("BOM" in (av["A"].get("reason") or ""), "bom: A reason should mention BOM")
    (evdir / "list_engines_summary.json").write_text(json.dumps(list_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------------- B. read-records matrix ----------------
    datasets = {"plain": plain, "acceptance": acc, "sim500": sim}
    for ds, path in datasets.items():
        header, rows = ref_records(audit.ref, path)
        for eng in "ABCDEF":
            tag = f"{ds}_{eng}"
            if (ds == "acceptance" and eng == "A") or (ds == "sim500" and eng == "A"):
                rc, res, events, err = audit.read_records(tag, R(path), "A")
                audit.check(rc == 5, f"{tag}: exit {rc} != 5")
                if res:
                    audit.check(res["status"] == "unsupported" and res["ok"] is False and res.get("supported") is False,
                                f"{tag}: status not unsupported")
                    e = res["error"]
                    audit.check(e["code"] == "E_ENGINE_UNSUPPORTED", f"{tag}: error code {e['code']}")
                    audit.check(e["details"].get("reason") == "quoted_or_multiline_field", f"{tag}: reason")
                    if ds == "acceptance":
                        audit.check(e["details"].get("first_offending_record_id") == "rec_000002", f"{tag}: offending record")
                        audit.check(e["details"].get("first_offending_column_id") == "col08", f"{tag}: offending column")
                    else:
                        rid = e["details"].get("first_offending_record_id")
                        cid = e["details"].get("first_offending_column_id")
                        audit.check(isinstance(rid, str) and rid.startswith("rec_") and isinstance(cid, str) and cid.startswith("col"),
                                    f"{tag}: offending locator missing ({rid},{cid})")
                    audit.check(e["details"].get("alternatives") == ["B", "C", "D", "E", "F"], f"{tag}: alternatives")
                audit.check(events and events[-1]["event"] == "completed" and events[-1]["status"] == "unsupported"
                            and events[-1]["exit_code"] == 5 and events[-1]["error_code"] == "E_ENGINE_UNSUPPORTED",
                            f"{tag}: unsupported terminal event")
                audit.check_events_basic(tag, events, "read-records", "completed", "unsupported", 5)
                audit.tables[tag] = {"dataset": R(path), "engine": "A", "status": "unsupported",
                                     "error": res["error"] if res else None,
                                     "events": [x["event"] for x in events]}
            else:
                audit.audit_engine_records(tag, R(path), eng, header, rows)
    header, rows = ref_records(audit.ref, acc)
    audit.audit_engine_records("acceptance_F_c2v2", R(acc), "F", header, rows, config="F_pandas3.0.1_c2_v2", f_chunks=2)
    header_p, rows_p = ref_records(audit.ref, plain)
    audit.audit_engine_records("plain_F_c2v2", R(plain), "F", header_p, rows_p, config="F_pandas3.0.1_c2_v2", f_chunks=2)
    audit.audit_engine_records("acceptance_C_par4", R(acc), "C", header, rows, config="C_par4_buf20m_csvparser_v5.10.1")

    # header-only input: 0 records, schema still read, no error
    for eng in "ABCDEF":
        tag = f"header_only_{eng}"
        rc, res, events, err = audit.read_records(tag, R(hdr_only), eng)
        ok = rc == 0 and res and res["status"] == "ok"
        audit.check(ok, f"{tag}: header-only should be ok rc={rc} err={err[:120]}")
        if ok:
            audit.check(res["record_count"] == 0 and res["scan_complete"] is True and res["first_record"] is None,
                        f"{tag}: header-only counts")
            audit.check([c["name"] for c in res["header"]["columns"]] == ["编号", "名称", "金额"], f"{tag}: header-only names")

    # duplicate header names: C++ engines preserve duplicates; pandas mangles names (documented limitation)
    dup_rows = []
    header_d, _ = ref_records(audit.ref, dup)
    for eng in "ABCDEF":
        tag = f"duplicate_columns_{eng}"
        rc, res, events, err = audit.read_records(tag, R(dup), eng)
        cols = [c["name"] for c in res["header"]["columns"]] if res and res.get("header") else None
        dup_rows.append({"engine": eng, "exit": rc, "status": res["status"] if res else None,
                         "columns": cols, "record_count": res.get("record_count") if res else None})
        audit.check(res and res["status"] == "ok" and res["record_count"] == 2, f"dup {eng}: status/record_count")
        if eng in "ABCD":
            audit.check(cols == header_d, f"dup {eng}: duplicate header names should be preserved: {cols}")
        else:
            audit.check(cols is not None and len(cols) == len(header_d), f"dup {eng}: column count {cols}")
    (evdir / "duplicate_columns_behavior.json").write_text(
        json.dumps({"reference_header": header_d, "engines": dup_rows,
                    "note": "pandas E/F mangle duplicate header names (e.g. 得分 -> 得分.1) by pandas design; "
                            "A/B/C/D preserve names. Preview is the authoritative header inspector."},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------------- C. tamper (same-length char change) ----------------
    orig_bytes = plain.read_bytes()
    needle = "A|B".encode("utf-8")
    pos = orig_bytes.find(needle)
    tampered_bytes = orig_bytes[:pos] + "A|C".encode("utf-8") + orig_bytes[pos + len(needle):]
    tamper_dir = evdir / "tampered_input"
    tamper_dir.mkdir(parents=True, exist_ok=True)
    tampered = tamper_dir / "acceptance_plain_tampered.csv"
    tampered.write_bytes(tampered_bytes)
    audit.check(len(tampered_bytes) == len(orig_bytes), "tamper: byte length changed")
    audit.check(hashlib.sha256(tampered_bytes).hexdigest() != hashlib.sha256(orig_bytes).hexdigest(), "tamper: sha unchanged")
    _, rows_orig = ref_records(audit.ref, plain)
    _, rows_tamp = ref_records(audit.ref, tampered)
    first_diff = None
    for ri, (a, b) in enumerate(zip(rows_orig, rows_tamp)):
        for ci, (va, vb) in enumerate(zip(a, b)):
            if va != vb:
                off = 0
                while off < len(va) and off < len(vb) and va[off] == vb[off]:
                    off += 1
                first_diff = {"record_id": f"rec_{ri+1:06d}", "column_id": f"col{ci+1:02d}", "char_offset": off,
                              "original": va, "changed": vb}
                break
        if first_diff:
            break
    tamper_report = {"file_size_same": len(tampered_bytes) == len(orig_bytes),
                     "original_sha256": hashlib.sha256(orig_bytes).hexdigest(),
                     "tampered_sha256": hashlib.sha256(tampered_bytes).hexdigest(),
                     "tampered_file": R(tampered), "reference_first_diff": first_diff, "engines": {}}
    for eng in "ABCDEF":
        tag = f"tamper_plain_{eng}"
        records_rel = audit.out_rel("records", f"{tag}.jsonl")
        rc, res, events, err = audit.read_records(tag, R(tampered), eng, records_out=records_rel)
        ok = rc == 0 and res and res["status"] == "ok"
        audit.check(ok, f"{tag}: read-records failed rc={rc} err={err[:120]}")
        if not ok:
            continue
        rows_t = [json.loads(l)["fields"] for l in (ws / records_rel).read_text(encoding="utf-8").splitlines() if l.strip()]
        rows_o = [json.loads(l)["fields"] for l in (evdir / "records" / f"plain_{eng}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        ediff = None
        for ri, (a, b) in enumerate(zip(rows_o, rows_t)):
            for ci, (va, vb) in enumerate(zip(a, b)):
                if va != vb:
                    off = 0
                    while off < len(va) and off < len(vb) and va[off] == vb[off]:
                        off += 1
                    ediff = {"record_id": f"rec_{ri+1:06d}", "column_id": f"col{ci+1:02d}", "char_offset": off,
                             "original": va, "changed": vb}
                    break
            if ediff:
                break
        orig_res = json.loads((evdir / "read_records" / f"plain_{eng}.json").read_text(encoding="utf-8"))
        orig_digest = orig_res["digest"]["content_sha256"]
        tamp_digest = res["digest"]["content_sha256"]
        col_orig = orig_res["digest"]["column_digests"]
        col_tamp = res["digest"]["column_digests"]
        changed_cols = [cid for cid in col_orig if col_orig[cid]["sha256"] != col_tamp[cid]["sha256"]]
        tamper_report["engines"][eng] = {
            "status": res["status"], "digest_changed": orig_digest != tamp_digest,
            "original_content_sha256": orig_digest, "tampered_content_sha256": tamp_digest,
            "changed_columns": changed_cols, "first_diff_detected": ediff,
            "tampered_stream_equals_reference": rows_t == rows_tamp,
            "result_file": audit.out_rel("read_records", f"{tag}.json"),
        }
        audit.check(orig_digest != tamp_digest, f"{tag}: digest must change after tamper")
        audit.check(ediff == first_diff, f"{tag}: first diff {ediff} != {first_diff}")
        audit.check(changed_cols == [first_diff["column_id"]], f"{tag}: changed columns {changed_cols}")
        audit.check(rows_t == rows_tamp, f"{tag}: tampered stream vs reference")
    (evdir / "tamper_check.json").write_text(json.dumps(tamper_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------------- D. Chinese + space path ----------------
    cn_dir = evdir / "中文 路径测试"
    cn_dir.mkdir(parents=True, exist_ok=True)
    cn_csv = cn_dir / "验收 样例.csv"
    shutil.copy2(plain, cn_csv)
    cn_report = {"input": R(cn_csv), "runs": {}}
    cn_out_rel = f"{audit.evrel}/中文 路径测试/输出/preview_cn.json"
    rc, out, err = audit.run(["preview", "--input", R(cn_csv), "--out", cn_out_rel, "--request-id", "audit_cn_preview"])
    pj = json.loads((ws / cn_out_rel).read_text(encoding="utf-8")) if (ws / cn_out_rel).exists() else None
    cn_report["runs"]["preview"] = {"exit": rc, "status": pj["status"] if pj else None,
                                    "request_input_echo": pj["request"]["input"] if pj else None,
                                    "sha_match": pj["input"]["file_sha256"] == hashlib.sha256(plain.read_bytes()).hexdigest() if pj else False}
    audit.check(rc == 0 and pj and pj["status"] == "ok", "cn path preview failed")
    audit.check(pj and pj["input"]["file_sha256"] == hashlib.sha256(plain.read_bytes()).hexdigest(), "cn path preview sha")
    for eng in ("B", "C", "D", "E", "F"):
        o_rel = f"{audit.evrel}/中文 路径测试/输出/trial_cn_{eng}.json"
        rc, out, err = audit.run(["trial", "--input", R(cn_csv), "--engine", eng, "--out", o_rel, "--request-id", f"audit_cn_trial_{eng}"])
        rj = json.loads((ws / o_rel).read_text(encoding="utf-8")) if (ws / o_rel).exists() else None
        cn_report["runs"][f"trial_{eng}"] = {"exit": rc, "status": rj["status"] if rj else None,
                                             "records_read": rj.get("records_read") if rj else None,
                                             "sha_match": rj["input"]["file_sha256"] == hashlib.sha256(plain.read_bytes()).hexdigest() if rj else False}
        audit.check(rc == 0 and rj and rj["status"] == "ok" and rj["records_read"] == 5, f"cn path trial {eng} rc={rc} err={err[:150]}")
    o_rel = f"{audit.evrel}/中文 路径测试/输出/read_cn_D.json"
    rc, out, err = audit.run(["read-records", "--input", R(cn_csv), "--engine", "D", "--out", o_rel, "--request-id", "audit_cn_read_D"])
    rj = json.loads((ws / o_rel).read_text(encoding="utf-8")) if (ws / o_rel).exists() else None
    plain_d_digest = json.loads((evdir / "read_records/plain_D.json").read_text(encoding="utf-8"))["digest"]["content_sha256"]
    cn_report["runs"]["read_records_D"] = {"exit": rc, "digest": rj["digest"]["content_sha256"] if rj else None,
                                           "matches_plain_D": bool(rj and rj["digest"]["content_sha256"] == plain_d_digest),
                                           "result_file": o_rel}
    audit.check(rc == 0 and rj and rj["digest"]["content_sha256"] == plain_d_digest, "cn path read-records D digest mismatch")
    (evdir / "chinese_path_check.json").write_text(json.dumps(cn_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---------------- E. trial tests ----------------
    tr = {}
    rc, out, err = audit.run(["trial", "--input", R(plain), "--engine", "A", "--out", audit.out_rel("trial", "plain_A.json"), "--request-id", "audit_trial_plain_A"])
    j = json.loads((evdir / "trial/plain_A.json").read_text(encoding="utf-8"))
    (evdir / "events/trial_plain_A.events.jsonl").write_text(out, encoding="utf-8")
    tr["plain_A"] = {"exit": rc, "status": j["status"], "records_read": j["records_read"], "scan_complete": j.get("scan_complete"),
                     "records_total": j.get("records_total"), "sample_fraction": j.get("sample_fraction"),
                     "timing": j.get("timing"), "note": j.get("note"), "is_full_measurement": j.get("is_full_measurement"),
                     "call_evidence": j.get("call_evidence"), "result_file": audit.out_rel("trial", "plain_A.json")}
    audit.check(rc == 0 and j["status"] == "ok" and j["records_read"] == 5 and j["scan_complete"] is True
                and j["records_total"] == 5 and j["sample_fraction"] == 1.0 and j["is_full_measurement"] is False
                and j["timing"]["scope"] == "trial_estimate" and "不进入正式测量" in j["note"], "trial plain A fields")
    audit.check_events_basic("trial_plain_A_events", audit.parse_events(out), "trial", "completed", "ok", 0)

    # NOTE: run with cwd = P1 root and the same relative paths as the frozen contract sample.
    rc, out, err = audit.run(["trial", "--input", "fixtures/acceptance/acceptance.csv", "--engine", "A",
                              "--out", "../evidence_5_7a/trial/acceptance_A.json", "--request-id", "audit_trial_acc_A"],
                             cwd=p1)
    j = json.loads((evdir / "trial/acceptance_A.json").read_text(encoding="utf-8"))
    (evdir / "events/trial_acceptance_A.events.jsonl").write_text(out, encoding="utf-8")
    contract = json.loads((p1 / "expected_results/contracts/trial_unsupported_A_acceptance.json").read_text(encoding="utf-8"))
    tr["acceptance_A"] = {"exit": rc, "status": j["status"], "error": j["error"], "note": j["note"],
                          "request": j["request"], "result_file": audit.out_rel("trial", "acceptance_A.json")}
    audit.check(rc == 5 and j["status"] == "unsupported" and j["ok"] is False and j["supported"] is False
                and j["records_read"] == 0 and j["timing"] is None, "trial acceptance A unsupported envelope")
    audit.check(j["error"]["code"] == contract["error"]["code"] and j["error"]["message"] == contract["error"]["message"]
                and j["error"]["details"] == contract["error"]["details"], "trial acceptance A error vs contract")
    audit.check(j["engine"] == contract["engine"], f"trial acceptance A engine block {j['engine']} != {contract['engine']}")
    audit.check(j["input"] == contract["input"] and j["request"]["input"] == contract["request"]["input"]
                and j["request"]["engine"] == "A" and j["request"]["max_records"] == 200, "trial acceptance A request/input")
    audit.check(j["note"] == contract["note"] and j["result_kind"] == "estimate", "trial acceptance A note/kind")
    evs = audit.parse_events(out)
    audit.check(len(evs) == 2 and evs[1]["event"] == "completed" and evs[1]["status"] == "unsupported"
                and evs[1]["exit_code"] == 5 and evs[1]["error_code"] == "E_ENGINE_UNSUPPORTED"
                and evs[1]["engine_id"] == "A" and evs[0]["engine_id"] == "A", "trial acceptance A events")

    rc, out, err = audit.run(["trial", "--input", R(sim), "--engine", "E", "--max-records", "100",
                              "--out", audit.out_rel("trial", "sim_E_100.json"), "--request-id", "audit_trial_sim_E_100"])
    j = json.loads((evdir / "trial/sim_E_100.json").read_text(encoding="utf-8"))
    tr["sim_E_100"] = {"exit": rc, "status": j["status"], "records_read": j["records_read"], "scan_complete": j["scan_complete"],
                       "records_total": j["records_total"], "sample_fraction": j["sample_fraction"]}
    audit.check(rc == 0 and j["records_read"] == 100 and j["scan_complete"] is False and j["records_total"] is None
                and j["sample_fraction"] is None, "trial E sim 100 partial")

    rc, out, err = audit.run(["trial", "--input", R(acc), "--engine", "F", "--config-id", "F_pandas3.0.1_c2_v2",
                              "--out", audit.out_rel("trial", "acc_F_c2.json"), "--request-id", "audit_trial_acc_F_c2"])
    j = json.loads((evdir / "trial/acc_F_c2.json").read_text(encoding="utf-8"))
    tr["acc_F_c2"] = {"exit": rc, "status": j["status"], "records_read": j["records_read"],
                      "config_id": j["engine"]["config_id"], "chunk_rows": j["call_evidence"].get("chunk_rows"),
                      "chunks_seen": j["call_evidence"].get("chunks_seen")}
    audit.check(rc == 0 and j["records_read"] == 5 and j["engine"]["config_id"] == "F_pandas3.0.1_c2_v2"
                and j["call_evidence"]["chunk_rows"] == 2 and j["call_evidence"]["chunks_seen"] == 3, "trial F c2 chunks")

    arg_cases = [
        ("unknown_engine", ["trial", "--input", R(plain), "--engine", "Z", "--out", audit.out_rel("trial", "x1.json")], 2),
        ("legacy_E_config", ["trial", "--input", R(plain), "--engine", "E", "--config-id", "E_pandas3.0.1_full", "--out", audit.out_rel("trial", "x2.json")], 2),
        ("config_mismatch", ["trial", "--input", R(plain), "--engine", "E", "--config-id", "F_pandas3.0.1_c50000_v2", "--out", audit.out_rel("trial", "x3.json")], 2),
        ("bad_max_records", ["trial", "--input", R(plain), "--engine", "A", "--max-records", "0", "--out", audit.out_rel("trial", "x4.json")], 2),
        ("preview_max_101", ["preview", "--input", R(plain), "--max-records", "101", "--out", audit.out_rel("trial", "x5.json")], 2),
        ("bad_request_id", ["preview", "--input", R(plain), "--request-id", "bad id!", "--out", audit.out_rel("trial", "x6.json")], 2),
        ("analyze_missing_args", ["analyze", "--input", R(plain), "--engine", "A", "--out", audit.out_rel("trial", "x7.json")], 2),
        ("export_missing_analysis", ["export", "--analysis", "x", "--format", "html", "--out", audit.out_rel("trial", "x8.html")], 3),
        ("unknown_command", ["frobnicate"], 2),
    ]
    arg_results = {}
    for name, cmd, exp in arg_cases:
        rc, out, err = audit.run(cmd)
        arg_results[name] = {"exit": rc, "expected": exp, "stderr": err.strip()[:160]}
        audit.check(rc == exp, f"arg case {name}: exit {rc} != {exp}")
    tr["arg_cases"] = arg_results

    # ---------------- F. abnormal worker exit ----------------
    fake_worker = p1.parent / "tests" / "fake_worker_crash.py"
    rc, out, err = audit.run(["trial", "--input", R(plain), "--engine", "D", "--out", audit.out_rel("trial", "crash_D.json"),
                              "--request-id", "audit_crash_D"],
                             env={"STATFLOW_PYTHON_WORKER": R(fake_worker)})
    j = json.loads((evdir / "trial/crash_D.json").read_text(encoding="utf-8"))
    tr["worker_crash"] = {"exit": rc, "status": j["status"], "error": j["error"]}
    audit.check(rc == 8 and j["status"] == "failed" and j["error"]["code"] == "E_INTERNAL"
                and j["error"]["details"].get("exit_code") == 3, f"crash handling: rc={rc} status={j['status']} err={j['error']}")
    e = audit.parse_events(out)
    audit.check(e and e[-1]["event"] == "failed" and e[-1]["exit_code"] == 8, "crash terminal event")

    # ---------------- G. cancellation (test hook at batch boundary) ----------------
    cn = {}
    rc, out, err = audit.run(["trial", "--input", R(sim), "--engine", "D", "--max-records", "500", "--batch-rows", "100",
                              "--out", audit.out_rel("trial", "cancel_D.json"), "--request-id", "audit_cancel_D"],
                             env={"STATFLOW_TEST_CANCEL_AFTER_RECORDS": "100"})
    j = json.loads((evdir / "trial/cancel_D.json").read_text(encoding="utf-8"))
    e = audit.parse_events(out)
    cn["trial_D"] = {"exit": rc, "status": j["status"], "complete": j.get("complete"), "records_read": j.get("records_read"),
                     "error": j["error"], "events": [x["event"] for x in e]}
    audit.check(rc == 7 and j["status"] == "cancelled" and j["ok"] is False and j.get("complete") is False
                and j["records_read"] == 100 and j["error"]["code"] == "E_CANCELLED",
                f"cancel trial D: rc={rc} {j.get('status')} {j.get('records_read')}")
    audit.check(e and e[-1]["event"] == "cancelled" and e[-1]["exit_code"] == 7 and e[-1]["error_code"] == "E_CANCELLED"
                and e[-1]["valid"] is False, "cancel trial event")
    rc, out, err = audit.run(["read-records", "--input", R(sim), "--engine", "F", "--max-records", "500", "--batch-rows", "100",
                              "--out", audit.out_rel("trial", "cancel_F.json"), "--request-id", "audit_cancel_F"],
                             env={"STATFLOW_TEST_CANCEL_AFTER_RECORDS": "100"})
    j = json.loads((evdir / "trial/cancel_F.json").read_text(encoding="utf-8"))
    e = audit.parse_events(out)
    cn["read_F"] = {"exit": rc, "status": j["status"], "records_read": j.get("records_read"), "events": [x["event"] for x in e]}
    audit.check(rc == 7 and j["status"] == "cancelled" and j.get("records_read") == 100 and j["complete"] is False,
                f"cancel read F: rc={rc} {j.get('records_read')}")
    tr["cancel"] = cn

    # ---------------- H. invalid inputs per engine ----------------
    invalid = {}
    expectations = (
        ("empty_file", empty_file, {"A": ("E_EMPTY_INPUT", 4), "B": ("E_EMPTY_INPUT", 4), "C": ("E_EMPTY_INPUT", 4),
                                    "D": ("E_EMPTY_INPUT", 4), "E": ("E_EMPTY_INPUT", 4), "F": ("E_EMPTY_INPUT", 4)}),
        ("unclosed_quote", unclosed, {"A": ("E_ENGINE_UNSUPPORTED", 5), "B": ("E_COLUMN_COUNT", 4),
                                      "C": ("E_COLUMN_COUNT", 4), "D": ("E_UNCLOSED_QUOTE", 4),
                                      "E": ("E_UNCLOSED_QUOTE", 4), "F": ("E_UNCLOSED_QUOTE", 4)}),
        ("ragged_row", ragged, {"A": ("E_COLUMN_COUNT", 4), "B": ("E_COLUMN_COUNT", 4), "C": ("E_COLUMN_COUNT", 4),
                                "D": ("E_COLUMN_COUNT", 4)}),
    )
    for label, path, expected in expectations:
        rows_out = {}
        for eng in "ABCDEF":
            rc, res, events, err = audit.read_records(f"invalid_{label}_{eng}", R(path), eng)
            code = res["error"]["code"] if res and res.get("error") else None
            rows_out[eng] = {"exit": rc, "status": res["status"] if res else None, "code": code,
                             "message": (res["error"]["message"][:90] if res and res.get("error") else None)}
            if eng in expected:
                audit.check(rc == expected[eng][1] and code == expected[eng][0],
                            f"invalid {label} {eng}: exit/code {rc}/{code} != {expected[eng]}")
            elif label == "ragged_row" and eng in ("E", "F"):
                # Known pandas limitation: short rows are padded with "" and cannot be distinguished
                # from a genuine trailing empty field in a single-pass C-parser read. Recorded, and the
                # frozen `preview` import gate rejects this input with E_COLUMN_COUNT (see golden check).
                audit.check(rc == 0 and res is not None and res["status"] == "ok",
                            f"invalid ragged_row {eng}: unexpected {rc}/{res['status'] if res else None}")
                rows_out[eng]["known_limitation"] = ("pandas pads short rows with empty strings; preview rejects "
                                                     "ragged input with E_COLUMN_COUNT before engine selection")
            else:
                audit.check(rc != 0 and res is not None and res["status"] in ("failed", "unsupported"),
                            f"invalid {label} {eng}: should fail, got {rc}/{res['status'] if res else None}")
        invalid[label] = rows_out
    tr["invalid_inputs"] = invalid
    tr["known_engine_differences"] = [
        {"engines": ["E", "F"], "input": "ragged_row.csv",
         "behavior": "pandas C parser pads short rows with empty strings and returns ok",
         "mitigation": "StatFlow import flow runs preview first; preview returns E_COLUMN_COUNT for ragged rows"},
        {"engines": ["E", "F"], "input": "duplicate_columns.csv",
         "behavior": "pandas renames duplicate header names (得分 -> 得分.1); A/B/C/D preserve names",
         "mitigation": "preview reports W_DUPLICATE_COLUMN with stable column_ids col01..; analyze uses column_id"},
        {"engines": ["B", "C"], "input": "unclosed_quote.csv",
         "behavior": "csv-parser is lenient and absorbs the unclosed quote, then fails with E_COLUMN_COUNT",
         "mitigation": "preview detects E_UNCLOSED_QUOTE with line/record/column locator before engine use"},
    ]

    report = {"exe": exe.name, "p1": audit.p1rel, "checks": audit.checks,
              "errors": audit.errors, "passed": not audit.errors, "tables": audit.tables}
    (evdir / "engine_audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (evdir / "trial_and_faults.json").write_text(json.dumps(tr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"engine audit: {audit.checks} checks, {len(audit.errors)} errors -> {'PASS' if not audit.errors else 'FAIL'}")
    for e in audit.errors[:25]:
        print(" -", e)
    return 0 if not audit.errors else 1


if __name__ == "__main__":
    sys.exit(main())
