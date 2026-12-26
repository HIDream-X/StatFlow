#pragma once
#include "Json.h"
#include "Model.h"
#include <string>

namespace csvbench {

struct FullVerifyOutcome {
    bool parsed = false;
    ErrorInfo error;
    Answer answer;
    std::string content_sha256;
};

// Independent strict RFC4180/LF/UTF-8 reader for full content verification.
// It never runs inside the timed method path; it validates a written file.
FullVerifyOutcome full_verify_file(const std::string& path);

ExpectedAnswer expected_from_json(const Json* std_ans);
bool utf8_valid(const std::string& bytes);
bool read_file_bytes(const std::string& path, std::string& out);
std::string app_dir_join(const std::string& base, const std::string& rel);

} // namespace csvbench
