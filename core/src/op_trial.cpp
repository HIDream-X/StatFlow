#include "ops.h"
#include "events.h"
#include "engines.h"
#include "support/util.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <string>
#include <vector>

namespace statflow {
namespace {

struct TrialCtx {
    std::string input, out, request_id;
    long long max_records = 200;
    ResolvedConfig cfg;
    const EngineInfo* info = nullptr;
    bool fp_ok = false;
    std::string sha;
    long long size = 0;
};

Json trial_engine_json(const TrialCtx& c) {
    Json e = Json::object();
    e.set("engine_id", Json::string(c.cfg.engine_id));
    e.set("name", Json::string(c.info ? c.info->name : ""));
    e.set("config_id", Json::string(c.cfg.config_id));
    e.set("mode", Json::string(c.cfg.mode));
    return e;
}

Json trial_request_json(const TrialCtx& c) {
    Json r = Json::object();
    r.set("input", Json::string(c.input));
    r.set("engine", Json::string(c.cfg.engine_id));
    r.set("config_id", Json::string(c.cfg.config_id));
    r.set("max_records", Json::integer(c.max_records));
    return r;
}

Json trial_input_json(const TrialCtx& c) {
    if (!c.fp_ok) return Json::null();
    Json i = Json::object();
    i.set("file_sha256", Json::string(c.sha));
    i.set("size_bytes", Json::integer(c.size));
    return i;
}

const char* kTrialNoteOk = "试读为估计，不进入正式测量或排名";
const char* kTrialNoteUnsupported = "试读结果是估计，不是全量测量；成功时也不进入正式性能排名或推荐";

} // namespace

int cmd_trial(const OptMap& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    TrialCtx c;
    c.input = get("input");
    c.out = get("out");
    const std::string engine_id = get("engine");
    if (c.input.empty() || c.out.empty() || engine_id.empty()) {
        std::fprintf(stderr, "error: E_ARG: trial requires --input <csv> --engine <A-F> --out <json>\n");
        return 2;
    }
    if (opts.count("max-records")) {
        if (!parse_strict_int64(get("max-records"), c.max_records) || c.max_records < 1 || c.max_records > 1000000) {
            std::fprintf(stderr, "error: E_ARG: --max-records must be an integer in 1..1000000\n");
            return 2;
        }
    }
    long long batch_rows = 1000;
    if (opts.count("batch-rows")) {
        if (!parse_strict_int64(get("batch-rows"), batch_rows) || batch_rows < 1 || batch_rows > 1000000) {
            std::fprintf(stderr, "error: E_ARG: --batch-rows must be an integer in 1..1000000\n");
            return 2;
        }
    }
    bool rid_ok = false;
    std::string rid_err;
    c.request_id = request_id_from_opts(opts, rid_ok, rid_err);
    if (!rid_ok) {
        std::fprintf(stderr, "error: E_REQUEST_ID: %s\n", rid_err.c_str());
        return 2;
    }
    ReadIssue cfg_issue;
    if (!resolve_engine_config(engine_id, get("config-id"), c.cfg, cfg_issue)) {
        std::fprintf(stderr, "error: %s: %s\n", cfg_issue.code.c_str(), cfg_issue.message.c_str());
        return cfg_issue.exit_code ? cfg_issue.exit_code : 2;
    }
    c.info = find_engine_info(c.cfg.engine_id);
    c.fp_ok = (input_fingerprint(c.input, c.sha, c.size, c.fp_ok) == 0) && c.fp_ok;

    EventLog ev("trial", c.request_id);
    ev.emit("started", "init", "trial started", c.cfg.engine_id, c.cfg.config_id);

    auto finish_write = [&](const Json& res) -> bool {
        std::string werr;
        return write_json_result(c.out, res, werr);
    };

    auto emit_failed = [&](const ReadIssue& is, long long records_read) -> int {
        const bool unsupported = (is.code == "E_ENGINE_UNSUPPORTED");
        int ec = is.exit_code ? is.exit_code : exit_code_for_error(is.code);
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("trial"));
        res.set("request_id", Json::string(c.request_id));
        res.set("status", Json::string(unsupported ? "unsupported" : "failed"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("estimate"));
        res.set("is_full_measurement", Json::boolean(false));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        res.set("request", trial_request_json(c));
        res.set("engine", trial_engine_json(c));
        res.set("input", trial_input_json(c));
        res.set("supported", Json::boolean(false));
        res.set("records_requested", Json::integer(c.max_records));
        res.set("records_read", Json::integer(unsupported ? 0 : records_read));
        res.set("timing", Json::null());
        res.set("error", make_error_json(is.code, is.message, is.details, error_hint(is.code)));
        res.set("warnings", Json::array());
        res.set("note", Json::string(unsupported ? kTrialNoteUnsupported : kTrialNoteOk));
        bool wrote = finish_write(res);
        if (unsupported) {
            ev.emit("completed", "done", "engine " + c.cfg.engine_id + " unsupported on this input",
                    c.cfg.engine_id, c.cfg.config_id, 0, std::nullopt, std::string("unsupported"), 5,
                    "E_ENGINE_UNSUPPORTED", false,
                    wrote ? std::optional<std::string>(c.out) : std::nullopt);
        } else {
            ev.emit("failed", "run", is.message, c.cfg.engine_id, c.cfg.config_id, records_read, std::nullopt,
                    std::string("failed"), ec, is.code, false,
                    wrote ? std::optional<std::string>(c.out) : std::nullopt);
        }
        return ec;
    };

    auto emit_cancelled = [&](long long records_read) -> int {
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("trial"));
        res.set("request_id", Json::string(c.request_id));
        res.set("status", Json::string("cancelled"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("estimate"));
        res.set("is_full_measurement", Json::boolean(false));
        res.set("complete", Json::boolean(false));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        res.set("request", trial_request_json(c));
        res.set("engine", trial_engine_json(c));
        res.set("input", trial_input_json(c));
        res.set("supported", Json::boolean(true));
        res.set("records_requested", Json::integer(c.max_records));
        res.set("records_read", Json::integer(records_read));
        res.set("timing", Json::null());
        Json d = Json::object();
        d.set("records_read", Json::integer(records_read));
        res.set("error", make_error_json("E_CANCELLED", "已取消（在当前批次边界停止）", d,
                                         "部分结果不完整，不得当作成功或用于结论"));
        res.set("warnings", Json::array());
        res.set("note", Json::string(kTrialNoteOk));
        bool wrote = finish_write(res);
        ev.emit("cancelled", "done", "cancelled", c.cfg.engine_id, c.cfg.config_id, records_read, std::nullopt,
                std::string("cancelled"), 7, "E_CANCELLED", false,
                wrote ? std::optional<std::string>(c.out) : std::nullopt);
        return 7;
    };

    if (!is_regular_file(c.input)) {
        c.fp_ok = false;
        ReadIssue is;
        is.code = "E_IO_READ";
        is.message = "输入文件不存在或不可读: " + c.input;
        is.details = Json::object();
        is.details.set("input", Json::string(c.input));
        is.finalize();
        return emit_failed(is, 0);
    }

    ReaderOptions ropts;
    ropts.batch_rows = static_cast<size_t>(batch_rows);
    ropts.python_exe = resolve_python_executable();
    ropts.worker_script = resolve_worker_script();
    ReadIssue issue;
    std::unique_ptr<ICsvRecordReader> reader = create_reader(c.cfg, ropts, issue);
    if (!reader) {
        if (!issue.exit_code) issue.finalize();
        return emit_failed(issue, 0);
    }

    auto t_start = std::chrono::steady_clock::now();
    std::vector<std::string> header;
    if (!reader->open(c.input, header, issue)) {
        reader->close();
        if (!issue.exit_code) issue.finalize();
        return emit_failed(issue, 0);
    }

    long long records_read = 0;
    bool scan_complete = false;
    std::vector<std::vector<std::string>> rows;
    for (;;) {
        if (g_cancel_flag || test_cancel_reached(records_read)) {
            reader->cancel();
            reader->close();
            return emit_cancelled(records_read);
        }
        long long remaining = c.max_records - records_read;
        if (remaining <= 0) { scan_complete = false; break; }
        size_t want = static_cast<size_t>(std::min<long long>(batch_rows, remaining));
        bool eof = false;
        if (!reader->read_batch(want, rows, eof, issue)) {
            reader->close();
            if (issue.code == "E_CANCELLED") return emit_cancelled(records_read);
            if (!issue.exit_code) issue.finalize();
            return emit_failed(issue, issue.code == "E_ENGINE_UNSUPPORTED" ? 0 : records_read);
        }
        records_read += static_cast<long long>(rows.size());
        if (test_cancel_reached(records_read)) {
            reader->cancel();
            reader->close();
            return emit_cancelled(records_read);
        }
        if (eof) { scan_complete = true; break; }
        if (records_read >= c.max_records) { scan_complete = false; break; }
        if (rows.empty()) break;  // safety: avoid infinite loop if a reader returns nothing without eof
    }
    double elapsed_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_start).count();
    double total_ms = ms_since_program_start();
    reader->close();
    Json evidence = reader->call_evidence();

    Json timing = Json::object();
    timing.set("elapsed_ms", Json::number(elapsed_ms));
    timing.set("total_ms", Json::number(total_ms));
    timing.set("scope", Json::string("trial_estimate"));

    Json res = Json::object();
    res.set("schema_version", Json::string(kSchemaVersion));
    res.set("operation", Json::string("trial"));
    res.set("request_id", Json::string(c.request_id));
    res.set("status", Json::string("ok"));
    res.set("ok", Json::boolean(true));
    res.set("result_kind", Json::string("estimate"));
    res.set("is_full_measurement", Json::boolean(false));
    res.set("generated_at_utc", Json::string(now_utc_iso()));
    res.set("producer", producer_json());
    res.set("request", trial_request_json(c));
    res.set("engine", trial_engine_json(c));
    res.set("input", trial_input_json(c));
    res.set("supported", Json::boolean(true));
    res.set("records_requested", Json::integer(c.max_records));
    res.set("records_read", Json::integer(records_read));
    res.set("scan_complete", Json::boolean(scan_complete));
    res.set("records_total", scan_complete ? Json::integer(records_read) : Json::null());
    res.set("sample_fraction", (scan_complete && records_read > 0) ? Json::number(1.0) : Json::null());
    res.set("timing", timing);
    res.set("call_evidence", evidence);
    res.set("error", Json::null());
    res.set("warnings", Json::array());
    res.set("note", Json::string(kTrialNoteOk));

    std::string werr;
    if (!write_json_result(c.out, res, werr)) {
        std::fprintf(stderr, "error: E_IO_WRITE: %s\n", werr.c_str());
        ev.emit("failed", "write", "cannot write result file", c.cfg.engine_id, c.cfg.config_id, records_read,
                std::nullopt, std::string("failed"), 3, "E_IO_WRITE", false, std::nullopt);
        return 3;
    }
    std::optional<long long> total_opt = scan_complete ? std::optional<long long>(records_read) : std::nullopt;
    ev.emit("progress", "trial", "trial records=" + std::to_string(records_read), c.cfg.engine_id, c.cfg.config_id,
            records_read, total_opt);
    ev.emit("completed", "done", "trial completed", c.cfg.engine_id, c.cfg.config_id, records_read, total_opt,
            std::string("ok"), 0, std::nullopt, true, c.out);
    return 0;
}

} // namespace statflow
