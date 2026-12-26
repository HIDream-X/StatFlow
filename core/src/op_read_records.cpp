#include "ops.h"
#include "events.h"
#include "engines.h"
#include "support/sha256.h"
#include "support/util.h"
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <set>
#include <string>
#include <vector>

namespace statflow {
namespace {

void append_u64_le(Sha256& h, uint64_t v) {
    uint8_t b[8];
    for (int i = 0; i < 8; ++i) b[i] = static_cast<uint8_t>((v >> (8 * i)) & 0xff);
    h.update(b, 8);
}

void hash_row(Sha256& h, const std::vector<std::string>& fields) {
    append_u64_le(h, static_cast<uint64_t>(fields.size()));
    for (const auto& f : fields) {
        append_u64_le(h, static_cast<uint64_t>(f.size()));
        h.update(f);
    }
}

Json field_list_json(const std::vector<std::string>& raw, const std::vector<std::string>& col_ids,
                     const std::vector<std::string>& names) {
    Json arr = Json::array();
    for (size_t j = 0; j < raw.size(); ++j) {
        Json f = Json::object();
        f.set("column_id", Json::string(col_ids[j]));
        f.set("name", Json::string(names[j]));
        f.set("raw", Json::string(raw[j]));
        f.set("is_empty", Json::boolean(raw[j].empty()));
        arr.push(f);
    }
    return arr;
}

struct RCArgs {
    std::string input, out, engine_id, config_id, request_id, records_out;
    long long max_records = 0;
    long long batch_rows = 1000;
};

struct RCEngineMeta {
    std::string engine_id, name, config_id, mode;
};

Json rc_engine_json(const RCEngineMeta& m) {
    Json e = Json::object();
    e.set("engine_id", Json::string(m.engine_id));
    e.set("name", Json::string(m.name));
    e.set("config_id", Json::string(m.config_id));
    e.set("mode", Json::string(m.mode));
    return e;
}

Json rc_request_json(const RCArgs& a) {
    Json r = Json::object();
    r.set("input", Json::string(a.input));
    r.set("engine", Json::string(a.engine_id));
    r.set("config_id", Json::string(a.config_id));
    r.set("max_records", a.max_records == 0 ? Json::null() : Json::integer(a.max_records));
    return r;
}

Json rc_input_json(bool fp_ok, const std::string& sha, long long size) {
    if (!fp_ok) return Json::null();
    Json i = Json::object();
    i.set("file_sha256", Json::string(sha));
    i.set("size_bytes", Json::integer(size));
    return i;
}

} // namespace

int cmd_read_records(const OptMap& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    RCArgs a;
    a.input = get("input");
    a.out = get("out");
    a.engine_id = get("engine");
    if (a.input.empty() || a.out.empty() || a.engine_id.empty()) {
        std::fprintf(stderr, "error: E_ARG: read-records requires --input <csv> --engine <A-F> --out <json>\n");
        return 2;
    }
    if (opts.count("max-records")) {
        if (!parse_strict_int64(get("max-records"), a.max_records) || a.max_records < 1 || a.max_records > 100000000) {
            std::fprintf(stderr, "error: E_ARG: --max-records must be an integer in 1..100000000\n");
            return 2;
        }
    }
    if (opts.count("batch-rows")) {
        if (!parse_strict_int64(get("batch-rows"), a.batch_rows) || a.batch_rows < 1 || a.batch_rows > 1000000) {
            std::fprintf(stderr, "error: E_ARG: --batch-rows must be an integer in 1..1000000\n");
            return 2;
        }
    }
    a.records_out = get("records-out");
    bool rid_ok = false;
    std::string rid_err;
    a.request_id = request_id_from_opts(opts, rid_ok, rid_err);
    if (!rid_ok) {
        std::fprintf(stderr, "error: E_REQUEST_ID: %s\n", rid_err.c_str());
        return 2;
    }
    ResolvedConfig cfg;
    ReadIssue cfg_issue;
    if (!resolve_engine_config(a.engine_id, get("config-id"), cfg, cfg_issue)) {
        std::fprintf(stderr, "error: %s: %s\n", cfg_issue.code.c_str(), cfg_issue.message.c_str());
        return cfg_issue.exit_code ? cfg_issue.exit_code : 2;
    }
    a.engine_id = cfg.engine_id;
    a.config_id = cfg.config_id;
    const EngineInfo* info = find_engine_info(cfg.engine_id);
    RCEngineMeta meta{a.engine_id, info ? info->name : "", a.config_id, cfg.mode};

    std::string in_sha;
    long long in_size = 0;
    bool fp_ok2 = false;
    if (input_fingerprint(a.input, in_sha, in_size, fp_ok2) != 0) fp_ok2 = false;

    EventLog ev("read-records", a.request_id);
    ev.emit("started", "init", "read-records started", cfg.engine_id, cfg.config_id);

    auto emit_failed = [&](const ReadIssue& is, long long records_read) -> int {
        const bool unsupported = (is.code == "E_ENGINE_UNSUPPORTED");
        int ec = is.exit_code ? is.exit_code : exit_code_for_error(is.code);
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("read-records"));
        res.set("request_id", Json::string(a.request_id));
        res.set("status", Json::string(unsupported ? "unsupported" : "failed"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("record_audit"));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        res.set("request", rc_request_json(a));
        res.set("engine", rc_engine_json(meta));
        res.set("input", rc_input_json(fp_ok2, in_sha, in_size));
        res.set("supported", Json::boolean(false));
        res.set("records_read", Json::integer(unsupported ? 0 : records_read));
        res.set("error", make_error_json(is.code, is.message, is.details, error_hint(is.code)));
        res.set("warnings", Json::array());
        std::string werr;
        bool wrote = write_json_result(a.out, res, werr);
        if (unsupported) {
            ev.emit("completed", "done", "engine " + cfg.engine_id + " unsupported on this input",
                    cfg.engine_id, cfg.config_id, 0, std::nullopt, std::string("unsupported"), 5,
                    "E_ENGINE_UNSUPPORTED", false,
                    wrote ? std::optional<std::string>(a.out) : std::nullopt);
        } else {
            ev.emit("failed", "run", is.message, cfg.engine_id, cfg.config_id, records_read, std::nullopt,
                    std::string("failed"), ec, is.code, false,
                    wrote ? std::optional<std::string>(a.out) : std::nullopt);
        }
        return ec;
    };

    auto emit_cancelled = [&](long long records_read) -> int {
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("read-records"));
        res.set("request_id", Json::string(a.request_id));
        res.set("status", Json::string("cancelled"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("record_audit"));
        res.set("complete", Json::boolean(false));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        res.set("request", rc_request_json(a));
        res.set("engine", rc_engine_json(meta));
        res.set("input", rc_input_json(fp_ok2, in_sha, in_size));
        res.set("supported", Json::boolean(true));
        res.set("records_read", Json::integer(records_read));
        Json d = Json::object();
        d.set("records_read", Json::integer(records_read));
        res.set("error", make_error_json("E_CANCELLED", "已取消（在当前批次边界停止）", d,
                                         "部分结果不完整，不得当作成功或用于结论"));
        res.set("warnings", Json::array());
        std::string werr;
        bool wrote = write_json_result(a.out, res, werr);
        ev.emit("cancelled", "done", "cancelled", cfg.engine_id, cfg.config_id, records_read, std::nullopt,
                std::string("cancelled"), 7, "E_CANCELLED", false,
                wrote ? std::optional<std::string>(a.out) : std::nullopt);
        return 7;
    };

    if (!is_regular_file(a.input)) {
        ReadIssue is;
        is.code = "E_IO_READ";
        is.message = "输入文件不存在或不可读: " + a.input;
        is.details = Json::object();
        is.details.set("input", Json::string(a.input));
        is.finalize();
        return emit_failed(is, 0);
    }

    ReaderOptions ropts;
    ropts.batch_rows = static_cast<size_t>(a.batch_rows);
    ropts.python_exe = resolve_python_executable();
    ropts.worker_script = resolve_worker_script();
    ReadIssue issue;
    std::unique_ptr<ICsvRecordReader> reader = create_reader(cfg, ropts, issue);
    if (!reader) {
        if (!issue.exit_code) issue.finalize();
        return emit_failed(issue, 0);
    }
    std::vector<std::string> header;
    if (!reader->open(a.input, header, issue)) {
        reader->close();
        if (!issue.exit_code) issue.finalize();
        return emit_failed(issue, 0);
    }

    std::vector<std::string> col_ids, col_names;
    for (size_t j = 0; j < header.size(); ++j) {
        char cidbuf[32];
        std::snprintf(cidbuf, sizeof(cidbuf), "col%02zu", j + 1);
        col_ids.push_back(cidbuf);
        col_names.push_back(header[j]);
    }
    // Content hash: header frame followed by each data record frame (u64le length framing).
    Sha256 content;
    hash_row(content, header);
    std::string header_sha = [&] {
        Sha256 h;
        hash_row(h, header);
        return h.final_hex();
    }();

    std::vector<Sha256> col_hashers(header.size());
    std::vector<long long> col_non_empty(header.size(), 0);
    std::vector<std::set<std::string>> col_distinct(header.size());
    long long record_count = 0;
    bool scan_complete = false;
    Json first_record, last_record;
    std::string records_out_text;

    std::vector<std::vector<std::string>> rows;
    for (;;) {
        if (g_cancel_flag || test_cancel_reached(record_count)) {
            reader->cancel();
            reader->close();
            return emit_cancelled(record_count);
        }
        size_t want = static_cast<size_t>(a.batch_rows);
        if (a.max_records > 0) {
            long long remaining = a.max_records - record_count;
            if (remaining <= 0) { scan_complete = false; break; }
            want = static_cast<size_t>(std::min<long long>(a.batch_rows, remaining));
        }
        bool eof = false;
        if (!reader->read_batch(want, rows, eof, issue)) {
            reader->close();
            if (issue.code == "E_CANCELLED") return emit_cancelled(record_count);
            if (!issue.exit_code) issue.finalize();
            return emit_failed(issue, issue.code == "E_ENGINE_UNSUPPORTED" ? 0 : record_count);
        }
        for (const auto& r : rows) {
            ++record_count;
            char rid[32];
            std::snprintf(rid, sizeof(rid), "rec_%06lld", record_count);
            hash_row(content, r);
            Json rj = Json::object();
            rj.set("record_id", Json::string(rid));
            rj.set("logical_index", Json::integer(record_count));
            rj.set("fields", field_list_json(r, col_ids, col_names));
            if (!first_record.has("record_id")) first_record = rj;
            last_record = rj;
            for (size_t j = 0; j < r.size() && j < header.size(); ++j) {
                append_u64_le(col_hashers[j], static_cast<uint64_t>(r[j].size()));
                col_hashers[j].update(r[j]);
                if (!r[j].empty()) {
                    ++col_non_empty[j];
                    col_distinct[j].insert(r[j]);
                }
            }
            if (!a.records_out.empty()) {
                Json line = Json::object();
                line.set("record_id", Json::string(rid));
                line.set("logical_index", Json::integer(record_count));
                Json fa = Json::array();
                for (const auto& v : r) fa.push(Json::string(v));
                line.set("fields", fa);
                records_out_text += line.dump(false) + "\n";
            }
        }
        if (test_cancel_reached(record_count)) {
            reader->cancel();
            reader->close();
            return emit_cancelled(record_count);
        }
        if (eof) { scan_complete = true; break; }
        if (a.max_records > 0 && record_count >= a.max_records) { scan_complete = false; break; }
        if (rows.empty()) break;
    }
    reader->close();
    Json evidence = reader->call_evidence();

    if (!a.records_out.empty()) {
        if (!write_file_text(a.records_out, records_out_text)) {
            ReadIssue is;
            is.code = "E_IO_WRITE";
            is.message = "无法写入记录流文件: " + a.records_out;
            is.details = Json::object();
            is.finalize();
            return emit_failed(is, record_count);
        }
    }

    Json col_digests = Json::object();
    for (size_t j = 0; j < header.size(); ++j) {
        Json cj = Json::object();
        cj.set("sha256", Json::string(col_hashers[j].final_hex()));
        cj.set("non_empty", Json::integer(col_non_empty[j]));
        cj.set("distinct_non_empty", Json::integer(static_cast<long long>(col_distinct[j].size())));
        col_digests.set(col_ids[j], cj);
    }
    Json digest = Json::object();
    digest.set("content_sha256", Json::string(content.final_hex()));
    digest.set("scope", Json::string("header_row_and_data_rows_u64le_length_framed"));
    digest.set("header_sha256", Json::string(header_sha));
    digest.set("column_digests", col_digests);

    Json hdr = Json::object();
    Json hcols = Json::array();
    for (size_t j = 0; j < header.size(); ++j) {
        Json c = Json::object();
        c.set("column_id", Json::string(col_ids[j]));
        c.set("ordinal", Json::integer(static_cast<long long>(j + 1)));
        c.set("name", Json::string(header[j]));
        hcols.push(c);
    }
    hdr.set("columns", hcols);
    hdr.set("column_count", Json::integer(static_cast<long long>(header.size())));

    Json res = Json::object();
    res.set("schema_version", Json::string(kSchemaVersion));
    res.set("operation", Json::string("read-records"));
    res.set("request_id", Json::string(a.request_id));
    res.set("status", Json::string("ok"));
    res.set("ok", Json::boolean(true));
    res.set("result_kind", Json::string("record_audit"));
    res.set("generated_at_utc", Json::string(now_utc_iso()));
    res.set("producer", producer_json());
    res.set("request", rc_request_json(a));
    res.set("engine", rc_engine_json(meta));
    res.set("input", rc_input_json(fp_ok2, in_sha, in_size));
    res.set("supported", Json::boolean(true));
    res.set("record_count", Json::integer(record_count));
    res.set("scan_complete", Json::boolean(scan_complete));
    res.set("header", hdr);
    res.set("digest", digest);
    res.set("first_record", record_count > 0 ? first_record : Json::null());
    res.set("last_record", record_count > 0 ? last_record : Json::null());
    res.set("records_file", a.records_out.empty() ? Json::null() : Json::string(a.records_out));
    res.set("call_evidence", evidence);
    res.set("warnings", Json::array());
    res.set("error", Json::null());

    std::string werr;
    if (!write_json_result(a.out, res, werr)) {
        std::fprintf(stderr, "error: E_IO_WRITE: %s\n", werr.c_str());
        ev.emit("failed", "write", "cannot write result file", cfg.engine_id, cfg.config_id, record_count,
                std::nullopt, std::string("failed"), 3, "E_IO_WRITE", false, std::nullopt);
        return 3;
    }
    std::optional<long long> total_opt = scan_complete ? std::optional<long long>(record_count) : std::nullopt;
    ev.emit("progress", "read-records", "read-records count=" + std::to_string(record_count), cfg.engine_id,
            cfg.config_id, record_count, total_opt);
    ev.emit("completed", "done", "read-records completed", cfg.engine_id, cfg.config_id, record_count, total_opt,
            std::string("ok"), 0, std::nullopt, true, a.out);
    return 0;
}

} // namespace statflow
