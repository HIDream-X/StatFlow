#include "ops.h"
#include "events.h"
#include "engines.h"
#include "support/util.h"
#include "support/sha256.h"
#include <cstdio>
#include <string>
#include <vector>

namespace statflow {
namespace {

Json capabilities_json(const EngineCaps& c) {
    Json j = Json::object();
    j.set("quoted_fields", Json::boolean(c.quoted_fields));
    j.set("embedded_newline", Json::boolean(c.embedded_newline));
    j.set("embedded_comma_in_quotes", Json::boolean(c.embedded_comma_in_quotes));
    j.set("utf8_bom", Json::boolean(c.utf8_bom));
    j.set("preserves_raw_text", Json::boolean(c.preserves_raw_text));
    return j;
}

Json engine_list_entry(const EngineInfo& e) {
    Json j = Json::object();
    j.set("engine_id", Json::string(e.engine_id));
    j.set("name", Json::string(e.name));
    j.set("default_config_id", Json::string(e.default_config_id));
    j.set("mode", Json::string(e.mode));
    j.set("capabilities", capabilities_json(e.caps));
    Json du = Json::array();
    for (const auto& s : e.declared_unsupported) du.push(Json::string(s));
    j.set("declared_unsupported", du);
    return j;
}

Json availability_entry(const EngineAvailability& av, bool with_locator) {
    Json j = Json::object();
    j.set("available", Json::boolean(av.available));
    j.set("status", Json::string(av.status));
    j.set("reason_code", av.reason_code.empty() ? Json::null() : Json::string(av.reason_code));
    j.set("reason", av.reason.empty() ? Json::null() : Json::string(av.reason));
    if (with_locator) {
        j.set("first_offending_record_id", av.has_record ? Json::string(av.first_offending_record_id) : Json::null());
        j.set("first_offending_column_id", av.has_column ? Json::string(av.first_offending_column_id) : Json::null());
    }
    return j;
}

std::string detect_input_kind(const std::string& input_path) {
    std::string raw;
    if (!read_file_bytes(input_path, raw)) return "unreadable";
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
        static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF)
        return "utf8_bom";
    EngineAvailability a = check_engine_availability("A", input_path);
    return a.available ? "plain_no_quoted_fields" : "contains_quoted_or_nonplain_fields";
}

} // namespace

int cmd_list_engines(const OptMap& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    const std::string out = get("out");
    if (out.empty()) {
        std::fprintf(stderr, "error: E_ARG: list-engines requires --out <json>\n");
        return 2;
    }
    const bool has_input = opts.count("input") != 0;
    const std::string input = has_input ? get("input") : std::string();
    bool rid_ok = false;
    std::string rid_err;
    std::string request_id = request_id_from_opts(opts, rid_ok, rid_err);
    if (!rid_ok) {
        std::fprintf(stderr, "error: E_REQUEST_ID: %s\n", rid_err.c_str());
        return 2;
    }

    EventLog ev("list-engines", request_id);
    ev.emit("started", "init", "list-engines started");

    auto emit_failed = [&](const std::string& code, const std::string& message, const Json& details) -> int {
        int ec = exit_code_for_error(code);
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("list-engines"));
        res.set("request_id", Json::string(request_id));
        res.set("status", Json::string("failed"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("engine_list"));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        Json req = Json::object();
        req.set("input", has_input ? Json::string(input) : Json::null());
        req.set("input_kind", Json::string(has_input ? "csv_file" : "none"));
        res.set("request", req);
        res.set("warnings", Json::array());
        res.set("error", make_error_json(code, message, details, error_hint(code)));
        std::string werr;
        bool wrote = write_json_result(out, res, werr);
        ev.emit("failed", "scan", message, std::nullopt, std::nullopt, std::nullopt, std::nullopt,
                std::string("failed"), ec, code, false,
                wrote ? std::optional<std::string>(out) : std::nullopt);
        return ec;
    };

    std::string sha, input_kind = "none";
    long long size = 0;
    if (has_input) {
        if (!is_regular_file(input)) {
            Json d = Json::object();
            d.set("input", Json::string(input));
            return emit_failed("E_IO_READ", "输入文件不存在或不可读: " + input, d);
        }
        std::string raw;
        if (!read_file_bytes(input, raw)) {
            Json d = Json::object();
            d.set("input", Json::string(input));
            return emit_failed("E_IO_READ", "输入文件不存在或不可读: " + input, d);
        }
        sha = sha256_hex(raw);
        size = static_cast<long long>(raw.size());
        input_kind = detect_input_kind(input);
    }

    Json res = Json::object();
    res.set("schema_version", Json::string(kSchemaVersion));
    res.set("operation", Json::string("list-engines"));
    res.set("request_id", Json::string(request_id));
    res.set("status", Json::string("ok"));
    res.set("ok", Json::boolean(true));
    res.set("result_kind", Json::string("engine_list"));
    res.set("generated_at_utc", Json::string(now_utc_iso()));
    res.set("producer", producer_json());
    Json req = Json::object();
    req.set("input", has_input ? Json::string(input) : Json::null());
    req.set("input_kind", Json::string(has_input ? input_kind : "none"));
    res.set("request", req);
    if (has_input) {
        Json inp = Json::object();
        inp.set("file_sha256", Json::string(sha));
        inp.set("size_bytes", Json::integer(size));
        res.set("input", inp);
    } else {
        res.set("input", Json::null());
    }
    Json engines = Json::array();
    for (const auto& e : engine_infos()) engines.push(engine_list_entry(e));
    res.set("engines", engines);
    if (has_input) {
        Json avail = Json::object();
        for (const auto& e : engine_infos()) {
            EngineAvailability av = check_engine_availability(e.engine_id, input);
            avail.set(e.engine_id, availability_entry(av, e.engine_id == "A"));
        }
        res.set("availability", avail);
    } else {
        res.set("availability", Json::null());
    }
    res.set("warnings", Json::array());
    res.set("error", Json::null());

    std::string werr;
    if (!write_json_result(out, res, werr)) {
        std::fprintf(stderr, "error: E_IO_WRITE: %s\n", werr.c_str());
        ev.emit("failed", "write", "cannot write result file", std::nullopt, std::nullopt, std::nullopt,
                std::nullopt, std::string("failed"), 3, "E_IO_WRITE", false, std::nullopt);
        return 3;
    }
    ev.emit("completed", "done", "list-engines completed", std::nullopt, std::nullopt, std::nullopt, std::nullopt,
            std::string("ok"), 0, std::nullopt, true, out);
    return 0;
}

} // namespace statflow
