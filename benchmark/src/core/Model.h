#pragma once
#include <optional>
#include <string>
#include <vector>

namespace csvbench {

constexpr const char* kSchemaVersion = "csvbench-v1";
constexpr const char* kCoreVersion = "0.3.0-audit";

struct Config {
    std::string config_id;
    std::string method;          // A..F
    std::string mode;
    std::string library;
    std::string library_version;
    std::optional<int> threads_requested;
    std::optional<int> chunk_rows;
    std::string fixed_params_json; // canonical compact JSON, keys sorted
    std::string config_key;
};

struct Answer {
    long long row_count = 0;
    long long column_count = 0;
    long long sum = 0;
    std::optional<long long> min;
    std::optional<long long> max;
    std::optional<double> mean;
};

struct ExpectedAnswer {
    bool present = false;
    Answer answer;
    std::string content_sha256;
};

struct ErrorInfo {
    bool present = false;
    std::string code;
    std::string message;
    static ErrorInfo none() { return ErrorInfo{}; }
    static ErrorInfo make(const std::string& c, const std::string& m) { ErrorInfo e; e.present = true; e.code = c; e.message = m; return e; }
};

struct RunRecord {
    std::string schema_version = kSchemaVersion;
    std::string batch_id;
    std::string run_id;
    std::string phase;
    int repeat_index = 1;
    std::string environment_id;
    std::string dataset_id;
    std::string file_sha256;
    long long file_size_bytes = 0;
    std::string data_type;
    std::string method;
    std::string config_id;
    std::string mode;
    std::optional<int> threads_requested;
    std::optional<int> threads_actual;
    std::optional<int> chunk_rows;
    std::optional<double> elapsed_ms;
    std::optional<double> total_ms;
    std::optional<long long> baseline_ws_bytes;
    std::optional<long long> peak_ws_bytes;
    std::optional<long long> row_count;
    std::optional<long long> column_count;
    std::optional<long long> sum;
    std::optional<long long> min;
    std::optional<long long> max;
    std::optional<double> mean;
    std::optional<std::string> check_id;
    std::string status = "failed";
    bool valid = false;
    ErrorInfo error;
};

struct CheckRecord {
    std::string check_id;
    std::string check_scope = "run"; // run | binding
    std::string batch_id;
    std::string environment_id;
    std::string phase;
    std::string run_id; // empty for binding
    std::string dataset_id;
    std::string file_sha256;
    std::string method;
    std::string config_id;
    std::string check_type = "light"; // light | full
    std::optional<long long> expected_row_count, expected_column_count, expected_sum;
    std::optional<long long> expected_min, expected_max;
    std::optional<double> expected_mean;
    std::string expected_content_sha256;
    std::optional<long long> actual_row_count, actual_column_count, actual_sum;
    std::optional<long long> actual_min, actual_max;
    std::optional<double> actual_mean;
    std::string actual_content_sha256;
    std::string result = "failed";
    bool valid = false;
    std::string error_code;
    std::string error_message;
};

const std::vector<Config>& registered_configs();
const Config* find_config(const std::string& config_id);
// Resolves default config or a registered/new configuration derived from method + flags.
bool resolve_config(const std::string& method, const std::string& config_id,
                    const std::optional<int>& threads, const std::optional<int>& chunk_rows,
                    Config& out, std::string& error);

std::string canonical_fixed_params(const std::string& json_compact_sorted);
std::string make_config_key(const Config& c);
std::string method_display_name(const std::string& method);
bool is_valid_method(const std::string& method);
bool parse_strict_int64(const std::string& text, long long& out);
bool parse_strict_int(const std::string& text, int& out);
bool parse_double_text(const std::string& text, double& out);
std::string now_utc_iso();
std::string json_escape_csv(const std::string& s);
std::string fmt_num_opt(const std::optional<double>& v);
std::string fmt_int_opt(const std::optional<long long>& v);

bool csv_light_match(const Answer& actual, const Answer& expected, std::string* detail = nullptr);
std::string status_for_error_code(const std::string& code);

} // namespace csvbench
