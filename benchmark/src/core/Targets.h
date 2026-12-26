#pragma once
#include "Model.h"
#include <memory>
#include <string>

namespace csvbench {

struct TargetResult {
    bool ok = false;
    ErrorInfo error;
    Answer answer;
    double elapsed_ms = 0.0;
    double total_ms = 0.0;
    long long baseline_ws_bytes = -1;
    long long peak_ws_bytes = -1;
    std::optional<int> threads_actual;
    // Optional library introspection for csv-parser methods (B/C); -1 means not applicable.
    int library_parse_worker_count = -1;
    long long library_speculative_chunks = -1;
    long long library_chunk_size = -1;
    int library_threading = -1; // -1 unknown, 0 false, 1 true
};

struct TargetFullResult {
    bool ok = false;
    bool unsupported = false;
    ErrorInfo error;
    Answer answer;
    std::string content_sha256;
};

// Unified interface implemented by all six schemes (A..F).
class ICsvTarget {
public:
    virtual ~ICsvTarget() = default;
    virtual std::string method() const = 0;
    virtual TargetResult run(const Config& cfg, const std::string& input_path) = 0;
    // Independent full validation using the scheme's own parsing engine (never used in timed measurement).
    virtual TargetFullResult full_verify(const Config& cfg, const std::string& input_path) = 0;
};

class NativeCsvTarget : public ICsvTarget {
public:
    std::string method() const override { return "A"; }
    TargetResult run(const Config& cfg, const std::string& input_path) override;
    TargetFullResult full_verify(const Config& cfg, const std::string& input_path) override;
};

class CsvParserTarget : public ICsvTarget {
public:
    std::string method() const override { return "C"; }
    TargetResult run(const Config& cfg, const std::string& input_path) override;
    TargetFullResult full_verify(const Config& cfg, const std::string& input_path) override;
};

class PythonTarget : public ICsvTarget {
public:
    std::string method() const override { return "D"; }
    TargetResult run(const Config& cfg, const std::string& input_path) override;
    TargetFullResult full_verify(const Config& cfg, const std::string& input_path) override;
};

std::unique_ptr<ICsvTarget> make_target(const Config& cfg);
TargetFullResult full_verify_target(const Config& cfg, const std::string& input_path);
std::string resolve_python_worker_script();

} // namespace csvbench
