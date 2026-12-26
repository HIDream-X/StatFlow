#include "util.h"
#include "pathutil.h"
#include <windows.h>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <random>
#include <thread>

namespace statflow {

std::atomic<bool> g_cancel_flag{false};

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

bool valid_request_id(const std::string& s) {
    if (s.empty() || s.size() > 64) return false;
    for (unsigned char c : s) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '_' || c == '.' || c == '-';
        if (!ok) return false;
    }
    return true;
}

std::string generate_request_id() {
    std::time_t t = std::time(nullptr);
    std::tm tm{};
#ifdef _WIN32
    gmtime_s(&tm, &t);
#else
    gmtime_r(&t, &tm);
#endif
    char buf[32];
    std::strftime(buf, sizeof(buf), "%Y%m%dT%H%M%SZ", &tm);
    std::random_device rd;
    unsigned v = rd() & 0xffffu;
    char hex[8];
    std::snprintf(hex, sizeof(hex), "%04x", v);
    return std::string("req_") + buf + "_" + hex;
}

bool parse_strict_int64(const std::string& text, long long& out) {
    if (text.empty()) return false;
    size_t i = 0;
    bool neg = false;
    if (text[0] == '-') { neg = true; i = 1; if (text.size() == 1) return false; }
    unsigned long long acc = 0;
    const unsigned long long limit_pos = static_cast<unsigned long long>(9223372036854775807LL);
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
        if (acc == limit_neg) out = (-9223372036854775807LL - 1);
        else out = -static_cast<long long>(acc);
    } else {
        out = static_cast<long long>(acc);
    }
    return true;
}

bool parse_strict_int(const std::string& text, int& out) {
    long long v = 0;
    if (!parse_strict_int64(text, v)) return false;
    if (v < -2147483648LL || v > 2147483647LL) return false;
    out = static_cast<int>(v);
    return true;
}

bool parse_strict_double_text(const std::string& text, double& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    errno = 0;
    double v = std::strtod(text.c_str(), &end);
    if (!end || *end != '\0' || errno == ERANGE || !std::isfinite(v)) return false;
    out = v;
    return true;
}

std::string get_env(const char* name, const std::string& def) {
    wchar_t buf[4096];
    DWORD n = GetEnvironmentVariableW(utf8_to_wide(name).c_str(), buf, 4096);
    if (n == 0 || n >= 4096) return def;
    return wide_to_utf8(std::wstring(buf, n));
}

std::string executable_path() {
    std::vector<wchar_t> buf(32768);
    DWORD n = GetModuleFileNameW(nullptr, buf.data(), static_cast<DWORD>(buf.size()));
    if (n == 0 || n >= buf.size()) return std::string();
    return wide_to_utf8(std::wstring(buf.data(), n));
}

std::string executable_dir() {
    std::string p = executable_path();
    if (p.empty()) return ".";
    size_t q = p.find_last_of("\\/");
    if (q == std::string::npos) return ".";
    return p.substr(0, q);
}

unsigned long current_pid() { return static_cast<unsigned long>(GetCurrentProcessId()); }

bool file_exists(const std::string& path) {
    std::filesystem::path p = path_from_utf8(path);
    std::error_code ec;
    return std::filesystem::exists(p, ec);
}

bool is_regular_file(const std::string& path) {
    std::filesystem::path p = path_from_utf8(path);
    std::error_code ec;
    return std::filesystem::is_regular_file(p, ec);
}

bool read_file_bytes(const std::string& path, std::string& out) {
    std::ifstream in(path_from_utf8(path), std::ios::binary);
    if (!in) return false;
    in.seekg(0, std::ios::end);
    std::streamoff len = in.tellg();
    in.clear();
    in.seekg(0, std::ios::beg);
    out.clear();
    if (len > 0) out.reserve(static_cast<size_t>(len));
    char buf[65536];
    while (in) {
        in.read(buf, sizeof(buf));
        std::streamsize got = in.gcount();
        if (got > 0) out.append(buf, static_cast<size_t>(got));
    }
    return !in.bad();
}

bool write_file_text(const std::string& path, const std::string& content) {
    std::filesystem::path p = path_from_utf8(path);
    std::error_code ec;
    if (p.has_parent_path()) std::filesystem::create_directories(p.parent_path(), ec);
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    if (!out) return false;
    out.write(content.data(), static_cast<std::streamsize>(content.size()));
    out.flush();
    return static_cast<bool>(out);
}

size_t utf8_first_invalid(const std::string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t need = 0;
        unsigned cp = 0;
        if (c >= 0xC2 && c <= 0xDF) { need = 1; cp = c & 0x1F; }
        else if (c >= 0xE0 && c <= 0xEF) { need = 2; cp = c & 0x0F; }
        else if (c >= 0xF0 && c <= 0xF4) { need = 3; cp = c & 0x07; }
        else return i;
        if (i + need >= n) return i;
        for (size_t k = 1; k <= need; ++k) {
            unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return i;
            cp = (cp << 6) | (cc & 0x3F);
        }
        if (need == 2) {
            if (cp < 0x800) return i;
            if (cp >= 0xD800 && cp <= 0xDFFF) return i;
        } else if (need == 3) {
            if (cp < 0x10000 || cp > 0x10FFFF) return i;
        }
        i += need + 1;
    }
    return std::string::npos;
}

int exit_code_for_error(const std::string& code) {
    if (code == "E_ARG" || code == "E_REQUEST_ID" || code == "E_UNKNOWN_OPERATION" ||
        code == "E_UNKNOWN_ENGINE" || code == "E_UNKNOWN_CONFIG" ||
        code == "E_ENGINE_CONFIG_MISMATCH" || code == "E_DICTIONARY" || code == "E_INVALID_ANALYSIS") return 2;
    if (code == "E_IO_READ" || code == "E_IO_WRITE") return 3;
    if (code == "E_EMPTY_INPUT" || code == "E_INVALID_UTF8" || code == "E_UNCLOSED_QUOTE" ||
        code == "E_QUOTE_SYNTAX" || code == "E_BAD_LINE_ENDING" || code == "E_COLUMN_COUNT") return 4;
    if (code == "E_ENGINE_UNSUPPORTED" || code == "E_MISSING_DEPENDENCY") return 5;
    if (code == "E_NOT_IMPLEMENTED") return 6;
    if (code == "E_CANCELLED") return 7;
    return 8;
}

std::string error_hint(const std::string& code) {
    if (code == "E_IO_READ") return "检查输入/输出路径是否存在、是否有读取或写入权限";
    if (code == "E_IO_WRITE") return "检查 --out 路径所在目录是否可写";
    if (code == "E_ENGINE_UNSUPPORTED") return "该引擎不支持当前输入格式，请显式选择可用引擎（不会自动切换）";
    if (code == "E_MISSING_DEPENDENCY") return "检查 Python 可执行文件与 statflow_worker.py 是否可用";
    if (code == "E_INVALID_UTF8") return "请将输入另存为 UTF-8 编码";
    if (code == "E_ARG") return "检查命令行参数（可用 --help 查看），包括复核日志内容";
    if (code == "E_DICTIONARY") return "按 details.path 修正字典字段；字典校验失败时不产生分析结果";
    if (code == "E_INVALID_ANALYSIS") return "export 只接受成功的 analyze 结果（operation=analyze、status=ok、results 非空）；请先重新运行 analyze";
    if (code == "E_UNKNOWN_ENGINE" || code == "E_UNKNOWN_CONFIG" || code == "E_ENGINE_CONFIG_MISMATCH")
        return "检查 --engine 与 --config-id；StatFlow 产品默认配置见接口规范（旧 v1 配置不作为产品配置）";
    return kPreviewFailureHint;
}

std::string basename_of(const std::string& path) {
    size_t q = path.find_last_of("\\/");
    return q == std::string::npos ? path : path.substr(q + 1);
}

Json producer_json() {
    Json p = Json::object();
    p.set("name", Json::string(kProductName));
    p.set("version", Json::string(kProductVersion));
    p.set("role", Json::string("product"));
    return p;
}

namespace {
std::chrono::steady_clock::time_point g_program_start = std::chrono::steady_clock::now();
}

void init_program_start() { g_program_start = std::chrono::steady_clock::now(); }

double ms_since_program_start() {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - g_program_start).count();
}

Json str_or_null(const std::string& s) { return s.empty() ? Json::null() : Json::string(s); }

} // namespace statflow
