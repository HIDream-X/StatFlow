#include "../core/Json.h"
#include "../core/Model.h"
#include "../core/Batch.h"
#include "../core/PathUtil.h"
#include "../core/ProcessRunner.h"
#include "../core/Sha256.h"
#include "../core/Targets.h"
#include "../core/Validator.h"
#include <windows.h>
#include <shellapi.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <optional>
#include <tuple>
#include <sstream>
#include <string>
#include <vector>

using namespace csvbench;
namespace fs = std::filesystem;

namespace {

bool write_text_file(const fs::path& path, const std::string& content) {
    std::ofstream out(path, std::ios::binary);
    if (!out) return false;
    out.write(content.data(), static_cast<std::streamsize>(content.size()));
    return static_cast<bool>(out);
}

std::string basename_no_ext(const std::string& path) {
    size_t slash = path.find_last_of("\\/");
    std::string name = slash == std::string::npos ? path : path.substr(slash + 1);
    size_t dot = name.find_last_of('.');
    if (dot != std::string::npos && dot > 0) name = name.substr(0, dot);
    return name;
}

std::string basename_with_ext(const std::string& path) {
    size_t slash = path.find_last_of("\\/");
    return slash == std::string::npos ? path : path.substr(slash + 1);
}

std::optional<int> parse_int_opt(const std::string& text, bool& ok) {
    int v = 0;
    ok = parse_strict_int(text, v);
    if (!ok) return std::nullopt;
    return v;
}

Json answer_to_json_obj(const Answer& a, bool with_hash = false, const std::string& hash = "") {
    Json o = Json::object();
    o.set("row_count", Json::integer(a.row_count));
    o.set("column_count", Json::integer(a.column_count));
    o.set("sum", Json::integer(a.sum));
    o.set("min", a.min ? Json::integer(*a.min) : Json::null());
    o.set("max", a.max ? Json::integer(*a.max) : Json::null());
    o.set("mean", a.mean ? Json::number(*a.mean) : Json::null());
    if (with_hash) o.set("content_sha256", hash.empty() ? Json::null() : Json::string(hash));
    return o;
}

Json run_to_json(const RunRecord& r) {
    Json o = Json::object();
    o.set("schema_version", Json::string(r.schema_version));
    o.set("batch_id", Json::string(r.batch_id));
    o.set("run_id", Json::string(r.run_id));
    o.set("phase", Json::string(r.phase));
    o.set("repeat_index", Json::integer(r.repeat_index));
    o.set("environment_id", Json::string(r.environment_id));
    o.set("dataset_id", Json::string(r.dataset_id));
    o.set("file_sha256", Json::string(r.file_sha256));
    o.set("file_size_bytes", Json::integer(r.file_size_bytes));
    o.set("data_type", Json::string(r.data_type));
    o.set("method", Json::string(r.method));
    o.set("config_id", Json::string(r.config_id));
    o.set("mode", Json::string(r.mode));
    o.set("threads_requested", r.threads_requested ? Json::integer(*r.threads_requested) : Json::null());
    o.set("threads_actual", r.threads_actual ? Json::integer(*r.threads_actual) : Json::null());
    o.set("chunk_rows", r.chunk_rows ? Json::integer(*r.chunk_rows) : Json::null());
    o.set("elapsed_ms", r.elapsed_ms ? Json::number(*r.elapsed_ms) : Json::null());
    o.set("total_ms", r.total_ms ? Json::number(*r.total_ms) : Json::null());
    o.set("baseline_ws_bytes", r.baseline_ws_bytes ? Json::integer(*r.baseline_ws_bytes) : Json::null());
    o.set("peak_ws_bytes", r.peak_ws_bytes ? Json::integer(*r.peak_ws_bytes) : Json::null());
    o.set("row_count", r.row_count ? Json::integer(*r.row_count) : Json::null());
    o.set("column_count", r.column_count ? Json::integer(*r.column_count) : Json::null());
    o.set("sum", r.sum ? Json::integer(*r.sum) : Json::null());
    o.set("min", r.min ? Json::integer(*r.min) : Json::null());
    o.set("max", r.max ? Json::integer(*r.max) : Json::null());
    o.set("mean", r.mean ? Json::number(*r.mean) : Json::null());
    o.set("check_id", r.check_id ? Json::string(*r.check_id) : Json::null());
    o.set("status", Json::string(r.status));
    o.set("valid", Json::boolean(r.valid));
    if (r.error.present) {
        Json e = Json::object();
        e.set("code", Json::string(r.error.code));
        e.set("message", Json::string(r.error.message));
        o.set("error", e);
    } else {
        o.set("error", Json::null());
    }
    return o;
}

const std::vector<std::string>& check_columns() {
    static const std::vector<std::string> cols = {
        "check_id", "check_scope", "batch_id", "environment_id", "phase", "run_id", "dataset_id",
        "file_sha256", "method", "config_id", "check_type",
        "expected_row_count", "expected_column_count", "expected_sum", "expected_min", "expected_max",
        "expected_mean", "expected_content_sha256", "actual_row_count", "actual_column_count",
        "actual_sum", "actual_min", "actual_max", "actual_mean", "actual_content_sha256",
        "result", "valid", "error_code", "error_message"};
    return cols;
}

std::string check_row_csv(const CheckRecord& c) {
    std::vector<std::string> vals;
    vals.push_back(c.check_id);
    vals.push_back(c.check_scope);
    vals.push_back(c.batch_id);
    vals.push_back(c.environment_id);
    vals.push_back(c.phase);
    vals.push_back(c.run_id);
    vals.push_back(c.dataset_id);
    vals.push_back(c.file_sha256);
    vals.push_back(c.method);
    vals.push_back(c.config_id);
    vals.push_back(c.check_type);
    const Answer* exp = nullptr;
    // expected values passed via fields below (not pointer); build manually
    vals.push_back(fmt_int_opt(c.expected_row_count));
    vals.push_back(fmt_int_opt(c.expected_column_count));
    vals.push_back(fmt_int_opt(c.expected_sum));
    vals.push_back(fmt_int_opt(c.expected_min));
    vals.push_back(fmt_int_opt(c.expected_max));
    vals.push_back(fmt_num_opt(c.expected_mean));
    vals.push_back(c.expected_content_sha256);
    vals.push_back(fmt_int_opt(c.actual_row_count));
    vals.push_back(fmt_int_opt(c.actual_column_count));
    vals.push_back(fmt_int_opt(c.actual_sum));
    vals.push_back(fmt_int_opt(c.actual_min));
    vals.push_back(fmt_int_opt(c.actual_max));
    vals.push_back(fmt_num_opt(c.actual_mean));
    vals.push_back(c.actual_content_sha256);
    vals.push_back(c.result);
    vals.push_back(c.valid ? "true" : "false");
    vals.push_back(c.error_code);
    vals.push_back(c.error_message);
    (void)exp;
    std::string line;
    for (size_t i = 0; i < vals.size(); ++i) {
        if (i) line.push_back(',');
        line += json_escape_csv(vals[i]);
    }
    line.push_back('\n');
    return line;
}

bool write_check_csv(const fs::path& path, const CheckRecord& c) {
    std::string out;
    for (size_t i = 0; i < check_columns().size(); ++i) {
        if (i) out.push_back(',');
        out += check_columns()[i];
    }
    out.push_back('\n');
    out += check_row_csv(c);
    return write_text_file(path, out);
}

void fill_check_expected(CheckRecord& c, const ExpectedAnswer& e) {
    if (!e.present) return;
    c.expected_row_count = e.answer.row_count;
    c.expected_column_count = e.answer.column_count;
    c.expected_sum = e.answer.sum;
    c.expected_min = e.answer.min;
    c.expected_max = e.answer.max;
    c.expected_mean = e.answer.mean;
    // light check rows keep hash columns empty per protocol
}

void fill_check_actual(CheckRecord& c, const Answer& a) {
    c.actual_row_count = a.row_count;
    c.actual_column_count = a.column_count;
    c.actual_sum = a.sum;
    c.actual_min = a.min;
    c.actual_max = a.max;
    c.actual_mean = a.mean;
}

bool load_manifest_file(const std::string& path, Json& manifest, std::string& error, int& exit_code) {
    std::string text;
    if (!read_file_bytes(path, text)) { error = "cannot read manifest: " + path; exit_code = 3; return false; }
    std::string jerr;
    if (!Json::parse(text, manifest, jerr)) { error = "manifest JSON parse error: " + jerr; exit_code = 4; return false; }
    if (!manifest.is_object()) { error = "manifest must be a JSON object"; exit_code = 4; return false; }
    std::string ver = manifest.get_string("schema_version", "");
    if (ver != kSchemaVersion) {
        error = "unsupported schema_version in manifest: '" + ver + "' (expected " + std::string(kSchemaVersion) + ")";
        exit_code = 5;
        return false;
    }
    const Json* ds = manifest.find("datasets");
    if (!ds || !ds->is_array()) { error = "manifest missing datasets array"; exit_code = 4; return false; }
    return true;
}

const Json* find_dataset(const Json& manifest, const std::string& dataset_id) {
    const Json* ds = manifest.find("datasets");
    if (!ds || !ds->is_array()) return nullptr;
    for (const auto& d : ds->arr) {
        if (d.is_object() && d.get_string("dataset_id", "") == dataset_id) return &d;
    }
    return nullptr;
}

bool load_environment_id(const std::string& path, std::string& env_id, std::string& error, int& exit_code) {
    if (path.empty()) { env_id = "local_unrecorded"; return true; }
    std::string text;
    if (!read_file_bytes(path, text)) { error = "cannot read environment file: " + path; exit_code = 3; return false; }
    Json env;
    std::string jerr;
    if (!Json::parse(text, env, jerr) || !env.is_object()) { error = "environment JSON parse error: " + jerr; exit_code = 4; return false; }
    std::string ver = env.get_string("schema_version", "");
    if (ver != kSchemaVersion) { error = "unsupported environment schema_version: " + ver; exit_code = 5; return false; }
    env_id = env.get_string("environment_id", "");
    if (env_id.empty()) { error = "environment missing environment_id"; exit_code = 4; return false; }
    return true;
}

std::string compact_timestamp() {
    std::time_t t = std::time(nullptr);
    std::tm tm{};
#ifdef _WIN32
    gmtime_s(&tm, &t);
#else
    gmtime_r(&t, &tm);
#endif
    char buf[32];
    std::strftime(buf, sizeof(buf), "%Y%m%dT%H%M%SZ", &tm);
    return std::string(buf);
}

Json make_event(const RunRecord& r, const std::string& event, const std::optional<std::string>& stage,
                const std::optional<std::string>& status, const std::optional<bool>& valid,
                const std::string& error_code, const std::string& message) {
    Json e = Json::object();
    e.set("schema_version", Json::string(kSchemaVersion));
    e.set("batch_id", Json::string(r.batch_id));
    e.set("phase", Json::string(r.phase));
    e.set("run_id", Json::string(r.run_id));
    e.set("event", Json::string(event));
    e.set("method", Json::string(r.method));
    e.set("timestamp_utc", Json::string(now_utc_iso()));
    e.set("stage", stage ? Json::string(*stage) : Json::null());
    e.set("status", status ? Json::string(*status) : Json::null());
    e.set("valid", valid ? Json::boolean(*valid) : Json::null());
    e.set("error_code", error_code.empty() ? Json::null() : Json::string(error_code));
    e.set("message", message.empty() ? Json::null() : Json::string(message));
    return e;
}

int cmd_list_methods() {
    const std::vector<std::tuple<std::string, std::string, std::vector<std::string>, std::string, bool, bool, std::string, std::vector<std::string>>> rows = {
        {"A", "C++ 原生", {"native_stream"}, "A_native_v1", false, false, "plain_unquoted_only",
         {"只支持普通无引号字段；遇引号、字段内逗号或跨行返回 unsupported", "非法整数或列数不符返回 failed"}},
        {"B", "C++ 同步", {"sync"}, "B_sync_csvparser_v5.10.1", false, false, "rfc4180_utf8_lf",
         {"csv-parser v5.10.1 threading=false", "仅同步单线程模式"}},
        {"C", "C++ 并行", {"parallel_fixed", "parallel_auto"}, "C_par2_csvparser_v5.10.1", true, false, "rfc4180_utf8_lf",
         {"csv-parser v5.10.1 推测并行；speculative_parallel_min_bytes=1", "实际工作线程数观测在第4步完善，当前 threads_actual 为 null"}},
        {"D", "Python csv", {"py_stream"}, "D_py3.13.5_csv", false, false, "rfc4180_utf8_lf",
         {"CPython 标准库 csv 逐条读取", "需要本机 Python 子进程"}},
        {"E", "pandas 全量", {"pandas_full"}, "E_pandas3.0.1_full", false, false, "rfc4180_utf8_lf",
         {"pandas 3.0.1 engine=c，显式 dtype，keep_default_na=false", "峰值工作集包含解释器与依赖"}},
        {"F", "pandas 分块", {"pandas_chunk"}, "F_pandas3.0.1_c50000", false, true, "rfc4180_utf8_lf",
         {"分块累计后全局合并；均值用全局 sum/row_count", "需要本机 Python 与 pandas"}},
    };
    for (const auto& r : rows) {
        Json o = Json::object();
        o.set("schema_version", Json::string(kSchemaVersion));
        o.set("method", Json::string(std::get<0>(r)));
        o.set("display_name", Json::string(std::get<1>(r)));
        o.set("available", Json::boolean(true));
        Json modes = Json::array();
        for (const auto& m : std::get<2>(r)) modes.push(Json::string(m));
        o.set("modes", modes);
        o.set("default_config_id", Json::string(std::get<3>(r)));
        o.set("library", Json::string(find_config(std::get<3>(r))->library));
        o.set("library_version", Json::string(find_config(std::get<3>(r))->library_version));
        o.set("thread_control", Json::boolean(std::get<4>(r)));
        o.set("chunk_control", Json::boolean(std::get<5>(r)));
        o.set("format_support", Json::string(std::get<6>(r)));
        Json lim = Json::array();
        for (const auto& l : std::get<7>(r)) lim.push(Json::string(l));
        o.set("limitations", lim);
        std::cout << o.dump(false) << "\n";
    }
    return 0;
}

std::optional<int> default_threads_actual_for(const Config& cfg) {
    if (cfg.method == "A" || cfg.method == "B" || cfg.method == "D") return 1;
    return std::nullopt;
}

int cmd_run_demo(const std::map<std::string, std::string>& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    std::string method = get("method");
    std::string input = get("input");
    std::string out_dir = get("out");
    if (!is_valid_method(method) || input.empty() || out_dir.empty()) {
        std::cerr << "run-demo requires --method <A-F> --input <csv> --out <dir>\n";
        return 2;
    }
    std::string phase = get("phase").empty() ? "demo" : get("phase");
    if (phase != "demo" && phase != "sample") {
        std::cerr << "--phase for run-demo must be demo or sample\n";
        return 2;
    }
    std::optional<int> threads, chunk;
    std::string threads_s = get("threads"), chunk_s = get("chunk-rows");
    if (!threads_s.empty()) {
        bool ok = false; threads = parse_int_opt(threads_s, ok);
        if (!ok) { std::cerr << "invalid --threads\n"; return 2; }
    }
    if (!chunk_s.empty()) {
        bool ok = false; chunk = parse_int_opt(chunk_s, ok);
        if (!ok) { std::cerr << "invalid --chunk-rows\n"; return 2; }
    }
    Config cfg;
    std::string cfg_err;
    if (!resolve_config(method, get("config-id"), threads, chunk, cfg, cfg_err)) {
        std::cerr << cfg_err << "\n";
        return 2;
    }
    std::string run_id = get("run-id");
    if (run_id.empty()) {
        run_id = std::string(phase == "sample" ? "sample_" : "demo_") + method + "_" + compact_timestamp();
    }
    if (get("run-id").empty() && phase == "demo") {
        // keep generated demo id
    }
    if (phase == "sample" && run_id.rfind("sample_", 0) != 0) {
        std::cerr << "--phase sample requires run_id starting with sample_\n";
        return 4;
    }
    std::string dataset_id = get("dataset-id");
    if (dataset_id.empty()) dataset_id = basename_no_ext(input);
    std::string env_id;
    std::string err;
    int exit_code = 0;
    if (!load_environment_id(get("environment"), env_id, err, exit_code)) {
        std::cerr << err << "\n";
        return exit_code;
    }
    Json manifest;
    const Json* ds_entry = nullptr;
    bool have_manifest = !get("manifest").empty();
    if (have_manifest) {
        if (!load_manifest_file(get("manifest"), manifest, err, exit_code)) {
            std::cerr << err << "\n";
            return exit_code;
        }
        ds_entry = find_dataset(manifest, dataset_id);
        if (!ds_entry) {
            std::cerr << "manifest does not contain dataset_id: " << dataset_id << "\n";
            return 4;
        }
        bool ds_sample = ds_entry->get_bool("sample_only", false) || manifest.get_bool("sample_only", false);
        if (phase == "sample" && !ds_sample) {
            std::cerr << "--phase sample requires dataset marked sample_only=true in manifest\n";
            return 4;
        }
    }
    fs::path in_path = path_from_utf8(input);
    std::error_code ec;
    if (!fs::exists(in_path, ec) || !fs::is_regular_file(in_path, ec)) {
        std::cerr << "input file not found: " << input << "\n";
        return 3;
    }
    long long file_size = static_cast<long long>(fs::file_size(in_path, ec));
    if (ec) { std::cerr << "cannot read input file size\n"; return 3; }
    bool sha_ok = false;
    std::string file_sha = sha256_file_hex(input, &sha_ok);
    if (!sha_ok) { std::cerr << "cannot read input file\n"; return 3; }

    ExpectedAnswer expected;
    std::string data_type = "plain";
    bool sample_only_flag = false;
    if (ds_entry) {
        if (!ds_entry->has("file_sha256") || !ds_entry->has("file_size_bytes") || !ds_entry->has("data_type")) {
            std::cerr << "manifest dataset entry missing file_sha256/file_size_bytes/data_type\n";
            return 4;
        }
        std::string msha = ds_entry->get_string("file_sha256", "");
        long long msize = ds_entry->get_int("file_size_bytes", -1);
        if (msha != file_sha || msize != file_size) {
            std::cerr << "input file does not match manifest fingerprint/size\n";
            return 4;
        }
        data_type = ds_entry->get_string("data_type", "plain");
        sample_only_flag = ds_entry->get_bool("sample_only", false) || manifest.get_bool("sample_only", false);
        expected = expected_from_json(ds_entry->find("standard_answer"));
    }

    fs::path out_path = path_from_utf8(out_dir);
    fs::create_directories(out_path, ec);
    if (ec) { std::cerr << "cannot create output directory\n"; return 3; }

    RunRecord rec;
    rec.batch_id = phase == "sample" ? "sample_demo" : "live_demo";
    rec.run_id = run_id;
    rec.phase = phase;
    rec.repeat_index = 1;
    rec.environment_id = env_id;
    rec.dataset_id = dataset_id;
    rec.file_sha256 = file_sha;
    rec.file_size_bytes = file_size;
    rec.data_type = data_type;
    rec.method = cfg.method;
    rec.config_id = cfg.config_id;
    rec.mode = cfg.mode;
    rec.threads_requested = cfg.threads_requested;
    rec.chunk_rows = cfg.chunk_rows;

    std::cout << make_event(rec, "started", std::nullopt, std::nullopt, std::nullopt, "", "").dump(false) << "\n" << std::flush;

    auto target = make_target(cfg);
    TargetResult outcome;
    if (!target) {
        outcome.error = ErrorInfo::make("E_INTERNAL", "no target implementation");
    } else {
        outcome = target->run(cfg, input);
    }

    CheckRecord chk;
    bool write_check = true;
    if (outcome.ok) {
        rec.elapsed_ms = outcome.elapsed_ms;
        rec.total_ms = outcome.total_ms;
        if (outcome.baseline_ws_bytes >= 0) rec.baseline_ws_bytes = outcome.baseline_ws_bytes;
        if (outcome.peak_ws_bytes >= 0) rec.peak_ws_bytes = outcome.peak_ws_bytes;
        rec.threads_actual = outcome.threads_actual ? outcome.threads_actual : default_threads_actual_for(cfg);
        rec.row_count = outcome.answer.row_count;
        rec.column_count = outcome.answer.column_count;
        rec.sum = outcome.answer.sum;
        rec.min = outcome.answer.min;
        rec.max = outcome.answer.max;
        rec.mean = outcome.answer.mean;
        if (expected.present) {
            std::string detail;
            if (csv_light_match(outcome.answer, expected.answer, &detail)) {
                rec.status = "ok";
                rec.valid = true;
                rec.error = ErrorInfo::none();
            } else {
                rec.status = "mismatch";
                rec.valid = false;
                rec.error = ErrorInfo::make("E_MISMATCH", detail.empty() ? "light check mismatch" : detail);
            }
            fill_check_expected(chk, expected);
            fill_check_actual(chk, outcome.answer);
        } else {
            rec.status = "unverified";
            rec.valid = false;
            rec.error = ErrorInfo::none();
            write_check = false;
        }
    } else {
        rec.status = status_for_error_code(outcome.error.code);
        rec.valid = false;
        rec.error = outcome.error;
        rec.threads_actual = default_threads_actual_for(cfg);
        // failed/unsupported: all measurement and answer fields stay null per protocol
    }
    if (rec.status != "unverified") {
        rec.check_id = "chk_run_" + run_id;
    } else {
        rec.check_id = std::nullopt;
    }

    if (write_check) {
        chk.check_id = "chk_run_" + run_id;
        chk.check_scope = "run";
        chk.batch_id = rec.batch_id;
        chk.environment_id = rec.environment_id;
        chk.phase = rec.phase;
        chk.run_id = rec.run_id;
        chk.dataset_id = rec.dataset_id;
        chk.file_sha256 = rec.file_sha256;
        chk.method = rec.method;
        chk.config_id = rec.config_id;
        chk.check_type = "light";
        chk.result = rec.status;
        chk.valid = rec.valid;
        if (rec.error.present) { chk.error_code = rec.error.code; chk.error_message = rec.error.message; }
        if (!write_check_csv(out_path / "check.csv", chk)) {
            std::cerr << "cannot write check.csv\n";
            return 3;
        }
    }
    if (!write_text_file(out_path / "run.json", run_to_json(rec).dump(false) + "\n")) {
        std::cerr << "cannot write run.json\n";
        return 3;
    }

    if (rec.status != "ok") {
        std::cout << make_event(rec, "error", std::nullopt, rec.status, rec.valid,
                                rec.error.present ? rec.error.code : "", rec.error.present ? rec.error.message : "").dump(false) << "\n" << std::flush;
    }
    std::cout << make_event(rec, "finished", std::string("done"), rec.status, rec.valid,
                            rec.error.present ? rec.error.code : "", rec.error.present ? rec.error.message : "").dump(false) << "\n" << std::flush;
    return (rec.status == "ok" && rec.valid) ? 0 : 1;
}

int cmd_verify_method(const std::map<std::string, std::string>& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    std::string method = get("method"), config_id = get("config-id"), input = get("input");
    std::string manifest_path = get("manifest");
    if (method.empty() || input.empty()) {
        std::cerr << "verify-method requires --method <A-F> --input <csv> [--config-id <id>] [--manifest <manifest.json>] [--dataset-id <id>]\n";
        return 2;
    }
    Config cfg;
    std::string rerr;
    if (!resolve_config(method, config_id, std::nullopt, std::nullopt, cfg, rerr)) {
        std::cerr << "cannot resolve config: " << rerr << "\n";
        return 4;
    }
    std::error_code ec;
    fs::path in_path = path_from_utf8(input);
    if (!fs::exists(in_path, ec) || !fs::is_regular_file(in_path, ec)) {
        std::cerr << "input file not found: " << input << "\n";
        return 3;
    }
    long long file_size = static_cast<long long>(fs::file_size(in_path, ec));
    bool sha_ok = false;
    std::string file_sha = sha256_file_hex(input, &sha_ok);
    if (!sha_ok) { std::cerr << "cannot read input file\n"; return 3; }

    TargetFullResult fr = full_verify_target(cfg, input);
    Json manifest;
    bool have_manifest = false;
    std::string dataset_id = get("dataset-id");
    if (dataset_id.empty()) dataset_id = basename_no_ext(input);
    ExpectedAnswer expected;
    bool file_sha_match = false, file_size_match = false;
    if (!manifest_path.empty()) {
        std::string err;
        int exit_code = 0;
        if (!load_manifest_file(manifest_path, manifest, err, exit_code)) {
            std::cerr << err << "\n";
            return exit_code;
        }
        const Json* ds = find_dataset(manifest, dataset_id);
        if (!ds) { std::cerr << "manifest does not contain dataset_id: " << dataset_id << "\n"; return 4; }
        if (!ds->has("file_sha256") || !ds->has("file_size_bytes") || !ds->has("standard_answer")) {
            std::cerr << "manifest dataset entry missing required fields\n";
            return 4;
        }
        expected = expected_from_json(ds->find("standard_answer"));
        file_sha_match = (file_sha == ds->get_string("file_sha256", ""));
        file_size_match = (file_size == ds->get_int("file_size_bytes", -1));
        have_manifest = true;
    }

    Json out = Json::object();
    out.set("schema_version", Json::string(kSchemaVersion));
    out.set("command", Json::string("verify-method"));
    out.set("method", Json::string(cfg.method));
    out.set("config_id", Json::string(cfg.config_id));
    out.set("dataset_id", Json::string(dataset_id));
    out.set("file_size_bytes", Json::integer(file_size));
    out.set("file_sha256", Json::string(file_sha));
    bool stats_match = false, hash_match = false;
    std::string status;
    std::string error_code, error_message;
    if (fr.unsupported) {
        status = "unsupported";
        error_code = fr.error.present ? fr.error.code : "E_UNSUPPORTED_FORMAT";
        error_message = fr.error.present ? fr.error.message : "method does not support this input format";
    } else if (!fr.ok) {
        status = "failed";
        error_code = fr.error.present ? fr.error.code : "E_INTERNAL";
        error_message = fr.error.present ? fr.error.message : "full verification failed";
    } else if (have_manifest) {
        std::string detail;
        stats_match = csv_light_match(fr.answer, expected.answer, &detail);
        hash_match = (fr.content_sha256 == expected.content_sha256);
        if (stats_match && hash_match && file_sha_match && file_size_match) {
            status = "ok";
        } else {
            status = "mismatch";
            error_code = "E_MISMATCH";
            error_message = !hash_match ? "content_sha256 mismatch" : (!stats_match ? (detail.empty() ? "stats mismatch" : detail) :
                            (!file_sha_match ? "file_sha256 mismatch" : "file_size_bytes mismatch"));
        }
    } else {
        status = "ok";
    }
    out.set("status", Json::string(status));
    out.set("supported", Json::boolean(!fr.unsupported));
    out.set("matches_standard", Json::boolean(status == "ok"));
    out.set("stats_match", Json::boolean(stats_match));
    out.set("content_hash_match", Json::boolean(hash_match));
    out.set("file_sha256_match", have_manifest ? Json::boolean(file_sha_match) : Json::null());
    out.set("file_size_match", have_manifest ? Json::boolean(file_size_match) : Json::null());
    if (fr.ok) out.set("actual", answer_to_json_obj(fr.answer, true, fr.content_sha256));
    else out.set("actual", Json::null());
    if (have_manifest) out.set("expected", answer_to_json_obj(expected.answer, true, expected.content_sha256));
    else out.set("expected", Json::null());
    if (error_code.empty()) out.set("error", Json::null());
    else {
        Json e = Json::object();
        e.set("code", Json::string(error_code));
        e.set("message", Json::string(error_message));
        out.set("error", e);
    }
    std::cout << out.dump(false) << "\n";
    return status == "ok" ? 0 : 1;
}

int cmd_verify_full(const std::map<std::string, std::string>& opts) {
    auto get = [&](const std::string& k) -> std::string {
        auto it = opts.find(k);
        return it == opts.end() ? std::string() : it->second;
    };
    std::string input = get("input"), manifest_path = get("manifest");
    if (input.empty() || manifest_path.empty()) {
        std::cerr << "verify-full requires --input <csv> --manifest <manifest.json> [--dataset-id <id>]\n";
        return 2;
    }
    std::string err;
    int exit_code = 0;
    Json manifest;
    if (!load_manifest_file(manifest_path, manifest, err, exit_code)) {
        std::cerr << err << "\n";
        return exit_code;
    }
    std::string dataset_id = get("dataset-id");
    if (dataset_id.empty()) dataset_id = basename_no_ext(input);
    const Json* ds = find_dataset(manifest, dataset_id);
    if (!ds) { std::cerr << "manifest does not contain dataset_id: " << dataset_id << "\n"; return 4; }
    if (!ds->has("file_sha256") || !ds->has("file_size_bytes") || !ds->has("standard_answer")) {
        std::cerr << "manifest dataset entry missing required fields\n";
        return 4;
    }
    std::error_code ec;
    fs::path in_path = path_from_utf8(input);
    if (!fs::exists(in_path, ec) || !fs::is_regular_file(in_path, ec)) {
        std::cerr << "input file not found: " << input << "\n";
        return 3;
    }
    long long file_size = static_cast<long long>(fs::file_size(in_path, ec));
    bool sha_ok = false;
    std::string file_sha = sha256_file_hex(input, &sha_ok);
    if (!sha_ok) { std::cerr << "cannot read input file\n"; return 3; }

    ExpectedAnswer expected = expected_from_json(ds->find("standard_answer"));
    FullVerifyOutcome fv = full_verify_file(input);
    std::string status;
    bool matches = false, stats_match = false, hash_match = false;
    bool file_sha_match = false, file_size_match = false;
    std::string error_code, error_message;
    file_sha_match = (file_sha == ds->get_string("file_sha256", ""));
    file_size_match = (file_size == ds->get_int("file_size_bytes", -1));

    if (!fv.parsed) {
        status = "failed";
        error_code = fv.error.code;
        error_message = fv.error.message;
    } else if (!expected.present) {
        status = "unverified";
    } else {
        std::string detail;
        stats_match = csv_light_match(fv.answer, expected.answer, &detail);
        hash_match = (fv.content_sha256 == expected.content_sha256);
        matches = stats_match && hash_match && file_sha_match && file_size_match;
        status = matches ? "ok" : "mismatch";
        if (!matches) {
            error_code = "E_MISMATCH";
            if (!hash_match) error_message = "content_sha256 mismatch";
            else if (!stats_match) error_message = detail.empty() ? "stats mismatch" : detail;
            else if (!file_sha_match) error_message = "file_sha256 mismatch";
            else error_message = "file_size_bytes mismatch";
        }
    }
    Json out = Json::object();
    out.set("schema_version", Json::string(kSchemaVersion));
    out.set("command", Json::string("verify-full"));
    out.set("dataset_id", Json::string(dataset_id));
    out.set("file_name", Json::string(basename_with_ext(input)));
    out.set("file_size_bytes", Json::integer(file_size));
    out.set("file_sha256", Json::string(file_sha));
    out.set("status", Json::string(status));
    out.set("matches_standard", Json::boolean(matches));
    out.set("stats_match", Json::boolean(stats_match));
    out.set("content_hash_match", Json::boolean(hash_match));
    out.set("file_sha256_match", Json::boolean(file_sha_match));
    out.set("file_size_match", Json::boolean(file_size_match));
    if (fv.parsed) {
        out.set("actual", answer_to_json_obj(fv.answer, true, fv.content_sha256));
    } else {
        out.set("actual", Json::null());
    }
    if (expected.present) {
        out.set("expected", answer_to_json_obj(expected.answer, true, expected.content_sha256));
    } else {
        out.set("expected", Json::null());
    }
    if (error_code.empty()) out.set("error", Json::null());
    else {
        Json e = Json::object();
        e.set("code", Json::string(error_code));
        e.set("message", Json::string(error_message));
        out.set("error", e);
    }
    std::cout << out.dump(false) << "\n";
    return status == "ok" ? 0 : 1;
}

void print_help() {
    std::cout << "CsvBenchCli " << kCoreVersion << " (" << kSchemaVersion << ")\n"
              << "Usage:\n"
              << "  CsvBenchCli.exe --version | --help\n"
              << "  CsvBenchCli.exe list-methods\n"
              << "  CsvBenchCli.exe environment [--seed <n>] [--out <environment.json>]\n"
              << "  CsvBenchCli.exe run-demo --method <A-F> --input <csv> --out <dir> [--config-id <id>] [--threads <n>] [--chunk-rows <n>] [--run-id <id>] [--phase demo|sample] [--dataset-id <id>] [--manifest <manifest.json>] [--environment <environment.json>]\n"
              << "  CsvBenchCli.exe run-batch --plan <batch_plan.json> --out <dir> [--resume] [--allow-formal]\n"
              << "  CsvBenchCli.exe verify-full --input <csv> --manifest <manifest.json> [--dataset-id <id>]\n"
              << "  CsvBenchCli.exe verify-method --method <A-F> --input <csv> [--config-id <id>] [--manifest <manifest.json>] [--dataset-id <id>]\n"
              << "  CsvBenchCli.exe summarize --runs <runs.jsonl> --out <summary.csv> [--plan <batch_plan.json> | --required-valid <n>]\n"
              << "  (internal) CsvBenchCli.exe worker --method <A-F> --config-id <id> --input <csv> --result <json> [--full-verify]\n"
              << "Safety: run-batch refuses phase=formal unless --allow-formal is passed after explicit user authorization.\n";
}

} // namespace

int main(int argc, char** argv) {
    (void)argc; (void)argv;
    SetConsoleOutputCP(CP_UTF8);
    std::ios::sync_with_stdio(false);
    std::vector<std::string> args;
    int wargc = 0;
    LPWSTR* wargv = CommandLineToArgvW(GetCommandLineW(), &wargc);
    if (wargv) {
        for (int i = 0; i < wargc; ++i) args.push_back(wide_to_utf8(wargv[i]));
        LocalFree(wargv);
    }
    if (args.size() < 2) { print_help(); return 2; }
    std::string cmd = args[1];
    if (cmd == "--version") { std::cout << "CsvBenchCli " << kCoreVersion << " (" << kSchemaVersion << ")\n"; return 0; }
    if (cmd == "--help" || cmd == "help") { print_help(); return 0; }
    if (cmd == "list-methods") return cmd_list_methods();
    if (cmd != "run-demo" && cmd != "verify-full" && cmd != "verify-method" && cmd != "run-batch" &&
        cmd != "environment" && cmd != "worker" && cmd != "summarize") {
        std::cerr << "unknown command: " << cmd << "\n";
        return 2;
    }
    std::map<std::string, std::string> opts;
    for (size_t i = 2; i < args.size(); ++i) {
        const std::string& a = args[i];
        if (a.rfind("--", 0) != 0) { std::cerr << "unexpected argument: " << a << "\n"; return 2; }
        std::string key = a.substr(2);
        if (key == "resume" || key == "allow-formal" || key == "full-verify") { opts[key] = "true"; continue; }
        if (i + 1 >= args.size()) { std::cerr << "missing value for " << a << "\n"; return 2; }
        opts[key] = args[++i];
    }
    try {
        if (cmd == "run-demo") return cmd_run_demo(opts);
        if (cmd == "verify-full") return cmd_verify_full(opts);
        if (cmd == "verify-method") return cmd_verify_method(opts);
        if (cmd == "run-batch") return cmd_run_batch(opts);
        if (cmd == "environment") return cmd_environment(opts);
        if (cmd == "worker") return cmd_worker(opts);
        return cmd_summarize(opts);
    } catch (const std::exception& e) {
        std::cerr << "internal error: " << e.what() << "\n";
        return 6;
    }
}
