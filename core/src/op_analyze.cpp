#include "ops.h"
#include "events.h"
#include "engines.h"
#include "analysis.h"
#include "dict.h"
#include "support/util.h"
#include "support/sha256.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <optional>
#include <string>
#include <vector>

namespace statflow {
namespace {

Json engine_block(const ResolvedConfig& cfg) {
    Json e = Json::object();
    e.set("engine_id", Json::string(cfg.engine_id));
    const EngineInfo* info = find_engine_info(cfg.engine_id);
    e.set("name", Json::string(info ? info->name : ""));
    e.set("config_id", Json::string(cfg.config_id));
    e.set("mode", Json::string(cfg.mode));
    return e;
}

} // namespace

int cmd_analyze(const OptMap& opts) {
    auto t_analyze_start = std::chrono::steady_clock::now();
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    const std::string input = get("input");
    const std::string dict_path = get("dict");
    const std::string out = get("out");
    const std::string engine_id = get("engine");
    const std::string review_log_path = get("review-log");
    if (input.empty() || dict_path.empty() || out.empty() || engine_id.empty()) {
        std::fprintf(stderr,
                     "error: E_ARG: analyze requires --input <csv> --dict <dict.json> --engine <A-F> --out <json>\n");
        return 2;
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
    const std::string request_id = request_id_from_opts(opts, rid_ok, rid_err);
    if (!rid_ok) {
        std::fprintf(stderr, "error: E_REQUEST_ID: %s\n", rid_err.c_str());
        return 2;
    }
    ResolvedConfig cfg;
    ReadIssue cfg_issue;
    if (!resolve_engine_config(engine_id, get("config-id"), cfg, cfg_issue)) {
        std::fprintf(stderr, "error: %s: %s\n", cfg_issue.code.c_str(), cfg_issue.message.c_str());
        return cfg_issue.exit_code ? cfg_issue.exit_code : 2;
    }
    const EngineInfo* info = find_engine_info(cfg.engine_id);

    EventLog ev("analyze", request_id);
    ev.emit("started", "init", "analyze started", cfg.engine_id, cfg.config_id);

    std::string in_sha;
    long long in_size = 0;
    bool fp_ok = false;
    if (input_fingerprint(input, in_sha, in_size, fp_ok) != 0) fp_ok = false;

    // review log bytes (read early; parsed after dataset identity is known)
    bool has_review = !review_log_path.empty();
    std::string review_raw;
    std::string review_sha = "none";
    if (has_review) {
        if (!is_regular_file(review_log_path) || !read_file_bytes(review_log_path, review_raw)) {
            ReadIssue is;
            is.code = "E_IO_READ";
            is.message = "复核日志文件不存在或不可读: " + review_log_path;
            is.details = Json::object();
            is.details.set("path", Json::string(review_log_path));
            is.finalize();
            std::fprintf(stderr, "error: E_IO_READ: %s\n", is.message.c_str());
            return 3;
        }
        review_sha = sha256_hex(review_raw);
    }

    auto request_json = [&]() {
        Json r = Json::object();
        r.set("input", Json::string(input));
        r.set("dict", Json::string(dict_path));
        r.set("engine", Json::string(cfg.engine_id));
        r.set("config_id", Json::string(cfg.config_id));
        r.set("review_log", has_review ? Json::string(review_log_path) : Json::null());
        return r;
    };
    auto input_json = [&]() {
        if (!fp_ok) return Json::null();
        Json i = Json::object();
        i.set("file_sha256", Json::string(in_sha));
        i.set("size_bytes", Json::integer(in_size));
        return i;
    };

    // Failure envelope builder shared by all failure paths.
    auto emit_failure = [&](const ReadIssue& is, long long records_processed, const Json& dict_json,
                            const Json& call_ev) -> int {
        const bool unsupported = (is.code == "E_ENGINE_UNSUPPORTED");
        int ec = is.exit_code ? is.exit_code : exit_code_for_error(is.code);
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("analyze"));
        res.set("request_id", Json::string(request_id));
        res.set("status", Json::string(unsupported ? "unsupported" : "failed"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("analysis"));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        res.set("request", request_json());
        res.set("input", input_json());
        res.set("dictionary", dict_json);
        res.set("engine", engine_block(cfg));
        res.set("supported", Json::boolean(!unsupported && ec != 5));
        res.set("call_evidence", call_ev);
        res.set("results", Json::null());
        res.set("warnings", Json::array());
        res.set("error", make_error_json(is.code, is.message, is.details, error_hint(is.code)));
        std::string werr;
        bool wrote = write_json_result(out, res, werr);
        if (unsupported) {
            ev.emit("completed", "done", "engine " + cfg.engine_id + " unsupported on this input", cfg.engine_id,
                    cfg.config_id, records_processed, std::nullopt, std::string("unsupported"), 5,
                    "E_ENGINE_UNSUPPORTED", false, wrote ? std::optional<std::string>(out) : std::nullopt);
        } else {
            ev.emit("failed", "analyze", is.message, cfg.engine_id, cfg.config_id, records_processed, std::nullopt,
                    std::string("failed"), ec, is.code, false,
                    wrote ? std::optional<std::string>(out) : std::nullopt);
        }
        return ec;
    };

    auto emit_cancelled = [&](long long records_processed, const Json& dict_json, const Json& call_ev) -> int {
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("analyze"));
        res.set("request_id", Json::string(request_id));
        res.set("status", Json::string("cancelled"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("analysis"));
        res.set("complete", Json::boolean(false));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        res.set("request", request_json());
        res.set("input", input_json());
        res.set("dictionary", dict_json);
        res.set("engine", engine_block(cfg));
        res.set("supported", Json::boolean(true));
        res.set("call_evidence", call_ev);
        res.set("results", Json::null());
        res.set("warnings", Json::array());
        Json d = Json::object();
        d.set("records_processed", Json::integer(records_processed));
        res.set("error", make_error_json("E_CANCELLED", "已取消（在当前批次边界停止）", d,
                                         "部分结果不完整，不得当作成功或用于结论"));
        std::string werr;
        bool wrote = write_json_result(out, res, werr);
        ev.emit("cancelled", "done", "cancelled", cfg.engine_id, cfg.config_id, records_processed, std::nullopt,
                std::string("cancelled"), 7, "E_CANCELLED", false,
                wrote ? std::optional<std::string>(out) : std::nullopt);
        return 7;
    };

    if (!is_regular_file(input)) {
        fp_ok = false;
        ReadIssue is;
        is.code = "E_IO_READ";
        is.message = "输入文件不存在或不可读: " + input;
        is.details = Json::object();
        is.details.set("input", Json::string(input));
        is.finalize();
        return emit_failure(is, 0, Json::null(), Json::null());
    }

    ReaderOptions ropts;
    ropts.batch_rows = static_cast<size_t>(batch_rows);
    ropts.python_exe = resolve_python_executable();
    ropts.worker_script = resolve_worker_script();
    ReadIssue issue;
    std::unique_ptr<ICsvRecordReader> reader = create_reader(cfg, ropts, issue);
    if (!reader) {
        if (!issue.exit_code) issue.finalize();
        return emit_failure(issue, 0, Json::null(), Json::null());
    }
    std::vector<std::string> header;
    if (!reader->open(input, header, issue)) {
        reader->close();
        Json cev = reader->call_evidence();
        if (!issue.exit_code) issue.finalize();
        return emit_failure(issue, 0, Json::null(), cev);
    }

    // ---------- dictionary: read, parse, validate against CSV header ----------
    Dictionary dict;
    Json dict_json = Json::null();
    {
        std::string dict_raw;
        bool dict_ok = is_regular_file(dict_path) && read_file_bytes(dict_path, dict_raw);
        if (!dict_ok) {
            reader->close();
            ReadIssue is;
            is.code = "E_IO_READ";
            is.message = "字典文件不存在或不可读: " + dict_path;
            is.details = Json::object();
            is.details.set("path", Json::string(dict_path));
            is.finalize();
            return emit_failure(is, 0, Json::null(), Json::null());
        }
        std::string dict_sha = sha256_hex(dict_raw);
        Json dj;
        std::string jerr;
        bool parsed = Json::parse(dict_raw, dj, jerr);
        bool valid = false;
        if (!parsed) {
            issue.code = "E_DICTIONARY";
            issue.message = "字典校验失败: 非法 JSON: " + jerr;
            issue.details = Json::object();
            issue.details.set("path", Json::string("$"));
            issue.details.set("reason", Json::string("invalid JSON: " + jerr));
            issue.finalize();
            valid = false;
        } else {
            valid = parse_and_validate_dictionary(dj, header, dict, issue);
            if (valid) {
                dict.source_sha256 = dict_sha;
                dict_json = Json::object();
                dict_json.set("dictionary_version", Json::string(dict.dictionary_version));
                dict_json.set("sha256", Json::string(dict_sha));
                dict_json.set("record_id_column", Json::string(dict.record_id_column));
                dict_json.set("schema_version", Json::string(dict.schema_version));
            }
        }
        if (!valid) {
            reader->close();
            if (!issue.exit_code) issue.finalize();
            return emit_failure(issue, 0, Json::null(), Json::null());
        }
    }

    // ---------- parse review log (JSON Lines: {"action":"exclude"|"undo","record_id":"005"}) ----------
    std::vector<ReviewAction> actions;
    if (has_review) {
        size_t pos = 0;
        long long lineno = 0;
        while (pos <= review_raw.size()) {
            size_t nl = review_raw.find('\n', pos);
            std::string line = (nl == std::string::npos) ? review_raw.substr(pos) : review_raw.substr(pos, nl - pos);
            if (!line.empty() && line.back() == '\r') line.pop_back();
            ++lineno;
            if (!line.empty()) {
                Json aj;
                std::string jerr;
                bool bad = false;
                if (!Json::parse(line, aj, jerr) || !aj.is_object()) bad = true;
                std::string action, rid;
                if (!bad) {
                    const Json* a = aj.find("action");
                    const Json* r = aj.find("record_id");
                    if (!a || !a->is_string() || !r || !r->is_string()) bad = true;
                    else { action = a->sval; rid = r->sval; }
                }
                if (bad) {
                    reader->close();
                    ReadIssue is;
                    is.code = "E_ARG";
                    is.message = "复核日志第 " + std::to_string(lineno) + " 行格式错误（需 JSON 对象含 action 与 record_id 字符串）";
                    is.details = Json::object();
                    is.details.set("line", Json::integer(lineno));
                    is.finalize();
                    return emit_failure(is, 0, dict_json, Json::null());
                }
                actions.push_back(ReviewAction{action, rid});
            }
            if (nl == std::string::npos) break;
            pos = nl + 1;
        }
    }

    // ---------- read all records through the selected engine ----------
    std::vector<std::vector<std::string>> rows;
    long long records_read = 0;
    for (;;) {
        if (g_cancel_flag || test_cancel_reached(records_read)) {
            reader->cancel();
            reader->close();
            Json cev = reader->call_evidence();
            return emit_cancelled(records_read, dict_json, cev);
        }
        std::vector<std::vector<std::string>> batch;
        bool eof = false;
        if (!reader->read_batch(static_cast<size_t>(batch_rows), batch, eof, issue)) {
            reader->close();
            Json cev = reader->call_evidence();
            if (issue.code == "E_CANCELLED") return emit_cancelled(records_read, dict_json, cev);
            if (!issue.exit_code) issue.finalize();
            return emit_failure(issue, records_read, dict_json, cev);
        }
        for (auto& r : batch) rows.push_back(std::move(r));
        records_read += static_cast<long long>(batch.size());
        if (test_cancel_reached(records_read)) {
            reader->cancel();
            reader->close();
            Json cev = reader->call_evidence();
            return emit_cancelled(records_read, dict_json, cev);
        }
        if (eof) break;
        if (batch.empty()) break;
    }
    reader->close();
    Json call_ev = reader->call_evidence();

    // header sanity: rows must match header column count (engines already enforce)
    for (size_t i = 0; i < rows.size(); ++i) {
        if (rows[i].size() != header.size()) {
            ReadIssue is;
            is.code = "E_COLUMN_COUNT";
            char rid[32];
            std::snprintf(rid, sizeof(rid), "rec_%06zu", i + 1);
            is.message = "第 " + std::to_string(i + 1) + " 条逻辑记录列数异常：期望 " +
                         std::to_string(header.size()) + "，实际 " + std::to_string(rows[i].size());
            is.details = Json::object();
            is.details.set("record_id", Json::string(rid));
            is.details.set("logical_record_number", Json::integer(static_cast<long long>(i) + 2));
            is.details.set("expected_columns", Json::integer(static_cast<long long>(header.size())));
            is.details.set("actual_columns", Json::integer(static_cast<long long>(rows[i].size())));
            is.finalize();
            return emit_failure(is, records_read, dict_json, call_ev);
        }
    }

    // ---------- run analysis ----------
    AnalysisInput ain;
    ain.header = header;
    ain.rows = std::move(rows);
    ain.dict = dict;
    ain.review_actions = actions;
    ain.input_sha256 = in_sha;
    ain.review_log_sha256 = review_sha;
    ain.engine_id = cfg.engine_id;
    ain.config_id = cfg.config_id;
    Json results;
    Json warnings;
    if (!run_analysis(ain, results, warnings, issue)) {
        if (!issue.exit_code) issue.finalize();
        return emit_failure(issue, records_read, dict_json, call_ev);
    }

    Json res = Json::object();
    {
        // Informational timing only: not a formal performance measurement.
        double elapsed = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_analyze_start).count();
        Json* meta_mut = results.find_mut("analysis_meta");
        if (meta_mut && meta_mut->is_object()) meta_mut->set("analysis_elapsed_ms", Json::number(elapsed));
    }
    res.set("schema_version", Json::string(kSchemaVersion));
    res.set("operation", Json::string("analyze"));
    res.set("request_id", Json::string(request_id));
    res.set("status", Json::string("ok"));
    res.set("ok", Json::boolean(true));
    res.set("result_kind", Json::string("analysis"));
    res.set("generated_at_utc", Json::string(now_utc_iso()));
    res.set("producer", producer_json());
    res.set("request", request_json());
    res.set("input", input_json());
    res.set("dictionary", dict_json);
    res.set("engine", engine_block(cfg));
    res.set("supported", Json::boolean(true));
    res.set("call_evidence", call_ev);
    res.set("results", results);
    res.set("warnings", warnings);
    res.set("error", Json::null());

    std::string werr;
    if (!write_json_result(out, res, werr)) {
        std::fprintf(stderr, "error: E_IO_WRITE: %s\n", werr.c_str());
        ev.emit("failed", "write", "cannot write result file", cfg.engine_id, cfg.config_id, records_read,
                std::nullopt, std::string("failed"), 3, "E_IO_WRITE", false, std::nullopt);
        return 3;
    }
    ev.emit("progress", "analyze", "analyze records=" + std::to_string(records_read), cfg.engine_id, cfg.config_id,
            records_read, records_read);
    ev.emit("completed", "done", "analyze completed", cfg.engine_id, cfg.config_id, records_read, records_read,
            std::string("ok"), 0, std::nullopt, true, out);
    return 0;
}

} // namespace statflow
