#include "ops.h"
#include "support/util.h"
#include "support/sha256.h"
#include <cstdio>
#include <filesystem>

namespace statflow {

bool write_json_result(const std::string& path, const Json& j, std::string& err) {
    std::string text = j.dump(true) + "\n";
    if (!write_file_text(path, text)) {
        err = "cannot write result file: " + path;
        return false;
    }
    return true;
}

std::string request_id_from_opts(const OptMap& opts, bool& ok, std::string& err_msg) {
    ok = true;
    auto it = opts.find("request-id");
    if (it == opts.end()) return generate_request_id();
    if (!valid_request_id(it->second)) {
        ok = false;
        err_msg = "invalid --request-id (must match ^[A-Za-z0-9_.-]{1,64}$)";
        return std::string();
    }
    return it->second;
}

Json make_error_json(const std::string& code, const std::string& message, const Json& details,
                     const std::string& hint) {
    Json err = Json::object();
    err.set("code", Json::string(code));
    err.set("message", Json::string(message));
    err.set("details", details);
    err.set("hint", Json::string(hint));
    return err;
}

int input_fingerprint(const std::string& path, std::string& sha_out, long long& size_out, bool& ok) {
    ok = false;
    sha_out.clear();
    size_out = 0;
    std::string raw;
    if (!is_regular_file(path) || !read_file_bytes(path, raw)) return 3;
    sha_out = sha256_hex(raw);
    size_out = static_cast<long long>(raw.size());
    ok = true;
    return 0;
}

bool test_cancel_reached(long long records_processed) {
    static const long long threshold = [] {
        std::string v = get_env("STATFLOW_TEST_CANCEL_AFTER_RECORDS");
        if (v.empty()) return -1LL;
        long long n = -1;
        if (!parse_strict_int64(v, n)) return -1LL;
        return n;
    }();
    if (threshold >= 0 && records_processed >= threshold) g_cancel_flag = true;
    return g_cancel_flag.load();
}

} // namespace statflow
