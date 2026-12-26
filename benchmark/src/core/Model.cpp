#include "Model.h"
#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <limits>
#include <map>

namespace csvbench {
namespace {
Config make_cfg(const std::string& id, const std::string& method, const std::string& mode,
                const std::string& lib, const std::string& ver,
                std::optional<int> threads, std::optional<int> chunk, const std::string& fixed) {
    Config c;
    c.config_id = id; c.method = method; c.mode = mode; c.library = lib; c.library_version = ver;
    c.threads_requested = threads; c.chunk_rows = chunk; c.fixed_params_json = fixed;
    c.config_key = make_config_key(c);
    return c;
}
const char* kEFixed =
    "{\"dtype\":{\"amount\":\"int64\",\"id\":\"int64\",\"name\":\"string\",\"note\":\"string\",\"region\":\"string\"},"
    "\"engine\":\"c\",\"keep_default_na\":false}";
const char* kEFixedV2 =
    "{\"dtype\":{\"amount\":\"int64\",\"id\":\"int64\",\"name\":\"string\",\"note\":\"string\",\"region\":\"string\"},"
    "\"engine\":\"c\",\"implementation\":\"v2_single_pass_header\",\"keep_default_na\":false}";
std::string fFixed(int chunk) {
    return "{\"chunksize\":" + std::to_string(chunk) +
           ",\"dtype\":{\"amount\":\"int64\",\"id\":\"int64\",\"name\":\"string\",\"note\":\"string\",\"region\":\"string\"},"
           "\"engine\":\"c\",\"keep_default_na\":false}";
}
std::string fFixedV2(int chunk) {
    return "{\"chunksize\":" + std::to_string(chunk) +
           ",\"dtype\":{\"amount\":\"int64\",\"id\":\"int64\",\"name\":\"string\",\"note\":\"string\",\"region\":\"string\"},"
           "\"engine\":\"c\",\"implementation\":\"v2_single_pass_header\",\"keep_default_na\":false}";
}
std::string cFixedBufParams(size_t chunk_bytes) {
    return "{\"chunk_size\":" + std::to_string(chunk_bytes) +
           ",\"speculative_parallel_min_bytes\":1,\"threading\":true}";
}
} // namespace

std::string make_config_key(const Config& c) {
    std::string t = c.threads_requested ? std::to_string(*c.threads_requested) : "na";
    std::string ch = c.chunk_rows ? std::to_string(*c.chunk_rows) : "na";
    return c.method + "|" + c.mode + "|" + c.library + "@" + c.library_version + "|t=" + t + "|c=" + ch +
           "|p=" + c.fixed_params_json;
}

const std::vector<Config>& registered_configs() {
    static const std::vector<Config> cfgs = [] {
        std::vector<Config> v;
        v.push_back(make_cfg("A_native_v1", "A", "native_stream", "csvbench-native", "core-0.1.0",
                             1, std::nullopt, "{\"parser\":\"native_streaming\"}"));
        v.push_back(make_cfg("B_sync_csvparser_v5.10.1", "B", "sync", "vincentlaucsb/csv-parser", "5.10.1",
                             1, std::nullopt, "{\"threading\":false}"));
        v.push_back(make_cfg("C_par2_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1",
                             2, std::nullopt, "{\"speculative_parallel_min_bytes\":1,\"threading\":true}"));
        v.push_back(make_cfg("C_par4_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1",
                             4, std::nullopt, "{\"speculative_parallel_min_bytes\":1,\"threading\":true}"));
        v.push_back(make_cfg("C_par8_csvparser_v5.10.1", "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1",
                             8, std::nullopt, "{\"speculative_parallel_min_bytes\":1,\"threading\":true}"));
        v.push_back(make_cfg("C_auto_csvparser_v5.10.1", "C", "parallel_auto", "vincentlaucsb/csv-parser", "5.10.1",
                             0, std::nullopt, "{\"speculative_parallel_min_bytes\":1,\"threading\":true}"));
        v.push_back(make_cfg("D_py3.13.5_csv", "D", "py_stream", "CPython-stdlib-csv", "3.13.5",
                             1, std::nullopt, "{\"encoding\":\"utf-8\",\"newline\":\"\"}"));
        v.push_back(make_cfg("E_pandas3.0.1_full", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5",
                             std::nullopt, std::nullopt, kEFixed));
        v.push_back(make_cfg("E_pandas3.0.1_full_v2", "E", "pandas_full", "pandas", "3.0.1+numpy2.3.1+py3.13.5",
                             std::nullopt, std::nullopt, kEFixedV2));
        v.push_back(make_cfg("F_pandas3.0.1_c2", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5",
                             std::nullopt, 2, fFixed(2)));
        v.push_back(make_cfg("F_pandas3.0.1_c50000", "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5",
                             std::nullopt, 50000, fFixed(50000)));
        return v;
    }();
    return cfgs;
}

const Config* find_config(const std::string& config_id) {
    for (const auto& c : registered_configs()) if (c.config_id == config_id) return &c;
    static std::map<std::string, Config> dynamic_cfgs;
    auto it = dynamic_cfgs.find(config_id);
    if (it != dynamic_cfgs.end()) return &it->second;
    // Dynamic registered-by-formula configs (C_parN, F_cN); protocol allows new IDs following the same formula.
    const std::string cpre = "C_par", csuf = "_csvparser_v5.10.1";
    if (config_id.rfind(cpre, 0) == 0 && config_id.size() > cpre.size() + csuf.size() &&
        config_id.substr(config_id.size() - csuf.size()) == csuf) {
        std::string mid = config_id.substr(cpre.size(), config_id.size() - cpre.size() - csuf.size());
        // C_par<N>_buf<MB>m_csvparser_v5.10.1: explicit fixed total read buffer (MB*1,000,000 bytes)
        const std::string btag = "_buf";
        size_t bp = mid.find(btag);
        if (bp != std::string::npos && mid.size() > bp + btag.size() + 1 && mid.back() == 'm') {
            std::string ns = mid.substr(0, bp);
            std::string mbs = mid.substr(bp + btag.size(), mid.size() - bp - btag.size() - 1);
            int n = 0, mb = 0;
            if (parse_strict_int(ns, n) && n >= 1 && parse_strict_int(mbs, mb) && mb >= 1) {
                size_t bytes = static_cast<size_t>(mb) * 1000000ull;
                Config c = make_cfg(config_id, "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", n,
                                    std::nullopt, cFixedBufParams(bytes));
                auto res = dynamic_cfgs.emplace(config_id, c);
                return &res.first->second;
            }
        }
        int n = 0;
        if (parse_strict_int(mid, n) && n >= 1) {
            Config c = make_cfg(config_id, "C", "parallel_fixed", "vincentlaucsb/csv-parser", "5.10.1", n,
                                std::nullopt, "{\"speculative_parallel_min_bytes\":1,\"threading\":true}");
            auto res = dynamic_cfgs.emplace(config_id, c);
            return &res.first->second;
        }
    }
    const std::string fpre = "F_pandas3.0.1_c";
    if (config_id.rfind(fpre, 0) == 0 && config_id.size() > fpre.size()) {
        std::string mid = config_id.substr(fpre.size());
        bool v2 = false;
        if (mid.size() > 3 && mid.substr(mid.size() - 3) == "_v2") {
            v2 = true;
            mid = mid.substr(0, mid.size() - 3);
        }
        int n = 0;
        if (parse_strict_int(mid, n) && n >= 1) {
            Config c = make_cfg(config_id, "F", "pandas_chunk", "pandas", "3.0.1+numpy2.3.1+py3.13.5",
                                std::nullopt, n, v2 ? fFixedV2(n) : fFixed(n));
            auto res = dynamic_cfgs.emplace(config_id, c);
            return &res.first->second;
        }
    }
    return nullptr;
}

bool resolve_config(const std::string& method, const std::string& config_id,
                    const std::optional<int>& threads, const std::optional<int>& chunk_rows,
                    Config& out, std::string& error) {
    if (!is_valid_method(method)) { error = "unknown method: " + method; return false; }
    Config base;
    if (!config_id.empty()) {
        const Config* found = find_config(config_id);
        if (!found) { error = "unknown config_id: " + config_id; return false; }
        base = *found;
        if (base.method != method) { error = "config_id " + config_id + " belongs to method " + base.method; return false; }
    } else {
        if (method == "A") base = *find_config("A_native_v1");
        else if (method == "B") base = *find_config("B_sync_csvparser_v5.10.1");
        else if (method == "C") base = *find_config("C_par2_csvparser_v5.10.1");
        else if (method == "D") base = *find_config("D_py3.13.5_csv");
        else if (method == "E") base = *find_config("E_pandas3.0.1_full");
        else base = *find_config("F_pandas3.0.1_c50000");
    }
    if (threads) {
        if (method == "C") {
            int n = *threads;
            if (base.threads_requested && *base.threads_requested != n) {
                error = "--threads conflicts with --config-id";
                return false;
            }
            if (n == 0) base = *find_config("C_auto_csvparser_v5.10.1");
            else if (n == 2) base = *find_config("C_par2_csvparser_v5.10.1");
            else if (n == 4) base = *find_config("C_par4_csvparser_v5.10.1");
            else if (n == 8) base = *find_config("C_par8_csvparser_v5.10.1");
            else if (n >= 1) {
                base = make_cfg("C_par" + std::to_string(n) + "_csvparser_v5.10.1", "C", "parallel_fixed",
                                "vincentlaucsb/csv-parser", "5.10.1", n, std::nullopt,
                                "{\"speculative_parallel_min_bytes\":1,\"threading\":true}");
            } else { error = "invalid --threads"; return false; }
        } else {
            std::optional<int> current = base.threads_requested;
            if (!current || *current != *threads) { error = "--threads is not configurable for method " + method; return false; }
        }
    }
    if (chunk_rows) {
        if (method != "F") { error = "--chunk-rows is only valid for method F"; return false; }
        int n = *chunk_rows;
        if (n <= 0) { error = "--chunk-rows must be >= 1"; return false; }
        if (base.chunk_rows && *base.chunk_rows != n) { error = "--chunk-rows conflicts with --config-id"; return false; }
        if (n == 2) base = *find_config("F_pandas3.0.1_c2");
        else if (n == 50000) base = *find_config("F_pandas3.0.1_c50000");
        else {
            base = make_cfg("F_pandas3.0.1_c" + std::to_string(n), "F", "pandas_chunk", "pandas",
                            "3.0.1+numpy2.3.1+py3.13.5", std::nullopt, n, fFixed(n));
        }
    }
    out = base;
    return true;
}

std::string method_display_name(const std::string& method) {
    if (method == "A") return "C++ 原生";
    if (method == "B") return "C++ 同步";
    if (method == "C") return "C++ 并行";
    if (method == "D") return "Python csv";
    if (method == "E") return "pandas 全量";
    if (method == "F") return "pandas 分块";
    return method;
}

bool is_valid_method(const std::string& method) {
    return method.size() == 1 && method[0] >= 'A' && method[0] <= 'F';
}

bool parse_strict_int64(const std::string& text, long long& out) {
    if (text.empty()) return false;
    size_t i = 0;
    bool neg = false;
    if (text[0] == '-') { neg = true; i = 1; if (text.size() == 1) return false; }
    unsigned long long acc = 0;
    const unsigned long long limit_pos = static_cast<unsigned long long>(std::numeric_limits<long long>::max());
    const unsigned long long limit_neg = limit_pos + 1ull;
    for (; i < text.size(); ++i) {
        unsigned char c = static_cast<unsigned char>(text[i]);
        if (c < '0' || c > '9') return false;
        unsigned digit = c - '0';
        unsigned long long limit = neg ? limit_neg : limit_pos;
        if (acc > (limit - digit) / 10ull) return false;
        acc = acc * 10ull + digit;
    }
    if (neg) {
        if (acc == limit_neg) out = std::numeric_limits<long long>::min();
        else out = -static_cast<long long>(acc);
    } else {
        out = static_cast<long long>(acc);
    }
    return true;
}

bool parse_strict_int(const std::string& text, int& out) {
    long long v;
    if (!parse_strict_int64(text, v)) return false;
    if (v < std::numeric_limits<int>::min() || v > std::numeric_limits<int>::max()) return false;
    out = static_cast<int>(v);
    return true;
}

bool parse_double_text(const std::string& text, double& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    errno = 0;
    double v = std::strtod(text.c_str(), &end);
    if (!end || *end != '\0' || errno == ERANGE || !std::isfinite(v)) return false;
    out = v;
    return true;
}

std::string now_utc_iso() {
    std::time_t t = std::time(nullptr);
    std::tm tm{};
#ifdef _WIN32
    gmtime_s(&tm, &t);
#else
    gmtime_r(&t, &tm);
#endif
    char buf[32];
    std::strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &tm);
    return std::string(buf);
}

std::string json_escape_csv(const std::string& s) {
    bool need = false;
    for (char c : s) if (c == ',' || c == '"' || c == '\n' || c == '\r') { need = true; break; }
    if (!need) return s;
    std::string out = "\"";
    for (char c : s) {
        if (c == '"') out += "\"\"";
        else out.push_back(c);
    }
    out.push_back('"');
    return out;
}

std::string fmt_num_opt(const std::optional<double>& v) {
    if (!v) return std::string();
    char buf[64];
    if (std::fabs(*v - std::round(*v)) < 1e-12 && std::fabs(*v) < 1e15) {
        long long iv = static_cast<long long>(std::llround(*v));
        std::snprintf(buf, sizeof(buf), "%lld", iv);
    } else {
        std::snprintf(buf, sizeof(buf), "%.6f", *v);
        std::string s(buf);
        while (!s.empty() && s.back() == '0') s.pop_back();
        if (!s.empty() && s.back() == '.') s.pop_back();
        return s;
    }
    return std::string(buf);
}

std::string fmt_int_opt(const std::optional<long long>& v) {
    return v ? std::to_string(*v) : std::string();
}

bool csv_light_match(const Answer& actual, const Answer& expected, std::string* detail) {
    if (actual.row_count != expected.row_count) { if (detail) *detail = "row_count mismatch"; return false; }
    if (actual.column_count != expected.column_count) { if (detail) *detail = "column_count mismatch"; return false; }
    if (actual.sum != expected.sum) { if (detail) *detail = "sum mismatch: actual " + std::to_string(actual.sum) + " expected " + std::to_string(expected.sum); return false; }
    if (actual.min != expected.min) { if (detail) *detail = "min mismatch"; return false; }
    if (actual.max != expected.max) { if (detail) *detail = "max mismatch"; return false; }
    if (actual.mean.has_value() != expected.mean.has_value()) { if (detail) *detail = "mean presence mismatch"; return false; }
    if (actual.mean && expected.mean) {
        double diff = std::fabs(*actual.mean - *expected.mean);
        double tol = 1e-9 * std::max(1.0, std::max(std::fabs(*actual.mean), std::fabs(*expected.mean)));
        if (!(diff <= 1e-9 || diff <= tol)) {
            if (detail) *detail = "mean mismatch";
            return false;
        }
    }
    return true;
}

std::string status_for_error_code(const std::string& code) {
    if (code == "E_UNSUPPORTED_FORMAT") return "unsupported";
    return "failed";
}

} // namespace csvbench
