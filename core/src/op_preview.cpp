#include "ops.h"
#include "events.h"
#include "strict_csv.h"
#include "support/util.h"
#include "support/sha256.h"
#include <algorithm>
#include <cstdio>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace statflow {
namespace {

bool is_all_digits_ascii(const std::string& v) {
    if (v.empty()) return false;
    for (char c : v) if (c < '0' || c > '9') return false;
    return true;
}

bool match_int_re(const std::string& v) {
    if (v.empty()) return false;
    size_t i = 0;
    if (v[0] == '-') { i = 1; if (v.size() == 1) return false; }
    if (i >= v.size()) return false;
    if (v[i] == '0') return i + 1 == v.size();
    if (v[i] < '1' || v[i] > '9') return false;
    for (; i < v.size(); ++i) if (v[i] < '0' || v[i] > '9') return false;
    return true;
}

bool match_dec_re(const std::string& v) {
    if (v.empty()) return false;
    size_t i = 0;
    if (v[0] == '-') { i = 1; if (v.size() == 1) return false; }
    if (i >= v.size()) return false;
    if (v[i] == '0') {
        ++i;
    } else if (v[i] >= '1' && v[i] <= '9') {
        ++i;
        while (i < v.size() && v[i] >= '0' && v[i] <= '9') ++i;
    } else {
        return false;
    }
    if (i >= v.size() || v[i] != '.') return false;
    ++i;
    if (i >= v.size()) return false;
    for (; i < v.size(); ++i) if (v[i] < '0' || v[i] > '9') return false;
    return true;
}

struct ColumnDef {
    std::string column_id;
    int ordinal = 0;
    std::string name;
};

struct DataRecord {
    long long logical_index = 0;
    std::vector<std::string> raw;
};

Json syntax_error_details(const StrictParseError& e) {
    Json d = Json::object();
    if (e.code == "E_UNCLOSED_QUOTE") {
        d.set("reason", Json::string(e.reason));
        d.set("line", Json::integer(e.line));
    } else if (e.code == "E_QUOTE_SYNTAX") {
        d.set("position", Json::integer(e.position));
        d.set("char", Json::string(e.bad_char));
        d.set("line", Json::integer(e.line));
    } else {
        d.set("position", Json::integer(e.position));
    }
    return d;
}

Json type_hint_for(const std::vector<std::string>& vals) {
    std::set<std::string> distinct_set(vals.begin(), vals.end());
    std::vector<std::string> distinct(distinct_set.begin(), distinct_set.end());
    std::string sug, reason;
    if (vals.empty()) {
        sug = "unknown_empty";
        reason = "预览范围内无非空值";
    } else {
        bool leading_zero = false;
        bool has_pipe = false;
        bool all_1_5 = true;
        bool all_int = true;
        bool all_dec = true;
        for (const auto& v : vals) {
            if (v.size() > 1 && v[0] == '0' && is_all_digits_ascii(v)) leading_zero = true;
            if (v.find('|') != std::string::npos) has_pipe = true;
            if (!(v == "1" || v == "2" || v == "3" || v == "4" || v == "5")) all_1_5 = false;
            if (!match_int_re(v)) all_int = false;
            if (!match_dec_re(v)) all_dec = false;
        }
        if (leading_zero) {
            sug = "code_text_preserve_leading_zeros";
            reason = "存在带前导零的数字文本，必须按文本保留";
        } else if (has_pipe) {
            sug = "multi_select_text_hint";
            reason = "存在以 | 分隔的多值文本，多选分隔符需字典确认";
        } else if (all_1_5 && distinct.size() >= 2 && distinct.size() <= 5) {
            sug = "ordinal_1_5_hint";
            reason = "取值仅在 1..5，可能是量表题；不得未经确认求均值";
        } else if (all_int) {
            sug = "numeric_integer_text";
            reason = "全部非空值为十进制整数文本";
        } else if (all_dec) {
            sug = "numeric_decimal_text";
            reason = "全部非空值为十进制小数文本";
        } else {
            sug = "text_hint";
            reason = "自由文本或混合格式";
        }
    }
    Json h = Json::object();
    h.set("suggested", Json::string(sug));
    h.set("reason", Json::string(reason));
    h.set("observed_non_empty", Json::integer(static_cast<long long>(vals.size())));
    h.set("distinct_non_empty", Json::integer(static_cast<long long>(distinct.size())));
    return h;
}

} // namespace

int cmd_preview(const OptMap& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    const std::string input = get("input");
    const std::string out = get("out");
    if (input.empty() || out.empty()) {
        std::fprintf(stderr, "error: E_ARG: preview requires --input <csv> and --out <json>\n");
        return 2;
    }
    long long max_records = 20;
    if (opts.count("max-records")) {
        if (!parse_strict_int64(get("max-records"), max_records) || max_records < 1 || max_records > 100) {
            std::fprintf(stderr, "error: E_ARG: --max-records must be an integer in 1..100\n");
            return 2;
        }
    }
    bool rid_ok = false;
    std::string rid_err;
    std::string request_id = request_id_from_opts(opts, rid_ok, rid_err);
    if (!rid_ok) {
        std::fprintf(stderr, "error: E_REQUEST_ID: %s\n", rid_err.c_str());
        return 2;
    }

    EventLog ev("preview", request_id);
    ev.emit("started", "init", "preview started");

    auto emit_failed = [&](const std::string& code, const std::string& message, const Json& details) -> int {
        int ec = exit_code_for_error(code);
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("preview"));
        res.set("request_id", Json::string(request_id));
        res.set("status", Json::string("failed"));
        res.set("ok", Json::boolean(false));
        res.set("result_kind", Json::string("preview"));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        Json req = Json::object();
        req.set("input", Json::string(input));
        req.set("max_records", Json::integer(max_records));
        res.set("request", req);
        res.set("warnings", Json::array());
        res.set("error", make_error_json(code, message, details, kPreviewFailureHint));
        std::string werr;
        bool wrote = write_json_result(out, res, werr);
        ev.emit("failed", "parse", message, std::nullopt, std::nullopt, std::nullopt, std::nullopt,
                std::string("failed"), ec, code, false,
                wrote ? std::optional<std::string>(out) : std::nullopt);
        return ec;
    };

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
    const std::string sha = sha256_hex(raw);
    const bool bom = raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
                     static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF;
    const std::string body = bom ? raw.substr(3) : raw;
    size_t bad = utf8_first_invalid(body);
    if (bad != std::string::npos) {
        Json d = Json::object();
        d.set("position", Json::integer(static_cast<long long>(bad)));
        return emit_failed("E_INVALID_UTF8", "输入不是合法 UTF-8", d);
    }
    if (body.empty()) {
        Json d = Json::object();
        d.set("size_bytes", Json::integer(static_cast<long long>(raw.size())));
        return emit_failed("E_EMPTY_INPUT", "输入为空文件（无表头）", d);
    }
    const std::string line_ending = body.find("\r\n") != std::string::npos ? "crlf_or_mixed" : "lf";

    StrictRecordParser parser(body);
    std::vector<StrictField> hfields;
    bool had_nl = false;
    StrictParseError perr;
    StrictRecordParser::Status st = parser.next(hfields, had_nl, perr);
    auto header_error_details = [&](const StrictParseError& e) {
        Json d = syntax_error_details(e);
        d.set("logical_record_number", Json::integer(1));
        d.set("record_id", Json::null());
        d.set("column_index", Json::null());
        d.set("column_id", Json::null());
        return d;
    };
    if (st == StrictRecordParser::Status::Error) {
        return emit_failed(perr.code, perr.message, header_error_details(perr));
    }
    if (st == StrictRecordParser::Status::Eof) {
        Json d = Json::object();
        d.set("size_bytes", Json::integer(static_cast<long long>(raw.size())));
        return emit_failed("E_EMPTY_INPUT", "输入为空文件（无表头）", d);
    }

    std::vector<ColumnDef> columns;
    for (size_t i = 0; i < hfields.size(); ++i) {
        char cidbuf[32];
        std::snprintf(cidbuf, sizeof(cidbuf), "col%02zu", i + 1);
        columns.push_back(ColumnDef{cidbuf, static_cast<int>(i + 1), hfields[i].raw});
    }
    const size_t col_count = columns.size();

    std::vector<DataRecord> records;
    bool eof = false;
    long long rec_idx = 0;
    while (rec_idx < max_records) {
        if (parser.pos() >= body.size()) { eof = true; break; }
        std::vector<StrictField> f;
        bool hn = false;
        StrictParseError pe;
        StrictRecordParser::Status s2 = parser.next(f, hn, pe);
        if (s2 == StrictRecordParser::Status::Error) {
            if (pe.code == "E_UNCLOSED_QUOTE") {
                long long data_rec = rec_idx + 1;
                char rid[32];
                std::snprintf(rid, sizeof(rid), "rec_%06lld", data_rec);
                Json d = Json::object();
                d.set("reason", Json::string(pe.reason));
                d.set("line", Json::integer(pe.line));
                d.set("record_id", Json::string(rid));
                d.set("logical_record_number", Json::integer(data_rec + 1));
                bool col_ok = pe.column_index >= 1 && pe.column_index <= static_cast<long long>(col_count);
                if (col_ok) {
                    d.set("column_index", Json::integer(pe.column_index));
                    d.set("column_id", Json::string(columns[static_cast<size_t>(pe.column_index - 1)].column_id));
                } else {
                    d.set("column_index", Json::null());
                    d.set("column_id", Json::null());
                }
                return emit_failed(pe.code, pe.message, d);
            }
            return emit_failed(pe.code, pe.message, syntax_error_details(pe));
        }
        if (s2 == StrictRecordParser::Status::Eof) { eof = true; break; }
        if (f.empty()) { eof = true; break; }
        ++rec_idx;
        char rid[32];
        std::snprintf(rid, sizeof(rid), "rec_%06lld", rec_idx);
        if (f.size() != col_count) {
            char msg[256];
            std::snprintf(msg, sizeof(msg), "第 %lld 条逻辑记录列数异常：期望 %zu，实际 %zu", rec_idx, col_count, f.size());
            Json d = Json::object();
            d.set("record_id", Json::string(rid));
            d.set("logical_record_number", Json::integer(rec_idx + 1));
            d.set("expected_columns", Json::integer(static_cast<long long>(col_count)));
            d.set("actual_columns", Json::integer(static_cast<long long>(f.size())));
            return emit_failed("E_COLUMN_COUNT", msg, d);
        }
        DataRecord rec;
        rec.logical_index = rec_idx;
        rec.raw.reserve(f.size());
        for (const auto& fld : f) rec.raw.push_back(fld.raw);
        records.push_back(std::move(rec));
    }

    bool scan_complete = false;
    if (!eof) {
        std::string rest = body.substr(parser.pos());
        scan_complete = (rest.empty() || rest == "\n" || rest == "\r\n");
    } else {
        scan_complete = true;
    }
    const long long shown = static_cast<long long>(records.size());

    // Header warnings
    Json warnings = Json::array();
    std::vector<std::string> empty_cols;
    for (const auto& c : columns) if (c.name.empty()) empty_cols.push_back(c.column_id);
    if (!empty_cols.empty()) {
        Json w = Json::object();
        w.set("code", Json::string("W_EMPTY_COLUMN_NAME"));
        Json ids = Json::array();
        for (const auto& cid : empty_cols) ids.push(Json::string(cid));
        w.set("column_ids", ids);
        w.set("message", Json::string("存在空列名；列 ID 仍按位置稳定生成"));
        warnings.push(w);
    }
    std::map<std::string, std::vector<std::string>> seen;
    for (const auto& c : columns) if (!c.name.empty()) seen[c.name].push_back(c.column_id);
    std::vector<std::string> dup_names;
    std::vector<std::string> dup_ids;
    for (const auto& kv : seen) {
        if (kv.second.size() > 1) {
            dup_names.push_back(kv.first);
            for (const auto& id : kv.second) dup_ids.push_back(id);
        }
    }
    std::sort(dup_names.begin(), dup_names.end());
    std::sort(dup_ids.begin(), dup_ids.end());
    if (!dup_names.empty()) {
        Json w = Json::object();
        w.set("code", Json::string("W_DUPLICATE_COLUMN"));
        Json dn = Json::array();
        for (const auto& n : dup_names) dn.push(Json::string(n));
        w.set("duplicate_names", dn);
        Json di = Json::array();
        for (const auto& id : dup_ids) di.push(Json::string(id));
        w.set("column_ids", di);
        w.set("message", Json::string("存在重复列名；按列 ID 区分，不自动改名"));
        warnings.push(w);
    }
    if (scan_complete && shown == 0) {
        Json w = Json::object();
        w.set("code", Json::string("W_NO_DATA_ROWS"));
        w.set("message", Json::string("输入只有表头，没有数据记录"));
        w.set("column_ids", Json::array());
        warnings.push(w);
    }

    // Result JSON
    Json res = Json::object();
    res.set("schema_version", Json::string(kSchemaVersion));
    res.set("operation", Json::string("preview"));
    res.set("request_id", Json::string(request_id));
    res.set("status", Json::string("ok"));
    res.set("ok", Json::boolean(true));
    res.set("result_kind", Json::string("preview"));
    res.set("generated_at_utc", Json::string(now_utc_iso()));
    res.set("producer", producer_json());
    Json req = Json::object();
    req.set("input", Json::string(input));
    req.set("max_records", Json::integer(max_records));
    res.set("request", req);
    Json inp = Json::object();
    inp.set("file_sha256", Json::string(sha));
    inp.set("size_bytes", Json::integer(static_cast<long long>(raw.size())));
    inp.set("encoding", Json::string("utf-8"));
    inp.set("bom_present", Json::boolean(bom));
    inp.set("line_ending_detected", Json::string(line_ending));
    res.set("input", inp);
    Json hdr = Json::object();
    Json hcols = Json::array();
    for (const auto& c : columns) {
        Json cj = Json::object();
        cj.set("column_id", Json::string(c.column_id));
        cj.set("ordinal", Json::integer(c.ordinal));
        cj.set("name", Json::string(c.name));
        hcols.push(cj);
    }
    hdr.set("columns", hcols);
    hdr.set("column_count", Json::integer(static_cast<long long>(col_count)));
    Json dn = Json::array();
    for (const auto& n : dup_names) dn.push(Json::string(n));
    hdr.set("duplicate_names", dn);
    Json en = Json::array();
    for (const auto& id : empty_cols) en.push(Json::string(id));
    hdr.set("empty_names", en);
    res.set("header", hdr);
    res.set("scan_complete", Json::boolean(scan_complete));
    res.set("data_record_count_total", scan_complete ? Json::integer(shown) : Json::null());
    res.set("records_shown", Json::integer(shown));
    Json recs = Json::array();
    for (const auto& rec : records) {
        Json rj = Json::object();
        char rid[32];
        std::snprintf(rid, sizeof(rid), "rec_%06lld", rec.logical_index);
        rj.set("record_id", Json::string(rid));
        rj.set("logical_index", Json::integer(rec.logical_index));
        Json fields = Json::array();
        for (size_t j = 0; j < rec.raw.size(); ++j) {
            Json fj = Json::object();
            fj.set("column_id", Json::string(columns[j].column_id));
            fj.set("name", Json::string(columns[j].name));
            fj.set("raw", Json::string(rec.raw[j]));
            fj.set("is_empty", Json::boolean(rec.raw[j].empty()));
            fields.push(fj);
        }
        rj.set("fields", fields);
        recs.push(rj);
    }
    res.set("records", recs);
    Json hints = Json::object();
    for (size_t j = 0; j < columns.size(); ++j) {
        std::vector<std::string> vals;
        for (const auto& rec : records) {
            const std::string& v = rec.raw[j];
            if (!v.empty()) vals.push_back(v);
        }
        hints.set(columns[j].column_id, type_hint_for(vals));
    }
    res.set("type_hints", hints);
    res.set("type_hint_policy", Json::string("hint_only_requires_confirmation"));
    res.set("warnings", warnings);
    res.set("error", Json::null());

    std::string werr;
    if (!write_json_result(out, res, werr)) {
        std::fprintf(stderr, "error: E_IO_WRITE: %s\n", werr.c_str());
        ev.emit("failed", "write", "cannot write result file", std::nullopt, std::nullopt, shown, std::nullopt,
                std::string("failed"), 3, "E_IO_WRITE", false, std::nullopt);
        return 3;
    }

    std::optional<long long> total_opt = scan_complete ? std::optional<long long>(shown) : std::nullopt;
    ev.emit("progress", "preview", "preview records=" + std::to_string(shown), std::nullopt, std::nullopt, shown,
            total_opt);
    for (const auto& w : warnings.arr) {
        std::string wcode = w.get_string("code");
        std::string wmsg = w.get_string("message");
        ev.emit("warning", "header", wmsg, std::nullopt, std::nullopt, shown, total_opt, std::nullopt, std::nullopt,
                std::nullopt, std::nullopt, std::nullopt, wcode);
    }
    ev.emit("completed", "done", "preview completed", std::nullopt, std::nullopt, shown, total_opt,
            std::string("ok"), 0, std::nullopt, true, out);
    return 0;
}

} // namespace statflow
