#pragma once
#include <atomic>
#include <optional>
#include <string>
#include <vector>
#include "json.h"

namespace statflow {

// Set by Ctrl+C handler (or by the test-only cancel hook) to request cooperative cancellation.
extern std::atomic<bool> g_cancel_flag;

constexpr const char* kSchemaVersion = "statflow-v1";
constexpr const char* kProductName = "StatFlowCli";
constexpr const char* kProductVersion = "0.3.0-5.7c";
constexpr const char* kPreviewFailureHint = "检查输入 CSV 的引号转义（字段内双引号写成两个双引号）、换行与列数";

std::string now_utc_iso();
bool valid_request_id(const std::string& s);          // ^[A-Za-z0-9_.-]{1,64}$
std::string generate_request_id();
bool parse_strict_int64(const std::string& text, long long& out);
bool parse_strict_int(const std::string& text, int& out);
bool parse_strict_double_text(const std::string& text, double& out);

std::string get_env(const char* name, const std::string& def = "");
std::string executable_path();
std::string executable_dir();
unsigned long current_pid();

bool file_exists(const std::string& path);
bool is_regular_file(const std::string& path);
bool read_file_bytes(const std::string& path, std::string& out);
bool write_file_text(const std::string& path, const std::string& content);
// Returns offset of the first invalid UTF-8 byte sequence, or std::string::npos if valid.
size_t utf8_first_invalid(const std::string& s);

// Exit code contract (statflow-v1): 0 ok; 2 args; 3 IO; 4 data; 5 unsupported/missing dep; 6 not implemented; 7 cancelled; 8 internal.
int exit_code_for_error(const std::string& code);
std::string error_hint(const std::string& code);
std::string basename_of(const std::string& path);

Json producer_json();
Json str_or_null(const std::string& s);

// Program wall-clock origin set at start of main() (used by trial total_ms).
void init_program_start();
double ms_since_program_start();

} // namespace statflow
