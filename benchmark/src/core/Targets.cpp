#include "Targets.h"
#include "Json.h"
#include "PathUtil.h"
#include "ProcessRunner.h"
#include "Sha256.h"
#include "Validator.h"
#include "csv.hpp"
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <sstream>
#include <vector>

namespace csvbench {
namespace {
struct CsvHeader {
    std::vector<std::string> expected = {"id", "name", "region", "amount", "note"};
};

std::vector<std::string> split_commas(const std::string& line) {
    std::vector<std::string> out;
    std::string cur;
    for (char c : line) {
        if (c == ',') { out.push_back(cur); cur.clear(); }
        else cur.push_back(c);
    }
    out.push_back(cur);
    return out;
}

bool file_exists(const std::string& p) {
    std::ifstream in(path_from_utf8(p), std::ios::binary);
    return static_cast<bool>(in);
}

long long safe_peak_ws() {
    long long p = current_peak_ws_bytes();
    return p;
}

void append_u64_le(Sha256& h, uint64_t v) {
    uint8_t b[8];
    for (int i = 0; i < 8; ++i) b[i] = static_cast<uint8_t>((v >> (8 * i)) & 0xff);
    h.update(b, 8);
}

void hash_record(Sha256& h, const std::vector<std::string>& fields) {
    append_u64_le(h, static_cast<uint64_t>(fields.size()));
    for (const auto& field : fields) {
        append_u64_le(h, static_cast<uint64_t>(field.size()));
        h.update(field);
    }
}

std::optional<long long> fixed_int_param(const Config& cfg, const std::string& key) {
    Json j;
    std::string err;
    if (!Json::parse(cfg.fixed_params_json, j, err) || !j.is_object()) return std::nullopt;
    const Json* p = j.find(key);
    if (!p || p->type != Json::Type::Int) return std::nullopt;
    return p->ival;
}

bool config_is_v2_profile(const Config& cfg) {
    const std::string suf = "_v2";
    if (cfg.config_id.size() > suf.size() &&
        cfg.config_id.substr(cfg.config_id.size() - suf.size()) == suf) return true;
    return cfg.fixed_params_json.find("v2_single_pass_header") != std::string::npos;
}

// ---------- A: shared native streaming parser ----------
TargetResult parse_native_impl(const std::string& input_path, bool compute_hash, std::string* sha_out) {
    TargetResult res;
    long long baseline = current_working_set_bytes();
    res.baseline_ws_bytes = baseline;
    auto t0 = std::chrono::steady_clock::now();
    std::ifstream in(path_from_utf8(input_path), std::ios::binary);
    if (!in) { res.error = ErrorInfo::make("E_IO", "cannot open input file"); return res; }
    std::string line;
    if (!std::getline(in, line)) {
        res.error = ErrorInfo::make("E_MISSING_COLUMN", "missing header record");
        return res;
    }
    if (!line.empty() && line.back() == '\r') {
        res.error = ErrorInfo::make("E_CSV_PARSE", "CRLF is not allowed; protocol requires LF");
        return res;
    }
    if (line.find('"') != std::string::npos) {
        res.error = ErrorInfo::make("E_UNSUPPORTED_FORMAT", "A does not support quoted fields");
        return res;
    }
    auto header = split_commas(line);
    if (header.size() != 5 || header[0] != "id" || header[1] != "name" || header[2] != "region" ||
        header[3] != "amount" || header[4] != "note") {
        res.error = ErrorInfo::make("E_MISSING_COLUMN", "header does not match id,name,region,amount,note");
        return res;
    }
    Sha256 hasher;
    long long rows = 0, sum = 0, mn = 0, mx = 0;
    bool have = false;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') {
            res.error = ErrorInfo::make("E_CSV_PARSE", "CRLF is not allowed; protocol requires LF");
            return res;
        }
        if (line.find('"') != std::string::npos) {
            res.error = ErrorInfo::make("E_UNSUPPORTED_FORMAT", "A does not support quoted or multiline fields");
            return res;
        }
        auto f = split_commas(line);
        if (f.size() != 5) {
            res.error = ErrorInfo::make("E_COLUMN_COUNT", "data record does not have 5 columns");
            return res;
        }
        long long idv = 0, amt = 0;
        if (!parse_strict_int64(f[0], idv) || !parse_strict_int64(f[3], amt)) {
            res.error = ErrorInfo::make("E_BAD_INTEGER", "id or amount is not a strict decimal integer");
            return res;
        }
        if (!have) { mn = mx = amt; have = true; }
        else { if (amt < mn) mn = amt; if (amt > mx) mx = amt; }
        if ((amt > 0 && sum > std::numeric_limits<long long>::max() - amt) ||
            (amt < 0 && sum < std::numeric_limits<long long>::min() - amt)) {
            res.error = ErrorInfo::make("E_INTERNAL", "integer sum overflow");
            return res;
        }
        sum += amt;
        if (compute_hash) hash_record(hasher, f);
        ++rows;
    }
    if (in.bad()) { res.error = ErrorInfo::make("E_IO", "read failure"); return res; }
    auto t1 = std::chrono::steady_clock::now();
    res.elapsed_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
    res.total_ms = res.elapsed_ms;
    res.peak_ws_bytes = safe_peak_ws();
    if (res.peak_ws_bytes < 0) { res.error = ErrorInfo::make("E_MEMORY_MONITOR", "GetProcessMemoryInfo failed"); return res; }
    res.answer.row_count = rows;
    res.answer.column_count = 5;
    res.answer.sum = sum;
    if (rows > 0) {
        res.answer.min = mn;
        res.answer.max = mx;
        res.answer.mean = static_cast<double>(sum) / static_cast<double>(rows);
    }
    res.threads_actual = 1;
    if (compute_hash && sha_out) *sha_out = hasher.final_hex();
    res.ok = true;
    return res;
}

// ---------- B/C: shared csv-parser implementation ----------
TargetResult parse_csvparser_impl(const Config& cfg, const std::string& input_path,
                                  bool compute_hash, std::string* sha_out) {
    TargetResult res;
    long long baseline = current_working_set_bytes();
    res.baseline_ws_bytes = baseline;
    auto t0 = std::chrono::steady_clock::now();
    try {
        csv::CSVFormat fmt;
        fmt.delimiter(',').quote('"').no_header();
        if (cfg.method == "B") {
            fmt.threading(false);
        } else {
            fmt.threading(true);
            int n = cfg.threads_requested.value_or(0);
            fmt.speculative_parallel_threads(static_cast<size_t>(n < 0 ? 0 : n));
            auto min_bytes = fixed_int_param(cfg, "speculative_parallel_min_bytes");
            fmt.speculative_parallel_min_bytes(static_cast<size_t>(min_bytes && *min_bytes >= 0 ? *min_bytes : 1));
            auto chunk = fixed_int_param(cfg, "chunk_size");
            if (chunk && *chunk > 0) fmt.chunk_size(static_cast<size_t>(*chunk));
        }
        std::ifstream csv_stream(path_from_utf8(input_path), std::ios::binary);
        if (!csv_stream) {
            res.error = ErrorInfo::make("E_IO", "cannot open input file");
            return res;
        }
        csv::CSVReader reader(csv_stream, fmt);
        res.library_parse_worker_count = static_cast<int>(reader.parse_worker_count());
        res.library_threading = reader.get_format().is_threading_enabled() ? 1 : 0;
        res.library_chunk_size = static_cast<long long>(reader.get_format().get_chunk_size());
        Sha256 hasher;
        bool got_header = false;
        long long rows = 0, sum = 0, mn = 0, mx = 0;
        bool have = false;
        for (auto& row : reader) {
            if (!got_header) {
                if (row.size() != 5) {
                    res.error = ErrorInfo::make("E_MISSING_COLUMN", "header does not have 5 columns");
                    return res;
                }
                std::string h[5];
                for (int i = 0; i < 5; ++i) {
                    try { h[i] = row[i].get<std::string>(); }
                    catch (...) { res.error = ErrorInfo::make("E_CSV_PARSE", "cannot decode header field"); return res; }
                }
                if (h[0] != "id" || h[1] != "name" || h[2] != "region" || h[3] != "amount" || h[4] != "note") {
                    res.error = ErrorInfo::make("E_MISSING_COLUMN", "header does not match id,name,region,amount,note");
                    return res;
                }
                got_header = true;
                continue;
            }
            if (row.size() != 5) {
                res.error = ErrorInfo::make("E_COLUMN_COUNT", "data record does not have 5 columns");
                return res;
            }
            std::vector<std::string> fields;
            if (compute_hash) fields.resize(5);
            std::string id_s, amt_s;
            try {
                if (compute_hash) {
                    for (int i = 0; i < 5; ++i) fields[i] = row[i].get<std::string>();
                    id_s = fields[0];
                    amt_s = fields[3];
                } else {
                    id_s = row[0].get<std::string>();
                    amt_s = row[3].get<std::string>();
                }
            } catch (...) {
                res.error = ErrorInfo::make("E_CSV_PARSE", "cannot decode data field");
                return res;
            }
            long long idv = 0, amt = 0;
            if (!parse_strict_int64(id_s, idv) || !parse_strict_int64(amt_s, amt)) {
                res.error = ErrorInfo::make("E_BAD_INTEGER", "id or amount is not a strict decimal integer");
                return res;
            }
            if (!have) { mn = mx = amt; have = true; }
            else { if (amt < mn) mn = amt; if (amt > mx) mx = amt; }
            if ((amt > 0 && sum > std::numeric_limits<long long>::max() - amt) ||
                (amt < 0 && sum < std::numeric_limits<long long>::min() - amt)) {
                res.error = ErrorInfo::make("E_INTERNAL", "integer sum overflow");
                return res;
            }
            sum += amt;
            if (compute_hash) hash_record(hasher, fields);
            ++rows;
        }
        if (!got_header) {
            res.error = ErrorInfo::make("E_MISSING_COLUMN", "missing header record");
            return res;
        }
        res.library_speculative_chunks = static_cast<long long>(reader.speculative_diagnostics().chunks);
        auto t1 = std::chrono::steady_clock::now();
        res.elapsed_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
        res.total_ms = res.elapsed_ms;
        res.peak_ws_bytes = safe_peak_ws();
        if (res.peak_ws_bytes < 0) { res.error = ErrorInfo::make("E_MEMORY_MONITOR", "GetProcessMemoryInfo failed"); return res; }
        res.answer.row_count = rows;
        res.answer.column_count = 5;
        res.answer.sum = sum;
        if (rows > 0) {
            res.answer.min = mn;
            res.answer.max = mx;
            res.answer.mean = static_cast<double>(sum) / static_cast<double>(rows);
        }
        if (cfg.method == "B") res.threads_actual = 1;
        else res.threads_actual = std::nullopt;
        if (compute_hash && sha_out) *sha_out = hasher.final_hex();
        res.ok = true;
        return res;
    } catch (const std::exception& e) {
        res.error = ErrorInfo::make("E_CSV_PARSE", std::string("csv-parser error: ") + e.what());
        return res;
    } catch (...) {
        res.error = ErrorInfo::make("E_CSV_PARSE", "csv-parser unknown error");
        return res;
    }
}

// ---------- D/E/F: Python worker argument construction ----------
std::string python_executable() {
    const char* py_env = std::getenv("CSVBENCH_PYTHON");
    return (py_env && *py_env) ? py_env : "python";
}

bool append_python_worker_args(const Config& cfg, const std::string& input_path, bool full_verify,
                               std::vector<std::string>& args, ErrorInfo& err) {
    std::string worker = resolve_python_worker_script();
    if (worker.empty()) {
        err = ErrorInfo::make("E_IO", "python_worker.py not found (set CSVBENCH_PYTHON_WORKER)");
        return false;
    }
    args = {python_executable(), worker, "--method", cfg.method, "--input", input_path};
    if (cfg.chunk_rows) {
        args.push_back("--chunk-rows");
        args.push_back(std::to_string(*cfg.chunk_rows));
    }
    if (config_is_v2_profile(cfg)) args.push_back("--profile");
    if (config_is_v2_profile(cfg)) args.push_back("v2");
    if (full_verify) args.push_back("--full-verify");
    return true;
}
} // namespace

std::string resolve_python_worker_script() {
    const char* env = std::getenv("CSVBENCH_PYTHON_WORKER");
    if (env && *env && file_exists(env)) return env;
    std::string exe_dir = get_executable_dir();
    std::vector<std::string> candidates = {
        app_dir_join(exe_dir, "python_worker.py"),
        app_dir_join(exe_dir, "../src/python_worker.py"),
        app_dir_join(exe_dir, "../../src/python_worker.py"),
#ifdef CSVBENCH_SOURCE_DIR
        app_dir_join(CSVBENCH_SOURCE_DIR, "src/python_worker.py"),
#endif
    };
    for (const auto& c : candidates) if (file_exists(c)) return c;
    return std::string();
}

TargetResult NativeCsvTarget::run(const Config& cfg, const std::string& input_path) {
    (void)cfg;
    return parse_native_impl(input_path, false, nullptr);
}

TargetFullResult NativeCsvTarget::full_verify(const Config& cfg, const std::string& input_path) {
    (void)cfg;
    TargetFullResult out;
    std::string hash;
    TargetResult r = parse_native_impl(input_path, true, &hash);
    if (r.ok) {
        out.ok = true;
        out.answer = r.answer;
        out.content_sha256 = hash;
    } else {
        out.error = r.error;
        out.unsupported = (r.error.code == "E_UNSUPPORTED_FORMAT");
    }
    return out;
}

TargetResult CsvParserTarget::run(const Config& cfg, const std::string& input_path) {
    return parse_csvparser_impl(cfg, input_path, false, nullptr);
}

TargetFullResult CsvParserTarget::full_verify(const Config& cfg, const std::string& input_path) {
    TargetFullResult out;
    std::string hash;
    TargetResult r = parse_csvparser_impl(cfg, input_path, true, &hash);
    if (r.ok) {
        out.ok = true;
        out.answer = r.answer;
        out.content_sha256 = hash;
    } else {
        out.error = r.error;
        out.unsupported = (r.error.code == "E_UNSUPPORTED_FORMAT");
    }
    return out;
}

TargetResult PythonTarget::run(const Config& cfg, const std::string& input_path) {
    TargetResult res;
    std::vector<std::string> args;
    if (!append_python_worker_args(cfg, input_path, false, args, res.error)) return res;
    ChildProcessResult child = run_child_capture_args(args);
    if (!child.started) {
        res.error = ErrorInfo::make("E_CHILD_EXIT", child.launch_error.empty() ? "cannot start python child" : child.launch_error);
        return res;
    }
    Json j;
    std::string jerr;
    std::string payload = child.stdout_text;
    while (!payload.empty() && (payload.back() == '\n' || payload.back() == '\r' || payload.back() == ' ')) payload.pop_back();
    size_t last_nl = payload.find_last_of('\n');
    if (last_nl != std::string::npos) payload = payload.substr(last_nl + 1);
    if (payload.empty() || !Json::parse(payload, j, jerr) || !j.is_object()) {
        res.error = ErrorInfo::make("E_CHILD_EXIT", "python worker produced no valid JSON (exit=" +
                                    std::to_string(child.exit_code) + "): " + child.stderr_text.substr(0, 200));
        return res;
    }
    if (!j.get_bool("ok", false)) {
        const Json* err = j.find("error");
        std::string code = (err && err->get_string("code", "").size()) ? err->get_string("code") : "E_INTERNAL";
        std::string msg = (err && err->get_string("message", "").size()) ? err->get_string("message") : "python worker error";
        res.error = ErrorInfo::make(code, msg);
        return res;
    }
    if (!j.has("peak_ws_bytes") || !j.find("peak_ws_bytes")->is_number() ||
        !j.has("baseline_ws_bytes") || !j.find("baseline_ws_bytes")->is_number()) {
        res.error = ErrorInfo::make("E_MEMORY_MONITOR", "python worker did not report working set");
        return res;
    }
    res.answer.row_count = j.get_int("row_count");
    res.answer.column_count = j.get_int("column_count");
    res.answer.sum = j.get_int("sum");
    const Json* mn = j.find("min");
    const Json* mx = j.find("max");
    const Json* mean = j.find("mean");
    if (mn && mn->is_number()) res.answer.min = mn->type == Json::Type::Int ? mn->ival : static_cast<long long>(mn->dval);
    if (mx && mx->is_number()) res.answer.max = mx->type == Json::Type::Int ? mx->ival : static_cast<long long>(mx->dval);
    if (mean && mean->is_number()) res.answer.mean = mean->type == Json::Type::Int ? static_cast<double>(mean->ival) : mean->dval;
    res.elapsed_ms = j.find("elapsed_ms") && j.find("elapsed_ms")->is_number()
                         ? (j.find("elapsed_ms")->type == Json::Type::Int ? static_cast<double>(j.find("elapsed_ms")->ival) : j.find("elapsed_ms")->dval)
                         : 0.0;
    res.total_ms = child.wall_ms;
    res.baseline_ws_bytes = j.get_int("baseline_ws_bytes");
    res.peak_ws_bytes = j.get_int("peak_ws_bytes");
    if (cfg.method == "D") res.threads_actual = 1;
    else res.threads_actual = std::nullopt;
    res.ok = true;
    return res;
}

TargetFullResult PythonTarget::full_verify(const Config& cfg, const std::string& input_path) {
    TargetFullResult out;
    std::vector<std::string> args;
    if (!append_python_worker_args(cfg, input_path, true, args, out.error)) return out;
    ChildProcessResult child = run_child_capture_args_timed(args, 1800000);
    if (!child.started) {
        out.error = ErrorInfo::make("E_CHILD_EXIT", child.launch_error.empty() ? "cannot start python child" : child.launch_error);
        return out;
    }
    if (child.timed_out) {
        out.error = ErrorInfo::make("E_TIMEOUT", "python full verification timed out");
        return out;
    }
    Json j;
    std::string jerr;
    std::string payload = child.stdout_text;
    while (!payload.empty() && (payload.back() == '\n' || payload.back() == '\r' || payload.back() == ' ')) payload.pop_back();
    size_t last_nl = payload.find_last_of('\n');
    if (last_nl != std::string::npos) payload = payload.substr(last_nl + 1);
    if (payload.empty() || !Json::parse(payload, j, jerr) || !j.is_object()) {
        out.error = ErrorInfo::make("E_CHILD_EXIT", "python worker produced no valid JSON (exit=" +
                                    std::to_string(child.exit_code) + "): " + child.stderr_text.substr(0, 200));
        return out;
    }
    if (!j.get_bool("ok", false)) {
        const Json* err = j.find("error");
        std::string code = (err && err->get_string("code", "").size()) ? err->get_string("code") : "E_INTERNAL";
        std::string msg = (err && err->get_string("message", "").size()) ? err->get_string("message") : "python worker error";
        out.error = ErrorInfo::make(code, msg);
        out.unsupported = (code == "E_UNSUPPORTED_FORMAT");
        return out;
    }
    out.answer.row_count = j.get_int("row_count");
    out.answer.column_count = j.get_int("column_count");
    out.answer.sum = j.get_int("sum");
    const Json* mn = j.find("min");
    const Json* mx = j.find("max");
    const Json* mean = j.find("mean");
    if (mn && mn->is_number()) out.answer.min = mn->type == Json::Type::Int ? mn->ival : static_cast<long long>(mn->dval);
    if (mx && mx->is_number()) out.answer.max = mx->type == Json::Type::Int ? mx->ival : static_cast<long long>(mx->dval);
    if (mean && mean->is_number()) out.answer.mean = mean->type == Json::Type::Int ? static_cast<double>(mean->ival) : mean->dval;
    out.content_sha256 = j.get_string("content_sha256", "");
    if (out.content_sha256.size() != 64) {
        out.error = ErrorInfo::make("E_INTERNAL", "python full verification missing content_sha256");
        return out;
    }
    out.ok = true;
    return out;
}

std::unique_ptr<ICsvTarget> make_target(const Config& cfg) {
    if (cfg.method == "A") return std::make_unique<NativeCsvTarget>();
    if (cfg.method == "B" || cfg.method == "C") return std::make_unique<CsvParserTarget>();
    if (cfg.method == "D" || cfg.method == "E" || cfg.method == "F") return std::make_unique<PythonTarget>();
    return nullptr;
}

TargetFullResult full_verify_target(const Config& cfg, const std::string& input_path) {
    auto target = make_target(cfg);
    if (!target) {
        TargetFullResult out;
        out.error = ErrorInfo::make("E_INTERNAL", "no target for method " + cfg.method);
        return out;
    }
    return target->full_verify(cfg, input_path);
}

} // namespace csvbench
