#include "ops.h"
#include "events.h"
#include "engines.h"
#include "support/util.h"
#include "support/sha256.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>
#include <optional>
#include <set>
#include <string>
#include <vector>

namespace statflow {
namespace {

struct RawVal {
    bool has = false;
    double v = 0.0;
};

struct SummaryRow {
    std::map<std::string, std::string> f;
};

std::string trim_copy(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r' || s[a] == '\n')) ++a;
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\r' || s[b - 1] == '\n')) --b;
    return s.substr(a, b - a);
}

std::vector<std::string> parse_csv_line(const std::string& line) {
    std::vector<std::string> out;
    std::string cur;
    bool inq = false;
    for (size_t i = 0; i < line.size(); ++i) {
        char c = line[i];
        if (inq) {
            if (c == '"') {
                if (i + 1 < line.size() && line[i + 1] == '"') {
                    cur.push_back('"');
                    ++i;
                } else {
                    inq = false;
                }
            } else {
                cur.push_back(c);
            }
        } else if (c == '"') {
            inq = true;
        } else if (c == ',') {
            out.push_back(cur);
            cur.clear();
        } else {
            cur.push_back(c);
        }
    }
    out.push_back(cur);
    return out;
}

RawVal opt_double(const std::map<std::string, std::string>& f, const std::string& key) {
    RawVal r;
    auto it = f.find(key);
    if (it == f.end()) return r;
    std::string t = trim_copy(it->second);
    if (t.empty()) return r;
    double v = 0.0;
    if (parse_strict_double_text(t, v) && std::isfinite(v)) {
        r.has = true;
        r.v = v;
    }
    return r;
}

bool opt_int(const std::map<std::string, std::string>& f, const std::string& key, bool& has, long long& v) {
    has = false;
    auto it = f.find(key);
    if (it == f.end()) return true;
    std::string t = trim_copy(it->second);
    if (t.empty()) return true;
    long long x = 0;
    if (!parse_strict_int64(t, x)) return false;
    has = true;
    v = x;
    return true;
}

std::string sfield(const std::map<std::string, std::string>& f, const std::string& key) {
    auto it = f.find(key);
    return it == f.end() ? std::string() : trim_copy(it->second);
}

long long run_ids_count_of(const std::string& run_ids) {
    long long n = 0;
    size_t pos = 0;
    while (pos <= run_ids.size()) {
        size_t bar = run_ids.find('|', pos);
        std::string part = (bar == std::string::npos) ? run_ids.substr(pos) : run_ids.substr(pos, bar - pos);
        if (!trim_copy(part).empty()) ++n;
        if (bar == std::string::npos) break;
        pos = bar + 1;
    }
    return n;
}

Json str_array_of(const std::vector<std::string>& v) {
    Json a = Json::array();
    for (const auto& s : v) a.push(Json::string(s));
    return a;
}

void add_reason(Json& arr, const std::string& code, const std::string& msg, const Json& details) {
    Json r = Json::object();
    r.set("code", Json::string(code));
    r.set("message", Json::string(msg));
    r.set("details", details);
    arr.push(r);
}

struct Candidate {
    std::string config_id, method, engine_name, mode;
    std::string complete_s;
    RawVal peak_max, peak_med, q1, emed, q3, total, rel_iqr;
    bool has_nvalid = false, has_nfailed = false, has_file_size = false;
    long long n_valid = 0, n_failed = 0, file_size = 0, run_count = 0;
    bool has_run_count = false;
    bool has_threads_req = false;
    long long threads_req = 0;
    std::string threads_actual;
    bool has_chunk = false;
    long long chunk_rows = 0;
    Json exclusion_reasons = Json::array();
    bool eligible = false;
    bool has_score = false;
    double score = 0.0;
    int rank = 0;
    std::string tie_group;
    std::vector<std::string> tied_with;
    Json normalized = Json::null();
    Json contributions = Json::null();
};

Json raw_json(const Candidate& c) {
    Json r = Json::object();
    r.set("peak_MB_max", c.peak_max.has ? Json::number(c.peak_max.v) : Json::null());
    r.set("peak_MB_median", c.peak_med.has ? Json::number(c.peak_med.v) : Json::null());
    r.set("total_ms_median", c.total.has ? Json::number(c.total.v) : Json::null());
    r.set("elapsed_ms_q1", c.q1.has ? Json::number(c.q1.v) : Json::null());
    r.set("elapsed_ms_median", c.emed.has ? Json::number(c.emed.v) : Json::null());
    r.set("elapsed_ms_q3", c.q3.has ? Json::number(c.q3.v) : Json::null());
    r.set("relative_iqr", c.rel_iqr.has ? Json::number(c.rel_iqr.v) : Json::null());
    r.set("n_valid", c.has_nvalid ? Json::integer(c.n_valid) : Json::null());
    r.set("n_failed", c.has_nfailed ? Json::integer(c.n_failed) : Json::null());
    r.set("complete", Json::boolean(c.complete_s == "true"));
    r.set("threads_requested", c.has_threads_req ? Json::integer(c.threads_req) : Json::null());
    r.set("threads_actual_values", c.threads_actual.empty() ? Json::null() : Json::string(c.threads_actual));
    r.set("chunk_rows", c.has_chunk ? Json::integer(c.chunk_rows) : Json::null());
    r.set("run_ids_count", c.has_run_count ? Json::integer(c.run_count) : Json::null());
    return r;
}

const char* kAlgorithmName = "statflow-recommend-v1";

Json algorithm_json() {
    Json a = Json::object();
    a.set("name", Json::string(kAlgorithmName));
    a.set("candidate_set", Json::string("same_comparable_set_only: batch_id + environment_id + dataset_id + file_sha256"));
    a.set("evidence_rule",
          Json::string("phase=formal AND complete=true AND n_valid>=1 AND n_failed=0 AND run_ids_count=n_valid"));
    a.set("budget_rule", Json::string("peak_MB_max <= budget_mb (unrounded max across repeats; missing metric is excluded, never treated as 0)"));
    Json metrics = Json::object();
    Json sp = Json::object();
    sp.set("field", Json::string("total_ms_median"));
    sp.set("direction", Json::string("smaller_better"));
    sp.set("default_weight", Json::number(50.0));
    metrics.set("speed", sp);
    Json mem = Json::object();
    mem.set("field", Json::string("peak_MB_median"));
    mem.set("direction", Json::string("smaller_better"));
    mem.set("default_weight", Json::number(30.0));
    metrics.set("memory", mem);
    Json iq = Json::object();
    iq.set("field", Json::string("relative_iqr"));
    iq.set("formula", Json::string("(elapsed_ms_q3 - elapsed_ms_q1) / elapsed_ms_median"));
    iq.set("direction", Json::string("smaller_better"));
    iq.set("default_weight", Json::number(20.0));
    iq.set("missing_when", Json::string("q3/q1/median missing or median <= 0"));
    metrics.set("iqr", iq);
    a.set("metrics", metrics);
    a.set("normalization", Json::string("norm_i = (max_i - current_i) / (max_i - min_i) over eligible candidates; if max_i == min_i all eligible candidates get norm_i = 1.0"));
    a.set("formula", Json::string("score = 100 * sum(weight_norm_i * norm_i); weight_norm_i = applied_i / sum(applied)"));
    a.set("tie_tolerance", Json::number(1e-9));
    a.set("tie_policy", Json::string("competition ranking (1,1,3); scores within 1e-9 points are tied and share the same rank; top tie is shown with all tied configs, deterministic display order by config_id, no arbitrary superiority claim"));
    a.set("single_candidate_policy", Json::string("qualification_only: score/normalized/contributions are null; only eligibility is reported, no composite advantage is fabricated"));
    a.set("priority_weights", Json::object());
    Json pw = a.find("priority_weights") ? *a.find("priority_weights") : Json::object();
    pw.set("speed", Json::string("speed=1, memory=0, iqr=0 (single-metric ordering)"));
    pw.set("memory", Json::string("speed=0, memory=1, iqr=0 (single-metric ordering)"));
    a.set("priority_weights", pw);
    return a;
}

Json weights_json(double w_req[3], double w_app[3], double w_norm[3], bool requested_present,
                  const std::string& source) {
    Json w = Json::object();
    Json req = Json::object();
    req.set("speed", Json::number(w_req[0]));
    req.set("memory", Json::number(w_req[1]));
    req.set("iqr", Json::number(w_req[2]));
    w.set("requested", requested_present ? req : Json::null());
    Json app = Json::object();
    app.set("speed", Json::number(w_app[0]));
    app.set("memory", Json::number(w_app[1]));
    app.set("iqr", Json::number(w_app[2]));
    w.set("applied", app);
    Json nm = Json::object();
    nm.set("speed", Json::number(w_norm[0]));
    nm.set("memory", Json::number(w_norm[1]));
    nm.set("iqr", Json::number(w_norm[2]));
    w.set("normalized", nm);
    w.set("source", Json::string(source));
    w.set("default_weights", Json::string("balanced 50/30/20; normalized by sum then multiplied by 100 in score"));
    return w;
}

int recommend_fail(const std::string& out, const std::string& request_id, const std::string& code,
                   const std::string& message, const Json& details, const Json& request_json) {
    int ec = exit_code_for_error(code);
    Json res = Json::object();
    res.set("schema_version", Json::string(kSchemaVersion));
    res.set("operation", Json::string("recommend"));
    res.set("request_id", Json::string(request_id));
    res.set("status", Json::string("failed"));
    res.set("ok", Json::boolean(false));
    res.set("result_kind", Json::string("recommendation"));
    res.set("generated_at_utc", Json::string(now_utc_iso()));
    res.set("producer", producer_json());
    res.set("request", request_json);
    res.set("error", make_error_json(code, message, details, error_hint(code)));
    res.set("warnings", Json::array());
    std::string werr;
    if (!out.empty()) write_json_result(out, res, werr);
    EventLog ev("recommend", request_id);
    ev.emit("failed", "recommend", message, std::nullopt, std::nullopt, std::nullopt, std::nullopt,
            std::string("failed"), ec, code, false, std::nullopt);
    return ec;
}

} // namespace

int cmd_recommend(const OptMap& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    const std::string summary = get("summary");
    const std::string out = get("out");
    const std::string input = get("input");
    const std::string dataset_id_opt = get("dataset-id");
    const std::string batch_id_opt = get("batch-id");
    if (summary.empty() || out.empty()) {
        std::fprintf(stderr, "error: E_ARG: recommend requires --summary <summary.csv> --out <json>\n");
        return 2;
    }
    bool rid_ok = false;
    std::string rid_err;
    const std::string request_id = request_id_from_opts(opts, rid_ok, rid_err);
    if (!rid_ok) {
        std::fprintf(stderr, "error: E_REQUEST_ID: %s\n", rid_err.c_str());
        return 2;
    }

    // ---- parse options ----
    bool budget_given = false;
    double budget_mb = 0.0;
    if (opts.count("budget-mb")) {
        if (!parse_strict_double_text(get("budget-mb"), budget_mb) || !std::isfinite(budget_mb) || budget_mb < 0.0) {
            std::fprintf(stderr, "error: E_ARG: --budget-mb must be a non-negative number\n");
            return 2;
        }
        budget_given = true;
    }
    std::string priority = get("priority").empty() ? "balanced" : get("priority");
    if (priority != "balanced" && priority != "speed" && priority != "memory") {
        std::fprintf(stderr, "error: E_ARG: --priority must be balanced|speed|memory\n");
        return 2;
    }
    bool weights_given = false;
    double w_req[3] = {50.0, 30.0, 20.0};
    if (opts.count("weights")) {
        std::string ws = get("weights");
        std::vector<std::string> parts;
        size_t pos = 0;
        while (pos <= ws.size()) {
            size_t c = ws.find(',', pos);
            parts.push_back(c == std::string::npos ? ws.substr(pos) : ws.substr(pos, c - pos));
            if (c == std::string::npos) break;
            pos = c + 1;
        }
        if (parts.size() != 3) {
            std::fprintf(stderr, "error: E_ARG: --weights must be three comma-separated non-negative numbers: speed,memory,iqr\n");
            return 2;
        }
        for (int i = 0; i < 3; ++i) {
            double v = 0.0;
            if (!parse_strict_double_text(trim_copy(parts[static_cast<size_t>(i)]), v) || !std::isfinite(v) || v < 0.0) {
                std::fprintf(stderr, "error: E_ARG: --weights values must be non-negative numbers\n");
                return 2;
            }
            w_req[i] = v;
        }
        weights_given = true;
    }

    Json request_json = Json::object();
    request_json.set("summary", Json::string(summary));
    request_json.set("input", input.empty() ? Json::null() : Json::string(input));
    request_json.set("dataset_id", dataset_id_opt.empty() ? Json::null() : Json::string(dataset_id_opt));
    request_json.set("batch_id", batch_id_opt.empty() ? Json::null() : Json::string(batch_id_opt));
    request_json.set("budget_mb", budget_given ? Json::number(budget_mb) : Json::null());
    request_json.set("priority", Json::string(priority));
    if (weights_given) {
        Json wg = Json::object();
        wg.set("speed", Json::number(w_req[0]));
        wg.set("memory", Json::number(w_req[1]));
        wg.set("iqr", Json::number(w_req[2]));
        request_json.set("weights", wg);
    } else {
        request_json.set("weights", Json::null());
    }

    EventLog ev("recommend", request_id);
    ev.emit("started", "init", "recommend started");

    // ---- weights ----
    double w_app[3] = {50.0, 30.0, 20.0};
    double w_norm[3] = {0.5, 0.3, 0.2};
    std::string w_source;
    Json warnings = Json::array();
    if (priority == "speed") {
        w_app[0] = 1.0; w_app[1] = 0.0; w_app[2] = 0.0;
        w_norm[0] = 1.0; w_norm[1] = 0.0; w_norm[2] = 0.0;
        w_source = "priority_speed";
        if (weights_given) {
            Json w = Json::object();
            w.set("code", Json::string("W_WEIGHTS_IGNORED_BY_PRIORITY"));
            w.set("message", Json::string("已选择速度优先（单项排序），--weights 被忽略"));
            w.set("details", Json::object());
            warnings.push(w);
        }
    } else if (priority == "memory") {
        w_app[0] = 0.0; w_app[1] = 1.0; w_app[2] = 0.0;
        w_norm[0] = 0.0; w_norm[1] = 1.0; w_norm[2] = 0.0;
        w_source = "priority_memory";
        if (weights_given) {
            Json w = Json::object();
            w.set("code", Json::string("W_WEIGHTS_IGNORED_BY_PRIORITY"));
            w.set("message", Json::string("已选择内存优先（单项排序），--weights 被忽略"));
            w.set("details", Json::object());
            warnings.push(w);
        }
    } else {
        double sum = w_req[0] + w_req[1] + w_req[2];
        if (sum <= 0.0) {
            w_app[0] = 50.0; w_app[1] = 30.0; w_app[2] = 20.0;
            w_source = "default_restored_from_all_zero";
            sum = 100.0;
            Json w = Json::object();
            w.set("code", Json::string("W_WEIGHTS_ALL_ZERO"));
            w.set("message", Json::string("权重全为 0，已恢复默认 50/30/20"));
            w.set("details", Json::object());
            warnings.push(w);
        } else {
            w_app[0] = w_req[0]; w_app[1] = w_req[1]; w_app[2] = w_req[2];
            w_source = weights_given ? "custom_weights" : "default_balanced";
        }
        w_norm[0] = w_app[0] / sum;
        w_norm[1] = w_app[1] / sum;
        w_norm[2] = w_app[2] / sum;
    }

    // ---- read summary.csv ----
    std::string summary_raw;
    if (!is_regular_file(summary) || !read_file_bytes(summary, summary_raw)) {
        Json d = Json::object();
        d.set("path", Json::string(summary));
        return recommend_fail(out, request_id, "E_IO_READ", "汇总文件不存在或不可读: " + summary, d, request_json);
    }
    const std::string summary_sha = sha256_hex(summary_raw);
    const long long summary_size = static_cast<long long>(summary_raw.size());

    std::vector<std::string> lines;
    {
        size_t pos = 0;
        while (pos <= summary_raw.size()) {
            size_t nl = summary_raw.find('\n', pos);
            std::string line = (nl == std::string::npos) ? summary_raw.substr(pos) : summary_raw.substr(pos, nl - pos);
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (pos == 0 && line.size() >= 3 && static_cast<unsigned char>(line[0]) == 0xEF &&
                static_cast<unsigned char>(line[1]) == 0xBB && static_cast<unsigned char>(line[2]) == 0xBF) {
                line = line.substr(3);
            }
            lines.push_back(line);
            if (nl == std::string::npos) break;
            pos = nl + 1;
        }
    }
    size_t hi = 0;
    while (hi < lines.size() && trim_copy(lines[hi]).empty()) ++hi;
    if (hi >= lines.size()) {
        Json d = Json::object();
        d.set("path", Json::string(summary));
        return recommend_fail(out, request_id, "E_ARG", "汇总文件为空（缺少表头）", d, request_json);
    }
    std::vector<std::string> header = parse_csv_line(lines[hi]);
    for (auto& hcell : header) hcell = trim_copy(hcell);
    std::vector<std::string> required = {
        "batch_id", "environment_id", "dataset_id", "file_sha256", "method", "config_id", "phase",
        "complete", "n_valid", "n_failed", "run_ids", "elapsed_ms_q1", "elapsed_ms_median",
        "elapsed_ms_q3", "total_ms_median", "peak_MB_median", "peak_MB_max"};
    std::vector<std::string> missing_cols;
    for (const auto& rc : required) {
        if (std::find(header.begin(), header.end(), rc) == header.end()) missing_cols.push_back(rc);
    }
    if (!missing_cols.empty()) {
        Json d = Json::object();
        d.set("missing_columns", str_array_of(missing_cols));
        return recommend_fail(out, request_id, "E_ARG", "summary.csv 缺少必需列", d, request_json);
    }
    std::vector<SummaryRow> rows;
    for (size_t li = hi + 1; li < lines.size(); ++li) {
        if (trim_copy(lines[li]).empty()) continue;
        std::vector<std::string> cells = parse_csv_line(lines[li]);
        SummaryRow r;
        for (size_t ci = 0; ci < header.size(); ++ci) {
            r.f[header[ci]] = ci < cells.size() ? cells[ci] : std::string();
        }
        rows.push_back(std::move(r));
    }
    const long long rows_total = static_cast<long long>(rows.size());
    std::vector<SummaryRow> formal_rows;
    for (const auto& r : rows) {
        if (sfield(r.f, "phase") == "formal") formal_rows.push_back(r);
    }
    const long long rows_formal = static_cast<long long>(formal_rows.size());
    const long long rows_ignored = rows_total - rows_formal;

    // ---- resolve input fingerprint (if any) ----
    bool input_given = !input.empty();
    std::string input_sha;
    long long input_size = 0;
    bool input_ok = false;
    if (input_given) {
        if (input_fingerprint(input, input_sha, input_size, input_ok) != 0) input_ok = false;
        if (!input_ok) {
            Json d = Json::object();
            d.set("input", Json::string(input));
            return recommend_fail(out, request_id, "E_IO_READ", "输入文件不存在或不可读: " + input, d, request_json);
        }
    }

    // ---- helper: build base envelope fields shared by unknown / formal ----
    auto make_base = [&](const std::string& mode, bool formal_rec) {
        Json res = Json::object();
        res.set("schema_version", Json::string(kSchemaVersion));
        res.set("operation", Json::string("recommend"));
        res.set("request_id", Json::string(request_id));
        res.set("status", Json::string("ok"));
        res.set("ok", Json::boolean(true));
        res.set("result_kind", Json::string("recommendation"));
        res.set("generated_at_utc", Json::string(now_utc_iso()));
        res.set("producer", producer_json());
        res.set("request", request_json);
        res.set("mode", Json::string(mode));
        res.set("is_formal_recommendation", Json::boolean(formal_rec));
        res.set("algorithm", algorithm_json());
        res.set("notes", Json::array());
        res.set("warnings", warnings);
        res.set("error", Json::null());
        return res;
    };

    auto write_ok = [&](const Json& res) -> int {
        std::string werr;
        if (!write_json_result(out, res, werr)) {
            std::fprintf(stderr, "error: E_IO_WRITE: %s\n", werr.c_str());
            ev.emit("failed", "write", "cannot write result file", std::nullopt, std::nullopt, std::nullopt,
                    std::nullopt, std::string("failed"), 3, "E_IO_WRITE", false, std::nullopt);
            return 3;
        }
        ev.emit("completed", "done", "recommend completed", std::nullopt, std::nullopt, std::nullopt, std::nullopt,
                std::string("ok"), 0, std::nullopt, true, out);
        return 0;
    };

    auto add_note = [](Json& res, const std::string& text) {
        Json* notes = res.find_mut("notes");
        if (notes && notes->is_array()) notes->push(Json::string(text));
    };

    // ---- unknown survey: no formal match for input sha256 ----
    auto emit_unknown = [&]() -> int {
        Json res = make_base("unknown_survey_estimate_only", false);
        Json src = Json::object();
        src.set("summary", Json::string(summary));
        src.set("summary_sha256", Json::string(summary_sha));
        src.set("summary_size_bytes", Json::integer(summary_size));
        src.set("rows_total", Json::integer(rows_total));
        src.set("rows_formal", Json::integer(rows_formal));
        src.set("rows_ignored_non_formal", Json::integer(rows_ignored));
        src.set("comparable_set", Json::null());
        Json unk = Json::object();
        unk.set("input", Json::string(input));
        unk.set("file_sha256", Json::string(input_sha));
        unk.set("size_bytes", Json::integer(input_size));
        unk.set("matched_formal_rows", Json::integer(0));
        unk.set("matched_dataset_ids", Json::array());
        src.set("unknown_input", unk);
        res.set("source", src);
        res.set("weights", Json::null());
        res.set("normalization_detail", Json::null());
        res.set("candidates", Json::array());
        res.set("eligible_count", Json::integer(0));
        res.set("excluded_count", Json::integer(0));
        res.set("single_candidate", Json::boolean(false));
        res.set("qualification_only", Json::boolean(false));
        res.set("ranking", Json::array());
        res.set("recommended", Json::null());
        Json nc = Json::object();
        nc.set("reason", Json::string("unknown_survey_no_formal_evidence"));
        nc.set("message", Json::string("当前输入文件没有同一文件的正式实测证据，不能给出正式推荐"));
        res.set("no_candidate", nc);
        Json adv = Json::object();
        adv.set("label", Json::string("估计性试读建议与保守入口（非正式推荐）"));
        adv.set("estimated", Json::boolean(true));
        adv.set("is_formal_recommendation", Json::boolean(false));
        Json st = Json::object();
        st.set("engine_id", Json::string("F"));
        st.set("config_id", Json::string("F_pandas3.0.1_c50000_v2"));
        st.set("reason", Json::string("分块读取（默认 50000 行/块），内存占用有界；先用 trial 估算前 N 条记录成本"));
        adv.set("suggested_trial", st);
        Json ce = Json::object();
        ce.set("engine_id", Json::string("F"));
        ce.set("config_id", Json::string("F_pandas3.0.1_c50000_v2"));
        ce.set("note", Json::string("保守入口：按批分块读入，不一次性载入全部记录；实际统计仍以 analyze 结果为准"));
        adv.set("conservative_entry", ce);
        Json cmds = Json::object();
        cmds.set("trial", Json::string("StatFlowCli.exe trial --input <csv> --engine F --config-id F_pandas3.0.1_c50000_v2 --out trial.json"));
        cmds.set("analyze", Json::string("StatFlowCli.exe analyze --input <csv> --dict <dict.json> --engine F --config-id F_pandas3.0.1_c50000_v2 --out analysis.json"));
        adv.set("command_examples", cmds);
        adv.set("requires_formal_measurement", Json::boolean(true));
        adv.set("note", Json::string("未知问卷只给标为估计的试读建议和保守入口；旧五列基准任务（CsvBench）的实测结果不能替代当前问卷的正式实测。"));
        res.set("estimate_advice", adv);
        add_note(res, "只对同一可比集合（batch_id、environment_id、dataset_id、file_sha256 相同且 phase=formal）的配置排名；不同批次/环境/文件不混算。");
        add_note(res, "预算过滤使用未舍入的多次峰值最大值 peak_MB_max ≤ 预算 MB；预算不是未来内存的保证。");
        add_note(res, "缺失指标直接排除，不补零；不完整或非正式记录不参与排名。");
        add_note(res, "未知问卷只给标为估计的试读建议与保守入口；旧五列基准任务实测不能替代问卷实测。");
        return write_ok(res);
    };

    // ---- resolve comparable set ----
    std::vector<SummaryRow> rows_ds;
    if (input_given) {
        for (const auto& r : formal_rows) {
            if (sfield(r.f, "file_sha256") != input_sha) continue;
            bool hfs = false;
            long long fsz = 0;
            opt_int(r.f, "file_size_bytes", hfs, fsz);
            if (hfs && fsz != input_size) continue;
            rows_ds.push_back(r);
        }
        if (rows_ds.empty()) return emit_unknown();
    }
    if (!dataset_id_opt.empty()) {
        std::vector<SummaryRow> filtered;
        for (const auto& r : rows_ds.empty() && !input_given ? formal_rows : rows_ds) {
            if (sfield(r.f, "dataset_id") == dataset_id_opt) filtered.push_back(r);
        }
        if (filtered.empty()) {
            Json d = Json::object();
            d.set("dataset_id", Json::string(dataset_id_opt));
            std::set<std::string> avail;
            for (const auto& r : formal_rows) avail.insert(sfield(r.f, "dataset_id"));
            d.set("available_datasets", str_array_of(std::vector<std::string>(avail.begin(), avail.end())));
            return recommend_fail(out, request_id, "E_ARG", "dataset_id 不在 summary 的 phase=formal 记录中", d, request_json);
        }
        rows_ds.swap(filtered);
    }
    if (rows_ds.empty()) {
        // dataset-id not given, input not given
        std::set<std::string> ds_set;
        for (const auto& r : formal_rows) ds_set.insert(sfield(r.f, "dataset_id"));
        if (ds_set.empty()) {
            // No formal rows at all: valid "no candidate" response.
            Json res = make_base("formal_comparable_set", false);
            Json src = Json::object();
            src.set("summary", Json::string(summary));
            src.set("summary_sha256", Json::string(summary_sha));
            src.set("summary_size_bytes", Json::integer(summary_size));
            src.set("rows_total", Json::integer(rows_total));
            src.set("rows_formal", Json::integer(rows_formal));
            src.set("rows_ignored_non_formal", Json::integer(rows_ignored));
            src.set("comparable_set", Json::null());
            res.set("source", src);
            res.set("weights", Json::null());
            res.set("normalization_detail", Json::null());
            res.set("candidates", Json::array());
            res.set("eligible_count", Json::integer(0));
            res.set("excluded_count", Json::integer(0));
            res.set("single_candidate", Json::boolean(false));
            res.set("qualification_only", Json::boolean(false));
            res.set("ranking", Json::array());
            res.set("recommended", Json::null());
            Json nc = Json::object();
            nc.set("reason", Json::string("no_formal_rows"));
            nc.set("message", Json::string("summary 中没有 phase=formal 的记录，无法给出正式推荐"));
            nc.set("excluded_reasons_summary", Json::object());
            res.set("no_candidate", nc);
            res.set("estimate_advice", Json::null());
            add_note(res, "只对同一可比集合（batch_id、environment_id、dataset_id、file_sha256 相同且 phase=formal）的配置排名；不同批次/环境/文件不混算。");
            add_note(res, "缺失指标直接排除，不补零；不完整或非正式记录不参与排名。");
            add_note(res, "旧五列基准任务实测不能替代问卷实测。");
            return write_ok(res);
        }
        if (ds_set.size() > 1) {
            Json d = Json::object();
            d.set("datasets", str_array_of(std::vector<std::string>(ds_set.begin(), ds_set.end())));
            d.set("hint", Json::string("请显式提供 --dataset-id <id> 或 --input <csv> 选择同一可比集合"));
            return recommend_fail(out, request_id, "E_ARG", "summary 包含多个数据集，必须指定 --dataset-id 或 --input 以免混合不可比数据", d, request_json);
        }
        std::string only_ds = *ds_set.begin();
        for (const auto& r : formal_rows) {
            if (sfield(r.f, "dataset_id") == only_ds) rows_ds.push_back(r);
        }
    }

    // batch selection / environment uniqueness
    if (!batch_id_opt.empty()) {
        std::vector<SummaryRow> filtered;
        for (const auto& r : rows_ds) {
            if (sfield(r.f, "batch_id") == batch_id_opt) filtered.push_back(r);
        }
        if (filtered.empty()) {
            Json d = Json::object();
            std::set<std::string> bs;
            for (const auto& r : rows_ds) bs.insert(sfield(r.f, "batch_id"));
            d.set("batch_id", Json::string(batch_id_opt));
            d.set("available_batches", str_array_of(std::vector<std::string>(bs.begin(), bs.end())));
            return recommend_fail(out, request_id, "E_ARG", "batch_id 不在所选数据集的 phase=formal 记录中", d, request_json);
        }
        rows_ds.swap(filtered);
    }
    {
        std::set<std::string> bset, eset, dsset, shaset;
        for (const auto& r : rows_ds) {
            bset.insert(sfield(r.f, "batch_id"));
            eset.insert(sfield(r.f, "environment_id"));
            dsset.insert(sfield(r.f, "dataset_id"));
            shaset.insert(sfield(r.f, "file_sha256"));
        }
        if (bset.size() > 1) {
            Json d = Json::object();
            d.set("batches", str_array_of(std::vector<std::string>(bset.begin(), bset.end())));
            d.set("hint", Json::string("不同批次不得混合排名；请提供 --batch-id <id>"));
            return recommend_fail(out, request_id, "E_ARG", "所选数据集存在多个正式批次，必须指定 --batch-id 避免跨批次混合", d, request_json);
        }
        if (eset.size() > 1) {
            Json d = Json::object();
            d.set("environments", str_array_of(std::vector<std::string>(eset.begin(), eset.end())));
            return recommend_fail(out, request_id, "E_ARG", "同一批次内出现多个 environment_id，不构成同一可比集合", d, request_json);
        }
        if (dsset.size() > 1 || shaset.size() > 1) {
            Json d = Json::object();
            d.set("datasets", str_array_of(std::vector<std::string>(dsset.begin(), dsset.end())));
            return recommend_fail(out, request_id, "E_ARG", "所选记录不是同一数据集/文件指纹，不构成同一可比集合", d, request_json);
        }
    }

    // Build candidates
    std::vector<Candidate> cands;
    std::set<std::string> seen_cfg;
    for (const auto& r : rows_ds) {
        Candidate c;
        c.config_id = sfield(r.f, "config_id");
        c.method = sfield(r.f, "method");
        c.mode = sfield(r.f, "mode");
        c.complete_s = sfield(r.f, "complete");
        if (!seen_cfg.insert(c.config_id).second) {
            Json d = Json::object();
            d.set("config_id", Json::string(c.config_id));
            return recommend_fail(out, request_id, "E_ARG", "同一可比集合内出现重复 config_id 行（疑似混合了多次运行）", d, request_json);
        }
        const EngineInfo* info = find_engine_info(c.method);
        c.engine_name = info ? info->name : c.method;
        c.peak_max = opt_double(r.f, "peak_MB_max");
        c.peak_med = opt_double(r.f, "peak_MB_median");
        c.q1 = opt_double(r.f, "elapsed_ms_q1");
        c.emed = opt_double(r.f, "elapsed_ms_median");
        c.q3 = opt_double(r.f, "elapsed_ms_q3");
        c.total = opt_double(r.f, "total_ms_median");
        if (c.q1.has && c.emed.has && c.q3.has && c.emed.v > 0.0) {
            c.rel_iqr.has = true;
            c.rel_iqr.v = (c.q3.v - c.q1.v) / c.emed.v;
        }
        opt_int(r.f, "n_valid", c.has_nvalid, c.n_valid);
        opt_int(r.f, "n_failed", c.has_nfailed, c.n_failed);
        opt_int(r.f, "file_size_bytes", c.has_file_size, c.file_size);
        opt_int(r.f, "threads_requested", c.has_threads_req, c.threads_req);
        opt_int(r.f, "chunk_rows", c.has_chunk, c.chunk_rows);
        c.threads_actual = sfield(r.f, "threads_actual_values");
        std::string run_ids = sfield(r.f, "run_ids");
        if (!run_ids.empty()) {
            c.has_run_count = true;
            c.run_count = run_ids_count_of(run_ids);
        }
        cands.push_back(std::move(c));
    }
    std::sort(cands.begin(), cands.end(), [](const Candidate& a, const Candidate& b) { return a.config_id < b.config_id; });

    // Evidence / budget / metric filters
    for (auto& c : cands) {
        if (c.complete_s != "true") {
            Json d = Json::object();
            d.set("complete", Json::string(c.complete_s.empty() ? "missing" : c.complete_s));
            add_reason(c.exclusion_reasons, "not_complete", "记录 complete 不为 true（未完成计划重复次数）", d);
        } else {
            if (!c.has_nvalid || c.n_valid < 1) {
                Json d = Json::object();
                d.set("n_valid", c.has_nvalid ? Json::integer(c.n_valid) : Json::null());
                add_reason(c.exclusion_reasons, "insufficient_evidence", "缺少有效正式重复记录（n_valid 必须 >= 1）", d);
            }
            if (!c.has_nfailed) {
                Json d = Json::object();
                add_reason(c.exclusion_reasons, "insufficient_evidence", "缺少 n_failed 字段，无法确认证据完整", d);
            } else if (c.n_failed > 0) {
                Json d = Json::object();
                d.set("n_failed", Json::integer(c.n_failed));
                add_reason(c.exclusion_reasons, "has_failed_runs", "正式组内存在失败记录（n_failed > 0）", d);
            }
            if (!c.has_run_count || c.run_count != c.n_valid) {
                Json d = Json::object();
                d.set("run_ids_count", c.has_run_count ? Json::integer(c.run_count) : Json::null());
                d.set("n_valid", c.has_nvalid ? Json::integer(c.n_valid) : Json::null());
                add_reason(c.exclusion_reasons, "evidence_mismatch", "run_ids 数量与 n_valid 不一致，证据不充分", d);
            }
        }
        if (budget_given) {
            if (!c.peak_max.has) {
                Json d = Json::object();
                d.set("metric", Json::string("peak_MB_max"));
                d.set("stage", Json::string("budget_filter"));
                add_reason(c.exclusion_reasons, "missing_metric", "缺少预算过滤所需指标 peak_MB_max（不按 0 处理）", d);
            } else if (c.peak_max.v > budget_mb) {
                Json d = Json::object();
                d.set("budget_mb", Json::number(budget_mb));
                d.set("peak_MB_max", Json::number(c.peak_max.v));
                d.set("over_MB", Json::number(c.peak_max.v - budget_mb));
                add_reason(c.exclusion_reasons, "budget_exceeded", "多次峰值最大值超过内存预算", d);
            }
        }
        // scoring metric completeness depends on priority/weights
        std::vector<std::string> missing_metrics;
        if (priority == "speed") {
            if (!c.total.has) missing_metrics.push_back("total_ms_median");
        } else if (priority == "memory") {
            if (!c.peak_med.has) missing_metrics.push_back("peak_MB_median");
        } else {
            bool use_speed = w_norm[0] > 0.0;
            bool use_mem = w_norm[1] > 0.0;
            bool use_iqr = w_norm[2] > 0.0;
            if (use_speed && !c.total.has) missing_metrics.push_back("total_ms_median");
            if (use_mem && !c.peak_med.has) missing_metrics.push_back("peak_MB_median");
            if (use_iqr && !c.rel_iqr.has) missing_metrics.push_back("relative_iqr");
        }
        if (!missing_metrics.empty()) {
            Json d = Json::object();
            d.set("metrics", str_array_of(missing_metrics));
            d.set("stage", Json::string("scoring"));
            add_reason(c.exclusion_reasons, "missing_metric", "评分所需指标缺失（不补零）", d);
        }
        c.eligible = c.exclusion_reasons.arr.empty();
    }

    std::vector<size_t> elig_idx;
    for (size_t i = 0; i < cands.size(); ++i) {
        if (cands[i].eligible) elig_idx.push_back(i);
    }
    const long long eligible_count = static_cast<long long>(elig_idx.size());
    const long long excluded_count = static_cast<long long>(cands.size() - elig_idx.size());

    std::vector<size_t> sorted_elig = elig_idx;
    bool single_candidate = (eligible_count == 1);
    Json normalization_detail = Json::null();
    if (eligible_count >= 2) {
        // metric accessor pointers
        auto metric_val = [&](size_t ci, int m) -> double {
            const Candidate& c = cands[ci];
            if (m == 0) return c.total.v;
            if (m == 1) return c.peak_med.v;
            return c.rel_iqr.v;
        };
        auto metric_has = [&](size_t ci, int m) -> bool {
            const Candidate& c = cands[ci];
            if (m == 0) return c.total.has;
            if (m == 1) return c.peak_med.has;
            return c.rel_iqr.has;
        };
        const char* mnames[3] = {"speed", "memory", "iqr"};
        double mn[3], mx[3];
        bool okm[3];
        for (int m = 0; m < 3; ++m) {
            okm[m] = true;
            for (size_t ci : elig_idx) if (!metric_has(ci, m)) okm[m] = false;
            mn[m] = mx[m] = 0.0;
            if (okm[m]) {
                mn[m] = mx[m] = metric_val(elig_idx[0], m);
                for (size_t ci : elig_idx) {
                    double v = metric_val(ci, m);
                    if (v < mn[m]) mn[m] = v;
                    if (v > mx[m]) mx[m] = v;
                }
            }
        }
        Json nd = Json::object();
        for (int m = 0; m < 3; ++m) {
            Json mj = Json::object();
            if (okm[m]) {
                mj.set("available_for_all_eligible", Json::boolean(true));
                mj.set("min", Json::number(mn[m]));
                mj.set("max", Json::number(mx[m]));
                mj.set("all_equal", Json::boolean(!(mx[m] > mn[m])));
            } else {
                mj.set("available_for_all_eligible", Json::boolean(false));
                mj.set("min", Json::null());
                mj.set("max", Json::null());
                mj.set("all_equal", Json::null());
            }
            nd.set(mnames[m], mj);
        }
        normalization_detail = nd;
        for (size_t ci : elig_idx) {
            Json nm = Json::object();
            Json cb = Json::object();
            double score = 0.0;
            for (int m = 0; m < 3; ++m) {
                double norm = 0.0;
                double contrib = 0.0;
                if (okm[m]) {
                    if (!(mx[m] > mn[m])) {
                        norm = 1.0;
                    } else {
                        norm = (mx[m] - metric_val(ci, m)) / (mx[m] - mn[m]);
                    }
                    contrib = 100.0 * w_norm[m] * norm;
                    score += contrib;
                    nm.set(mnames[m], Json::number(norm));
                    cb.set(mnames[m], Json::number(contrib));
                } else {
                    nm.set(mnames[m], Json::null());
                    cb.set(mnames[m], Json::number(0.0));
                }
            }
            cands[ci].normalized = nm;
            cands[ci].contributions = cb;
            cands[ci].has_score = true;
            cands[ci].score = score;
        }
        std::sort(sorted_elig.begin(), sorted_elig.end(), [&](size_t a, size_t b) {
            if (cands[a].score != cands[b].score) return cands[a].score > cands[b].score;
            return cands[a].config_id < cands[b].config_id;
        });
        // ranks with competition ranking; tie tolerance 1e-9
        const double tie_tol = 1e-9;
        size_t group_no = 0;
        size_t pos = 0;
        while (pos < sorted_elig.size()) {
            size_t end = pos + 1;
            double base = cands[sorted_elig[pos]].score;
            while (end < sorted_elig.size() && std::fabs(cands[sorted_elig[end]].score - base) <= tie_tol) ++end;
            ++group_no;
            std::string gid = "T" + std::to_string(group_no);
            for (size_t k = pos; k < end; ++k) {
                Candidate& c = cands[sorted_elig[k]];
                c.rank = static_cast<int>(pos + 1);
                c.tie_group = (end - pos > 1) ? gid : std::string();
                c.tied_with.clear();
                if (end - pos > 1) {
                    for (size_t k2 = pos; k2 < end; ++k2) {
                        if (k2 != k) c.tied_with.push_back(cands[sorted_elig[k2]].config_id);
                    }
                }
            }
            pos = end;
        }
    } else if (single_candidate) {
        Candidate& c = cands[elig_idx[0]];
        c.rank = 1;
        c.has_score = false;
        c.score = 0.0;
        c.normalized = Json::null();
        c.contributions = Json::null();
        c.tie_group.clear();
        c.tied_with.clear();
    }

    // sort order for output: eligible by rank then config_id; excluded by config_id
    std::sort(sorted_elig.begin(), sorted_elig.end(), [&](size_t a, size_t b) {
        if (cands[a].rank != cands[b].rank) return cands[a].rank < cands[b].rank;
        return cands[a].config_id < cands[b].config_id;
    });
    std::vector<size_t> out_order = sorted_elig;
    for (size_t i = 0; i < cands.size(); ++i) {
        if (!cands[i].eligible) out_order.push_back(i);
    }

    Json cand_arr = Json::array();
    std::map<std::string, long long> reason_counts;
    for (size_t ci : out_order) {
        const Candidate& c = cands[ci];
        Json cj = Json::object();
        cj.set("config_id", Json::string(c.config_id));
        cj.set("engine_id", Json::string(c.method));
        cj.set("engine_name", Json::string(c.engine_name));
        cj.set("mode", Json::string(c.mode));
        cj.set("eligible", Json::boolean(c.eligible));
        cj.set("qualified", Json::boolean(c.eligible));
        cj.set("exclusion_reasons", c.exclusion_reasons);
        cj.set("raw", raw_json(c));
        cj.set("normalized", c.normalized);
        cj.set("contributions", c.contributions);
        cj.set("score", (c.eligible && c.has_score) ? Json::number(c.score) : Json::null());
        cj.set("rank", (c.eligible && c.rank > 0) ? Json::integer(c.rank) : Json::null());
        cj.set("tie_group", c.tie_group.empty() ? Json::null() : Json::string(c.tie_group));
        cj.set("tied_with", str_array_of(c.tied_with));
        cand_arr.push(cj);
        if (!c.eligible) {
            for (const auto& r : c.exclusion_reasons.arr) {
                reason_counts[r.get_string("code")] += 1;
            }
        }
    }

    // if no normalization computed (single candidate), still show normalization detail as null
    // Sorting wasn't done when eligible_count >=2 with ties for final output - already sorted above.

    Json res = make_base("formal_comparable_set", eligible_count > 0);
    Json src = Json::object();
    src.set("summary", Json::string(summary));
    src.set("summary_sha256", Json::string(summary_sha));
    src.set("summary_size_bytes", Json::integer(summary_size));
    src.set("rows_total", Json::integer(rows_total));
    src.set("rows_formal", Json::integer(rows_formal));
    src.set("rows_ignored_non_formal", Json::integer(rows_ignored));
    {
        const SummaryRow& first = rows_ds[0];
        Json cs = Json::object();
        cs.set("batch_id", Json::string(sfield(first.f, "batch_id")));
        cs.set("environment_id", Json::string(sfield(first.f, "environment_id")));
        cs.set("dataset_id", Json::string(sfield(first.f, "dataset_id")));
        cs.set("file_sha256", Json::string(sfield(first.f, "file_sha256")));
        bool hfs = false;
        long long fsz = 0;
        opt_int(first.f, "file_size_bytes", hfs, fsz);
        cs.set("file_size_bytes", hfs ? Json::integer(fsz) : Json::null());
        cs.set("data_type", Json::string(sfield(first.f, "data_type")));
        cs.set("phase", Json::string("formal"));
        cs.set("configs_in_set", Json::integer(static_cast<long long>(rows_ds.size())));
        src.set("comparable_set", cs);
    }
    src.set("unknown_input", Json::null());
    res.set("source", src);
    res.set("weights", weights_json(w_req, w_app, w_norm, weights_given, w_source));
    res.set("normalization_detail", normalization_detail);
    res.set("candidates", cand_arr);
    res.set("eligible_count", Json::integer(eligible_count));
    res.set("excluded_count", Json::integer(excluded_count));
    res.set("single_candidate", Json::boolean(single_candidate));
    res.set("qualification_only", Json::boolean(single_candidate));

    Json ranking = Json::array();
    for (size_t ci : sorted_elig) ranking.push(Json::string(cands[ci].config_id));
    res.set("ranking", ranking);

    if (eligible_count == 0) {
        Json nc = Json::object();
        nc.set("reason", Json::string("no_eligible_candidate"));
        nc.set("message", Json::string(budget_given
                                            ? "没有候选方案同时满足正式证据要求与内存预算限制"
                                            : "没有候选方案满足正式证据要求"));
        Json rsum = Json::object();
        for (const auto& kv : reason_counts) rsum.set(kv.first, Json::integer(kv.second));
        nc.set("excluded_reasons_summary", rsum);
        Json sugg = Json::array();
        if (reason_counts.count("budget_exceeded")) {
            sugg.push(Json::string("提高 --budget-mb 预算或改用峰值更低的分块配置（如 F 分块）"));
        }
        if (reason_counts.count("missing_metric")) {
            sugg.push(Json::string("补全该配置的正式记录指标；缺失指标不会被当作 0"));
        }
        if (reason_counts.count("not_complete") || reason_counts.count("has_failed_runs") ||
            reason_counts.count("insufficient_evidence") || reason_counts.count("evidence_mismatch")) {
            sugg.push(Json::string("使用 phase=formal、complete=true、n_valid==R 且 run_ids 匹配的正式批次汇总"));
        }
        nc.set("suggestions", sugg);
        res.set("recommended", Json::null());
        res.set("no_candidate", nc);
    } else {
        const Candidate& top = cands[sorted_elig[0]];
        Json rec = Json::object();
        rec.set("config_id", Json::string(top.config_id));
        rec.set("engine_id", Json::string(top.method));
        rec.set("engine_name", Json::string(top.engine_name));
        rec.set("mode", Json::string(top.mode));
        rec.set("rank", Json::integer(1));
        rec.set("score", top.has_score ? Json::number(top.score) : Json::null());
        rec.set("qualification_only", Json::boolean(single_candidate));
        if (single_candidate) {
            rec.set("tied", Json::boolean(false));
            rec.set("tied_with", Json::array());
            rec.set("message", Json::string("单一候选：仅说明满足正式证据与预算条件（资格），不计算综合得分，不构成综合优势比较"));
            rec.set("score", Json::null());
        } else if (!top.tied_with.empty()) {
            rec.set("tied", Json::boolean(true));
            rec.set("tied_with", str_array_of(top.tied_with));
            rec.set("message", Json::string("并列第一：按综合得分并列（平局容差 1e-9），以 config_id 字典序展示首位，不代表优于并列项"));
        } else {
            rec.set("tied", Json::boolean(false));
            rec.set("tied_with", Json::array());
            rec.set("message", Json::string("综合得分最高（按所选优先级/权重与指标归一化计算）"));
        }
        res.set("recommended", rec);
        res.set("no_candidate", Json::null());
    }
    res.set("estimate_advice", Json::null());

    add_note(res, "只对同一可比集合（batch_id、environment_id、dataset_id、file_sha256 相同且 phase=formal）的配置排名；不同批次/环境/文件不混算。");
    add_note(res, "预算过滤使用未舍入的多次峰值最大值 peak_MB_max ≤ 预算 MB；预算不是未来内存的保证。");
    add_note(res, "缺失指标直接排除，不补零；不完整或非正式记录不参与排名。");
    add_note(res, "权重按和归一后乘 100；默认 50/30/20；速度优先/内存优先为单项排序；权重全零恢复默认并提示。");
    add_note(res, "单一候选只说明满足资格，不计算或伪造综合优势。");
    add_note(res, "未知问卷只给标为估计的试读建议与保守入口；旧五列基准任务实测不能替代问卷实测。");

    return write_ok(res);
}

} // namespace statflow
